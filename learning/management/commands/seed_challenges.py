from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from learning.catalogue import PRACTICAL_LABS
from learning.definitions import CHALLENGE_LIBRARY as LEGACY_LABS
from learning.definitions import EXERCISES  # noqa: F401
from learning.models import Challenge, LearningPath
from learning.terminal import virtual_files
from learning.validation import normalise_answer, step_keys
from learning.workspace import SIMULATORS, TOOLS, artifact, field_keys, validate_input
from learning.workspace_definitions import public_workspace

CHALLENGE_LIBRARY = LEGACY_LABS + PRACTICAL_LABS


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
    elif exercise["exercise_format"] == "workspace":
        workspace = exercise["workspace"]
        keys = field_keys(workspace)
        if not 1 <= len(workspace["stages"]) <= 5 or not 1 <= len(keys) <= 12:
            raise CommandError("Workspace requires bounded stages and fields.")
        if len(set(keys)) != len(keys) or set(workspace["tools"]) - TOOLS.keys():
            raise CommandError("Duplicate workspace fields or unknown tools.")
        if any(len(artifact(file)) > 4096 for file in workspace["files"].values()):
            raise CommandError("Workspace evidence files must be at most 4096 bytes.")
        for stage in workspace["stages"]:
            if not stage["rules"] or len(stage["hints"]) != 2 or not all(stage["hints"]):
                raise CommandError("Workspace stages require validation and two hints.")
            for rule in stage["rules"]:
                if rule.get("engine") not in SIMULATORS and rule.get("field") not in keys:
                    raise CommandError("Unknown workspace validator.")
        validate_input(
            workspace,
            {
                field["key"]: field["initial"]
                for stage in workspace["stages"]
                for field in stage["fields"]
            },
        )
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

    def add_arguments(self, parser):
        scope = parser.add_mutually_exclusive_group()
        scope.add_argument(
            "--legacy-only",
            action="store_true",
            help="Refresh only the original 40 definitions; useful for regression fixtures.",
        )

        scope.add_argument(
            "--workspaces-only",
            action="store_true",
            help="Populate or refresh the 43 practical workspaces without updating legacy labs.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        definitions = CHALLENGE_LIBRARY
        if options["legacy_only"]:
            definitions = LEGACY_LABS
        elif options["workspaces_only"]:
            definitions = PRACTICAL_LABS
        slugs = [exercise["slug"] for exercise in definitions]
        if len(set(slugs)) != len(slugs):
            raise CommandError("Duplicate challenge identifiers in library.")
        for exercise in definitions:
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
            challenge.hint = exercise.get("hint", "")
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
            elif challenge.exercise_format == Challenge.Format.WORKSPACE:
                challenge.validation_data = exercise["workspace"]
                challenge.task_data["workspace"] = public_workspace(exercise["workspace"])
                challenge.answer_hash = ""
            else:
                challenge.answer_hash = stable_hash(exercise["answer"], challenge.answer_hash)
                challenge.validation_data = {}
            challenge.full_clean()
            challenge.save()
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(definitions)} playable labs ready; existing progress preserved."
            )
        )
