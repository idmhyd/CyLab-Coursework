import codecs
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from learning.advanced_definitions import ADVANCED_EXERCISES
from learning.definitions import PHASE_FOUR_LIBRARY
from learning.models import Challenge
from learning.terminal import execute, virtual_files
from progress.models import Attempt, Completion, InvestigationProgress, TerminalState
from progress.services import submit_answer, total_xp
from progress.terminal import run_command


class VirtualFilesystemTests(SimpleTestCase):
    files = {
        "/lab/readme.txt": "hello workshop",
        "/lab/logs/auth.log": "ok user=ava\nfail user=milo\nok [literal]",
        "/lab/two words.txt": "quoted name",
        "/etc/passwd": "fictional fixture, never host data",
    }

    def test_navigation_and_listing(self):
        self.assertEqual(execute(self.files, "/", "pwd"), ("/", "/"))
        self.assertEqual(execute(self.files, "/", "ls"), ("/", "etc/\nlab/"))
        self.assertEqual(execute(self.files, "/", "cd lab"), ("/lab", "Directory: /lab"))
        self.assertEqual(execute(self.files, "/lab", "cd logs/.."), ("/lab", "Directory: /lab"))
        self.assertEqual(execute(self.files, "/lab", "ls logs"), ("/lab", "auth.log"))
        self.assertEqual(execute(self.files, "/lab", "ls readme.txt"), ("/lab", "readme.txt"))
        self.assertEqual(execute(self.files, "/lab", "cd"), ("/", "Directory: /"))

    def test_cat_and_literal_grep_with_quoted_arguments(self):
        self.assertEqual(execute(self.files, "/lab", "cat 'two words.txt'")[1], "quoted name")
        self.assertEqual(
            execute(self.files, "/lab", "grep 'user=milo' logs/auth.log")[1], "fail user=milo"
        )
        self.assertEqual(
            execute(self.files, "/lab", "grep '[literal]' logs/auth.log")[1], "ok [literal]"
        )
        self.assertEqual(
            execute(self.files, "/lab", "grep .* logs/auth.log")[1], "(no matching lines)"
        )

    def test_virtual_paths_never_open_host_files(self):
        with patch("builtins.open", side_effect=AssertionError("Host filesystem access")):
            self.assertEqual(
                execute(self.files, "/", "cat /etc/passwd")[1], "fictional fixture, never host data"
            )
            self.assertEqual(
                execute(self.files, "/lab", "cat ../../../etc/passwd")[1],
                "fictional fixture, never host data",
            )
            self.assertEqual(
                execute(self.files, "/", "cat /private/secret.env")[1], "No such virtual file."
            )
            self.assertEqual(
                execute(self.files, "/", "cat 'C:\\Windows\\win.ini'")[1], "No such virtual file."
            )

    def test_shell_syntax_and_arbitrary_commands_are_rejected(self):
        for command in ["ls; pwd", "cat file | bash", "$(pwd)", "`pwd`", "ls > out", "ls && pwd"]:
            self.assertIn("not supported", execute(self.files, "/lab", command)[1])
        for command in [
            "python x.py",
            "curl https://example.com",
            "rm readme.txt",
            "ls -la",
            "cat a b",
            "pwd x",
        ]:
            self.assertIn("Supported:", execute(self.files, "/lab", command)[1])
        self.assertIn("Unmatched quote", execute(self.files, "/", "cat 'missing")[1])

    def test_missing_files_directories_and_root_traversal(self):
        self.assertEqual(
            execute(self.files, "/lab", "cd missing"), ("/lab", "No such virtual directory.")
        )
        self.assertEqual(execute(self.files, "/", "cd ../../.."), ("/", "Directory: /"))
        self.assertEqual(execute(self.files, "/lab", "cat ../missing")[1], "No such virtual file.")
        self.assertEqual(execute(self.files, "/gone", "pwd"), ("/", "/"))

    def test_malformed_or_unbounded_virtual_files_are_rejected(self):
        for data in [
            None,
            [],
            {},
            {"relative": "x"},
            {"/../file": "x"},
            {"/file": 9},
            {"/file": "x" * 4001},
            {"/a": "file", "/a/b": "nested conflict"},
            {f"/file-{i}": "x" for i in range(31)},
        ]:
            with self.assertRaises(ValueError):
                virtual_files(data)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AdvancedLabTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        cls.user = get_user_model().objects.create_user(username="advanced-solver")
        cls.other = get_user_model().objects.create_user(username="other-advanced")
        cls.investigation = Challenge.objects.get(slug="gateway-case")
        cls.terminal = Challenge.objects.get(slug="recovery-bundle")

    def setUp(self):
        cache.clear()
        self.client.force_login(self.user)

    def command(self, command, slug="recovery-bundle", **kwargs):
        return self.client.post(
            reverse("learning:terminal", args=[slug]),
            {"command": command},
            HTTP_ACCEPT="application/json",
            **kwargs,
        )

    def stage(self, key, answer, follow=False):
        return self.client.post(
            reverse("learning:submit", args=[self.investigation.slug]),
            {"stage": key, key: answer},
            follow=follow,
        )

    def test_new_decoding_material_matches_expected_answers(self):
        rot = next(d for d in ADVANCED_EXERCISES if d["slug"] == "rot13-note")
        xor = next(d for d in ADVANCED_EXERCISES if d["slug"] == "xor-note")
        self.assertEqual(codecs.decode("purpx bevtva", "rot_13"), rot["answer"])
        self.assertEqual(
            bytes(value ^ 0x2A for value in bytes.fromhex("46 45 49 41")).decode(), xor["answer"]
        )

    def test_terminal_findings_are_derived_from_evidence_not_embedded_flags(self):
        for slug in ["recovery-bundle", "resolver-console", "archive-terminal"]:
            definition = next(d for d in ADVANCED_EXERCISES if d["slug"] == slug)
            self.assertNotIn(definition["answer"], "\n".join(definition["terminal_files"].values()))
        files = self.terminal.terminal_data
        parts = [
            execute(files, "/", f"cat /bundle/parts/part-{letter}.txt")[1].split("=")[1]
            for letter in ["a", "b"]
        ]
        finding = "flag{" + "_".join(codecs.decode(part, "rot_13") for part in parts) + "}"
        self.assertTrue(
            submit_answer(user=self.user, challenge_id=self.terminal.pk, answer=finding).created
        )

    def test_terminal_endpoint_navigation_and_refresh_resume(self):
        self.assertEqual(self.command("cd /bundle").json()["cwd"], "/bundle")
        self.assertIn("manifest.txt", self.command("ls").json()["output"])
        self.assertIn("ROT13", self.command("cat manifest.txt").json()["output"])
        response = self.client.get(reverse("learning:challenge", args=[self.terminal.slug]))
        self.assertContains(response, "cat manifest.txt")
        self.assertEqual(response.context["terminal"].cwd, "/bundle")
        self.assertEqual(len(response.context["terminal"].history), 3)
        self.assertFalse(Attempt.objects.exists())
        self.assertEqual(total_xp(self.user), 0)

    def test_terminal_state_isolated_by_user_and_challenge(self):
        self.command("cd /bundle")
        self.client.force_login(self.other)
        self.assertEqual(self.command("pwd").json()["cwd"], "/")
        self.client.force_login(self.user)
        self.assertEqual(self.command("pwd", slug="archive-terminal").json()["cwd"], "/")
        self.assertEqual(
            TerminalState.objects.get(user=self.user, challenge=self.terminal).cwd, "/bundle"
        )
        self.assertEqual(TerminalState.objects.count(), 3)

    def test_terminal_history_bounded_and_commands_never_award_xp(self):
        for i in range(35):
            run_command(user=self.user, challenge_id=self.terminal.pk, command=f"ls /missing-{i}")
        history = TerminalState.objects.get().history
        self.assertEqual(len(history), 30)
        self.assertEqual(history[0]["command"], "ls /missing-5")
        self.assertEqual(history[-1]["command"], "ls /missing-34")
        self.assertFalse(Attempt.objects.exists())
        self.assertFalse(Completion.objects.exists())

    def test_terminal_command_length_and_invalid_commands(self):
        for command in ["", "   ", "x" * 201]:
            self.assertEqual(self.command(command).status_code, 400)
        self.assertFalse(TerminalState.objects.exists())
        for command in [None, "", "x" * 201]:
            with self.assertRaises(ValueError):
                run_command(user=self.user, challenge_id=self.terminal.pk, command=command)
        self.assertIn("Supported:", self.command("sudo cat /etc/passwd").json()["output"])
        self.assertEqual(self.command("cat /etc/passwd").json()["output"], "No such virtual file.")

    def test_terminal_rate_budget_is_user_owned(self):
        for _ in range(30):
            self.assertEqual(self.command("pwd").status_code, 200)
        response = self.command("pwd")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "60")
        self.assertEqual(len(TerminalState.objects.get().history), 30)
        self.client.force_login(self.other)
        self.assertEqual(self.command("pwd").status_code, 200)

    def test_terminal_requires_session_csrf_post_and_published_terminal(self):
        url = reverse("learning:terminal", args=[self.terminal.slug])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(url, {"command": "ls"}).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(url, {"command": "ls"}).status_code, 403)
        client.get(reverse("learning:challenge", args=[self.terminal.slug]))
        self.assertEqual(
            client.post(
                url, {"command": "ls", "csrfmiddlewaretoken": client.cookies["csrftoken"].value}
            ).status_code,
            302,
        )
        self.client.force_login(self.user)
        self.assertEqual(self.command("ls", slug="cookie-inspection").status_code, 404)
        self.terminal.is_published = False
        self.terminal.save()
        self.assertEqual(self.command("ls").status_code, 404)

    def test_terminal_get_has_no_side_effects_and_private_files_not_in_initial_page(self):
        response = self.client.get(reverse("learning:challenge", args=[self.terminal.slug]))
        self.assertNotIn("terminal_data", response.context["challenge"])
        self.assertNotContains(response, "fragment=ebgngr")
        self.assertNotContains(response, "flag{rotate_keys}")
        self.assertNotContains(response, self.terminal.answer_hash)
        self.assertFalse(TerminalState.objects.exists())

    def test_terminal_html_escapes_transcript_and_malformed_files_fail_safely(self):
        self.terminal.terminal_data = {"/fixture.txt": "<script>alert(1)</script>"}
        self.terminal.save()
        self.command("cat /fixture.txt")
        response = self.client.get(reverse("learning:challenge", args=[self.terminal.slug]))
        self.assertContains(response, "&lt;script&gt;")
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.terminal.terminal_data = {"/fixture.txt": 5}
        self.terminal.save()
        self.assertIn("unavailable", self.command("cat /fixture.txt").json()["output"])

    def test_terminal_output_bounded(self):
        self.terminal.terminal_data = {"/" + ("a" * 240) + str(index): "x" for index in range(30)}
        self.terminal.save()
        self.assertLessEqual(len(self.command("ls").json()["output"]), 4000)

    def test_individual_stage_saved_no_xp_and_survives_refresh(self):
        response = self.stage("step_1", "198.51.100.23", follow=True)
        self.assertContains(response, "Stage saved")
        progress = InvestigationProgress.objects.get()
        self.assertEqual(progress.completed_steps, ["step_1"])
        self.assertNotIn("198.51.100.23", str(progress.completed_steps))
        self.assertEqual(total_xp(self.user), 0)
        response = self.client.get(reverse("learning:challenge", args=[self.investigation.slug]))
        self.assertEqual(response.context["saved_count"], 1)
        self.assertNotIn("step_1", response.context["form"].fields)
        self.assertContains(response, "findings saved")

    def test_stages_award_only_on_last_and_repeats_are_safe(self):
        answers = {
            "step_1": "198.51.100.23",
            "step_2": "g12",
            "step_3": "path traversal",
            "step_4": "path_within_root",
        }
        for index, (key, answer) in enumerate(answers.items(), 1):
            self.stage(key, answer)
            self.assertEqual(total_xp(self.user), 150 if index == 4 else 0)
        self.stage("step_4", "path_within_root")
        self.stage("step_4", "wrong")
        self.assertEqual(total_xp(self.user), 150)
        self.assertEqual(Completion.objects.count(), 1)
        self.assertEqual(Attempt.objects.count(), 6)
        self.assertFalse(Attempt.objects.latest("pk").is_correct)

    def test_bulk_submission_after_saved_stage_validates_only_remaining(self):
        self.stage("step_1", "198.51.100.23")
        response = self.client.post(
            reverse("learning:submit", args=[self.investigation.slug]),
            {"step_2": "g12", "step_3": "path traversal", "step_4": "path_within_root"},
            follow=True,
        )
        self.assertContains(response, "You earned 150 XP")
        self.assertEqual(len(InvestigationProgress.objects.get().completed_steps), 4)

    def test_wrong_stage_does_not_erase_saved_stages(self):
        self.stage("step_1", "198.51.100.23")
        self.stage("step_2", "wrong")
        self.stage("step_1", "wrong")
        self.assertEqual(InvestigationProgress.objects.get().completed_steps, ["step_1"])
        self.assertEqual(total_xp(self.user), 0)

    def test_stage_payload_validation_and_forged_state(self):
        url = reverse("learning:submit", args=[self.investigation.slug])
        for payload in [
            {"stage": "step_99", "step_99": "x"},
            {"stage": "step_1"},
            {"stage": "step_1", "step_1": "x" * 201},
        ]:
            self.assertEqual(self.client.post(url, payload).status_code, 400)
        response = self.client.post(
            url,
            {
                "stage": "step_1",
                "step_1": "198.51.100.23",
                "completed_steps": ["step_1", "step_2", "step_3", "step_4"],
                "xp_awarded": 999,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(InvestigationProgress.objects.get().completed_steps, ["step_1"])
        self.assertEqual(total_xp(self.user), 0)

    def test_saved_stages_are_owned_by_current_user(self):
        self.stage("step_1", "198.51.100.23")
        self.client.force_login(self.other)
        response = self.client.get(reverse("learning:challenge", args=[self.investigation.slug]))
        self.assertEqual(response.context["saved_count"], 0)
        self.assertIn("step_1", response.context["form"].fields)

    def test_changed_validation_does_not_trust_old_saved_steps(self):
        self.stage("step_1", "198.51.100.23")
        self.investigation.validation_data["step_1"] = "invalid-new-hash"
        self.investigation.save()
        response = self.client.get(reverse("learning:challenge", args=[self.investigation.slug]))
        self.assertEqual(response.context["saved_count"], 0)
        self.assertEqual(total_xp(self.user), 0)

    def test_completion_failure_rolls_back_stage_and_attempt(self):
        answer = next(d for d in ADVANCED_EXERCISES if d["slug"] == "gateway-case")["answer"]
        with patch("progress.services.award_completion", side_effect=RuntimeError("failed")):
            with self.assertRaises(RuntimeError):
                submit_answer(user=self.user, challenge_id=self.investigation.pk, answer=answer)
        self.assertFalse(InvestigationProgress.objects.exists())
        self.assertFalse(Attempt.objects.exists())

    def test_seed_preserves_user_records_partial_stages_terminal_state_and_original_labs(self):
        self.stage("step_1", "198.51.100.23")
        self.command("cd /bundle")
        submit_answer(
            user=self.user,
            challenge_id=Challenge.objects.get(slug="cookie-inspection").pk,
            answer="secure",
        )
        models = [
            get_user_model(),
            Attempt,
            Completion,
            InvestigationProgress,
            TerminalState,
            Challenge,
        ]
        snapshots = [list(model.objects.order_by("pk").values()) for model in models]
        for _ in range(2):
            call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        self.assertEqual(
            [list(model.objects.order_by("pk").values()) for model in models], snapshots
        )

    def test_seed_adds_twenty_without_changing_existing_phase_four_rows(self):
        Challenge.objects.filter(slug__in=[d["slug"] for d in ADVANCED_EXERCISES]).delete()
        old_slugs = [d["slug"] for d in PHASE_FOUR_LIBRARY]
        snapshot = list(Challenge.objects.order_by("pk").values())
        call_command("seed_challenges", legacy_only=True, stdout=StringIO())
        self.assertEqual(Challenge.objects.count(), 40)
        self.assertEqual(
            list(Challenge.objects.filter(slug__in=old_slugs).order_by("pk").values()), snapshot
        )

    def test_format_filters_compose_and_survive_stage_navigation(self):
        url = reverse("learning:library")
        for value, count in [("terminal", 3), ("forensics", 4), ("investigation", 8), ("http", 4)]:
            response = self.client.get(url, {"exercise_format": value})
            self.assertEqual(response.context["page_obj"].paginator.count, count)
        self.assertEqual(self.client.get(url, {"exercise_format": "unknown"}).status_code, 400)
        response = self.client.get(
            url, {"exercise_format": "terminal", "path": "cryptography", "difficulty": "hard"}
        )
        self.assertEqual([c["slug"] for c in response.context["challenges"]], ["recovery-bundle"])
        query = "?scope=library&exercise_format=investigation&difficulty=hard&page=1"
        response = self.client.post(
            reverse("learning:submit", args=[self.investigation.slug]) + query,
            {"stage": "step_1", "step_1": "198.51.100.23"},
        )
        self.assertIn("exercise_format=investigation", response.url)
        self.assertIn("difficulty=hard", response.url)

    def test_existing_investigation_completion_is_already_saved_without_reaward(self):
        Completion.objects.create(user=self.user, challenge=self.investigation, xp_awarded=125)
        response = self.client.get(reverse("learning:challenge", args=[self.investigation.slug]))
        self.assertEqual(response.context["saved_count"], 4)
        self.assertEqual(len(response.context["form"].fields), 4)
        response = self.stage("step_1", "198.51.100.23", follow=True)
        self.assertContains(response, "no additional XP")
        self.assertEqual(total_xp(self.user), 125)
        self.assertEqual(Completion.objects.count(), 1)
