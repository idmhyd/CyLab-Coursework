from django.db.models import Case, Exists, OuterRef, Value, When

from progress.models import Completion

from .models import Challenge
from .validation import answer_is_correct, normalise_answer  # noqa: F401


def public_challenges(user):
    """Explicit public projection excludes both single-answer and step validation hashes."""
    queryset = Challenge.objects.filter(is_published=True).annotate(
        format_label=Case(
            *[
                When(exercise_format=value, then=Value(label))
                for value, label in Challenge.Format.choices
            ],
            default=Value("Text answer"),
        )
    )
    if user.is_authenticated:
        queryset = queryset.annotate(
            completed=Exists(Completion.objects.filter(user=user, challenge_id=OuterRef("pk")))
        )
    fields = [
        "id",
        "slug",
        "title",
        "description",
        "difficulty",
        "exercise_format",
        "format_label",
        "xp_reward",
        "hint",
        "task_data",
        "path_id",
        "path__title",
        "path__slug",
    ]
    if user.is_authenticated:
        fields.append("completed")
    return queryset.values(*fields)


def filter_challenges(queryset, cleaned):
    if cleaned.get("path"):
        queryset = queryset.filter(path=cleaned["path"])
    if cleaned.get("difficulty"):
        queryset = queryset.filter(difficulty=cleaned["difficulty"])
    if cleaned.get("q"):
        queryset = queryset.filter(title__icontains=cleaned["q"])
    if cleaned.get("exercise_format"):
        queryset = queryset.filter(exercise_format=cleaned["exercise_format"])
    if cleaned.get("completion"):
        queryset = queryset.filter(completed=cleaned["completion"] == "completed")
    return queryset
