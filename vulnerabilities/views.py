from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .forms import SearchForm
from .services import NVDUnavailable, detail, enforce_browser_limit, search
from .validators import CVE_PATTERN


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
        context["result"] = search(search_query, page_number)
        context["query"] = search_query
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
