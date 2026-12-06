import base64
from collections import Counter
from copy import deepcopy
from importlib import import_module
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from learning.definitions import CHALLENGE_LIBRARY
from learning.models import Challenge, LearningPath
from learning.validation import answer_is_correct
from progress.models import Attempt, Completion
from progress.services import progress_summary, submit_answer, total_xp


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class LibraryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        cls.user = get_user_model().objects.create_user(
            username="library-solver", bio="Keep my bio"
        )
        cls.other = get_user_model().objects.create_user(username="another-solver")

    def get_library(self, **query):
        return self.client.get(reverse("learning:library"), query)

    def test_expanded_complete_definitions_cover_every_path_difficulty_and_format(self):
        self.assertEqual(len(CHALLENGE_LIBRARY), 40)
        self.assertEqual(
            Counter(d["difficulty"] for d in CHALLENGE_LIBRARY),
            {"easy": 15, "medium": 15, "hard": 10},
        )
        self.assertEqual(
            set(d["exercise_format"] for d in CHALLENGE_LIBRARY),
            set(Challenge.Format.values) - {Challenge.Format.WORKSPACE},
        )
        for path in LearningPath.objects.all():
            labs = [d for d in CHALLENGE_LIBRARY if d["path"] == path.slug]
            self.assertEqual(
                Counter(d["difficulty"] for d in labs), {"easy": 3, "medium": 3, "hard": 2}
            )
        for definition in CHALLENGE_LIBRARY:
            for key in ["description", "exercise_text", "hint", "expected_format"]:
                self.assertTrue(definition[key])

    def test_every_lab_can_be_solved_through_its_shared_form_and_repeat_rewards_once(self):
        self.client.force_login(self.user)
        for definition in CHALLENGE_LIBRARY:
            with self.subTest(slug=definition["slug"]):
                answer = definition["answer"]
                payload = answer if isinstance(answer, dict) else {"answer": answer}
                url = reverse("learning:submit", args=[definition["slug"]])
                if isinstance(answer, dict):
                    invalid = {key: "incorrect" for key in answer}
                elif definition["exercise_format"] == Challenge.Format.MULTIPLE_CHOICE:
                    invalid = {
                        "answer": next(
                            choice["value"]
                            for choice in definition["choices"]
                            if choice["value"] != answer
                        ),
                    }
                else:
                    invalid = {"answer": "incorrect"}
                failed = self.client.post(url, invalid)
                self.assertContains(failed, '<li class="error">That answer does not match.')
                self.assertEqual(
                    {key: failed.context["form"][key].value() for key in invalid}, invalid
                )
                first = self.client.post(url, payload, follow=True)
                self.assertContains(first, '<li class="success">Challenge completed!')
                self.assertTrue(first.redirect_chain[0][0].endswith("#lab-feedback"))
                self.assertFalse(first.context["form"].is_bound)
                self.assertContains(self.client.post(url, payload, follow=True), "no additional XP")
        self.assertEqual(total_xp(self.user), 3750)
        self.assertEqual(Completion.objects.filter(user=self.user).count(), 40)
        self.assertEqual(Attempt.objects.filter(user=self.user).count(), 120)
        summary = progress_summary(self.user)
        self.assertEqual(summary["level"], 38)
        self.assertEqual(summary["completion_percentage"], 100)
        self.assertEqual([d["completed"] for d in summary["difficulties"]], [15, 15, 10])

    def test_encoding_evidence_decodes_to_expected_answers(self):
        outer = base64.b64decode("NjM2ZjY0NjUyMDcyNjU3NjY5NjU3Nw==").decode()
        layered = next(d for d in CHALLENGE_LIBRARY if d["slug"] == "layered-dispatch")
        self.assertEqual(outer, layered["answer"]["step_1"])
        self.assertEqual(bytes.fromhex(outer).decode(), layered["answer"]["step_2"])
        self.assertEqual(
            bytes.fromhex("74 72 75 73 74 20 62 75 74 20 76 65 72 69 66 79").decode(),
            "trust but verify",
        )
        self.assertEqual(
            "".join(chr((ord(c) - 97 - 3) % 26 + 97) if c != " " else " " for c in "vhfxuh ode"),
            "secure lab",
        )

    def test_all_formats_reject_incorrect_answers(self):
        for definition in CHALLENGE_LIBRARY:
            challenge = Challenge.objects.get(slug=definition["slug"])
            if isinstance(definition["answer"], dict):
                answer = {key: "wrong" for key in definition["answer"]}
            else:
                answer = "wrong"
            self.assertFalse(answer_is_correct(challenge, answer))

    def test_multi_step_partial_answer_is_incorrect_without_reward(self):
        challenge = Challenge.objects.get(slug="request-trace")
        result = submit_answer(
            user=self.user, challenge_id=challenge.pk, answer={"step_1": "r18", "step_2": "wrong"}
        )
        self.assertFalse(result.is_correct)
        self.assertEqual(total_xp(self.user), 0)
        self.assertFalse(Attempt.objects.get().is_correct)

    def test_multi_step_missing_and_oversized_fields_rejected_before_attempt(self):
        self.client.force_login(self.user)
        url = reverse("learning:submit", args=["request-trace"])
        for payload in [{"step_1": "r18"}, {"step_1": "r18", "step_2": "x" * 201}]:
            self.assertEqual(self.client.post(url, payload).status_code, 400)
        challenge = Challenge.objects.get(slug="request-trace")
        for answer in [
            {"step_1": "r18"},
            "r18",
            {"step_1": "r18", "step_2": "owner_check", "extra": "x"},
        ]:
            with self.assertRaises(ValueError):
                submit_answer(user=self.user, challenge_id=challenge.pk, answer=answer)
        self.assertFalse(Attempt.objects.exists())

    def test_multi_step_answers_normalise_each_field(self):
        challenge = Challenge.objects.get(slug="profile-crosscheck")
        result = submit_answer(
            user=self.user,
            challenge_id=challenge.pk,
            answer={"step_1": " @MORGAN_C ", "step_2": " CEDAR MAKERS "},
        )
        self.assertTrue(result.created)
        self.assertEqual(result.xp_awarded, 150)

    def test_choices_render_accessible_radios_and_reject_forged_tokens(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("learning:challenge", args=["script-source-policy"]))
        self.assertContains(response, 'type="radio"', count=3)
        self.assertContains(response, "<legend>")
        response = self.client.post(
            reverse("learning:submit", args=["script-source-policy"]), {"answer": "invented"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Attempt.objects.exists())

    def test_investigation_hashes_are_never_in_public_context_or_html(self):
        challenge = Challenge.objects.get(slug="request-trace")
        response = self.client.get(reverse("learning:challenge", args=[challenge.slug]))
        self.assertNotIn("validation_data", response.context["challenge"])
        self.assertNotIn("answer_hash", response.context["challenge"])
        for value in challenge.validation_data.values():
            self.assertNotContains(response, value)
        self.assertContains(response, "Expected answer:")

    def test_difficulty_filter(self):
        for difficulty, count in [("easy", 15), ("medium", 15), ("hard", 10)]:
            response = self.get_library(difficulty=difficulty)
            self.assertEqual(response.context["page_obj"].paginator.count, count)
            self.assertTrue(
                all(c["difficulty"] == difficulty for c in response.context["challenges"])
            )

    def test_path_and_title_search_compose_case_insensitively(self):
        response = self.get_library(path="cryptography", q="DISPATCH", difficulty="easy")
        self.assertEqual(
            {c["slug"] for c in response.context["challenges"]},
            {"encoded-dispatch", "caesar-dispatch"},
        )
        self.assertEqual(response.context["available_xp"], 100)

    def test_empty_search(self):
        response = self.get_library(q="there is no such lab")
        self.assertContains(response, "No matching labs")
        self.assertEqual(response.context["available_xp"], 0)

    def test_invalid_filters_and_bounded_pagination(self):
        for query in [
            {"difficulty": "legendary"},
            {"path": "unknown"},
            {"q": "x" * 101},
            {"completion": "unknown"},
        ]:
            self.assertEqual(self.get_library(**query).status_code, 400)
        for page in ["0", "-1", "1000000", "999999", "abc", "1.1"]:
            self.assertEqual(self.get_library(page=page).status_code, 404)

    def test_anonymous_completion_filter_explains_login_requirement(self):
        response = self.get_library(completion="completed")
        self.assertContains(response, "Log in to filter your completion status", status_code=400)

    def test_completion_filters_and_available_xp_are_user_owned(self):
        cookie = Challenge.objects.get(slug="cookie-inspection")
        submit_answer(user=self.user, challenge_id=cookie.pk, answer="secure")
        self.client.force_login(self.user)
        response = self.get_library(completion="completed")
        self.assertEqual([c["slug"] for c in response.context["challenges"]], [cookie.slug])
        self.assertEqual(response.context["available_xp"], 0)
        response = self.get_library(completion="incomplete")
        self.assertEqual(response.context["page_obj"].paginator.count, 39)
        self.assertEqual(response.context["available_xp"], 3700)
        self.client.force_login(self.other)
        self.assertEqual(
            self.get_library(completion="completed").context["page_obj"].paginator.count, 0
        )

    def test_filters_survive_pagination_detail_submission_and_back_navigation(self):
        self.client.force_login(self.user)
        response = self.get_library(completion="incomplete", page="2")
        self.assertEqual(len(response.context["challenges"]), 12)
        self.assertContains(response, "completion=incomplete")
        query = "?scope=library&completion=incomplete&page=2"
        detail = reverse("learning:challenge", args=["cookie-inspection"])
        response = self.client.get(detail + query)
        self.assertEqual(
            response.context["back_url"],
            reverse("learning:library") + "?completion=incomplete&page=2",
        )
        response = self.client.post(
            reverse("learning:submit", args=["cookie-inspection"]) + query, {"answer": "wrong"}
        )
        self.assertIn("completion=incomplete", response.context["state_query"])
        self.assertIn("page=2", response.context["state_query"])
        self.assertIn("scope=library", response.context["state_query"])
        response = self.client.get(
            detail, {"scope": "https://evil.example", "next": "https://evil.example"}
        )
        self.assertTrue(response.context["back_url"].startswith("/learn/paths/web-security/"))

    def test_path_view_keeps_difficulty_and_cannot_change_its_path(self):
        response = self.client.get(
            reverse("learning:path", args=["web-security"]),
            {"path": "cryptography", "difficulty": "hard", "q": "Request Trace"},
        )
        self.assertEqual([c["slug"] for c in response.context["challenges"]], ["request-trace"])
        self.assertContains(response, "difficulty=hard")

    def test_per_path_and_difficulty_progress_retains_withdrawn_history(self):
        for slug, answer in [
            ("cookie-inspection", "secure"),
            ("hex-dispatch", "trust but verify"),
            ("request-trace", {"step_1": "r18", "step_2": "owner_check"}),
        ]:
            submit_answer(
                user=self.user, challenge_id=Challenge.objects.get(slug=slug).pk, answer=answer
            )
        summary = progress_summary(self.user)
        self.assertEqual(
            [p["slug"] for p in summary["paths"]],
            list(LearningPath.objects.values_list("slug", flat=True)),
        )
        self.assertEqual(summary["total_xp"], 300)
        self.assertEqual(summary["level"], 4)
        self.assertEqual(summary["completion_percentage"], 8)
        self.assertEqual([d["completed"] for d in summary["difficulties"]], [1, 1, 1])
        web = next(p for p in summary["paths"] if p["slug"] == "web-security")
        self.assertEqual(
            (web["published_completed"], web["available"], web["percentage"]), (2, 8, 25)
        )
        Challenge.objects.filter(slug="cookie-inspection").update(is_published=False)
        summary = progress_summary(self.user)
        self.assertEqual(summary["total_xp"], 300)
        self.assertEqual(summary["completion_percentage"], 5)
        web = next(p for p in summary["paths"] if p["slug"] == "web-security")
        self.assertEqual(
            (web["completed"], web["published_completed"], web["available"]), (2, 1, 7)
        )

    def test_seed_preserves_all_user_records_ids_and_validation_hashes(self):
        challenge = Challenge.objects.get(slug="request-trace")
        submit_answer(
            user=self.user,
            challenge_id=challenge.pk,
            answer={"step_1": "r18", "step_2": "owner_check"},
        )
        models = [get_user_model(), Attempt, Completion]
        records = [list(model.objects.order_by("pk").values()) for model in models]
        ids_and_hashes = list(
            Challenge.objects.order_by("pk").values("pk", "slug", "answer_hash", "validation_data")
        )
        custom = Challenge.objects.create(
            path=LearningPath.objects.first(),
            title="Own draft",
            slug="own-draft",
            description="Keep me",
            xp_reward=80,
        )
        custom_record = Challenge.objects.filter(pk=custom.pk).values().get()
        for _ in range(2):
            call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        self.assertEqual([list(model.objects.order_by("pk").values()) for model in models], records)
        self.assertEqual(
            list(
                Challenge.objects.exclude(pk=custom.pk)
                .order_by("pk")
                .values("pk", "slug", "answer_hash", "validation_data")
            ),
            ids_and_hashes,
        )
        self.assertEqual(Challenge.objects.filter(pk=custom.pk).values().get(), custom_record)

    def test_configured_rewards_apply_only_to_future_completions(self):
        challenge = Challenge.objects.get(slug="hex-dispatch")
        submit_answer(user=self.user, challenge_id=challenge.pk, answer="trust but verify")
        with override_settings(CYLAB_DIFFICULTY_XP={"easy": 60, "medium": 120, "hard": 180}):
            call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        challenge.refresh_from_db()
        self.assertEqual(challenge.xp_reward, 120)
        self.assertEqual(total_xp(self.user), 100)
        self.assertEqual(
            submit_answer(
                user=self.user, challenge_id=challenge.pk, answer="trust but verify"
            ).xp_awarded,
            0,
        )
        self.assertEqual(
            submit_answer(
                user=self.other, challenge_id=challenge.pk, answer="trust but verify"
            ).xp_awarded,
            120,
        )

    def test_invalid_seed_rolls_back_changes(self):
        definitions = deepcopy(CHALLENGE_LIBRARY)
        definitions[0]["title"] = "Temporary change"
        definitions[1]["difficulty"] = "unknown"
        with patch("learning.management.commands.seed_challenges.CHALLENGE_LIBRARY", definitions):
            with self.assertRaises(CommandError):
                call_command("seed_challenges", stdout=StringIO())
        self.assertEqual(Challenge.objects.get(slug="cookie-inspection").title, "Cookie Inspection")

    def test_validation_rejects_unknown_strategy_and_bad_private_steps(self):
        challenge = Challenge.objects.get(slug="request-trace")
        challenge.validation_data = {"step_1": "bad"}
        self.assertFalse(answer_is_correct(challenge, {"step_1": "r18", "step_2": "owner_check"}))
        challenge.exercise_format = "unregistered"
        self.assertFalse(answer_is_correct(challenge, "arbitrary"))


class DifficultyMigrationTests(TransactionTestCase):
    def test_upgrade_converts_legacy_difficulty_without_changing_progress(self):
        target = ("learning", "0003_challenge_exercise_format_challenge_validation_data_and_more")
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        old_targets = [
            ("learning", "0002_seed_learning_paths"),
            ("accounts", "0001_initial"),
            ("progress", "0001_initial"),
        ]
        executor.migrate(old_targets)
        try:
            old_apps = executor.loader.project_state(old_targets).apps
            old_challenge = old_apps.get_model("learning", "Challenge")
            old_path = old_apps.get_model("learning", "LearningPath")
            # Use historical fields when the profile migration has not run yet.
            old_user = old_apps.get_model("accounts", "User")
            old_attempt = old_apps.get_model("progress", "Attempt")
            old_completion = old_apps.get_model("progress", "Completion")
            models = [old_user, old_attempt, old_completion]
            path = old_path.objects.create(title="Migration fixture", slug="migration-fixture")
            user = old_user.objects.create_user(username="legacy-user")
            challenge = old_challenge.objects.create(
                path=path,
                slug="legacy",
                title="Legacy",
                description="Original",
                difficulty="beginner",
                xp_reward=75,
            )
            medium = old_challenge.objects.create(
                path=path,
                slug="legacy-medium",
                title="Legacy medium",
                description="Original",
                difficulty="intermediate",
            )
            old_attempt.objects.create(user=user, challenge_id=challenge.pk, is_correct=True)
            old_completion.objects.create(user=user, challenge_id=challenge.pk, xp_awarded=75)
            snapshots = [list(model.objects.order_by("pk").values()) for model in models]
            executor = MigrationExecutor(connection)
            executor.migrate(latest)
            updated = Challenge.objects.get(pk=challenge.pk)
            self.assertEqual(
                (updated.slug, updated.difficulty, updated.xp_reward), ("legacy", "easy", 75)
            )
            self.assertEqual(Challenge.objects.get(pk=medium.pk).difficulty, "medium")
            self.assertEqual(
                [list(model.objects.order_by("pk").values()) for model in models],
                snapshots,
            )
            module = import_module("learning.migrations." + target[1])
            module.downgrade_difficulties(
                executor.loader.project_state([target]).apps, SimpleNamespace(connection=connection)
            )
            updated.refresh_from_db()
            self.assertEqual(updated.difficulty, "beginner")
        finally:
            MigrationExecutor(connection).migrate(latest)
