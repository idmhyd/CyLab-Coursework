from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image, PngImagePlugin


def photo_file(colour="red", size=(640, 320)):
    output = BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("GPS", "private-location-marker")
    Image.new("RGB", size, colour).save(output, format="PNG", pnginfo=metadata)
    return SimpleUploadedFile("photo.png", output.getvalue(), content_type="image/png")


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AvatarTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="photo-owner")
        self.other = get_user_model().objects.create_user(username="other")
        self.client.force_login(self.user)
        self.edit_url = reverse("accounts:edit_profile")
        self.photo_url = reverse("accounts:avatar")

    def test_upload_is_resized_reencoded_without_metadata_and_served_privately(self):
        self.assertRedirects(
            self.client.post(self.edit_url, {"avatar_file": photo_file()}),
            reverse("accounts:profile"),
        )
        self.user.refresh_from_db()
        image = Image.open(BytesIO(bytes(self.user.avatar_data)))
        self.assertEqual(image.format, "JPEG")
        self.assertEqual(image.size, (256, 128))
        self.assertNotIn(b"private-location-marker", bytes(self.user.avatar_data))
        response = self.client.get(self.photo_url)
        self.assertEqual(response.content, bytes(self.user.avatar_data))
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(
            self.client.get(reverse("accounts:profile")), 'class="profile-avatar profile-photo"'
        )

    def test_replace_and_remove_restore_initials(self):
        self.client.post(self.edit_url, {"avatar_file": photo_file()})
        self.user.refresh_from_db()
        first = bytes(self.user.avatar_data)
        self.assertContains(self.client.get(self.edit_url), "Remove current photo and use initials")
        self.client.post(self.edit_url, {"avatar_file": photo_file("blue")})
        self.user.refresh_from_db()
        self.assertNotEqual(bytes(self.user.avatar_data), first)
        self.assertRedirects(
            self.client.post(self.edit_url, {"remove_avatar": "on"}), reverse("accounts:profile")
        )
        self.user.refresh_from_db()
        self.assertEqual(bytes(self.user.avatar_data), b"")
        self.assertEqual(self.client.get(self.photo_url).status_code, 404)
        self.assertNotContains(
            self.client.get(reverse("accounts:profile")), 'class="profile-avatar profile-photo"'
        )

    def test_invalid_types_dimensions_and_decompression_warnings_are_rejected(self):
        for upload in [
            SimpleUploadedFile(
                "fake.png", b"<svg onload=alert(1)></svg>", content_type="image/png"
            ),
            SimpleUploadedFile("broken.jpg", b"\xff\xd8broken"),
            photo_file(size=(4097, 1)),
        ]:
            response = self.client.post(self.edit_url, {"avatar_file": upload})
            self.assertIn("avatar_file", response.context["form"].errors)
            self.assertContains(response, 'href="#id_avatar_file"')
        with patch("accounts.avatars.Image.MAX_IMAGE_PIXELS", 10):
            response = self.client.post(self.edit_url, {"avatar_file": photo_file(size=(4, 3))})
        self.assertIn("avatar_file", response.context["form"].errors)
        self.user.refresh_from_db()
        self.assertEqual(bytes(self.user.avatar_data), b"")

    def test_oversized_and_multiple_file_uploads_are_bounded(self):
        oversized = SimpleUploadedFile("huge.png", b"x" * (2 * 1024 * 1024 + 65537))
        self.assertEqual(
            self.client.post(self.edit_url, {"avatar_file": oversized}).status_code, 400
        )
        response = self.client.post(
            self.edit_url, {"avatar_file": photo_file(), "extra": photo_file()}
        )
        self.assertEqual(response.status_code, 400)
        self.client.logout()
        self.assertEqual(
            self.client.post(
                reverse("accounts:register"), {"avatar_file": photo_file()}
            ).status_code,
            400,
        )
        self.user.refresh_from_db()
        self.assertEqual(bytes(self.user.avatar_data), b"")

    def test_edit_without_new_photo_keeps_existing_image(self):
        self.client.post(self.edit_url, {"avatar_file": photo_file()})
        self.user.refresh_from_db()
        before = bytes(self.user.avatar_data)
        self.assertRedirects(
            self.client.post(self.edit_url, {"display_name": "New name"}),
            reverse("accounts:profile"),
        )
        self.user.refresh_from_db()
        self.assertEqual(bytes(self.user.avatar_data), before)
        self.assertEqual(self.user.display_name, "New name")

    def test_avatar_auth_csrf_and_ownership(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.photo_url).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.edit_url, {"avatar_file": photo_file()}).status_code, 403)
        self.client.force_login(self.user)
        self.client.post(self.edit_url, {"avatar_file": photo_file(), "user_id": self.other.pk})
        self.other.refresh_from_db()
        self.assertEqual(bytes(self.other.avatar_data), b"")
        self.client.force_login(self.other)
        self.assertEqual(
            self.client.get(self.photo_url, {"user_id": self.user.pk}).status_code, 404
        )

    def test_replacement_and_removal_cannot_be_submitted_together(self):
        response = self.client.post(
            self.edit_url, {"avatar_file": photo_file(), "remove_avatar": "on"}
        )
        self.assertContains(response, "Choose either a replacement photo or removal, not both")
        self.user.refresh_from_db()
        self.assertEqual(bytes(self.user.avatar_data), b"")

    def test_jpeg_exif_orientation_is_applied_and_metadata_is_removed(self):
        output = BytesIO()
        image = Image.new("RGB", (100, 50), "blue")
        exif = image.getexif()
        exif[274] = 6
        exif[270] = "private-description"
        image.save(output, format="JPEG", exif=exif)
        upload = SimpleUploadedFile("camera.jpg", output.getvalue(), content_type="image/jpeg")
        self.client.post(self.edit_url, {"avatar_file": upload})
        self.user.refresh_from_db()
        saved = Image.open(BytesIO(bytes(self.user.avatar_data)))
        self.assertEqual(saved.size, (50, 100))
        self.assertFalse(saved.getexif())
        self.assertNotIn(b"private-description", bytes(self.user.avatar_data))
