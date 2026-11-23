from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from learning.definitions import CHALLENGE_LIBRARY, EXERCISES  # noqa: F401
from learning.models import Challenge, LearningPath
from learning.terminal import virtual_files
from learning.validation import normalise_answer, step_keys


def stable_hash(value, current):
    value = normalise_answer(value)
    return current if current and check_password(value, current) else make_password(value)


def validate_definition(exercise):
    if exercise["difficulty"] not in Challenge.Difficulty.values:
        raise CommandError("Unknown difficulty in challenge definition.")
    if exercise["exercise_format"] not in Challenge.Format.values:
        raise CommandError("Unknown exercise format in challenge definition.")
    if exercise["exercise_format"] == "investigation":
        keys = step_keys(exercise)
        if not keys or set(exercise["answer"]) != set(keys):
            raise CommandError("Investigation steps and private answers must match.")
    elif not isinstance(exercise["answer"], str):
        raise CommandError("Single-answer definitions require a text answer.")
    if exercise["exercise_format"] == "terminal":
        try:
            virtual_files(exercise.get("terminal_files"))
        except ValueError as error:
            raise CommandError(str(error)) from error
    if exercise["exercise_format"] == "multiple_choice":
        values = [choice["value"] for choice in exercise["choices"]]
        if len(set(values)) != len(values) or exercise["answer"] not in values:
            raise CommandError("Choice tokens must be unique and contain the expected answer.")


class Command(BaseCommand):
    help = "Create or refresh the managed labs without changing identifiers or user progress."

    @transaction.atomic
    def handle(self, *args, **options):
        slugs = [exercise["slug"] for exercise in CHALLENGE_LIBRARY]
        if len(set(slugs)) != len(slugs):
            raise CommandError("Duplicate challenge identifiers in library.")
        for exercise in CHALLENGE_LIBRARY:
            validate_definition(exercise)
            path = LearningPath.objects.get(slug=exercise["path"])
            challenge, _ = Challenge.objects.get_or_create(
                slug=exercise["slug"],
                defaults={
                    "path": path,
                    "title": exercise["title"],
                    "description": exercise["description"],
                },
            )
            challenge.path = path
            challenge.title = exercise["title"]
            challenge.description = exercise["description"]
            challenge.task_data = {
                key: exercise[key]
                for key in ["exercise_text", "expected_format", "steps", "choices"]
                if key in exercise
            }
            challenge.terminal_data = exercise.get("terminal_files", {})
            challenge.hint = exercise["hint"]
            challenge.exercise_format = exercise["exercise_format"]
            challenge.difficulty = exercise["difficulty"]
            challenge.xp_reward = settings.CYLAB_DIFFICULTY_XP[exercise["difficulty"]]
            challenge.is_published = True
            if challenge.exercise_format == Challenge.Format.INVESTIGATION:
                current = challenge.validation_data
                challenge.validation_data = {
                    key: stable_hash(value, current.get(key, ""))
                    for key, value in exercise["answer"].items()
                }
                challenge.answer_hash = ""
            else:
                challenge.answer_hash = stable_hash(exercise["answer"], challenge.answer_hash)
                challenge.validation_data = {}
            challenge.full_clean()
            challenge.save()
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(CHALLENGE_LIBRARY)} playable labs ready; existing progress preserved."
            )
        )
