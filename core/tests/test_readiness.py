import json
import os
import runpy
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import connection
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import include, path, reverse

from learning.definitions import CHALLENGE_LIBRARY
from learning.models import Challenge
from progress.models import Attempt, Completion, InvestigationProgress, TerminalState
from progress.services import personal_summary


def failed_request(request):
    raise RuntimeError("PRIVATE-EXCEPTION-MARKER")


# This URL exists only when the test explicitly overrides ROOT_URLCONF.
urlpatterns = [path("test-failure/", failed_request), path("", include("config.urls"))]
handler500 = "core.views.server_error"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_challenges", legacy_only=True, stdout=StringIO())

    def setUp(self):
        cache.clear()

    def post_with_csrf(self, url, data):
        return self.client.post(
            url, {**data, "csrfmiddlewaretoken": self.client.cookies["csrftoken"].value}
        )

    def test_complete_session_journey_with_csrf_mocked_nvd_and_repeat_safe_xp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.client.get(reverse("core:home")).status_code, 200)
        self.client.get(reverse("accounts:register"))
        self.assertRedirects(
            self.post_with_csrf(
                reverse("accounts:register"),
                {
                    "username": "demo_learner",
                    "email": "learner@example.test",
                    "password1": "Coursework!Demo947",
                    "password2": "Coursework!Demo947",
                },
            ),
            reverse("accounts:profile"),
        )
        user = get_user_model().objects.get(username="demo_learner")
        self.assertRedirects(
            self.post_with_csrf(reverse("accounts:logout"), {}), reverse("core:home")
        )
        self.client.get(reverse("accounts:login"))
        self.assertRedirects(
            self.post_with_csrf(
                reverse("accounts:login"),
                {
                    "username": user.username,
                    "password": "Coursework!Demo947",
                },
            ),
            reverse("accounts:profile"),
        )
        self.assertEqual(
            self.client.get(reverse("learning:path", args=["web-security"])).status_code, 200
        )
        response = self.client.get(
            reverse("learning:library"), {"q": "Cookie", "difficulty": "easy"}
        )
        self.assertEqual(response.context["page_obj"].paginator.count, 1)
        lab = Challenge.objects.get(slug="cookie-inspection")
        self.client.get(reverse("learning:challenge", args=[lab.slug]))
        submit = reverse("learning:submit", args=[lab.slug])
        wrong = self.post_with_csrf(submit, {"answer": "wrong"})
        self.assertContains(wrong, '<li class="error">That answer does not match.')
        self.assertEqual(wrong.context["form"]["answer"].value(), "wrong")
        self.assertEqual(Completion.objects.filter(user=user).count(), 0)
        self.assertEqual(
            self.post_with_csrf(submit, {"answer": "secure", "xp": "999999"}).status_code, 302
        )
        self.assertEqual(self.post_with_csrf(submit, {"answer": "secure"}).status_code, 302)
        response = self.client.get(reverse("progress:overview"))
        self.assertEqual(response.context["total_xp"], lab.xp_reward)
        self.assertEqual(response.context["completed_count"], 1)
        self.assertEqual(response.context["level_percentage"], lab.xp_reward % 100)
        self.assertEqual(
            [attempt.is_correct for attempt in reversed(list(response.context["recent_attempts"]))],
            [False, True, True],
        )

        terminal_definition = next(
            item for item in CHALLENGE_LIBRARY if item["slug"] == "recovery-bundle"
        )
        terminal = Challenge.objects.get(slug="recovery-bundle")
        self.client.get(reverse("learning:challenge", args=[terminal.slug]))
        response = self.post_with_csrf(
            reverse("learning:terminal", args=[terminal.slug]),
            {"command": "cat /bundle/manifest.txt"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(
            "ROT13", TerminalState.objects.get(user=user, challenge=terminal).history[-1]["output"]
        )
        self.assertEqual(
            self.post_with_csrf(
                reverse("learning:submit", args=[terminal.slug]),
                {"answer": terminal_definition["answer"]},
            ).status_code,
            302,
        )
        investigation_definition = next(
            item for item in CHALLENGE_LIBRARY if item["exercise_format"] == "investigation"
        )
        investigation = Challenge.objects.get(slug=investigation_definition["slug"])
        self.client.get(reverse("learning:challenge", args=[investigation.slug]))
        for key, answer in investigation_definition["answer"].items():
            response = self.post_with_csrf(
                reverse("learning:submit", args=[investigation.slug]), {"stage": key, key: answer}
            )
            self.assertEqual(response.status_code, 302)
        self.assertEqual(
            len(
                InvestigationProgress.objects.get(
                    user=user, challenge=investigation
                ).completed_steps
            ),
            len(investigation_definition["answer"]),
        )
        expected_xp = lab.xp_reward + terminal.xp_reward + investigation.xp_reward
        for name in ["progress:dashboard", "accounts:profile", "progress:overview"]:
            response = self.client.get(reverse(name))
            self.assertEqual(response.context["total_xp"], expected_xp)
            self.assertEqual(response.context["level"], expected_xp // 100 + 1)
            self.assertTrue(
                any(
                    badge["key"] == "first_step"
                    for badge in response.context["unlocked_achievements"]
                )
            )
        self.assertContains(self.client.get(reverse("progress:leaderboard")), user.username)

        payload = {
            "totalResults": 1,
            "vulnerabilities": [
                {
                    "cve": {
                        "id": "CVE-2021-44228",
                        "descriptions": [{"lang": "en", "value": "Controlled regression fixture."}],
                    }
                }
            ],
        }
        with patch("vulnerabilities.services.build_opener") as transport:
            response_body = Mock()
            response_body.read.return_value = json.dumps(payload).encode()
            transport.return_value.open.return_value.__enter__.return_value = response_body
            response = self.client.get(reverse("vulnerabilities:explorer"), {"q": "CVE-2021-44228"})
            self.assertContains(response, "Controlled regression fixture.")
            self.assertIn("cveIds=", transport.return_value.open.call_args.args[0].full_url)
            # Simulate the outbound gap expiring; never wait or call a live API.
            cache.delete("nvd:outbound-slot")
            response = self.client.get(reverse("vulnerabilities:explorer"), {"q": "training"})
            self.assertContains(response, "CVE-2021-44228")
            self.assertIn(
                "keywordSearch=training", transport.return_value.open.call_args.args[0].full_url
            )
            self.assertContains(
                self.client.get(reverse("vulnerabilities:detail", args=["CVE-2021-44228"])),
                "Controlled regression fixture.",
            )
            self.assertEqual(transport.return_value.open.call_count, 2)
        self.assertRedirects(
            self.post_with_csrf(reverse("accounts:logout"), {}), reverse("core:home")
        )
        for name in ["progress:dashboard", "accounts:profile", "progress:overview"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(Completion.objects.filter(user=user).count(), 3)

    def test_progress_query_reduction_keeps_same_snapshot_metrics(self):
        user = get_user_model().objects.create_user(username="query_check")
        lab = Challenge.objects.get(slug="cookie-inspection")
        Completion.objects.create(user=user, challenge=lab, xp_awarded=73)
        Challenge.objects.filter(pk=lab.pk).update(xp_reward=999, is_published=False)
        with CaptureQueriesContext(connection) as dashboard_queries:
            summary = personal_summary(user)
        with CaptureQueriesContext(connection) as profile_queries:
            profile = personal_summary(user, include_recommendations=False)
        self.assertEqual(len(dashboard_queries), 7)
        self.assertEqual(len(profile_queries), 6)
        self.assertEqual(summary["total_xp"], 73)
        self.assertEqual(profile["total_xp"], 73)
        self.assertEqual(summary["completed_count"], 1)
        self.assertEqual(summary["published_completed_count"], 0)
        self.assertEqual(profile["recommendations"], [])

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False, ROOT_URLCONF=__name__)
    def test_production_500_dispatch_uses_safe_database_free_template(self):
        client = Client(raise_request_exception=False)
        with self.assertNumQueries(0):
            response = client.get("/test-failure/")
        self.assertContains(response, "Temporarily unavailable", status_code=500)
        self.assertContains(response, "Browse the challenge library", status_code=500)
        self.assertNotContains(response, "PRIVATE-EXCEPTION-MARKER", status_code=500)
        self.assertNotContains(response, "Traceback", status_code=500)
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
        self.assertIn("no-store", response["Cache-Control"])

    def test_empty_states_and_unicode_filter_remain_usable(self):
        user = get_user_model().objects.create_user(username="empty_learner")
        self.client.force_login(user)
        response = self.client.get(reverse("progress:dashboard"))
        for text in ["No completed labs yet", "Complete your first lab"]:
            self.assertContains(response, text)
        self.assertContains(self.client.get(reverse("progress:overview")), "No attempts yet")
        response = self.client.get(reverse("learning:library"), {"q": "不存在🔐"})
        self.assertContains(response, "No matching labs")
        self.assertEqual(response.context["page_obj"].paginator.count, 0)

    def test_invalid_findings_commands_and_removed_objects_do_not_award_xp(self):
        user = get_user_model().objects.create_user(username="invalid_check")
        self.client.force_login(user)
        submit = reverse("learning:submit", args=["cookie-inspection"])
        for answer in ["", " \t\n", "x" * 201, "\x00"]:
            self.assertEqual(self.client.post(submit, {"answer": answer}).status_code, 400)
        terminal = Challenge.objects.filter(exercise_format="terminal").first()
        command_url = reverse("learning:terminal", args=[terminal.slug])
        for command in ["", " \t", "x" * 201, "\x00"]:
            self.assertEqual(self.client.post(command_url, {"command": command}).status_code, 400)
        self.assertEqual(Attempt.objects.count(), 0)
        self.assertEqual(Completion.objects.count(), 0)
        self.assertEqual(TerminalState.objects.count(), 0)
        Challenge.objects.filter(slug="cookie-inspection").update(is_published=False)
        self.assertEqual(self.client.post(submit, {"answer": "secure"}).status_code, 404)
        self.assertEqual(
            self.client.post(
                reverse("learning:submit", args=["nonexistent"]), {"answer": "x"}
            ).status_code,
            404,
        )
        self.assertEqual(Completion.objects.count(), 0)


class EnvironmentReadinessTests(SimpleTestCase):
    settings_file = Path(__file__).resolve().parents[2] / "config" / "settings.py"

    def test_host_whitespace_and_production_cookie_settings(self):
        with patch.dict(
            os.environ,
            {"DJANGO_ALLOWED_HOSTS": " localhost , 127.0.0.1 , ", "DJANGO_DEBUG": " false "},
        ):
            settings = runpy.run_path(str(self.settings_file))
        self.assertEqual(settings["ALLOWED_HOSTS"], ["localhost", "127.0.0.1"])
        self.assertFalse(settings["DEBUG"])
        self.assertTrue(settings["SESSION_COOKIE_SECURE"])
        self.assertTrue(settings["CSRF_COOKIE_SECURE"])
        self.assertTrue(settings["SECURE_SSL_REDIRECT"])

    def test_blank_secret_fails_without_exposing_its_value(self):
        with patch.dict(os.environ, {"DJANGO_SECRET_KEY": "   "}):
            with self.assertRaisesMessage(ImproperlyConfigured, "Set DJANGO_SECRET_KEY"):
                runpy.run_path(str(self.settings_file))
