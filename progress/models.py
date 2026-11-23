from django.conf import settings
from django.db import models


class Completion(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="completions"
    )
    challenge = models.ForeignKey(
        "learning.Challenge", on_delete=models.PROTECT, related_name="completions"
    )
    xp_awarded = models.PositiveIntegerField()
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-completed_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "challenge"], name="one_completion_per_user_challenge"
            )
        ]


class Attempt(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attempts"
    )
    challenge = models.ForeignKey(
        "learning.Challenge", on_delete=models.PROTECT, related_name="attempts"
    )
    is_correct = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-submitted_at"]


class InvestigationProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    challenge = models.ForeignKey("learning.Challenge", on_delete=models.PROTECT)
    completed_steps = models.JSONField(default=list, blank=True)
    definition_digest = models.CharField(max_length=64)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "challenge"], name="one_investigation_progress_per_user_challenge"
            )
        ]


class TerminalState(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    challenge = models.ForeignKey("learning.Challenge", on_delete=models.PROTECT)
    cwd = models.CharField(max_length=300, default="/")
    history = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "challenge"], name="one_terminal_state_per_user_challenge"
            )
        ]
