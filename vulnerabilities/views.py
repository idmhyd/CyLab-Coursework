from urllib.parse import urlencode

from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .forms import SearchForm
from .services import NVDUnavailable, detail, enforce_browser_limit, search
from .validators import CVE_PATTERN, CVSS_FAMILIES


def _limit(request):
    if request.user.is_authenticated:
        visitor_identity = f"user:{request.user.pk}"
    else:
        remote_address = request.META.get("REMOTE_ADDR", "unknown")
        visitor_identity = "ip:" + remote_address
    enforce_browser_limit(visitor_identity)


def _failure(request, template, context, error):
    response = render(request, template, {**context, "error": error.message}, status=error.status)
    response["Retry-After"] = error.retry_after
    return response


def _result_page(result, version, severity, order):
    records = []
    for record in result["records"]:
        # Never change a cached record's headline metric when a search selects another one.
        matching_version = [
            metric
            for metric in record["metrics"]
            if not version
            or metric["version"] == version
            or (version == "3.x" and metric["version"].startswith("3."))
        ]
        if version and not matching_version:
            continue
        metric = (
            next(
                (
                    metric
                    for metric in matching_version
                    if severity
                    and metric["version"].startswith(CVSS_FAMILIES.get(version, "3") + ".")
                    and metric["severity"] == severity
                ),
                {},
            )
            if severity
            else (matching_version[0] if matching_version else {})
        )
        if severity and version in ("3.0", "3.1") and not metric:
            continue
        records.append({**record, "metric": metric})
    if order == "newest":
        records.sort(
            key=lambda record: (
                record["published"].timestamp() if record["published"] else float("-inf")
            ),
            reverse=True,
        )
    elif order == "score":
        records.sort(key=lambda record: record["metric"].get("score", -1), reverse=True)
    return {**result, "records": records}


@require_GET
def explorer(request):
    form = SearchForm(request.GET if request.GET else None)
    context = {"form": form}
    if not form.is_bound:
        return render(request, "vulnerabilities/explorer.html", context)
    if not form.is_valid():
        return render(request, "vulnerabilities/explorer.html", context, status=400)
    try:
        _limit(request)
        search_query = form.cleaned_data["q"]
        page_number = form.cleaned_data["page"]
        fields = form.cleaned_data
        filters = {
            key: fields[key]
            for key in ("severity", "version", "published_from", "published_to")
            if fields[key]
        }
        result = search(search_query, page_number, **filters)
        context["result"] = _result_page(
            result, fields["version"], fields["severity"], fields["order"]
        )
        context["page_filtered"] = bool(fields["version"])
        context["pagination_query"] = urlencode(
            {
                "q": search_query,
                **filters,
                **({"order": fields["order"]} if fields["order"] else {}),
            }
        )
    except ValidationError as error:
        form.add_error(None, error)
        return render(request, "vulnerabilities/explorer.html", context, status=400)
    except NVDUnavailable as error:
        return _failure(request, "vulnerabilities/explorer.html", context, error)
    return render(request, "vulnerabilities/explorer.html", context)


@require_GET
def vulnerability_detail(request, cve_id):
    cve_id = cve_id.upper()
    if not CVE_PATTERN.fullmatch(cve_id):
        raise Http404("Invalid CVE ID")
    context = {
        "cve_id": cve_id,
        "page_title": f"{cve_id} — CyLab Vulnerability Explorer",
        "page_description": (
            f"Read the public NVD record for {cve_id}, including its description, "
            "CVSS severity and publication dates."
        ),
    }
    try:
        _limit(request)
        context["record"] = detail(cve_id)
    except NVDUnavailable as error:
        return _failure(request, "vulnerabilities/detail.html", context, error)
    return render(
        request, "vulnerabilities/detail.html", context, status=200 if context["record"] else 404
    )
