from django.core.validators import MinValueValidator
from django.db import models


class LearningPath(models.Model):
    title = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "title"]

    def __str__(self):
        return self.title


class Challenge(models.Model):
    class Difficulty(models.TextChoices):
        EASY = "easy", "Easy"
        MEDIUM = "medium", "Medium"
        HARD = "hard", "Hard"

    class Format(models.TextChoices):
        TERMINAL = "terminal", "Simulated terminal"
        FORENSICS = "forensics", "Forensics evidence"
        TEXT = "text", "Text answer"
        DECODING = "decoding", "Decoding"
        LOG = "log", "Log analysis"
        HTTP = "http", "HTTP/security analysis"
        INVESTIGATION = "investigation", "Multi-step investigation"
        WORKSPACE = "workspace", "Practical workspace"
        MULTIPLE_CHOICE = "multiple_choice", "Multiple choice"

    exercise_format = models.CharField(max_length=20, choices=Format.choices, default=Format.TEXT)
    validation_data = models.JSONField(
        default=dict,
        blank=True,
        help_text="Private step answer hashes; never include in public contexts.",
    )
    terminal_data = models.JSONField(
        default=dict,
        blank=True,
        help_text="Private virtual files, disclosed only by simulated commands.",
    )
    path = models.ForeignKey(LearningPath, on_delete=models.PROTECT, related_name="challenges")
    title = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    description = models.TextField()
    difficulty = models.CharField(
        max_length=20, choices=Difficulty.choices, default=Difficulty.EASY
    )
    xp_reward = models.PositiveIntegerField(default=50, validators=[MinValueValidator(1)])
    task_data = models.JSONField(default=dict, blank=True)
    answer_hash = models.CharField(
        max_length=128, blank=True, help_text="Django password hash; never expose publicly."
    )
    hint = models.TextField(blank=True)
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["path__order", "title"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(xp_reward__gt=0), name="positive_challenge_xp"
            )
        ]

    def __str__(self):
        return self.title
