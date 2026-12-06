from datetime import date, datetime, timedelta
from datetime import timezone as datetime_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.paginator import Paginator
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from learning.models import Challenge
from progress.gamification import (
    ACHIEVEMENTS,
    achievement_summary,
    leaderboard_row,
    leaderboard_users,
    level_summary,
    streak_summary,
)
from progress.models import Attempt, Completion, InvestigationProgress, TerminalState
from progress.services import award_completion, personal_summary, total_xp


class LevelTests(SimpleTestCase):
    def test_thresholds_preserve_existing_levels(self):
        for xp, expected in [(0, 1), (99, 1), (100, 2), (199, 2), (200, 3), (3750, 38)]:
            with self.subTest(xp=xp):
                self.assertEqual(level_summary(xp)["level"], expected)

    def test_next_level_and_percentage(self):
        self.assertEqual(
            level_summary(250),
            {
                "level": 3,
                "level_title": "Analyst",
                "next_level_xp": 300,
                "xp_remaining": 50,
                "level_percentage": 50,
            },
        )

    def test_threshold_resets_progress(self):
        for xp in [0, 100, 900, 10000]:
            summary = level_summary(xp)
            self.assertEqual(summary["level_percentage"], 0)
            self.assertEqual(summary["xp_remaining"], 100)
            self.assertEqual(summary["next_level_xp"], xp + 100)

    def test_titles_continue_for_high_levels(self):
        self.assertEqual(level_summary(400)["level_title"], "Specialist")
        self.assertEqual(level_summary(500)["level_title"], "Practitioner")
        self.assertEqual(level_summary(10000)["level_title"], "Expert")


class StreakTests(SimpleTestCase):
    today = date(2026, 1, 2)

    def stamps(self, offsets):
        return [
            datetime.combine(
                self.today + timedelta(days=offset),
                datetime.min.time(),
                tzinfo=datetime_timezone.utc,
            )
            for offset in offsets
        ]

    def test_empty_history(self):
        self.assertEqual(
            streak_summary([], today=self.today), {"current_streak": 0, "longest_streak": 0}
        )

    def test_today_and_same_day_duplicates(self):
        self.assertEqual(
            streak_summary(self.stamps([0, 0, 0]), today=self.today),
            {"current_streak": 1, "longest_streak": 1},
        )

    def test_consecutive_days_cross_year_boundary(self):
        self.assertEqual(
            streak_summary(self.stamps([0, -2, -1]), today=self.today),
            {"current_streak": 3, "longest_streak": 3},
        )

    def test_yesterday_keeps_streak_alive(self):
        self.assertEqual(
            streak_summary(self.stamps([-3, -2, -1]), today=self.today)["current_streak"], 3
        )

    def test_gap_resets_current_but_keeps_longest(self):
        self.assertEqual(
            streak_summary(self.stamps([-7, -6, -5, -1, 0]), today=self.today),
            {"current_streak": 2, "longest_streak": 3},
        )

    def test_expired_streak(self):
        self.assertEqual(
            streak_summary(self.stamps([-4, -3, -2]), today=self.today),
            {"current_streak": 0, "longest_streak": 3},
        )

    def test_future_dates_do_not_count(self):
        self.assertEqual(streak_summary(self.stamps([1, 2]), today=self.today)["longest_streak"], 0)

    @override_settings(TIME_ZONE="UTC")
    def test_configured_calendar_ignores_request_timezone(self):
        stamps = [
            datetime(2026, 1, 1, 23, 30, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 2, 0, 30, tzinfo=datetime_timezone.utc),
        ]
        with timezone.override("America/New_York"):
            self.assertEqual(streak_summary(stamps, today=self.today)["current_streak"], 2)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class GamificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_challenges", legacy_only=True, verbosity=0)
        cls.user = get_user_model().objects.create_user(
            username="learner", email="private@example.com", bio="Private learning bio"
        )
        cls.other = get_user_model().objects.create_user(
            username="other", email="other@example.com"
        )
        cls.labs = list(Challenge.objects.filter(is_published=True).order_by("pk"))

    def complete(self, labs=None, user=None, xp=None):
        return [
            Completion.objects.create(
                user=user or self.user,
                challenge=lab,
                xp_awarded=lab.xp_reward if xp is None else xp,
            )
            for lab in (labs if labs is not None else self.labs)
        ]

    def badge(self, key):
        return next(b for b in personal_summary(self.user)["achievements"] if b["key"] == key)

    def test_empty_achievements(self):
        summary = personal_summary(self.user)
        self.assertEqual(len(summary["achievements"]), 14)
        self.assertEqual(summary["unlocked_achievements"], [])
        self.assertEqual(summary["total_xp"], 0)

    def test_every_achievement_unlocks_from_complete_library(self):
        self.complete()
        badges = personal_summary(self.user)["achievements"]
        self.assertEqual(len({b["key"] for b in badges}), 14)
        self.assertTrue(all(b["unlocked"] and b["unlocked_at"] for b in badges))

    def test_each_achievement_boundary_and_unlock_time(self):
        for badge in ACHIEVEMENTS:
            with self.subTest(badge=badge.key):
                rows = [
                    {
                        "id": n,
                        "challenge__difficulty": "easy",
                        "challenge__path__slug": "web-security",
                        "challenge__exercise_format": "text",
                        "completed_at": datetime(2026, 1, 1, tzinfo=datetime_timezone.utc)
                        + timedelta(minutes=n),
                        **({f"challenge__{badge.field}": badge.value} if badge.field else {}),
                    }
                    for n in range(badge.target)
                ]
                before = next(b for b in achievement_summary(rows[:-1]) if b["key"] == badge.key)
                after = next(b for b in achievement_summary(rows) if b["key"] == badge.key)
                self.assertFalse(before["unlocked"])
                self.assertTrue(after["unlocked"])
                self.assertEqual(after["unlocked_at"], rows[-1]["completed_at"])

    def test_first_step_idempotency_and_repeat_xp(self):
        lab = self.labs[0]
        completion, _ = award_completion(user=self.user, challenge=lab)
        before = self.badge("first_step")
        award_completion(user=self.user, challenge=lab)
        after = self.badge("first_step")
        self.assertEqual(before, after)
        self.assertEqual(before["unlocked_at"], completion.completed_at)
        self.assertEqual(total_xp(self.user), lab.xp_reward)
        self.assertEqual(Completion.objects.count(), 1)

    def test_attempts_stages_and_commands_do_not_unlock_achievements(self):
        lab = self.labs[0]
        Attempt.objects.create(user=self.user, challenge=lab, is_correct=True)
        Attempt.objects.create(user=self.user, challenge=lab, is_correct=False)
        TerminalState.objects.create(
            user=self.user, challenge=lab, history=[{"command": "pwd", "output": "/"}]
        )
        InvestigationProgress.objects.create(
            user=self.user, challenge=lab, completed_steps=["step_1"]
        )
        summary = personal_summary(self.user)
        self.assertEqual(summary["unlocked_achievements"], [])
        self.assertEqual(summary["current_streak"], 0)
        self.assertEqual(summary["total_xp"], 0)

    def test_other_users_progress_is_excluded(self):
        self.complete(user=self.other)
        summary = personal_summary(self.user)
        self.assertEqual(summary["completed_count"], 0)
        self.assertEqual(summary["unlocked_achievements"], [])
        self.assertEqual(len(summary["recent_completions"]), 0)

    def test_dashboard_statistics(self):
        self.complete(self.labs[:2], xp=125)
        self.client.force_login(self.user)
        response = self.client.get(reverse("progress:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_xp"], 250)
        self.assertEqual(response.context["level"], 3)
        self.assertEqual(response.context["completed_count"], 2)
        self.assertEqual(response.context["available_count"], 40)
        self.assertEqual(response.context["completion_percentage"], 5)
        self.assertContains(response, "250 XP")
        self.assertContains(response, "50 XP to level 4")
        self.assertContains(response, "2 / 40")
        self.assertContains(response, "Continue learning")
        self.assertContains(response, "View full progress")
        self.assertContains(response, f'href="{reverse("progress:overview")}"')
        for heading in [
            "Progress by learning path",
            "Completed by difficulty",
            "Completed by challenge format",
            "Completed lab history",
            "Attempt history",
            "Longest completion streak",
        ]:
            self.assertNotContains(response, heading)

    def test_dashboard_activity_and_recent_achievements_are_small_and_newest_first(self):
        completions = self.complete()
        self.client.force_login(self.user)
        response = self.client.get(reverse("progress:dashboard"))
        recent = response.context["recent_achievements"]
        self.assertEqual(len(recent), 3)
        self.assertEqual(
            [badge["unlocked_at"] for badge in recent],
            sorted(
                [badge["unlocked_at"] for badge in response.context["achievements"]], reverse=True
            )[:3],
        )
        self.assertEqual(response.content.count(b'class="card achievement unlocked"'), 3)
        self.assertEqual(response.content.count(b"<li><div>"), 5)
        self.assertContains(response, completions[-1].challenge.title)
        self.assertContains(response, "View all achievements")
        self.assertNotContains(response, "Locked")
        response = self.client.get(reverse("progress:overview"))
        self.assertEqual(response.content.count(b'class="card achievement unlocked"'), 14)

    def test_dashboard_has_three_recommendations_and_continues_with_first(self):
        self.complete(self.labs[:2])
        self.client.force_login(self.user)
        response = self.client.get(reverse("progress:dashboard"))
        recommendations = response.context["recommendations"]
        self.assertEqual(len(recommendations), 3)
        next_lab_url = reverse("learning:challenge", args=[recommendations[0]["slug"]])
        self.assertContains(
            response,
            f'<a class="button" href="{next_lab_url}">Continue learning</a>',
            html=True,
        )
        self.assertFalse({lab.pk for lab in self.labs[:2]} & {lab["id"] for lab in recommendations})

    def test_progress_has_detailed_breakdowns_and_repeat_attempt_statistics(self):
        self.complete(self.labs[:3], xp=17)
        self.complete(self.labs[3:5], user=self.other)
        Attempt.objects.bulk_create(
            [
                Attempt(user=self.user, challenge=self.labs[0], is_correct=correct)
                for correct in [False, True, True]
            ]
            + [Attempt(user=self.other, challenge=self.labs[0], is_correct=True)]
        )
        Challenge.objects.filter(pk=self.labs[0].pk).update(is_published=False, xp_reward=999)
        self.client.force_login(self.user)
        response = self.client.get(reverse("progress:overview"))
        self.assertEqual(response.context["total_xp"], 51)
        self.assertEqual(response.context["attempt_count"], 3)
        self.assertEqual(response.context["correct_attempt_count"], 2)
        self.assertEqual(response.context["completed_count"], 3)
        self.assertEqual(response.context["published_completed_count"], 2)
        for rows in ["paths", "difficulties", "formats"]:
            self.assertEqual(sum(row["completed"] for row in response.context[rows]), 3)
        self.assertEqual(len(response.context["paths"]), 5)
        self.assertEqual(len(response.context["formats"]), len(Challenge.Format.choices))
        for text in [
            "Progress by learning path",
            "Completed by difficulty",
            "Completed by challenge format",
            "Completed lab history",
            "Attempt history",
            "Archived",
            "Achievements",
            "Correct attempts, including repeats",
        ]:
            self.assertContains(response, text)
        self.assertNotContains(response, "Recommended next labs")
        self.assertNotContains(response, 'aria-label="Progress toward next level"')
        self.assertNotContains(
            response, f'href="{reverse("learning:challenge", args=[self.labs[0].slug])}"'
        )

    def test_progress_histories_are_complete_paginated_and_user_owned(self):
        completions = self.complete(self.labs[:25])
        self.complete(self.labs[:2], user=self.other)
        attempts = Attempt.objects.bulk_create(
            [Attempt(user=self.user, challenge=self.labs[0], is_correct=False) for _ in range(41)]
        )
        Attempt.objects.create(user=self.other, challenge=self.labs[0], is_correct=True)
        # Equal timestamps must still give stable page boundaries.
        Attempt.objects.filter(user=self.user).update(submitted_at=timezone.now())
        Completion.objects.filter(user=self.user).update(completed_at=timezone.now())
        self.client.force_login(self.user)
        url = reverse("progress:overview")
        first = self.client.get(url)
        second = self.client.get(url, {"completions_page": "2", "attempts_page": "2"})
        third = self.client.get(url, {"completions_page": "2", "attempts_page": "3"})
        self.assertEqual(
            [len(first.context["completion_page"]), len(second.context["completion_page"])], [20, 5]
        )
        self.assertEqual(
            [
                row["id"]
                for response in [first, second]
                for row in response.context["completion_page"]
            ],
            [completion.pk for completion in reversed(completions)],
        )
        self.assertEqual(
            [
                attempt.pk
                for response in [first, second, third]
                for attempt in response.context["attempt_page"]
            ],
            [attempt.pk for attempt in reversed(attempts)],
        )
        self.assertContains(second, "?completions_page=2&amp;attempts_page=3#attempt-history")
        self.assertContains(second, "?completions_page=1&amp;attempts_page=2#completion-history")
        self.assertContains(second, 'aria-label="Completed lab history pages"')
        self.assertContains(second, 'aria-label="Attempt history pages"')

    def test_progress_history_page_bounds_and_empty_states(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("progress:overview"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No completed labs yet")
        self.assertContains(response, "No attempts yet")
        for field in ["completions_page", "attempts_page"]:
            for value in ["", "0", "-1", "2", "1000000", "999999", "abc", "1.5", "١"]:
                with self.subTest(field=field, value=value):
                    self.assertEqual(
                        self.client.get(reverse("progress:overview"), {field: value}).status_code,
                        404,
                    )

    def test_profile_statistics_and_privacy(self):
        self.complete(self.labs[:1], xp=250)
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, "learner")
        self.assertContains(response, "Analyst")
        self.assertContains(response, "Member since")
        self.assertEqual(response.context["total_xp"], 250)
        self.assertEqual(response.context["completed_count"], 1)
        self.assertNotContains(response, self.user.email)
        self.assertNotContains(response, self.other.email)
        self.assertContains(response, self.user.bio)
        self.assertContains(response, "Learning summary")
        self.assertContains(response, "View full progress")
        self.assertContains(response, "Featured achievements")
        for text in [
            "Progress by learning path",
            "Completed by difficulty",
            "Recent activity",
            "Completed lab history",
            "Attempt history",
            "Recommended next labs",
        ]:
            self.assertNotContains(response, text)

    def test_level_consistency_on_all_pages(self):
        self.complete(self.labs[:1], xp=450)
        self.client.force_login(self.user)
        for name in ["progress:dashboard", "progress:overview", "accounts:profile"]:
            response = self.client.get(reverse(name))
            self.assertEqual(response.context["level"], 5)
            self.assertContains(response, "Specialist")
        response = self.client.get(reverse("progress:leaderboard"))
        self.assertEqual(response.context["leaders"][0]["level"], 5)

    def test_private_pages_require_login_and_post_is_rejected(self):
        for name in ["progress:dashboard", "progress:overview", "accounts:profile"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)
        self.client.force_login(self.user)
        for name in [
            "progress:dashboard",
            "progress:overview",
            "accounts:profile",
            "progress:leaderboard",
        ]:
            self.assertEqual(
                self.client.post(
                    reverse(name), {"xp": "99999", "achievement": "lab_veteran"}
                ).status_code,
                405,
            )
        self.assertEqual(total_xp(self.user), 0)

    def test_read_pages_preserve_completion_xp_and_activity(self):
        completions = self.complete(self.labs[:2], xp=17)
        before = list(Completion.objects.values())
        self.client.force_login(self.user)
        for name in [
            "progress:dashboard",
            "progress:overview",
            "accounts:profile",
            "progress:leaderboard",
        ]:
            self.client.get(reverse(name), {"xp": "99999", "level": "500", "badges": "14"})
        self.assertEqual(list(Completion.objects.values()), before)
        self.assertEqual(total_xp(self.user), 34)
        self.assertEqual(Attempt.objects.count(), 0)
        self.assertEqual(len(completions), 2)

    def test_withdrawn_labs_preserve_historical_achievements_and_xp(self):
        self.complete(self.labs[:1], xp=77)
        Challenge.objects.filter(pk=self.labs[0].pk).update(is_published=False, xp_reward=999)
        summary = personal_summary(self.user)
        self.assertEqual(summary["total_xp"], 77)
        self.assertEqual(summary["completed_count"], 1)
        self.assertEqual(summary["published_completed_count"], 0)
        self.assertEqual(summary["completion_percentage"], 0)
        self.assertTrue(self.badge("first_step")["unlocked"])

    def test_recent_completions_are_bounded_newest_first(self):
        completions = self.complete(self.labs[:10])
        recent = personal_summary(self.user)["recent_completions"]
        self.assertEqual(len(recent), 6)
        self.assertEqual(
            [row["id"] for row in recent], [row.pk for row in reversed(completions[-6:])]
        )

    def test_recommendations_are_unfinished_published_easy_and_deterministic(self):
        self.complete(self.labs[:2])
        first = personal_summary(self.user)["recommendations"]
        self.assertEqual(first, personal_summary(self.user)["recommendations"])
        self.assertEqual(len(first), 3)
        self.assertTrue(all(row["difficulty"] == "easy" for row in first))
        self.assertFalse({row["id"] for row in first} & {lab.pk for lab in self.labs[:2]})
        self.assertFalse(any("answer_hash" in row or "task_data" in row for row in first))

    def test_recommendations_prioritize_paths_with_less_progress(self):
        web = [lab for lab in self.labs if lab.path.slug == "web-security"]
        self.complete(web[:1])
        rows = personal_summary(self.user)["recommendations"]
        self.assertTrue(all(row["path__slug"] != "web-security" for row in rows))

    def test_recommendation_difficulty_advances_when_easy_finished(self):
        self.complete([lab for lab in self.labs if lab.difficulty == "easy"])
        self.assertTrue(
            all(
                row["difficulty"] == "medium"
                for row in personal_summary(self.user)["recommendations"]
            )
        )

    def test_complete_library_has_empty_recommendations(self):
        self.complete()
        summary = personal_summary(self.user)
        self.assertEqual(summary["recommendations"], [])
        self.assertEqual(summary["completion_percentage"], 100)
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("progress:dashboard")), "Library complete")

    def test_recommendations_exclude_drafts(self):
        Challenge.objects.update(is_published=False)
        self.assertEqual(personal_summary(self.user)["recommendations"], [])
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("progress:dashboard")), "No labs available")

    def test_leaderboard_orders_by_snapshot_xp_not_challenge_reward(self):
        self.complete(self.labs[:1], xp=200)
        self.complete(self.labs[:3], user=self.other, xp=50)
        Challenge.objects.update(xp_reward=9999)
        rows = list(leaderboard_users())
        self.assertEqual([row["username"] for row in rows], ["learner", "other"])
        self.assertEqual([row["earned_xp"] for row in rows], [200, 150])

    def test_leaderboard_ties_use_completions_then_case_insensitive_username(self):
        alpha = get_user_model().objects.create_user(username="Alpha")
        self.complete(self.labs[:1], xp=100)
        self.complete(self.labs[:2], user=self.other, xp=50)
        self.complete(self.labs[:2], user=alpha, xp=50)
        self.assertEqual(
            [row["username"] for row in leaderboard_users()], ["Alpha", "other", "learner"]
        )

    def test_leaderboard_case_only_ties_use_id(self):
        first = get_user_model().objects.create_user(username="Case")
        second = get_user_model().objects.create_user(username="case")
        rows = list(leaderboard_users().filter(pk__in=[first.pk, second.pk]))
        self.assertEqual([row["id"] for row in rows], [first.pk, second.pk])

    def test_leaderboard_privacy_and_current_user_highlight(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("progress:leaderboard"))
        self.assertNotContains(response, self.user.email)
        self.assertNotContains(response, self.other.email)
        self.assertNotContains(response, self.user.bio)
        self.assertContains(response, "current-learner")
        self.assertEqual(sum(row["is_current_user"] for row in response.context["leaders"]), 1)
        self.assertTrue(
            all("email" not in row and "password" not in row for row in response.context["leaders"])
        )

    def test_leaderboard_achievement_counts_match_personal_summary(self):
        self.complete()
        row = leaderboard_row(list(leaderboard_users())[0], 1, self.user.pk)
        self.assertEqual(
            row["achievement_count"], len(personal_summary(self.user)["unlocked_achievements"])
        )
        self.assertEqual(row["achievement_count"], 14)
        self.assertEqual(row["total_xp"], 3750)

    def test_leaderboard_pagination_and_global_ranks(self):
        get_user_model().objects.bulk_create(
            [get_user_model()(username=f"member{n:02d}") for n in range(25)]
        )
        response = self.client.get(
            reverse("progress:leaderboard"), {"page": "2", "rank": "1", "xp": "999999"}
        )
        self.assertEqual(len(response.context["leaders"]), 7)
        self.assertEqual(response.context["leaders"][0]["rank"], 21)
        self.assertEqual(response.context["leaders"][-1]["rank"], 27)

    def test_leaderboard_page_bounds(self):
        for page in ["0", "-1", "2", "1000000", "abc", "1.5", "١"]:
            with self.subTest(page=page):
                self.assertEqual(
                    self.client.get(reverse("progress:leaderboard"), {"page": page}).status_code,
                    404,
                )

    def test_leaderboard_has_two_queries_independent_of_page_size(self):
        get_user_model().objects.bulk_create(
            [get_user_model()(username=f"member{n:02d}") for n in range(25)]
        )
        with self.assertNumQueries(2):
            page = Paginator(leaderboard_users(), 20).page(1)
            rows = [leaderboard_row(row, n + 1, None) for n, row in enumerate(page.object_list)]
        self.assertEqual(len(rows), 20)

    def test_inactive_users_excluded_and_empty_public_state(self):
        get_user_model().objects.update(is_active=False)
        response = self.client.get(reverse("progress:leaderboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No active learners yet")

    def test_profile_bio_escapes_html(self):
        self.user.bio = "<script>alert('x')</script>"
        self.user.save()
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:profile"))
        self.assertNotContains(response, "<script>alert")
        self.assertContains(response, "&lt;script&gt;")

    def test_gamification_pages_make_no_external_calls(self):
        self.client.force_login(self.user)
        with patch("urllib.request.urlopen", side_effect=AssertionError("Live network forbidden")):
            for name in [
                "progress:dashboard",
                "progress:overview",
                "accounts:profile",
                "progress:leaderboard",
            ]:
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
