from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse


class AccountTests(TestCase):
    def test_registration_creates_hashed_password_and_session(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "learner",
                "email": "learner@example.com",
                "password1": "Forest!Learning82",
                "password2": "Forest!Learning82",
            },
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        user = get_user_model().objects.get(username="learner")
        self.assertTrue(user.check_password("Forest!Learning82"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_weak_password_and_duplicate_username_are_rejected(self):
        get_user_model().objects.create_user(username="learner", password="Forest!Learning82")
        response = self.client.post(
            reverse("accounts:register"),
            {"username": "learner", "password1": "123", "password2": "123"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("username", response.context["form"].errors)
        self.assertIn("password2", response.context["form"].errors)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_login_logout_and_private_profile(self):
        user = get_user_model().objects.create_user(
            username="learner", password="Forest!Learning82"
        )
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 302)
        response = self.client.post(
            reverse("accounts:login"), {"username": user.username, "password": "Forest!Learning82"}
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("accounts:logout")), reverse("core:home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_invalid_login_and_external_redirect(self):
        get_user_model().objects.create_user(username="learner", password="Forest!Learning82")
        response = self.client.post(
            reverse("accounts:login"), {"username": "learner", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        response = self.client.post(
            reverse("accounts:login"),
            {
                "username": "learner",
                "password": "Forest!Learning82",
                "next": "https://evil.example",
            },
        )
        self.assertRedirects(response, reverse("accounts:profile"))

    def test_csrf_required_for_registration_and_logout(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse("accounts:register"), {}).status_code, 403)
        client.force_login(get_user_model().objects.create_user(username="learner"))
        self.assertEqual(client.post(reverse("accounts:logout")).status_code, 403)
