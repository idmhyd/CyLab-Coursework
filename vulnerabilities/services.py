"""Bounded backend-only NVD client. No database writes or automatic retries."""

import hashlib
import json
import math
from http.client import HTTPException
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .validators import CVE_PATTERN, MAX_PAGES, PAGE_SIZE, clean_query

BASE_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
REQUEST_TIMEOUT = 10
CACHE_SECONDS = 900
REQUEST_GAP_SECONDS = 7
OUTBOUND_LOCK = Lock()


class NVDUnavailable(Exception):
    message = "NVD is temporarily unavailable. Please try again shortly."
    status = 503
    retry_after = 30

    def __init__(self):
        super().__init__(self.message)


class NVDRequestLimit(NVDUnavailable):
    message = "Request limit reached. Please wait a moment before trying again."
    status = 429
    retry_after = REQUEST_GAP_SECONDS


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response_stream, status_code, message, headers, new_url):
        # Never forward an API credential to a redirected endpoint.
        return None


def _text(value, limit=10000):
    return value[:limit] if isinstance(value, str) else ""


def _date(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = parse_datetime(value[:64])
        if parsed and timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed, timezone.get_default_timezone())
        return parsed
    except (ValueError, OverflowError):
        return None


def _metric(metrics):
    if not isinstance(metrics, dict):
        return {}
    for key, version in [
        ("cvssMetricV40", "4.0"),
        ("cvssMetricV31", "3.1"),
        ("cvssMetricV30", "3.0"),
        ("cvssMetricV2", "2.0"),
    ]:
        candidates = metrics.get(key)
        if not isinstance(candidates, list):
            continue
        candidates = [metric for metric in candidates if isinstance(metric, dict)]
        # For the same CVSS version, prefer NVD's entry and then a primary entry.
        candidates.sort(
            key=lambda metric: (
                metric.get("source") != "nvd@nist.gov",
                metric.get("type") != "Primary",
            )
        )
        for metric in candidates:
            cvss_data = metric.get("cvssData")
            if not isinstance(cvss_data, dict):
                continue
            score = cvss_data.get("baseScore")
            if isinstance(score, bool) or not isinstance(score, (int, float)):
                continue
            if not math.isfinite(score) or not 0 <= score <= 10:
                continue
            severity = _text(
                cvss_data.get("baseSeverity") or metric.get("baseSeverity"), 20
            ).upper()
            if severity not in {"NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"}:
                if version != "2.0" and score >= 9:
                    severity = "CRITICAL"
                elif score >= 7:
                    severity = "HIGH"
                elif score >= 4:
                    severity = "MEDIUM"
                elif score > 0 or version == "2.0":
                    severity = "LOW"
                else:
                    severity = "NONE"
            return {
                "score": score,
                "severity": severity,
                "version": version,
                "vector": _text(cvss_data.get("vectorString"), 200),
                "source": _text(metric.get("source"), 200),
            }
    return {}


def _record(item):
    if not isinstance(item, dict) or not isinstance(item.get("cve"), dict):
        return None
    cve = item["cve"]
    cve_id = cve.get("id")
    if not isinstance(cve_id, str) or not CVE_PATTERN.fullmatch(cve_id):
        return None
    descriptions = cve.get("descriptions")
    if not isinstance(descriptions, list):
        descriptions = []
    first_description = {}
    description = {}
    for candidate in descriptions:
        if not isinstance(candidate, dict) or not _text(candidate.get("value")):
            continue
        if not first_description:
            first_description = candidate
        if candidate.get("lang") == "en":
            description = candidate
            break
    if not description:
        description = first_description
    weakness_entries = cve.get("weaknesses")
    if not isinstance(weakness_entries, list):
        weakness_entries = []
    weaknesses = []
    for entry in weakness_entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("description"), list):
            continue
        for value in entry["description"]:
            if isinstance(value, dict) and _text(value.get("value"), 100):
                weaknesses.append(_text(value["value"], 100))
    return {
        "id": cve_id,
        "description": _text(description.get("value")) or "Description not available.",
        "published": _date(cve.get("published")),
        "modified": _date(cve.get("lastModified")),
        "status": _text(cve.get("vulnStatus"), 100) or "Not provided",
        "metric": _metric(cve.get("metrics")),
        "weaknesses": list(dict.fromkeys(weaknesses))[:20],
        "nvd_url": "https://nvd.nist.gov/vuln/detail/" + cve_id,
    }


def _parse(payload, query, page):
    if not isinstance(payload, dict) or not isinstance(payload.get("vulnerabilities"), list):
        raise NVDUnavailable()
    total = payload.get("totalResults")
    if isinstance(total, bool) or not isinstance(total, int) or total < 0:
        raise NVDUnavailable()
    records = []
    skipped = 0
    is_cve_lookup = bool(CVE_PATTERN.fullmatch(query))
    for item in payload["vulnerabilities"][:PAGE_SIZE]:
        record = _record(item)
        if record and (not is_cve_lookup or record["id"] == query):
            records.append(record)
        else:
            skipped += 1
    if not records and total > (page - 1) * PAGE_SIZE:
        raise NVDUnavailable()
    return {
        "records": records,
        "total": total,
        "page": page,
        "has_previous": page > 1,
        "has_next": page < MAX_PAGES and page * PAGE_SIZE < total and not is_cve_lookup,
        "limited": total > PAGE_SIZE * MAX_PAGES,
        "partial": bool(skipped),
        "fetched_at": timezone.now(),
    }


def enforce_browser_limit(identity):
    # Fixed window from the first request. Trust REMOTE_ADDR, not forwarded headers.
    visitor_cache_key = "nvd:visitor:" + hashlib.sha256(identity.encode()).hexdigest()
    if cache.add(visitor_cache_key, 1, timeout=60):
        return
    try:
        request_count = cache.incr(visitor_cache_key)
    except ValueError:
        cache.add(visitor_cache_key, 1, timeout=60)
        return
    if request_count > 20:
        error = NVDRequestLimit()
        error.retry_after = 60
        raise error


def _fetch_page(query, page, is_cve_lookup, failed_cache_key):
    """Send one bounded request and translate upstream failures for the caller."""
    parameters = {"resultsPerPage": PAGE_SIZE, "startIndex": (page - 1) * PAGE_SIZE}
    if is_cve_lookup:
        parameters["cveIds"] = query
    else:
        parameters["keywordSearch"] = query
    headers = {"Accept": "application/json", "User-Agent": "CyLab-Coursework/1.0"}
    api_key = settings.NVD_API_KEY
    if api_key:
        headers["apiKey"] = api_key
    request_url = BASE_URL + "?" + urlencode(parameters, quote_via=quote)
    request = Request(request_url, headers=headers)
    try:
        with build_opener(NoRedirects()).open(request, timeout=REQUEST_TIMEOUT) as response:
            response_bytes = response.read(MAX_RESPONSE_BYTES + 1)
        if len(response_bytes) > MAX_RESPONSE_BYTES:
            raise NVDUnavailable()
        payload = json.loads(response_bytes.decode("utf-8"))
        return _parse(payload, query, page)
    except HTTPError as error:
        if error.code in {403, 429}:
            try:
                retry_after = int(error.headers.get("Retry-After", "30"))
                backoff_seconds = max(30, min(300, retry_after))
            except (ValueError, TypeError, AttributeError):
                backoff_seconds = 30
            cache.set("nvd:backoff", True, timeout=backoff_seconds)
        cache.set(failed_cache_key, True, timeout=30)
        raise NVDUnavailable() from None
    except (
        URLError,
        TimeoutError,
        HTTPException,
        OSError,
        ValueError,
        RecursionError,
        NVDUnavailable,
    ):
        cache.set(failed_cache_key, True, timeout=30)
        raise NVDUnavailable() from None


def search(query, page=1):
    """Validate a search and use the cache before taking an outbound request slot."""
    query = clean_query(query)
    if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= MAX_PAGES:
        raise ValidationError("Choose a page between 1 and 20.")
    is_cve_lookup = bool(CVE_PATTERN.fullmatch(query))
    if is_cve_lookup and page != 1:
        raise ValidationError("CVE ID lookups have only one page.")
    query_digest = hashlib.sha256(query.casefold().encode()).hexdigest()
    response_cache_key = f"nvd:v1:response:{query_digest}:{page}"
    failed_cache_key = response_cache_key + ":failed"
    cached_result = cache.get(response_cache_key)
    if cached_result is not None:
        return cached_result
    if cache.get("nvd:backoff") or cache.get(failed_cache_key):
        raise NVDUnavailable()
    if not OUTBOUND_LOCK.acquire(blocking=False):
        raise NVDRequestLimit()
    try:
        # Recheck after acquiring the lock to collapse identical concurrent requests.
        cached_result = cache.get(response_cache_key)
        if cached_result is not None:
            return cached_result
        if cache.get("nvd:backoff") or cache.get(failed_cache_key):
            raise NVDUnavailable()
        if not cache.add("nvd:outbound-slot", True, timeout=REQUEST_GAP_SECONDS):
            raise NVDRequestLimit()
        result = _fetch_page(query, page, is_cve_lookup, failed_cache_key)
        cache.set(response_cache_key, result, timeout=CACHE_SECONDS)
        # A card's detail page reuses the same normalised data instead of another request.
        for record in result["records"]:
            cache.set("nvd:v1:record:" + record["id"], record, timeout=CACHE_SECONDS)
        return result
    finally:
        OUTBOUND_LOCK.release()


def detail(cve_id):
    cve_id = clean_query(cve_id)
    if not CVE_PATTERN.fullmatch(cve_id):
        raise ValidationError("Use a complete CVE ID.")
    record = cache.get("nvd:v1:record:" + cve_id)
    if record is not None:
        return record
    result = search(cve_id)
    return result["records"][0] if result["records"] else None
