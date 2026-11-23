from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from learning.models import Challenge, LearningPath


class PublicPageSitemap(Sitemap):
    def items(self):
        return ["core:home", "learning:library", "vulnerabilities:explorer"]

    def location(self, view_name):
        return reverse(view_name)


class LearningPathSitemap(Sitemap):
    def items(self):
        return LearningPath.objects.only("slug").order_by("pk")

    def location(self, path):
        return reverse("learning:path", args=[path.slug])


class ChallengeSitemap(Sitemap):
    def items(self):
        return Challenge.objects.filter(is_published=True).only("slug").order_by("pk")

    def location(self, challenge):
        return reverse("learning:challenge", args=[challenge.slug])


sitemaps = {"pages": PublicPageSitemap, "paths": LearningPathSitemap, "labs": ChallengeSitemap}
