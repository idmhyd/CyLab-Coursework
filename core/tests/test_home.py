from django.test import TestCase
from django.urls import reverse


class HomeTests(TestCase):
    def test_home_and_seeded_paths(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        for title in [
            "Web Security",
            "Cryptography",
            "Network Fundamentals",
            "Digital Forensics",
            "OSINT Basics",
        ]:
            self.assertContains(response, title)
        self.assertContains(response, 'name="description"')
        self.assertContains(response, 'href="#main"')
