from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from learning.models import Challenge, LearningPath


@require_GET
def home(request):
    paths = list(
        LearningPath.objects.annotate(
            lab_count=Count("challenges", filter=Q(challenges__is_published=True))
        ).order_by("order", "title")
    )
    return render(
        request,
        "core/home.html",
        {
            "paths": paths,
            "mission_count": sum(path.lab_count for path in paths),
            "level_count": len(Challenge.Difficulty.choices),
        },
    )


@require_GET
def robots(request):
    sitemap_url = request.build_absolute_uri(reverse("sitemap"))
    return HttpResponse(
        "User-agent: *\nDisallow: /accounts/\nDisallow: /progress/\n"
        "Disallow: /admin/\nDisallow: /*?\nSitemap: " + sitemap_url + "\n",
        content_type="text/plain",
    )


def bad_request(request, exception):
    # An invalid Host header must not be used again by canonical URL generation.
    return render(
        None,
        "400.html",
        {
            "page_title": "Check your request — CyLab",
            "page_description": (
                "CyLab could not process this request. Check your entries and try again."
            ),
        },
        status=400,
    )


def permission_denied(request, exception):
    return render(request, "403.html", status=403)


def csrf_failure(request, reason=""):
    return render(request, "403.html", status=403)


def page_not_found(request, exception):
    return render(request, "404.html", status=404)


def server_error(request):
    # Do not evaluate sessions or context processors when the database may be down.
    return render(None, "500.html", status=500)
