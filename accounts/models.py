from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    display_name = models.CharField(max_length=30, blank=True)
    bio = models.CharField(max_length=280, blank=True)
    preferred_path = models.ForeignKey(
        "learning.LearningPath", on_delete=models.SET_NULL, null=True, blank=True
    )
    featured_achievements = models.JSONField(default=list, blank=True)
    avatar_data = models.BinaryField(default=bytes, blank=True, editable=False)

    def __str__(self):
        return self.username
