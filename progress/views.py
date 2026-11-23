from django.contrib.auth.decorators import login_required
from django.core.paginator import EmptyPage, Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .gamification import leaderboard_row, leaderboard_users
from .models import Attempt
from .services import personal_summary


def history_page(rows, raw_page):
    if not raw_page.isascii() or not raw_page.isdecimal() or len(raw_page) > 6:
        raise Http404("Invalid history page.")
    try:
        return Paginator(rows, 20).page(int(raw_page))
    except EmptyPage as exc:
        raise Http404("History page unavailable.") from exc


@login_required
@require_GET
def overview(request):
    summary = personal_summary(request.user, include_recommendations=False)
    attempts = Attempt.objects.filter(user=request.user)
    summary.update(
        attempts.aggregate(
            attempt_count=Count("pk"), correct_attempt_count=Count("pk", filter=Q(is_correct=True))
        )
    )
    summary["completion_page"] = history_page(
        summary["completion_history"], request.GET.get("completions_page", "1")
    )
    summary["attempt_page"] = history_page(
        attempts.select_related("challenge")
        .only(
            "id",
            "challenge_id",
            "is_correct",
            "submitted_at",
            "challenge__title",
            "challenge__slug",
            "challenge__is_published",
        )
        .order_by("-submitted_at", "-pk"),
        request.GET.get("attempts_page", "1"),
    )
    return render(request, "progress/overview.html", summary)


@login_required
@require_GET
def dashboard(request):
    return render(request, "progress/dashboard.html", personal_summary(request.user))


@require_GET
def leaderboard(request):
    raw_page = request.GET.get("page", "1")
    if not raw_page.isascii() or not raw_page.isdecimal() or len(raw_page) > 6:
        raise Http404("Invalid page.")
    try:
        page = Paginator(leaderboard_users(), 20).page(int(raw_page))
    except EmptyPage as exc:
        raise Http404("Page unavailable.") from exc
    rows = [
        leaderboard_row(row, page.start_index() + index, request.user.pk)
        for index, row in enumerate(page.object_list)
    ]
    return render(request, "progress/leaderboard.html", {"page_obj": page, "leaders": rows})
