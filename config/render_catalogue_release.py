"""Temporary, service-scoped bootstrap for the practical catalogue release."""

from django.core.management import call_command
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder

from learning.catalogue import PRACTICAL_LABS
from learning.models import Challenge

LOCK_ID = 66240683
RELEASE_MIGRATION = ("learning", "0005_alter_challenge_exercise_format")


def apply_catalogue_release():
    slugs = {lab["slug"] for lab in PRACTICAL_LABS}
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_lock(%s)", [LOCK_ID])
        try:
            if RELEASE_MIGRATION not in MigrationRecorder(connection).applied_migrations():
                call_command("migrate", interactive=False)
            published = Challenge.objects.filter(slug__in=slugs, is_published=True).count()
            if published != len(slugs):
                call_command("seed_challenges", workspaces_only=True)
                print("CyLab Render release: managed catalogue populated.", flush=True)
        finally:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [LOCK_ID])
