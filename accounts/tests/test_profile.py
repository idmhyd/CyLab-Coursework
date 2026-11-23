from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from core.tests.test_quality import PageHTML
from learning.models import Challenge, LearningPath
from progress.models import Attempt, Completion, InvestigationProgress, TerminalState


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="learner", bio="Existing bio", password="ExistingPassword42!"
        )
        cls.other = get_user_model().objects.create_user(username="other", bio="Other private bio")
        cls.path = LearningPath.objects.get(slug="web-security")
        for index, (difficulty, exercise_format) in enumerate(
            [("easy", "text"), ("medium", "terminal"), ("hard", "investigation")]
        ):
            lab = Challenge.objects.create(
                path=cls.path,
                slug=f"profile-lab-{index}",
                title=f"Profile lab {index}",
                difficulty=difficulty,
                exercise_format=exercise_format,
                is_published=True,
            )
            Completion.objects.create(user=cls.user, challenge=lab, xp_awarded=73)
        Attempt.objects.create(user=cls.user, challenge=lab, is_correct=True)
        TerminalState.objects.create(user=cls.user, challenge=lab, history=[{"command": "pwd"}])
        InvestigationProgress.objects.create(user=cls.user, challenge=lab, completed_steps=["one"])

    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse("accounts:edit_profile")

    def test_existing_profile_defaults_and_compact_identity(self):
        response = self.client.get(reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.display_name, "")
        self.assertIsNone(self.user.preferred_path)
        self.assertEqual(self.user.featured_achievements, [])
        self.assertEqual(response.context["profile_name"], self.user.username)
        self.assertEqual(response.context["profile_initials"], "L")
        for text in [
            "@learner",
            "Existing bio",
            "Member since",
            "Not set",
            "219 earned XP",
            "3 completed labs",
            "1-day current streak",
            "Featured achievements",
            "Edit profile",
        ]:
            self.assertContains(response, text)
        self.assertNotContains(response, self.other.bio)
        for text in ["Attempt history", "Progress by learning path", "Completed by difficulty"]:
            self.assertNotContains(response, text)

    def test_edit_saves_preferences_and_keeps_account_and_progress_fields(self):
        original = get_user_model().objects.values().get(pk=self.user.pk)
        before = {
            model: list(model.objects.order_by("pk").values())
            for model in [Attempt, Completion, TerminalState, InvestigationProgress]
        }
        other = get_user_model().objects.values().get(pk=self.other.pk)
        response = self.client.post(
            self.url,
            {
                "display_name": "  Ada Learner  ",
                "bio": "Learning cryptography\nand web security.",
                "preferred_path": self.path.pk,
                "featured_achievements": ["first_step", "hard_mode", "terminal_user"],
            },
            follow=True,
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.display_name, "Ada Learner")
        self.assertEqual(self.user.preferred_path, self.path)
        self.assertEqual(
            self.user.featured_achievements, ["first_step", "hard_mode", "terminal_user"]
        )
        self.assertEqual(response.context["profile_initials"], "AL")
        self.assertContains(response, "Your profile has been updated")
        self.assertContains(response, "Web Security")
        self.assertEqual(len(response.context["featured_achievements"]), 3)
        after = get_user_model().objects.values().get(pk=self.user.pk)
        for field in original.keys() - {
            "display_name",
            "bio",
            "preferred_path_id",
            "featured_achievements",
        }:
            self.assertEqual(after[field], original[field], field)
        self.assertEqual(get_user_model().objects.values().get(pk=self.other.pk), other)
        for model, rows in before.items():
            self.assertEqual(list(model.objects.order_by("pk").values()), rows)

    def test_unknown_locked_and_other_users_achievements_are_rejected(self):
        for key in ["unknown", "lab_veteran", "<script>alert(1)</script>"]:
            with self.subTest(key=key):
                response = self.client.post(
                    self.url, {"display_name": "Changed", "featured_achievements": [key]}
                )
                self.assertFormError(
                    response.context["form"],
                    "featured_achievements",
                    f"Select a valid choice. {key} is not one of the available choices.",
                )
        self.client.force_login(self.other)
        response = self.client.post(self.url, {"featured_achievements": ["first_step"]})
        self.assertIn("featured_achievements", response.context["form"].errors)
        self.user.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.user.display_name, "")
        self.assertEqual(self.user.featured_achievements, [])
        self.assertEqual(self.other.featured_achievements, [])

    def test_featured_selection_is_limited_to_three_distinct_earned_badges(self):
        response = self.client.post(
            self.url,
            {
                "featured_achievements": [
                    "first_step",
                    "getting_serious",
                    "hard_mode",
                    "terminal_user",
                ]
            },
        )
        self.assertFormError(
            response.context["form"],
            "featured_achievements",
            "Choose at most 3 featured achievements.",
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.featured_achievements, [])
        self.assertRedirects(
            self.client.post(
                self.url,
                {
                    "featured_achievements": ["first_step", "first_step"],
                },
            ),
            reverse("accounts:profile"),
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.featured_achievements, ["first_step"])

    def test_invalid_lengths_and_learning_path_do_not_save_any_field(self):
        for data, field in [
            ({"display_name": "x" * 81}, "display_name"),
            ({"bio": "x" * 281}, "bio"),
            ({"preferred_path": "999999"}, "preferred_path"),
            ({"display_name": "null\x00name"}, "display_name"),
        ]:
            with self.subTest(field=field):
                response = self.client.post(self.url, data)
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["form"].errors)
                self.assertContains(response, 'role="alert"')
                self.assertContains(response, f'href="#id_{field}"')
        self.user.refresh_from_db()
        self.assertEqual(self.user.bio, "Existing bio")
        self.assertEqual(self.user.display_name, "")
        self.assertIsNone(self.user.preferred_path)

    def test_forged_identity_auth_and_reward_fields_cannot_be_saved(self):
        password = self.user.password
        response = self.client.post(
            self.url,
            {
                "display_name": "Own identity",
                "id": self.other.pk,
                "user_id": self.other.pk,
                "username": "attacker",
                "email": "attacker@example.com",
                "is_staff": "true",
                "is_superuser": "true",
                "password": "forged",
                "xp": "999999",
                "level": "999",
                "next": "https://evil.example/",
            },
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual(self.user.display_name, "Own identity")
        self.assertEqual(self.other.display_name, "")
        self.assertEqual(self.user.username, "learner")
        self.assertEqual(self.user.email, "")
        self.assertEqual(self.user.password, password)
        self.assertFalse(self.user.is_staff or self.user.is_superuser)
        self.assertEqual(
            sum(Completion.objects.filter(user=self.user).values_list("xp_awarded", flat=True)), 219
        )

    def test_optional_preferences_can_be_cleared(self):
        get_user_model().objects.filter(pk=self.user.pk).update(
            display_name="Ada", preferred_path=self.path, featured_achievements=["first_step"]
        )
        self.assertRedirects(
            self.client.post(
                self.url,
                {
                    "display_name": "  ",
                    "bio": "  ",
                    "preferred_path": "",
                },
            ),
            reverse("accounts:profile"),
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.display_name, "")
        self.assertEqual(self.user.bio, "")
        self.assertIsNone(self.user.preferred_path)
        self.assertEqual(self.user.featured_achievements, [])

    def test_profile_escapes_identity_and_hides_unearned_featured_keys(self):
        get_user_model().objects.filter(pk=self.user.pk).update(
            display_name="<script>name</script>",
            bio="<img src=x onerror=alert(1)>",
            featured_achievements=["unknown", "lab_veteran", "first_step"],
        )
        response = self.client.get(reverse("accounts:profile"))
        self.assertNotContains(response, "<script>name")
        self.assertNotContains(response, "<img src=x")
        self.assertContains(response, "&lt;script&gt;name")
        self.assertContains(response, "&lt;img")
        self.assertEqual(
            [badge["key"] for badge in response.context["featured_achievements"]], ["first_step"]
        )

    def test_editor_requires_login_and_csrf_and_rejects_other_methods(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.client.post(self.url, {}).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.url, {"display_name": "Forged"}).status_code, 403)
        client.get(self.url)
        self.assertRedirects(
            client.post(
                self.url,
                {
                    "display_name": "Valid",
                    "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
                },
            ),
            reverse("accounts:profile"),
        )
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.put(self.url, HTTP_X_CSRFTOKEN=token).status_code, 405)
        self.assertEqual(client.delete(self.url, HTTP_X_CSRFTOKEN=token).status_code, 405)

    def test_editor_is_accessible_private_and_read_only_on_get(self):
        before = list(get_user_model().objects.order_by("pk").values())
        response = self.client.get(self.url)
        self.assertEqual(list(get_user_model().objects.order_by("pk").values()), before)
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
        self.assertIn("private", response["Cache-Control"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(
            response, '<legend id="featured-label">Featured achievements</legend>', html=True
        )
        page = PageHTML(response.content)
        for control in page.inputs:
            self.assertIn(control["id"], page.labels)
            for description in control.get("aria-describedby", "").split():
                self.assertIn(description, page.ids)
        self.assertContains(response, f'href="{reverse("accounts:profile")}" aria-current="page"')

    def test_single_earned_badge_is_a_labelled_selectable_row_with_saved_choice(self):
        Completion.objects.filter(user=self.user).exclude(challenge__difficulty="easy").delete()
        get_user_model().objects.filter(pk=self.user.pk).update(
            featured_achievements=["first_step"]
        )
        response = self.client.get(self.url)
        self.assertEqual(response.content.count(b'type="checkbox"'), 1)
        self.assertContains(
            response,
            '<label class="achievement-choice" for="id_featured_achievements_0">'
            '<input type="checkbox" name="featured_achievements" value="first_step" '
            'id="id_featured_achievements_0" checked><span>First Step</span></label>',
            html=True,
        )
        self.assertContains(
            response, "Choose up to 3 earned achievements to display on your profile"
        )

    def test_empty_achievement_picker_has_no_empty_fieldset_or_checkboxes(self):
        self.client.force_login(self.other)
        response = self.client.get(self.url)
        self.assertContains(response, "No earned achievements to feature yet")
        self.assertNotContains(response, "<fieldset")
        self.assertNotContains(response, 'type="checkbox"')
        self.assertContains(response, "Save profile")

    def test_invalid_selection_retains_valid_checks_and_accessible_group_error(self):
        response = self.client.post(
            self.url,
            {
                "featured_achievements": [
                    "first_step",
                    "getting_serious",
                    "hard_mode",
                    "terminal_user",
                ]
            },
        )
        self.assertContains(response, "Choose at most 3 featured achievements")
        self.assertEqual(response.content.count(b" checked"), 4)
        self.assertContains(response, 'href="#id_featured_achievements"')
        self.assertContains(
            response,
            'aria-describedby="id_featured_achievements_helptext id_featured_achievements_error"',
        )
        self.assertIn("id_featured_achievements_error", PageHTML(response.content).ids)
