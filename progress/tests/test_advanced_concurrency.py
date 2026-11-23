from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.db import connection, connections
from django.test import TransactionTestCase, override_settings

from learning.models import Challenge, LearningPath
from progress.models import Attempt, Completion, InvestigationProgress, TerminalState
from progress.services import submit_answer, total_xp
from progress.terminal import run_command


@skipUnless(connection.vendor == "postgresql", "Row-lock concurrency requires PostgreSQL")
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AdvancedConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="concurrent-advanced")
        self.path = LearningPath.objects.create(
            title="Concurrent fixtures", slug="concurrent-fixtures"
        )

    def parallel(self, callback):
        barrier = Barrier(2)

        def worker(index):
            try:
                user = get_user_model().objects.get(pk=self.user.pk)
                barrier.wait(timeout=10)
                return callback(user, index)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker, index) for index in range(2)]
            return [future.result(timeout=20) for future in futures]

    def test_parallel_stages_keep_both_findings_and_award_once(self):
        challenge = Challenge.objects.create(
            path=self.path,
            title="Concurrent stages",
            slug="concurrent-stages",
            description="Fixture",
            exercise_format="investigation",
            difficulty="hard",
            xp_reward=150,
            is_published=True,
            task_data={"steps": [{"key": "step_1"}, {"key": "step_2"}]},
            validation_data={"step_1": make_password("first"), "step_2": make_password("second")},
        )

        def solve(user, index):
            key = f"step_{index + 1}"
            return submit_answer(
                user=user,
                challenge_id=challenge.pk,
                answer={key: ["first", "second"][index]},
                stage=key,
            )

        results = self.parallel(solve)
        self.assertEqual(sum(result.created for result in results), 1)
        self.assertEqual(total_xp(self.user), 150)
        self.assertEqual(InvestigationProgress.objects.get().completed_steps, ["step_1", "step_2"])
        self.assertEqual(Attempt.objects.count(), 2)
        self.assertEqual(Completion.objects.count(), 1)

    def test_parallel_commands_do_not_lose_transcript_entries(self):
        challenge = Challenge.objects.create(
            path=self.path,
            title="Concurrent terminal",
            slug="concurrent-terminal",
            description="Fixture",
            exercise_format="terminal",
            terminal_data={"/readme.txt": "fictional evidence"},
            is_published=True,
        )
        self.parallel(
            lambda user, index: run_command(
                user=user, challenge_id=challenge.pk, command=["pwd", "ls"][index]
            )
        )
        state = TerminalState.objects.get()
        self.assertEqual(len(state.history), 2)
        self.assertEqual({entry["command"] for entry in state.history}, {"pwd", "ls"})
        self.assertFalse(Completion.objects.exists())
