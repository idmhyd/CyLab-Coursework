from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.db import connection, connections
from django.test import TransactionTestCase

from learning.models import Challenge, LearningPath
from progress.models import Attempt, Completion
from progress.services import submit_answer, total_xp


@skipUnless(connection.vendor == "postgresql", "Row-lock concurrency requires PostgreSQL")
class ConcurrentSubmissionTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="parallel")
        self.other = get_user_model().objects.create_user(username="parallel-other")
        path = LearningPath.objects.create(title="Parallel path", slug="parallel-path")
        self.challenge = Challenge.objects.create(
            title="Parallel exercise",
            slug="parallel",
            path=path,
            xp_reward=50,
            answer_hash=make_password("accepted"),
            is_published=True,
        )

    def run_parallel(self, users):
        barrier = Barrier(2)

        def worker(user_id):
            try:
                user = get_user_model().objects.get(pk=user_id)
                barrier.wait(timeout=10)
                return submit_answer(user=user, challenge_id=self.challenge.pk, answer="accepted")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker, user.pk) for user in users]
            return [future.result(timeout=20) for future in futures]

    def test_same_user_parallel_correct_answers_award_once(self):
        results = self.run_parallel([self.user, self.user])
        self.assertTrue(all(result.is_correct for result in results))
        self.assertEqual(sum(result.created for result in results), 1)
        self.assertEqual(sum(result.xp_awarded for result in results), 50)
        self.assertEqual(Attempt.objects.count(), 2)
        self.assertEqual(Completion.objects.count(), 1)
        self.assertEqual(total_xp(self.user), 50)

    def test_different_users_parallel_answers_each_award_once(self):
        results = self.run_parallel([self.user, self.other])
        self.assertTrue(all(result.created for result in results))
        self.assertEqual(Completion.objects.count(), 2)
        self.assertEqual(Attempt.objects.count(), 2)
        self.assertEqual(total_xp(self.user), 50)
        self.assertEqual(total_xp(self.other), 50)
