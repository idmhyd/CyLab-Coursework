from html.parser import HTMLParser
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core.middleware import response_headers
from core.views import server_error
from learning.models import Challenge, LearningPath
from learning.validation import answer_is_correct
from progress.models import Attempt, Completion, TerminalState
from vulnerabilities.services import NVDRequestLimit, NVDUnavailable, _metric


class PageHTML(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.meta = {}
        self.links = []
        self.ids = set()
        self.labels = set()
        self.inputs = []
        self.feed(content.decode())

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == "meta":
            self.meta[attributes.get("name") or attributes.get("property")] = attributes.get(
                "content"
            )
        if tag == "link":
            self.links.append(attributes)
        if attributes.get("id"):
            self.ids.add(attributes["id"])
        if tag == "label":
            self.labels.add(attributes.get("for"))
        if tag in {"input", "select", "textarea"} and attributes.get("type") != "hidden":
            self.inputs.append(attributes)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class QualityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        cls.user = get_user_model().objects.create_user(
            username="quality", email="private@example.com"
        )
        cls.other = get_user_model().objects.create_user(username="other")
        cls.terminal = Challenge.objects.filter(exercise_format="terminal").first()
        cls.investigation = Challenge.objects.filter(exercise_format="investigation").first()
        cls.text_lab = Challenge.objects.get(slug="cookie-inspection")

    def setUp(self):
        cache.clear()

    def test_sitemap_contains_only_public_pages_and_published_labs(self):
        Challenge.objects.create(
            path=self.text_lab.path, slug="private-draft", title="Draft", xp_reward=50
        )
        Completion.objects.create(user=self.user, challenge=self.text_lab, xp_awarded=50)
        with patch(
            "vulnerabilities.services.build_opener", side_effect=AssertionError("No live API")
        ):
            response = self.client.get(reverse("sitemap"))
        self.assertEqual(response.status_code, 200)
        xml = ElementTree.fromstring(response.content)
        locations = {node.text for node in xml.findall("{*}url/{*}loc")}
        expected = {
            "http://testserver" + reverse(name)
            for name in ["core:home", "learning:library", "vulnerabilities:explorer"]
        }
        expected.update(
            "http://testserver" + reverse("learning:path", args=[path.slug])
            for path in LearningPath.objects.all()
        )
        expected.update(
            "http://testserver" + reverse("learning:challenge", args=[lab.slug])
            for lab in Challenge.objects.filter(is_published=True)
        )
        self.assertEqual(locations, expected)
        self.assertEqual(len(locations), 48)
        for private in ["/accounts/", "/progress/", "/admin/", "private-draft", self.user.email]:
            self.assertNotContains(response, private)

    def test_robots_points_to_sitemap_and_excludes_personal_and_query_pages(self):
        response = self.client.get(reverse("robots"))
        self.assertEqual(response["Content-Type"], "text/plain")
        for rule in [
            "Disallow: /accounts/",
            "Disallow: /progress/",
            "Disallow: /admin/",
            "Disallow: /*?",
            "Sitemap: http://testserver/sitemap.xml",
        ]:
            self.assertContains(response, rule)
        self.assertNotContains(response, "Disallow: /learn/")
        self.assertEqual(self.client.post(reverse("robots")).status_code, 405)

    def test_public_metadata_is_unique_escaped_and_has_absolute_canonical(self):
        urls = [
            reverse("core:home"),
            reverse("learning:library"),
            reverse("vulnerabilities:explorer"),
        ]
        urls += [reverse("learning:path", args=[path.slug]) for path in LearningPath.objects.all()]
        urls += [
            reverse("learning:challenge", args=[lab.slug])
            for lab in [self.text_lab, self.terminal, self.investigation]
        ]
        titles = set()
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                page = PageHTML(response.content)
                title = (
                    response.content.decode().split("<title>", 1)[1].split("</title>", 1)[0].strip()
                )
                self.assertNotIn(title, titles)
                titles.add(title)
                self.assertTrue(page.meta["description"])
                self.assertEqual(page.meta["robots"], "index, follow")
                self.assertEqual(page.meta["og:url"], "http://testserver" + url)
                self.assertEqual(page.meta["og:description"], page.meta["description"])
                self.assertIn({"rel": "canonical", "href": "http://testserver" + url}, page.links)

    def test_filtered_urls_use_clean_canonical_and_noindex(self):
        response = self.client.get(reverse("learning:library"), {"q": "Cookie", "page": "1"})
        page = PageHTML(response.content)
        self.assertEqual(page.meta["robots"], "noindex, nofollow")
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
        self.assertEqual(page.meta["og:url"], "http://testserver/learn/challenges/")

    def test_private_and_personalized_responses_are_not_indexed_or_shared_cached(self):
        for name in ["accounts:login", "accounts:register", "progress:leaderboard"]:
            response = self.client.get(reverse(name))
            self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
            self.assertIn("no-store", response["Cache-Control"])
        self.client.force_login(self.user)
        for name in [
            "core:home",
            "accounts:profile",
            "progress:dashboard",
            "progress:overview",
            "learning:library",
        ]:
            response = self.client.get(reverse(name))
            self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
            self.assertEqual(PageHTML(response.content).meta["robots"], "noindex, nofollow")
            self.assertIn("private", response["Cache-Control"])
            self.assertIn("no-store", response["Cache-Control"])
            self.assertNotContains(response, self.user.email)

    def test_labels_help_and_error_links_exist_on_account_filter_and_lab_forms(self):
        self.client.force_login(self.user)
        urls = [reverse("learning:library")]
        urls += [
            reverse("learning:challenge", args=[lab.slug])
            for lab in [
                self.text_lab,
                self.terminal,
                self.investigation,
                Challenge.objects.filter(exercise_format="multiple_choice").first(),
            ]
        ]
        for url in urls:
            response = self.client.get(url)
            page = PageHTML(response.content)
            for control in page.inputs:
                self.assertIn(control["id"], page.labels)
                for description in control.get("aria-describedby", "").split():
                    self.assertIn(description, page.ids)
        response = self.client.post(reverse("learning:submit", args=[self.investigation.slug]), {})
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'role="alert"', status_code=400)
        page = PageHTML(response.content)
        for control in page.inputs:
            for description in control.get("aria-describedby", "").split():
                self.assertIn(description, page.ids)
        self.client.logout()
        response = self.client.post(
            reverse("accounts:login"), {"username": "missing", "password": "wrong"}
        )
        self.assertContains(response, 'role="alert"')
        self.assertContains(response, "Check your entries")

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False)
    def test_security_headers_and_https_session_cookie_flags(self):
        response = self.client.get(reverse("accounts:login"), secure=True)
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Referrer-Policy"], "same-origin")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        for directive in [
            "script-src 'self'",
            "connect-src 'self'",
            "object-src 'none'",
            "form-action 'self'",
            "base-uri 'none'",
        ]:
            self.assertIn(directive, response["Content-Security-Policy"])
        self.assertNotIn("unsafe-inline", response["Content-Security-Policy"])
        self.assertNotIn("Content-Security-Policy", self.client.get("/admin/login/", secure=True))
        with override_settings(SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True):
            self.user.set_password("Coursework!Example76")
            self.user.save()
            response = self.client.post(
                reverse("accounts:login"),
                {"username": self.user.username, "password": "Coursework!Example76"},
                secure=True,
            )
            self.assertTrue(response.cookies["sessionid"]["secure"])
            self.assertTrue(response.cookies["sessionid"]["httponly"])
            self.assertEqual(response.cookies["sessionid"]["samesite"], "Lax")
            self.assertTrue(response.cookies["csrftoken"]["secure"])

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False)
    def test_safe_error_pages_and_csrf_failure_hide_internal_details(self):
        response = self.client.get("/", HTTP_HOST="untrusted.invalid")
        self.assertContains(response, "Check your request", status_code=400)
        for url in [
            "/unknown-path/",
            "/learn/paths/missing/",
            "/learn/challenges/missing/",
            "/learn/challenges/?page=999999999999999999",
            "/progress/leaderboard/?page=0",
        ]:
            response = self.client.get(url)
            self.assertContains(response, "Page not found", status_code=404)
            self.assertNotContains(response, "Traceback", status_code=404)
            self.assertNotContains(response, "urlpatterns", status_code=404)
            self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
        csrf_client = Client(enforce_csrf_checks=True)
        for name in ["accounts:login", "accounts:register", "accounts:logout"]:
            response = csrf_client.post(reverse(name), {})
            self.assertContains(response, "Request not permitted", status_code=403)
            self.assertNotContains(response, "CSRF cookie not set", status_code=403)

    def test_server_error_page_does_not_depend_on_database_or_authentication(self):
        request = RequestFactory().get("/")
        with self.assertNumQueries(0):
            response = response_headers(server_error)(request)
        self.assertContains(response, "Temporarily unavailable", status_code=500)
        self.assertIn("no-store", response["Cache-Control"])

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False)
    def test_oversized_post_and_too_many_fields_fail_without_progress_writes(self):
        self.client.force_login(self.user)
        url = reverse("learning:submit", args=[self.text_lab.slug])
        for data in [
            {"answer": "x" * 70000},
            {f"field{i}": "x" for i in range(40)},
            {"answer": "secure", "file": SimpleUploadedFile("unused.txt", b"not accepted")},
        ]:
            response = self.client.post(url, data)
            self.assertContains(response, "Check your request", status_code=400)
        self.assertEqual(Attempt.objects.count(), 0)
        self.assertEqual(Completion.objects.count(), 0)

    def test_terminal_transcripts_ignore_forged_user_and_never_expose_other_state(self):
        other_state = TerminalState.objects.create(
            user=self.other,
            challenge=self.terminal,
            history=[{"command": "pwd", "output": "OTHER-USER-ONLY"}],
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("learning:challenge", args=[self.terminal.slug]))
        self.assertNotContains(response, "OTHER-USER-ONLY")
        self.client.post(
            reverse("learning:terminal", args=[self.terminal.slug]),
            {"command": "pwd", "user": self.other.pk},
            HTTP_ACCEPT="application/json",
        )
        other_state.refresh_from_db()
        self.assertEqual(other_state.history, [{"command": "pwd", "output": "OTHER-USER-ONLY"}])
        self.assertEqual(
            TerminalState.objects.get(user=self.user, challenge=self.terminal).history[-1][
                "command"
            ],
            "pwd",
        )
        self.assertEqual(Attempt.objects.count(), 0)
        self.assertEqual(Completion.objects.count(), 0)

    def test_nvd_invalid_input_never_reaches_transport(self):
        with patch(
            "vulnerabilities.services.build_opener", side_effect=AssertionError("No live API")
        ):
            for params in [
                {"q": "x" * 101},
                {"q": "a\x00b"},
                {"q": "CVE-wrong"},
                {"q": "Django", "page": "99999"},
            ]:
                response = self.client.get(reverse("vulnerabilities:explorer"), params)
                self.assertEqual(response.status_code, 400)
                self.assertContains(response, "Check your entries", status_code=400)

    def test_nvd_failures_keep_safe_feedback_security_headers_and_noindex(self):
        for error in [NVDUnavailable(), NVDRequestLimit()]:
            with patch("vulnerabilities.views.search", side_effect=error):
                response = self.client.get(reverse("vulnerabilities:explorer"), {"q": "Django"})
            self.assertContains(response, error.message, status_code=error.status)
            self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
            self.assertIn("Content-Security-Policy", response)
            self.assertIn("Retry-After", response)


class RefactorRegressionTests(SimpleTestCase):
    def test_cvss_fallback_preserves_version_thresholds(self):
        for score in [0, 0.1, 3.9, 4, 6.9, 7, 8.9, 9, 10]:
            for key in ["cvssMetricV2", "cvssMetricV31"]:
                metric = _metric({key: [{"cvssData": {"baseScore": score}}]})
                expected = "LOW"
                if score >= 7:
                    expected = "HIGH"
                elif score >= 4:
                    expected = "MEDIUM"
                if key == "cvssMetricV31":
                    if score >= 9:
                        expected = "CRITICAL"
                    elif score == 0:
                        expected = "NONE"
                self.assertEqual(metric["severity"], expected)

    def test_unknown_validation_format_fails_closed(self):
        challenge = SimpleNamespace(exercise_format="unknown", answer_hash="hash")
        with patch("learning.validation.hashed_text", side_effect=AssertionError("Unknown format")):
            self.assertFalse(answer_is_correct(challenge, "answer"))
