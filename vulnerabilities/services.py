"""Bounded backend-only NVD client. No database writes or automatic retries."""

import hashlib
import json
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

from . import metadata
from .metadata import text as _text
from .validators import CVE_PATTERN, MAX_PAGES, PAGE_SIZE, clean_query, search_parameters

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


def _metric(data):
    """Return the preferred assessment for existing callers."""
    return next(iter(metadata.metrics(data)), {})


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
    weaknesses = list(dict.fromkeys(weaknesses))[:20]
    metrics = metadata.metrics(cve.get("metrics"))
    groups = metadata.configurations(cve.get("configurations"))
    affected = metadata.affected_products(cve.get("affected"))
    return {
        "id": cve_id,
        "description": _text(description.get("value")) or "Description not available.",
        "published": _date(cve.get("published")),
        "modified": _date(cve.get("lastModified")),
        "status": _text(cve.get("vulnStatus"), 100) or "Not provided",
        "metric": metrics[0] if metrics else {},
        "metrics": metrics,
        "weaknesses": weaknesses,
        "weakness_links": metadata.weakness_links(weaknesses),
        "configurations": groups,
        "affected": affected,
        "products": metadata.product_summary(affected, groups),
        "ssvc": metadata.ssvc(cve.get("metrics")),
        "kev": metadata.kev(cve),
        "references": metadata.references(cve.get("references")),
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


def _fetch_page(query, page, is_cve_lookup, failed_cache_key, filters):
    """Send one bounded request and translate upstream failures for the caller."""
    parameters = {"resultsPerPage": PAGE_SIZE, "startIndex": (page - 1) * PAGE_SIZE}
    if is_cve_lookup:
        parameters["cveIds"] = query
    else:
        parameters["keywordSearch"] = query
    parameters.update(filters)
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


def search(query, page=1, **filters):
    """Validate a search and use the cache before taking an outbound request slot."""
    query = clean_query(query)
    if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= MAX_PAGES:
        raise ValidationError("Choose a page between 1 and 20.")
    is_cve_lookup = bool(CVE_PATTERN.fullmatch(query))
    if is_cve_lookup and page != 1:
        raise ValidationError("CVE ID lookups have only one page.")
    parameters = search_parameters(query, **filters)
    query_key = json.dumps([query.casefold(), parameters], sort_keys=True)
    query_digest = hashlib.sha256(query_key.encode()).hexdigest()
    response_cache_key = f"nvd:v2:response:{query_digest}:{page}"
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
        result = _fetch_page(query, page, is_cve_lookup, failed_cache_key, parameters)
        cache.set(response_cache_key, result, timeout=CACHE_SECONDS)
        # A card's detail page reuses the same normalised data instead of another request.
        for record in result["records"]:
            cache.set("nvd:v2:record:" + record["id"], record, timeout=CACHE_SECONDS)
        return result
    finally:
        OUTBOUND_LOCK.release()


def detail(cve_id):
    cve_id = clean_query(cve_id)
    if not CVE_PATTERN.fullmatch(cve_id):
        raise ValidationError("Use a complete CVE ID.")
    record = cache.get("nvd:v2:record:" + cve_id)
    if record is not None:
        return record
    result = search(cve_id)
    return result["records"][0] if result["records"] else None
