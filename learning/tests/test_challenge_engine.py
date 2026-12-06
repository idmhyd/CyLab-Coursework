from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from learning.management.commands.seed_challenges import EXERCISES
from learning.models import Challenge
from progress.models import Attempt, Completion
from progress.services import submit_answer, total_xp


class ChallengeEngineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        cls.user = get_user_model().objects.create_user(username="solver")
        cls.other = get_user_model().objects.create_user(username="other")
        cls.challenge = Challenge.objects.get(slug="cookie-inspection")

    def solve(self, answer="secure", **extra):
        self.client.force_login(self.user)
        return self.client.post(
            reverse("learning:submit", args=[self.challenge.slug]),
            {"answer": answer, **extra},
            follow=True,
        )

    def test_all_five_paths_and_labs_are_public_and_playable(self):
        self.assertEqual(Challenge.objects.filter(is_published=True).count(), 40)
        for exercise in EXERCISES:
            with self.subTest(slug=exercise["slug"]):
                response = self.client.get(reverse("learning:path", args=[exercise["path"]]))
                self.assertContains(response, exercise["title"])
                self.assertContains(response, "50 XP")
                response = self.client.get(reverse("learning:challenge", args=[exercise["slug"]]))
                self.assertContains(response, "Exercise evidence")
                self.assertContains(response, "Log in to solve")
                self.assertEqual(
                    response.context["challenge"]["task_data"]["exercise_text"],
                    exercise["exercise_text"],
                )

    def test_submission_and_progress_require_authentication(self):
        response = self.client.post(
            reverse("learning:submit", args=[self.challenge.slug]), {"answer": "secure"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)
        self.assertEqual(self.client.get(reverse("progress:overview")).status_code, 302)
        self.assertEqual(Attempt.objects.count(), 0)

    def test_correct_answers_for_every_seeded_exercise(self):
        self.client.force_login(self.user)
        for exercise in EXERCISES:
            with self.subTest(slug=exercise["slug"]):
                response = self.client.post(
                    reverse("learning:submit", args=[exercise["slug"]]),
                    {"answer": "  " + exercise["answer"].upper() + "  "},
                    follow=True,
                )
                self.assertContains(response, "You earned 50 XP")
        self.assertEqual(total_xp(self.user), 250)
        self.assertEqual(Completion.objects.filter(user=self.user).count(), 5)
        self.assertEqual(Attempt.objects.filter(user=self.user, is_correct=True).count(), 5)

    def test_incorrect_answer_records_attempt_without_reward(self):
        response = self.solve("incorrect")
        self.assertContains(response, "does not match")
        self.assertFalse(Attempt.objects.get().is_correct)
        self.assertEqual(total_xp(self.user), 0)
        self.assertEqual(Completion.objects.count(), 0)

    def test_repeated_correct_and_incorrect_submissions(self):
        self.solve()
        response = self.solve()
        self.assertContains(response, "no additional XP")
        self.solve("wrong")
        self.assertEqual(Attempt.objects.filter(user=self.user).count(), 3)
        self.assertEqual(total_xp(self.user), 50)
        self.assertEqual(Completion.objects.count(), 1)

    def test_client_cannot_choose_user_xp_or_completion(self):
        self.solve(user=self.other.pk, xp_reward=999999, xp_awarded=999999, is_correct=False)
        self.assertEqual(total_xp(self.user), 50)
        self.assertEqual(total_xp(self.other), 0)
        self.assertEqual(Attempt.objects.get().user, self.user)

    def test_completion_status_belongs_to_current_user(self):
        self.solve()
        response = self.client.get(reverse("learning:path", args=["web-security"]))
        self.assertContains(response, "✓ Completed")
        self.client.force_login(self.other)
        response = self.client.get(reverse("learning:path", args=["web-security"]))
        self.assertNotContains(response, "✓ Completed")
        response = self.client.get(reverse("learning:challenge", args=[self.challenge.slug]))
        self.assertNotContains(response, "your XP has already been awarded")
        self.client.post(
            reverse("learning:submit", args=[self.challenge.slug]), {"answer": "secure"}
        )
        self.assertEqual(total_xp(self.other), 50)
        self.assertEqual(Completion.objects.count(), 2)

    def test_seeds_preserve_ids_hashes_and_progress(self):
        self.solve()
        ids = dict(Challenge.objects.values_list("slug", "pk"))
        hashes = dict(Challenge.objects.values_list("slug", "answer_hash"))
        call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        self.assertEqual(ids, dict(Challenge.objects.values_list("slug", "pk")))
        self.assertEqual(hashes, dict(Challenge.objects.values_list("slug", "answer_hash")))
        self.assertEqual(Challenge.objects.count(), 40)
        self.assertEqual(Completion.objects.count(), 1)
        self.assertEqual(Attempt.objects.count(), 1)
        self.assertEqual(total_xp(self.user), 50)

    def test_answer_hash_not_exposed_and_hints_available(self):
        response = self.client.get(reverse("learning:challenge", args=[self.challenge.slug]))
        self.assertNotContains(response, self.challenge.answer_hash)
        self.assertNotIn("answer_hash", response.context["challenge"])
        self.assertNotIn("answer", response.context["challenge"]["task_data"])
        self.assertContains(response, "Need a hint?")
        self.assertContains(response, self.challenge.hint)
        self.assertTrue(check_password("secure", self.challenge.answer_hash))

    def test_draft_and_unknown_challenges_are_unavailable(self):
        self.challenge.is_published = False
        self.challenge.save()
        self.client.force_login(self.user)
        for slug in [self.challenge.slug, "missing"]:
            self.assertEqual(
                self.client.get(reverse("learning:challenge", args=[slug])).status_code, 404
            )
            self.assertEqual(
                self.client.post(
                    reverse("learning:submit", args=[slug]), {"answer": "secure"}
                ).status_code,
                404,
            )
        Challenge.objects.filter(path=self.challenge.path).update(is_published=False)
        response = self.client.get(reverse("learning:path", args=["web-security"]))
        self.assertContains(response, "No published challenges")
        self.assertEqual(
            self.client.get(reverse("learning:path", args=["missing"])).status_code, 404
        )
        self.assertEqual(Attempt.objects.count(), 0)

    def test_empty_and_oversize_answers_show_accessible_errors(self):
        self.client.force_login(self.user)
        for answer in ["", " " * 3, "x" * 201]:
            response = self.client.post(
                reverse("learning:submit", args=[self.challenge.slug]), {"answer": answer}
            )
            self.assertEqual(response.status_code, 400)
            self.assertIn("answer", response.context["form"].errors)
            self.assertContains(response, 'for="id_answer"', status_code=400)
        self.assertEqual(Attempt.objects.count(), 0)

    def test_csrf_is_required_and_valid_token_works(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        url = reverse("learning:submit", args=[self.challenge.slug])
        self.assertEqual(client.post(url, {"answer": "secure"}).status_code, 403)
        client.get(reverse("learning:challenge", args=[self.challenge.slug]))
        response = client.post(
            url, {"answer": "secure", "csrfmiddlewaretoken": client.cookies["csrftoken"].value}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(total_xp(self.user), 50)

    def test_get_submission_never_mutates_data(self):
        self.client.force_login(self.user)
        self.assertEqual(
            self.client.get(reverse("learning:submit", args=[self.challenge.slug])).status_code, 405
        )
        self.assertEqual(Attempt.objects.count(), 0)

    def test_public_exercise_text_is_escaped(self):
        self.challenge.task_data = {"exercise_text": "<script>alert('x')</script>"}
        self.challenge.save()
        response = self.client.get(reverse("learning:challenge", args=[self.challenge.slug]))
        self.assertContains(response, "&lt;script&gt;")
        self.assertNotContains(response, "<script>")

    def test_submission_rolls_back_attempt_if_reward_fails(self):
        with patch("progress.services.award_completion", side_effect=RuntimeError("failed")):
            with self.assertRaises(RuntimeError):
                submit_answer(user=self.user, challenge_id=self.challenge.pk, answer="secure")
        self.assertEqual(Attempt.objects.count(), 0)
        self.assertEqual(Completion.objects.count(), 0)

    def test_progress_metrics_and_recent_attempt_ownership(self):
        self.solve()
        self.solve("wrong")
        second = Challenge.objects.get(slug="encoded-dispatch")
        submit_answer(user=self.user, challenge_id=second.pk, answer="stay curious")
        submit_answer(user=self.other, challenge_id=second.pk, answer="wrong")
        response = self.client.get(reverse("progress:overview"))
        self.assertEqual(response.context["total_xp"], 100)
        self.assertEqual(response.context["level"], 2)
        self.assertEqual(response.context["completed_count"], 2)
        self.assertEqual(response.context["completion_percentage"], 5)
        counts = {p["slug"]: p["completed"] for p in response.context["paths"]}
        self.assertEqual(counts["web-security"], 1)
        self.assertEqual(counts["cryptography"], 1)
        self.assertEqual(counts["osint-basics"], 0)
        self.assertEqual(len(response.context["recent_attempts"]), 3)
        self.assertTrue(all(a.user_id == self.user.pk for a in response.context["recent_attempts"]))

    def test_empty_progress_and_zero_published_labs(self):
        self.client.force_login(self.user)
        Challenge.objects.update(is_published=False)
        response = self.client.get(reverse("progress:overview"))
        self.assertEqual(response.context["completion_percentage"], 0)
        self.assertEqual(response.context["level"], 1)
        self.assertContains(response, "No attempts yet")

    def test_withdrawn_lab_retains_xp_without_inflating_percentage(self):
        self.solve()
        self.challenge.is_published = False
        self.challenge.save()
        response = self.client.get(reverse("progress:overview"))
        self.assertEqual(response.context["total_xp"], 50)
        self.assertEqual(response.context["completed_count"], 1)
        self.assertEqual(response.context["completion_percentage"], 0)

    def test_recent_attempts_are_bounded_and_newest_first(self):
        for _ in range(12):
            Attempt.objects.create(user=self.user, challenge=self.challenge)
        self.client.force_login(self.user)
        response = self.client.get(reverse("progress:overview"))
        attempts = list(response.context["recent_attempts"])
        self.assertEqual(len(attempts), 10)
        self.assertGreater(attempts[0].submitted_at, attempts[-1].submitted_at)
