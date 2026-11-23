from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from learning.models import Challenge
from progress.models import InvestigationProgress, TerminalState
from progress.services import progress_summary


class AdvancedMigrationTests(TransactionTestCase):
    def test_phase_four_data_and_completions_remain_valid_after_schema_upgrade(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        old_targets = [
            ("accounts", "0001_initial"),
            ("learning", "0003_challenge_exercise_format_challenge_validation_data_and_more"),
            ("progress", "0001_initial"),
        ]
        executor.migrate(old_targets)
        try:
            apps = executor.loader.project_state(old_targets).apps
            old_path = apps.get_model("learning", "LearningPath")
            old_challenge = apps.get_model("learning", "Challenge")
            # Fixtures must use the schema being tested, before optional profile fields exist.
            old_user = apps.get_model("accounts", "User")
            old_attempt = apps.get_model("progress", "Attempt")
            old_completion = apps.get_model("progress", "Completion")
            path = old_path.objects.create(title="Existing path", slug="existing-path")
            challenge = old_challenge.objects.create(
                path=path,
                slug="existing-case",
                title="Existing case",
                description="Keep evidence",
                difficulty="hard",
                exercise_format="investigation",
                xp_reward=150,
                is_published=True,
            )
            user = old_user.objects.create_user(username="existing-learner", bio="Keep my record")
            old_attempt.objects.create(user=user, challenge_id=challenge.pk, is_correct=True)
            old_completion.objects.create(user=user, challenge_id=challenge.pk, xp_awarded=150)
            models = [old_user, old_attempt, old_completion]
            records = [list(model.objects.order_by("pk").values()) for model in models]
            old_fields = [field.attname for field in old_challenge._meta.fields]
            original = old_challenge.objects.filter(pk=challenge.pk).values().get()
            MigrationExecutor(connection).migrate(latest)
            self.assertEqual(
                [list(model.objects.order_by("pk").values()) for model in models], records
            )
            self.assertEqual(
                Challenge.objects.filter(pk=challenge.pk).values(*old_fields).get(), original
            )
            user = get_user_model().objects.get(pk=user.pk)
            self.assertEqual(
                (user.display_name, user.preferred_path_id, user.featured_achievements),
                ("", None, []),
            )
            summary = progress_summary(user)
            self.assertEqual(summary["total_xp"], 150)
            self.assertEqual(summary["completed_count"], 1)
            self.assertEqual(summary["completion_percentage"], 100)
            self.assertFalse(InvestigationProgress.objects.exists())
            self.assertFalse(TerminalState.objects.exists())
        finally:
            MigrationExecutor(connection).migrate(latest)
