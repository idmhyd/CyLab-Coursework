from dataclasses import dataclass

from django.db import transaction
from django.db.models import Count, Q, Sum

from learning.models import Challenge, LearningPath
from learning.services import answer_is_correct

from .gamification import achievement_summary, level_summary, streak_summary
from .investigations import definition_digest, saved_steps, validate_findings
from .models import Attempt, Completion, InvestigationProgress


@dataclass(frozen=True)
class SubmissionResult:
    is_correct: bool
    created: bool
    xp_awarded: int
    steps_saved: int = 0
    stage_correct: bool = False


@transaction.atomic
def award_completion(*, user, challenge):
    """Call only after trusted backend validation. Unique rows prevent repeat XP."""
    return Completion.objects.get_or_create(
        user=user, challenge=challenge, defaults={"xp_awarded": challenge.xp_reward}
    )


@transaction.atomic
def submit_answer(*, user, challenge_id, answer, stage=None):
    if not user.is_authenticated or not user.is_active:
        raise ValueError("An active authenticated user is required.")
    # Lock the lab so concurrent submissions cannot overwrite saved stages.
    # The unique completion constraint prevents a second XP award at the database level.
    challenge = Challenge.objects.select_for_update().get(pk=challenge_id, is_published=True)
    steps_saved = 0
    stage_correct = False
    if challenge.exercise_format == Challenge.Format.INVESTIGATION:
        previously_confirmed_steps = saved_steps(user, challenge)
        confirmed_steps, is_correct, stage_correct = validate_findings(
            challenge, answer, previously_confirmed_steps, stage
        )
        InvestigationProgress.objects.update_or_create(
            user=user,
            challenge=challenge,
            defaults={
                "completed_steps": confirmed_steps,
                "definition_digest": definition_digest(challenge),
            },
        )
        steps_saved = len(confirmed_steps)
    else:
        if stage is not None:
            raise ValueError("This lab has no investigation stages.")
        is_correct = answer_is_correct(challenge, answer)
    Attempt.objects.create(user=user, challenge=challenge, is_correct=is_correct)
    if not is_correct:
        return SubmissionResult(
            is_correct=False,
            created=False,
            xp_awarded=0,
            steps_saved=steps_saved,
            stage_correct=stage_correct,
        )
    completion, completion_created = award_completion(user=user, challenge=challenge)
    xp_awarded = completion.xp_awarded if completion_created else 0
    return SubmissionResult(
        is_correct=True,
        created=completion_created,
        xp_awarded=xp_awarded,
        steps_saved=steps_saved,
        stage_correct=stage_correct,
    )


def total_xp(user):
    return user.completions.aggregate(total=Sum("xp_awarded"))["total"] or 0


def progress_summary(user):
    completions = Completion.objects.filter(user=user)
    totals = completions.aggregate(
        xp=Sum("xp_awarded"),
        completed=Count("pk"),
        published=Count("pk", filter=Q(challenge__is_published=True)),
    )
    earned_xp = totals["xp"] or 0
    available_lab_count = Challenge.objects.filter(is_published=True).count()
    completed_published_count = totals["published"]
    # Withdrawn labs still count in history and XP, but not in published percentages.
    path_completion_counts = completions.values("challenge__path_id").annotate(
        count=Count("id"), published=Count("id", filter=Q(challenge__is_published=True))
    )
    counts_by_path_id = {counts["challenge__path_id"]: counts for counts in path_completion_counts}
    learning_paths = LearningPath.objects.annotate(
        available=Count("challenges", filter=Q(challenges__is_published=True))
    ).order_by("order", "title")
    paths = []
    for path in learning_paths:
        counts = counts_by_path_id.get(path.pk, {})
        completed_published_labs = counts.get("published", 0)
        path_percentage = 0
        if path.available:
            path_percentage = round(completed_published_labs / path.available * 100)
        paths.append(
            {
                "title": path.title,
                "slug": path.slug,
                "completed": counts.get("count", 0),
                "published_completed": completed_published_labs,
                "available": path.available,
                "percentage": path_percentage,
            }
        )
    by_difficulty = dict(
        completions.values("challenge__difficulty")
        .annotate(count=Count("id"))
        .values_list("challenge__difficulty", "count")
    )
    completion_percentage = 0
    if available_lab_count:
        completion_percentage = round(completed_published_count / available_lab_count * 100)
    recent_attempts = (
        Attempt.objects.filter(user=user)
        .select_related("challenge")
        .only("id", "user_id", "challenge_id", "is_correct", "submitted_at", "challenge__title")[
            :10
        ]
    )
    return {
        "total_xp": earned_xp,
        **level_summary(earned_xp),
        "completed_count": totals["completed"],
        "available_count": available_lab_count,
        "published_completed_count": completed_published_count,
        "completion_percentage": completion_percentage,
        "paths": paths,
        "difficulties": [
            {"value": value, "label": label, "completed": by_difficulty.get(value, 0)}
            for value, label in Challenge.Difficulty.choices
        ],
        "recent_attempts": recent_attempts,
    }


def personal_summary(user, *, include_recommendations=True):
    """Extend the existing progress service without writing completion or user data."""
    summary = progress_summary(user)
    history = list(
        Completion.objects.filter(user=user)
        .order_by("completed_at", "pk")
        .values(
            "id",
            "challenge_id",
            "completed_at",
            "xp_awarded",
            "challenge__title",
            "challenge__slug",
            "challenge__is_published",
            "challenge__difficulty",
            "challenge__exercise_format",
            "challenge__path__slug",
        )
    )
    achievements = achievement_summary(history)
    unlocked_achievements = [badge for badge in achievements if badge["unlocked"]]
    completions_by_format = dict.fromkeys(Challenge.Format.values, 0)
    for completion in history:
        completions_by_format[completion["challenge__exercise_format"]] += 1
    newest_completions = list(reversed(history))
    newest_achievements = sorted(
        unlocked_achievements, key=lambda badge: (badge["unlocked_at"], badge["key"]), reverse=True
    )
    summary.update(
        achievements=achievements,
        unlocked_achievements=unlocked_achievements,
        recent_achievements=newest_achievements[:3],
        completion_history=newest_completions,
        recent_completions=newest_completions[:6],
        formats=[
            {"label": label, "completed": completions_by_format[value]}
            for value, label in Challenge.Format.choices
        ],
        recommendations=[],
        **streak_summary(row["completed_at"] for row in history),
    )
    if include_recommendations:
        summary["recommendations"] = recommended_labs(user, summary["paths"])
    return summary


def recommended_labs(user, paths):
    """Lowest unfinished difficulty, then less-complete paths and stable title order."""
    path_percentages = {path["slug"]: path["percentage"] for path in paths}
    difficulty_order = {
        value: order for order, (value, _) in enumerate(Challenge.Difficulty.choices)
    }
    completed_lab_ids = Completion.objects.filter(user=user).values("challenge_id")
    candidates = list(
        Challenge.objects.filter(is_published=True)
        .exclude(pk__in=completed_lab_ids)
        .values(
            "id",
            "title",
            "slug",
            "difficulty",
            "xp_reward",
            "path__slug",
            "path__title",
            "path__order",
        )
    )

    def recommendation_priority(lab):
        # Python compares these in order; the final ID gives stable ties.
        return (
            difficulty_order.get(lab["difficulty"], 3),
            path_percentages.get(lab["path__slug"], 0),
            lab["path__order"],
            lab["title"],
            lab["id"],
        )

    candidates.sort(key=recommendation_priority)
    return candidates[:3]
