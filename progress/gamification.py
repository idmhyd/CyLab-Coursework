"""Read-only gamification derived from trusted completion records."""

from dataclasses import dataclass
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce, Lower
from django.utils import timezone

XP_PER_LEVEL = 100
LEVEL_TITLES = (
    "Beginner",
    "Explorer",
    "Analyst",
    "Defender",
    "Specialist",
    "Practitioner",
    "Responder",
    "Researcher",
    "Mentor",
    "Expert",
)


def level_summary(xp):
    """Keep the original 100-XP thresholds; levels above ten retain Expert title."""
    level = xp // XP_PER_LEVEL + 1
    xp_in_current_level = xp % XP_PER_LEVEL
    title_index = min(level, len(LEVEL_TITLES)) - 1
    return {
        "level": level,
        "level_title": LEVEL_TITLES[title_index],
        "next_level_xp": level * XP_PER_LEVEL,
        "xp_remaining": XP_PER_LEVEL - xp_in_current_level,
        "level_percentage": xp_in_current_level,
    }


@dataclass(frozen=True)
class Achievement:
    key: str
    name: str
    description: str
    target: int
    field: str = ""
    value: str = ""


ACHIEVEMENTS = (
    Achievement("first_step", "First Step", "Complete your first lab.", 1),
    Achievement("easy_start", "Easy Start", "Complete 5 Easy labs.", 5, "difficulty", "easy"),
    Achievement(
        "getting_serious", "Getting Serious", "Complete a Medium lab.", 1, "difficulty", "medium"
    ),
    Achievement("hard_mode", "Hard Mode", "Complete a Hard lab.", 1, "difficulty", "hard"),
    Achievement(
        "web_learner",
        "Web Learner",
        "Complete 5 Web Security labs.",
        5,
        "path__slug",
        "web-security",
    ),
    Achievement(
        "crypto_learner",
        "Crypto Learner",
        "Complete 5 Cryptography labs.",
        5,
        "path__slug",
        "cryptography",
    ),
    Achievement(
        "network_learner",
        "Network Learner",
        "Complete 5 Network Fundamentals labs.",
        5,
        "path__slug",
        "network-fundamentals",
    ),
    Achievement(
        "forensics_learner",
        "Forensics Learner",
        "Complete 5 Digital Forensics labs.",
        5,
        "path__slug",
        "digital-forensics",
    ),
    Achievement(
        "osint_learner",
        "OSINT Learner",
        "Complete 5 OSINT Basics labs.",
        5,
        "path__slug",
        "osint-basics",
    ),
    Achievement(
        "terminal_user",
        "Terminal User",
        "Complete a simulated terminal lab.",
        1,
        "exercise_format",
        "terminal",
    ),
    Achievement(
        "investigator",
        "Investigator",
        "Complete 5 investigation labs.",
        5,
        "exercise_format",
        "investigation",
    ),
    Achievement("ten_down", "Ten Down", "Complete 10 labs.", 10),
    Achievement("halfway_there", "Halfway There", "Complete 20 labs.", 20),
    Achievement("lab_veteran", "Lab Veteran", "Complete 40 labs.", 40),
)


def achievement_summary(completions):
    """Unlock timestamp is the Nth matching completion, never a new persisted row."""
    history = sorted(
        completions, key=lambda completion: (completion["completed_at"], completion["id"])
    )
    achievements = []
    for badge in ACHIEVEMENTS:
        matching_completions = []
        for completion in history:
            if not badge.field or completion[f"challenge__{badge.field}"] == badge.value:
                matching_completions.append(completion)
        matching_count = len(matching_completions)
        unlocked = matching_count >= badge.target
        unlocked_at = None
        if unlocked:
            unlocked_at = matching_completions[badge.target - 1]["completed_at"]
        achievements.append(
            {
                "key": badge.key,
                "name": badge.name,
                "description": badge.description,
                "target": badge.target,
                "progress": min(matching_count, badge.target),
                "unlocked": unlocked,
                "unlocked_at": unlocked_at,
            }
        )
    return achievements


def streak_summary(completed_at, *, today=None):
    """Use the server's configured calendar (UTC); yesterday keeps a streak alive."""
    server_zone = timezone.get_default_timezone()
    today = today or timezone.localdate(timezone=server_zone)
    completion_days = set()
    for timestamp in completed_at:
        completion_day = timezone.localtime(timestamp, server_zone).date()
        if completion_day <= today:
            completion_days.add(completion_day)
    longest_streak = 0
    consecutive_days = 0
    previous_day = None
    for completion_day in sorted(completion_days):
        if previous_day == completion_day - timedelta(days=1):
            consecutive_days += 1
        else:
            consecutive_days = 1
        longest_streak = max(longest_streak, consecutive_days)
        previous_day = completion_day
    current_streak = 0
    if previous_day is not None and previous_day >= today - timedelta(days=1):
        current_streak = consecutive_days
    return {"current_streak": current_streak, "longest_streak": longest_streak}


def leaderboard_users():
    """One completion join; paginate before rendering, with no per-user queries."""
    annotations = {
        "earned_xp": Coalesce(Sum("completions__xp_awarded"), 0),
        "completed_count": Count("completions"),
    }
    for badge in ACHIEVEMENTS:
        if badge.field:
            annotations[f"badge_{badge.key}"] = Count(
                "completions", filter=Q(**{f"completions__challenge__{badge.field}": badge.value})
            )
    return (
        get_user_model()
        .objects.filter(is_active=True)
        .annotate(**annotations)
        .order_by("-earned_xp", "-completed_count", Lower("username"), "pk")
        .values("id", "username", *annotations)
    )


def leaderboard_row(row, rank, user_id):
    """Explicit public output excludes all private identity and validation fields."""
    achievement_count = 0
    for badge in ACHIEVEMENTS:
        count = row["completed_count"]
        if badge.field:
            count = row[f"badge_{badge.key}"]
        if count >= badge.target:
            achievement_count += 1
    return {
        "rank": rank,
        "username": row["username"],
        "total_xp": row["earned_xp"],
        "completed_count": row["completed_count"],
        "is_current_user": row["id"] == user_id,
        "achievement_count": achievement_count,
        **level_summary(row["earned_xp"]),
    }
