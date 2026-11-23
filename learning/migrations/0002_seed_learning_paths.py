from django.db import migrations

PATHS = [
    (
        "Web Security",
        "web-security",
        "Understand browsers, requests and the foundations of secure web applications.",
    ),
    (
        "Cryptography",
        "cryptography",
        "Explore encoding, hashing and how encryption protects information.",
    ),
    (
        "Network Fundamentals",
        "network-fundamentals",
        "Learn how devices communicate and what network traffic can tell you.",
    ),
    (
        "Digital Forensics",
        "digital-forensics",
        "Follow digital clues and learn to interpret evidence carefully.",
    ),
    (
        "OSINT Basics",
        "osint-basics",
        "Develop responsible techniques for investigating public information.",
    ),
]


def seed_paths(apps, schema_editor):
    path_model = apps.get_model("learning", "LearningPath")
    for order, (title, slug, description) in enumerate(PATHS, start=1):
        path_model.objects.using(schema_editor.connection.alias).get_or_create(
            slug=slug, defaults={"title": title, "description": description, "order": order}
        )


class Migration(migrations.Migration):
    dependencies = [("learning", "0001_initial")]
    # Preserve content on rollback; this migration inserts reference data only.
    operations = [migrations.RunPython(seed_paths, migrations.RunPython.noop)]
