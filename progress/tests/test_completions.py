from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from learning.models import Challenge, LearningPath
from progress.models import Attempt, Completion
from progress.services import award_completion, total_xp


class ProgressTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="learner")
        self.challenge = Challenge.objects.create(
            path=LearningPath.objects.first(),
            title="Example",
            slug="example",
            description="Controlled exercise",
            xp_reward=50,
        )

    def test_reward_is_awarded_once_and_preserves_original_value(self):
        first, created = award_completion(user=self.user, challenge=self.challenge)
        self.assertTrue(created)
        self.challenge.xp_reward = 100
        self.challenge.save()
        second, created = award_completion(user=self.user, challenge=self.challenge)
        self.assertFalse(created)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(total_xp(self.user), 50)
        other = get_user_model().objects.create_user(username="other")
        self.assertEqual(total_xp(other), 0)

    def test_database_prevents_duplicate_completion(self):
        award_completion(user=self.user, challenge=self.challenge)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Completion.objects.create(user=self.user, challenge=self.challenge, xp_awarded=50)

    def test_attempts_store_outcome_without_raw_answer(self):
        Attempt.objects.create(user=self.user, challenge=self.challenge, is_correct=False)
        self.assertEqual(self.user.attempts.count(), 1)
        self.assertEqual(total_xp(self.user), 0)

    def test_database_rejects_zero_reward(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.challenge.xp_reward = 0
            self.challenge.save()
