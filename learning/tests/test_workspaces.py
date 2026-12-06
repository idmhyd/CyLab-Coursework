import binascii
import hashlib
from collections import Counter
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from learning.catalogue import PRACTICAL_LABS
from learning.models import Challenge
from learning.workspace import run_tool
from progress.models import Attempt, Completion
from progress.services import submit_answer

EXPECTED_COUNTS = {
    "web-security": 23,
    "cryptography": 18,
    "network-fundamentals": 17,
    "digital-forensics": 14,
    "osint-basics": 11,
}

# Solved from the evidence and policies. Do not read private checks to construct these inputs.
SOLUTIONS = {
    "session-cookie-policy": {"flags": "HttpOnly, Secure", "same_site": "Strict"},
    "private-report-cache": {"cache_control": "private, max-age=60"},
    "partner-cors-desk": {
        "origins": "https://partner.example",
        "methods": "GET, PATCH",
        "headers": "X-Report-ID",
        "credentials": "yes",
    },
    "editor-approval-matrix": {
        "writer": "read, edit",
        "reviewer": "read, approve",
        "publisher": "read, publish",
    },
    "shift-session-window": {"idle": "15", "absolute": "480"},
    "image-intake-gate": {"extensions": "png, jpeg", "max_kib": "256", "verify": "yes"},
    "embedded-hours-widget": {"ancestors": "'self' https://partner.example"},
    "method-preserving-upgrade": {"redirect": "307"},
    "reading-room-referrer": {"policy": "strict-origin-when-cross-origin"},
    "return-target-allowlist": {"hostnames": "partner.example"},
    "shared-kiosk-draft": {"minutes": "10", "clear": "yes"},
    "claims-and-service-boundary": {"audience": "asset-console", "service": "asset-index"},
    "paired-login-audit": {
        "session": "s-74",
        "operation": "recovery-email-change",
        "time": "09:17:42",
    },
    "policy-regression-review": {
        "origins": "https://partner.example",
        "methods": "GET",
        "headers": "",
        "credentials": "yes",
        "cache_control": "private, max-age=30",
    },
    "gateway-trace-reconstruction": {"operation": "op-49", "revision": "rev-118"},
    "museum-shift-proof": {"shift": "7", "message": "north gate"},
    "vigenere-provenance": {"message": "CHECK BIRCH DOOR"},
    "xor-key-strip": {"key_hex": "4a11", "message": "vault ledger"},
    "receipt-canonical-bytes": {"digest": hashlib.sha256(b"receipt=83;copies=02").hexdigest()},
    "radio-crc-audit": {
        "filename": "capture-b.txt",
        "damaged": f"{binascii.crc32(b'seq=72;station=Bircl'):08x}",
    },
    "order-authentication": {"filename": "copy-a.txt", "copies": "12"},
    "certificate-renewal-window": {"serial": "c4-03", "name": "archives.example"},
    "binary-sensor-frame": {"zone": "7", "state": "ready"},
    "base64-transfer-receipt": {
        "bundle": "AC-49",
        "digest": hashlib.sha256(b"BUNDLE=AC-49\nSTATE=SEALED").hexdigest(),
    },
    "separator-fingerprint": {"separator": "1f", "segment": "amber"},
    "field-station-connectivity": {"interface": "192.0.2.19/27", "gateway": "192.0.2.1"},
    "warehouse-longest-prefix": {
        "routes": "0.0.0.0/0 uplink\n203.0.113.64/26 scanners\n203.0.113.0/24 west",
    },
    "dispatch-dns-cutover": {
        "records": "status.example A 192.0.2.15\ndispatch.example CNAME relay.example\n"
        "relay.example A 192.0.2.52",
    },
    "support-firewall-order": {"rules": "deny 192.0.2.7/32 *\nallow 192.0.2.0/28 443"},
    "studio-subnet-plan": {"left": "198.51.100.0/26", "right": "198.51.100.64/27"},
    "guest-dhcp-pool": {"start": "203.0.113.3", "end": "203.0.113.32"},
    "tunnel-mtu-budget": {"mtu": "1400"},
    "exhibit-vlan-repair": {"display": "30", "manager": "90", "trunk": "90, 30"},
    "packet-capture-desk": {"address": "192.0.2.42", "flow": "F12", "port": "631"},
    "signature-versus-suffix": {"format": "PNG", "signature": "89504e47"},
    "seal-manifest-audit": {
        "filename": "copy-2.bin",
        "changed_digest": hashlib.sha256(b"lot=R41\ncount=91\n").hexdigest(),
    },
    "clock-offset-timeline": {"time": "10:27:04", "badge": "B52"},
    "missing-draft-index": {"inode": "4826", "path": "/handoff/waves-copy"},
    "photo-export-provenance": {"asset": "raw-31", "time": "2030-06-05T07:14:08+02:00"},
    "paired-ledger-recovery": {"filename": "image-2.bin", "batch": "T-81"},
    "archive-notice-correction": {"room": "Map Room", "time": "16:40"},
    "fictional-cooperative-register": {"reference": "reg-614", "hostname": "ember-harbour.example"},
    "bulletin-integrity-trail": {"file": "mirror-b.txt", "service": "K-16"},
}


class CatalogueWorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_challenges", stdout=StringIO())
        cls.user = get_user_model().objects.create_user(username="workspace-learner")
        cls.other = get_user_model().objects.create_user(username="workspace-peer")

    def test_exact_published_counts_and_repeatable_seed(self):
        def snapshot():
            return list(Challenge.objects.order_by("pk").values())

        self.assertEqual(
            Counter(
                Challenge.objects.filter(is_published=True).values_list(
                    "path__slug",
                    flat=True,
                )
            ),
            EXPECTED_COUNTS,
        )
        self.assertEqual(len(SOLUTIONS), 43)
        self.assertEqual(set(SOLUTIONS), {lab["slug"] for lab in PRACTICAL_LABS})
        legacy = Challenge.objects.get(slug="cookie-inspection")
        submit_answer(user=self.user, challenge_id=legacy.pk, answer="secure")
        before = snapshot()
        completion = Completion.objects.get(user=self.user, challenge=legacy)
        call_command("seed_challenges", stdout=StringIO())
        self.assertEqual(before, snapshot())
        self.assertEqual(Completion.objects.get(pk=completion.pk).xp_awarded, completion.xp_awarded)

    def test_every_workspace_workflow_through_real_views(self):
        self.client.force_login(self.user)
        for definition in PRACTICAL_LABS:
            slug = definition["slug"]
            with self.subTest(slug=slug):
                challenge = Challenge.objects.get(slug=slug)
                view = reverse("learning:challenge", args=[slug])
                submit = reverse("learning:submit", args=[slug])
                page = self.client.get(view)
                self.assertContains(page, "Submit workspace")
                self.assertNotContains(page, "Run checks")
                self.assertNotContains(page, definition["workspace"]["feedback"])
                public = page.context["challenge"]["task_data"]["workspace"]
                self.assertNotIn("rules", public["stages"][0])
                self.assertNotIn("validation_data", page.context["challenge"])
                values = SOLUTIONS[slug]
                self.assertEqual(set(values), set(page.context["form"].fields))
                defaults = {
                    key: form_field.initial
                    for key, form_field in page.context["form"].fields.items()
                }
                initial = self.client.post(submit, {"action": "submit", **defaults})
                self.assertContains(initial, "Stage not yet satisfied")
                evidence = definition["workspace"]["files"]
                if "open" in definition["workspace"]["tools"]:
                    for name, file in evidence.items():
                        if "text" in file:
                            result = self.client.post(
                                submit,
                                {
                                    "action": "tool",
                                    "tool-operation": "open",
                                    "tool-filename": name,
                                },
                            )
                            self.assertContains(result, "Tool output")
                            self.assertEqual(result.context["tool_output"], file["text"])
                self.assertContains(
                    self.client.post(submit, {"action": "submit"}), "The workspace is incomplete"
                )
                wrong = {**values, next(iter(values)): "invalid training input"}
                incorrect = self.client.post(submit, {"action": "submit", **wrong})
                self.assertContains(incorrect, '<li class="error">The workspace is incomplete.')
                self.assertEqual(
                    {key: incorrect.context["form"][key].value() for key in values}, wrong
                )
                if len(public["stages"]) > 1:
                    self.assertContains(incorrect, "Complete the previous stage to check this one.")
                self.assertFalse(
                    Completion.objects.filter(user=self.user, challenge=challenge).exists()
                )
                success = self.client.post(submit, {"action": "submit", **values}, follow=True)
                self.assertContains(success, '<li class="success">Challenge completed!')
                self.assertContains(success, f"You earned {challenge.xp_reward} XP.")
                self.assertTrue(success.redirect_chain[0][0].endswith("#lab-feedback"))
                self.assertFalse(success.context["form"].is_bound)
                self.assertTrue(success.context["challenge"]["completed"])
                self.assertTrue(all(success.context["form"][key].value() == "" for key in values))
                self.assertEqual(
                    success.context["educational_feedback"], definition["workspace"]["feedback"]
                )
                repeat = self.client.post(submit, {"action": "submit", **values}, follow=True)
                self.assertContains(repeat, "no additional XP awarded.")
                self.assertTrue(all(repeat.context["form"][key].value() == "" for key in values))
                self.assertEqual(
                    Attempt.objects.filter(user=self.user, challenge=challenge).count(), 5
                )
                saved = Completion.objects.get(user=self.user, challenge=challenge)
                self.assertEqual(saved.xp_awarded, challenge.xp_reward)
                reset = self.client.get(view)
                self.assertFalse(reset.context["form"].is_bound)
                self.assertTrue(reset.context["challenge"]["completed"])
                self.assertEqual(
                    Completion.objects.get(pk=saved.pk).xp_awarded, challenge.xp_reward
                )
        self.assertEqual(Completion.objects.filter(user=self.user).count(), 43)

    def test_standalone_checks_are_unavailable(self):
        self.client.force_login(self.user)
        slug = "session-cookie-policy"
        response = self.client.post(
            reverse("learning:submit", args=[slug]), {"action": "preview", **SOLUTIONS[slug]}
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Attempt.objects.filter(user=self.user).exists())

    def test_multiple_valid_configurations_and_out_of_scope_firewall_rules(self):
        self.client.force_login(self.user)
        alternatives = {
            "field-station-connectivity": {"interface": "192.0.2.25/27"},
            "studio-subnet-plan": {"left": "198.51.100.64/26", "right": "198.51.100.0/27"},
            "guest-dhcp-pool": {"start": "203.0.113.24", "end": "203.0.113.60"},
            "method-preserving-upgrade": {"redirect": "308"},
            "support-firewall-order": {
                "rules": "deny 192.0.2.7/32 443\nallow 192.0.2.0/28 443\ndeny 0.0.0.0/0 *",
            },
        }
        for slug, overrides in alternatives.items():
            with self.subTest(slug=slug):
                self.assertContains(
                    self.client.post(
                        reverse("learning:submit", args=[slug]),
                        {
                            "action": "submit",
                            **SOLUTIONS[slug],
                            **overrides,
                        },
                        follow=True,
                    ),
                    "Challenge completed!",
                )
        overbroad = SOLUTIONS["support-firewall-order"]["rules"] + "\nallow 203.0.113.0/24 22"
        self.assertContains(
            self.client.post(
                reverse("learning:submit", args=["support-firewall-order"]),
                {"action": "submit", "rules": overbroad},
            ),
            "The workspace is incomplete",
        )

    def test_csrf_private_evidence_and_completion_isolation(self):
        url = reverse("learning:submit", args=["receipt-canonical-bytes"])
        values = SOLUTIONS["receipt-canonical-bytes"]
        self.assertEqual(self.client.post(url, {"action": "submit", **values}).status_code, 302)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        self.assertEqual(csrf_client.post(url, {"action": "submit", **values}).status_code, 403)
        self.client.force_login(self.user)
        self.assertContains(
            self.client.post(
                url,
                {"action": "tool", "tool-operation": "open", "tool-filename": "../../settings.py"},
            ),
            "Check your entries",
            status_code=400,
        )
        self.assertContains(
            self.client.post(url, {"action": "tool", "tool-operation": "shell"}),
            "Check your entries",
            status_code=400,
        )
        self.assertContains(
            self.client.post(url, {"action": "submit", "digest": "a" * 513}),
            "Check your entries",
            status_code=400,
        )
        self.assertContains(
            self.client.post(
                url, {"action": "submit", **values, "user_id": self.other.pk}, follow=True
            ),
            "Challenge completed!",
        )
        self.assertFalse(Completion.objects.filter(user=self.other).exists())


class WorkspaceToolTests(SimpleTestCase):
    def test_independent_tool_vectors_from_evidence(self):
        labs = {lab["slug"]: lab["workspace"] for lab in PRACTICAL_LABS}
        cases = [
            ("museum-shift-proof", "caesar", {"value": "uvyao nhal", "key": "7"}, "north gate"),
            (
                "vigenere-provenance",
                "vigenere",
                {"value": "FHXFK ULRVK DHRR", "key": "DAT"},
                "CHECK BIRCH DOOR",
            ),
            (
                "xor-key-strip",
                "xor",
                {"value": "3c703f7d3e3126742e762f63", "key": "4a11"},
                "vault ledger",
            ),
            ("binary-sensor-frame", "binary", {"value": "01010010 00110111"}, "R7"),
            ("separator-fingerprint", "hex", {"value": "3130331f616d626572"}, "103\x1famber"),
            (
                "receipt-canonical-bytes",
                "sha256",
                {"value": "abc"},
                "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
            ),
            ("base64-transfer-receipt", "base64", {"value": "QnVuZGxl"}, "Bundle"),
            (
                "seal-manifest-audit",
                "sha256-file",
                {"filename": "copy-1.bin"},
                hashlib.sha256(b"lot=R41\ncount=91\n").hexdigest(),
            ),
            (
                "signature-versus-suffix",
                "hex-file",
                {"filename": "drawing.dat"},
                "0000  89 50 4e 47 0d 0a 1a 0a 00 00 00 0d 49 48 44 52",
            ),
            (
                "radio-crc-audit",
                "crc32",
                {"filename": "capture-b.txt"},
                f"{binascii.crc32(b'seq=72;station=Birch'):08x}",
            ),
            (
                "order-authentication",
                "hmac",
                {"value": "Hi There", "key": "\x0b" * 20},
                "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7",
            ),
            (
                "paired-login-audit",
                "search",
                {"value": "U-93"},
                "ticket.txt:1  Account owner disputes step-up U-93.\n"
                "auth.log:2  09:16:14 U-93 s-74 accepted",
            ),
            (
                "field-station-connectivity",
                "subnet",
                {"value": "192.0.2.19/27"},
                "Network: 192.0.2.0/27\nMask: 255.255.255.224\n"
                "Usable endpoints: 192.0.2.1 to 192.0.2.30",
            ),
        ]
        for slug, operation, args, expected in cases:
            with self.subTest(operation=operation):
                self.assertEqual(run_tool(labs[slug], operation, **args), expected)
        transfer = labs["base64-transfer-receipt"]
        decoded = run_tool(transfer, "base64", value=transfer["files"]["envelope.txt"]["text"])
        self.assertEqual(decoded, "BUNDLE=AC-49\nSTATE=SEALED")
        self.assertEqual(
            run_tool(transfer, "sha256", value=decoded),
            SOLUTIONS["base64-transfer-receipt"]["digest"],
        )
        order = labs["order-authentication"]
        proof = order["files"]["receipt.txt"]["text"].splitlines()[-1].split(": ")[-1]
        for name in ("copy-a.txt", "copy-b.txt"):
            calculated = run_tool(
                order, "hmac", value=order["files"][name]["text"], key="lesson-key-7"
            )
            self.assertEqual(calculated == proof, name == "copy-a.txt")
        ledger = labs["paired-ledger-recovery"]
        sealed = ledger["files"]["intake.txt"]["text"].splitlines()[-1].split(": ")[-1]
        self.assertEqual(run_tool(ledger, "sha256-file", filename="image-2.bin"), sealed)
        self.assertNotEqual(run_tool(ledger, "sha256-file", filename="image-1.bin"), sealed)
        forensics_bytes = ledger["files"]["image-2.bin"]["hex"][16:]
        self.assertEqual(run_tool(ledger, "hex", value=forensics_bytes), "batch=T-81")
        jwt = labs["claims-and-service-boundary"]
        output = run_tool(jwt, "jwt", value=jwt["files"]["ticket.txt"]["text"])
        self.assertIn("Signature not verified.", output)
        self.assertIn('"aud": "asset-console"', output)
        with self.assertRaises(ValueError):
            run_tool(jwt, "jwt", value="not.a.token")
        with self.assertRaises(ValueError):
            run_tool(jwt, "open", filename="/etc/passwd")
        with self.assertRaises(ValueError):
            run_tool(jwt, "fetch", value="https://example.test")
