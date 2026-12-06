"""Web configuration and incident-response labs in fictional applications."""

import base64
import json

from learning.workspace_definitions import field, finding, lab, probe, stage

PATH = "web-security"
PARTNER = "https://partner.example"
PORTAL = "https://portal.example"


def web(slug, title, difficulty, description, objective, stages, feedback, **extras):
    return lab(PATH, slug, title, difficulty, description, objective, stages, feedback, **extras)


def claims(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")


TOKEN = (
    claims({"typ": "JWT", "alg": "HS256"})
    + "."
    + claims(
        {
            "iss": "https://auth.example",
            "aud": "asset-console",
            "sub": "svc-print",
            "exp": 1893456000,
        }
    )
    + ".training-placeholder"
)


WEB = [
    web(
        "session-cookie-policy",
        "Session Cookie Policy",
        "easy",
        "A reading-room portal needs to protect its session cookie after a security review.",
        "Configure the cookie so scripts cannot read it, plain HTTP cannot carry it, and even "
        "cross-site top-level navigation cannot send it. Preserve same-site HTTPS access.",
        [
            stage(
                "Harden the cookie",
                [
                    field(
                        "flags", "Cookie flags", "Secure", "Comma-separated Secure and HttpOnly."
                    ),
                    field("same_site", "SameSite policy", "Lax", "Strict, Lax, or None."),
                ],
                [
                    probe("Read from page script", "cookie", False, mode="script"),
                    probe("Send over same-site HTTPS", "cookie", True, mode="send"),
                    probe("Send over plain HTTP", "cookie", False, mode="send", http=True),
                    probe(
                        "Send on cross-site navigation",
                        "cookie",
                        False,
                        mode="send",
                        cross_site=True,
                        navigation=True,
                        visible=False,
                    ),
                ],
                "Script access, transport and cross-site sending are separate controls.",
                "Inspect why Lax can still send a cookie on some top-level navigations.",
            )
        ],
        "HttpOnly blocks script reads, Secure requires HTTPS, and Strict "
        "blocks cross-site sending.",
    ),
    web(
        "private-report-cache",
        "Private Report Cache",
        "easy",
        "A report dashboard was configured to keep copies of personalised pages.",
        "Let a user's browser reuse its report for 60 seconds. Prevent a shared cache from "
        "reusing the response at any age.",
        [
            stage(
                "Set response caching",
                [
                    field(
                        "cache_control",
                        "Cache-Control directives",
                        "public, max-age=300",
                        "Comma-separated directives.",
                    ),
                ],
                [
                    probe("Personal browser, age 59 seconds", "cache", True, shared=False, age=59),
                    probe("Shared cache, age 1 second", "cache", False, shared=True, age=1),
                    probe(
                        "Personal browser, age 60 seconds",
                        "cache",
                        False,
                        shared=False,
                        age=60,
                        visible=False,
                    ),
                ],
                "A private cache belongs to one browser.",
                "A positive max-age controls freshness.",
            )
        ],
        "Private and no-store address different requirements. Private permits browser reuse.",
    ),
    web(
        "partner-cors-desk",
        "Partner CORS Desk",
        "medium",
        "A partner portal needs credentialed access to a report API from one browser origin.",
        "Allow credentialed GET and PATCH from https://partner.example, including the "
        "X-Report-ID request header. Deny exports from other origins and deny DELETE.",
        [
            stage(
                "Configure origin and preflight policy",
                [
                    field("origins", "Allowed origins", "*", "Comma-separated complete origins."),
                    field("methods", "Allowed methods", "GET, DELETE"),
                    field("headers", "Allowed headers", "", "Comma-separated header names."),
                    field("credentials", "Allow credentials", "no", "yes or no"),
                ],
                [
                    probe(
                        "Partner sends authenticated GET",
                        "cors",
                        True,
                        origin=PARTNER,
                        method="get",
                        credentials=True,
                    ),
                    probe(
                        "Partner sends authenticated PATCH with X-Report-ID",
                        "cors",
                        True,
                        origin=PARTNER,
                        method="patch",
                        headers=["x-report-id"],
                        credentials=True,
                    ),
                    probe(
                        "External origin reads reports",
                        "cors",
                        False,
                        origin="https://other.example",
                        method="get",
                    ),
                    probe(
                        "Partner sends DELETE",
                        "cors",
                        False,
                        origin=PARTNER,
                        method="delete",
                        visible=False,
                    ),
                    probe(
                        "Only approved CORS operations",
                        "cors",
                        True,
                        visible=False,
                        only_origins=[PARTNER],
                        only_methods=["get", "patch"],
                    ),
                    probe(
                        "Wrong scheme",
                        "cors",
                        False,
                        origin="http://partner.example",
                        method="get",
                        visible=False,
                    ),
                ],
                "A credentialed request requires a specific origin, not a wildcard.",
                "Check the PATCH method and its extra request header separately.",
            )
        ],
        "This model checks browser permission to expose the response. Real servers still need "
        "authentication and authorisation.",
    ),
    web(
        "editor-approval-matrix",
        "Editor Approval Matrix",
        "medium",
        "A fictional magazine separates drafting, review and publication.",
        "Writers may read and edit drafts. Reviewers may read and approve them. "
        "Publishers may read and publish, with no draft editing or approval powers.",
        [
            stage(
                "Apply least privilege",
                [
                    field("writer", "Writer permissions", "read, edit, publish"),
                    field("reviewer", "Reviewer permissions", "read"),
                    field("publisher", "Publisher permissions", "read, edit"),
                ],
                [
                    probe(
                        f"{role.title()} · {action}",
                        "permissions",
                        action in {"read", extra},
                        role=role,
                        action=action,
                        visible=action in {"edit", "publish"},
                    )
                    for role, extra in (
                        ("writer", "edit"),
                        ("reviewer", "approve"),
                        ("publisher", "publish"),
                    )
                    for action in ("read", "edit", "approve", "publish")
                ],
                "Check permissions per role, including denied actions.",
                "Every role needs read; grant only its extra responsibility.",
            )
        ],
        "Separation of duties prevents one role from silently taking over another's decision.",
    ),
    web(
        "shift-session-window",
        "Shift Session Window",
        "medium",
        "An operations desk has long shifts but shares computers between operators.",
        "End an idle session at 15 minutes. End every session at 480 minutes even when active. "
        "Do not interrupt normal active work before either boundary.",
        [
            stage(
                "Configure expiry",
                [
                    field("idle", "Idle limit (minutes)", "60"),
                    field("absolute", "Absolute limit (minutes)", "60"),
                ],
                [
                    probe("14 idle minutes at age 30", "session", True, idle=14, age=30),
                    probe("15 idle minutes at age 30", "session", False, idle=15, age=30),
                    probe("Active at age 479 minutes", "session", True, idle=0, age=479),
                    probe(
                        "Active at age 480 minutes",
                        "session",
                        False,
                        idle=0,
                        age=480,
                        visible=False,
                    ),
                ],
                "Idle time and time since sign-in are measured independently.",
                "At the stated boundary the session should have expired.",
            )
        ],
        "Rolling inactivity checks and absolute expiry address unattended and long-lived sessions.",
    ),
    web(
        "image-intake-gate",
        "Image Intake Gate",
        "medium",
        "A community exhibition receives image submissions through a fictional form.",
        "Accept PNG and JPEG files up to 256 KiB. Check the detected file signature against "
        "the claimed type and decline other extensions. The simulator supplies signature matches.",
        [
            stage(
                "Configure upload intake",
                [
                    field("extensions", "Allowed extensions", "png, jpeg, html"),
                    field("max_kib", "Maximum size (KiB)", "512"),
                    field("verify", "Verify file signature", "no", "yes or no"),
                ],
                [
                    probe(
                        "PNG at the size limit",
                        "upload",
                        True,
                        name="cover.png",
                        size=256,
                        signature_ok=True,
                    ),
                    probe(
                        "JPEG at 257 KiB",
                        "upload",
                        False,
                        name="cover.jpeg",
                        size=257,
                        signature_ok=True,
                    ),
                    probe(
                        "PNG name with a different signature",
                        "upload",
                        False,
                        name="note.png",
                        size=20,
                        signature_ok=False,
                    ),
                    probe(
                        "Valid JPEG", "upload", True, name="photo.jpeg", size=42, signature_ok=True
                    ),
                    probe(
                        "Only image extensions",
                        "upload",
                        True,
                        visible=False,
                        only_extensions=["png", "jpeg"],
                    ),
                    probe(
                        "HTML attachment",
                        "upload",
                        False,
                        name="entry.html",
                        size=15,
                        signature_ok=True,
                        visible=False,
                    ),
                ],
                "A file name is a claim, not evidence of its contents.",
                "Keep maximum size and signature verification independent.",
            )
        ],
        "An intake policy checks extension, size and detected type independently. Real systems "
        "also need safe storage and processing.",
    ),
    web(
        "embedded-hours-widget",
        "Embedded Hours Widget",
        "medium",
        "A museum widget may appear in the museum dashboard and one partner publication.",
        "Configure frame ancestors so the same-origin dashboard and https://partner.example "
        "can embed the widget. Prevent all other origins from embedding it.",
        [
            stage(
                "Set framing policy",
                [
                    field(
                        "ancestors",
                        "frame-ancestors source list",
                        "*",
                        "Use space-separated origins or the CSP keywords 'self' and 'none'.",
                    ),
                ],
                [
                    probe(
                        "Dashboard embeds widget", "frames", True, origin=PORTAL, same_origin=True
                    ),
                    probe(
                        "Partner embeds widget", "frames", True, origin=PARTNER, same_origin=False
                    ),
                    probe(
                        "Unrelated origin embeds widget",
                        "frames",
                        False,
                        origin="https://other.example",
                        same_origin=False,
                    ),
                    probe(
                        "Only approved embedding sources",
                        "frames",
                        True,
                        visible=False,
                        only_sources=["'self'", PARTNER, PORTAL],
                    ),
                    probe(
                        "Partner over plain HTTP",
                        "frames",
                        False,
                        origin="http://partner.example",
                        same_origin=False,
                        visible=False,
                    ),
                ],
                "This directive controls who embeds a page.",
                "A same-origin keyword and a single exact HTTPS origin can coexist.",
            )
        ],
        "The model applies frame-ancestors only. Resource loading is controlled separately.",
    ),
    web(
        "method-preserving-upgrade",
        "Method-Preserving Upgrade",
        "easy",
        "An internal form gateway redirects insecure requests to HTTPS.",
        "Configure the training gateway to upgrade to HTTPS while retaining the original "
        "HTTP method, including POST. The preview shows the method at the HTTPS endpoint, "
        "or 'http' if the request was not upgraded.",
        [
            stage(
                "Set redirect behaviour",
                [
                    field(
                        "redirect",
                        "HTTP redirect status",
                        "302",
                        "Enter 301, 302, 303, 307, 308, or 0 for no upgrade.",
                    ),
                ],
                [
                    probe("Visit on GET", "redirect", "GET", method="GET"),
                    probe("Submit enquiry on POST", "redirect", "POST", method="POST"),
                    probe("Update on PATCH", "redirect", "PATCH", method="PATCH", visible=False),
                ],
                "The original method must arrive unchanged.",
                "307 and 308 preserve the method in the simulated browser.",
            )
        ],
        "307 and 308 preserve methods. A redirect also cannot protect data already sent over HTTP.",
    ),
    web(
        "reading-room-referrer",
        "Reading Room Referrer",
        "easy",
        "Links from a reading-room site should support aggregate analytics "
        "without sharing page paths.",
        "Send the full referrer to same-origin HTTPS pages, only the origin to other HTTPS "
        "sites, and no referrer on a downgrade to HTTP.",
        [
            stage(
                "Choose referrer behaviour",
                [
                    field(
                        "policy",
                        "Referrer-Policy value",
                        "unsafe-url",
                        "Enter a standard policy name.",
                    ),
                ],
                [
                    probe(
                        "Same-origin navigation", "referer", "Full URL", same=True, downgrade=False
                    ),
                    probe(
                        "Another HTTPS origin",
                        "referer",
                        "Origin only",
                        same=False,
                        downgrade=False,
                    ),
                    probe(
                        "HTTPS to HTTP",
                        "referer",
                        "None",
                        same=False,
                        downgrade=True,
                        visible=False,
                    ),
                ],
                "Distinguish a same-origin request from a downgrade.",
                "Look for a policy that suppresses downgrade referrers but still "
                "sends the origin over HTTPS.",
            )
        ],
        "Sending an origin instead of a complete URL limits leakage of paths and query parameters.",
        files={
            "policy-notes.txt": "no-referrer: send nothing.\n"
            "same-origin: full URL only on same-origin requests.\n"
            "unsafe-url: full URL to all destinations.\n"
            "strict-origin-when-cross-origin: full URL on same-origin requests, "
            "origin only on other HTTPS destinations, nothing on downgrade."
        },
        tools=("open",),
    ),
    web(
        "return-target-allowlist",
        "Return Target Allowlist",
        "medium",
        "A fictional membership service has a return link for sign-in and partner handoffs.",
        "Allow local paths and HTTPS links to partner.example. Reject other external "
        "destinations. An external hostname list uses exact matches.",
        [
            stage(
                "Configure return destinations",
                [
                    field(
                        "hostnames",
                        "Allowed external hostnames",
                        "partner.example, other.example",
                        "Comma-separated hostname values without a scheme.",
                    ),
                ],
                [
                    probe("Local settings page", "destination", True, target="/settings"),
                    probe(
                        "Approved partner",
                        "destination",
                        True,
                        target="https://partner.example/return",
                    ),
                    probe(
                        "Another HTTPS domain",
                        "destination",
                        False,
                        target="https://other.example/",
                    ),
                    probe(
                        "Plain HTTP to partner",
                        "destination",
                        False,
                        target="http://partner.example/",
                        visible=False,
                    ),
                    probe(
                        "Only approved return hosts",
                        "destination",
                        True,
                        visible=False,
                        only_hosts=["partner.example"],
                    ),
                    probe(
                        "Host suffix lookalike",
                        "destination",
                        False,
                        target="https://partner.example.other.example/",
                        visible=False,
                    ),
                ],
                "Use the parsed hostname rather than a substring of a destination.",
                "Allow exactly the partner hostname; local paths do not need a hostname entry.",
            )
        ],
        "An exact origin or hostname allowlist avoids unintended third-party destinations.",
    ),
    web(
        "shared-kiosk-draft",
        "Shared Kiosk Draft",
        "medium",
        "A shared check-in kiosk stores draft forms in its browser.",
        "Keep unsent data for active use under 10 minutes, expire it at 10 minutes, and "
        "clear it immediately on logout.",
        [
            stage(
                "Set draft retention",
                [
                    field("minutes", "Draft lifetime (minutes)", "120"),
                    field("clear", "Clear on logout", "no", "yes or no"),
                ],
                [
                    probe(
                        "Active draft after nine minutes", "retention", True, age=9, logout=False
                    ),
                    probe(
                        "Active draft after ten minutes", "retention", False, age=10, logout=False
                    ),
                    probe(
                        "Fresh draft after logout",
                        "retention",
                        False,
                        age=1,
                        logout=True,
                        visible=False,
                    ),
                ],
                "Automatic expiry is separate from the logout event.",
                "Keep a short active lifetime and remove the draft on logout regardless of age.",
            )
        ],
        "Time limits help during abandoned sessions, while logout cleanup protects shared devices.",
    ),
    web(
        "claims-and-service-boundary",
        "Claims and Service Boundary",
        "medium",
        "A fictional print worker is sending a training token to the wrong service.",
        "Open ticket.txt. Decode its token with the JWT reader. Compare the audience and "
        "issuer with the service register. Record the embedded audience and the service that "
        "should receive it. Decoding cannot authenticate a token.",
        [
            stage(
                "Trace audience and destination",
                [
                    field("audience", "Embedded audience"),
                    field("service", "Matching service ID"),
                ],
                [finding("audience", "asset-console"), finding("service", "asset-index")],
                "The audience is in the claims object.",
                "Match both issuer and audience in services.csv.",
            )
        ],
        "An audience claims who should consume a token. Real applications verify signatures, "
        "issuer, audience and expiration before trusting claims.",
        files={
            "ticket.txt": TOKEN,
            "services.csv": "service,issuer,audience\nprint-queue,https://auth.example,print\n"
            "asset-index,https://auth.example,asset-console\narchive,https://other.example,asset-console",
        },
        tools=("open", "jwt"),
    ),
    web(
        "paired-login-audit",
        "Paired Login Audit",
        "hard",
        "A fictional learning portal received a report of an unexpected account change.",
        "Correlate the step-up event to a session ID and then trace that session to the "
        "sensitive operation it authorised. Record the UTC timestamp of the operation.",
        [
            stage(
                "Correlate authentication",
                [field("session", "Session ID")],
                [finding("session", "s-74")],
                "Start with the unrecognised step-up ID in ticket.txt.",
                "Use auth.log to map the step-up identifier to a session.",
            ),
            stage(
                "Reconstruct the operation",
                [field("operation", "Operation"), field("time", "UTC time")],
                [finding("operation", "recovery-email-change"), finding("time", "09:17:42")],
                "Search actions.log for the linked session.",
                "Use the successful account change.",
            ),
        ],
        "Session identifiers correlate events across devices without "
        "treating a shared IP as proof of identity.",
        files={
            "ticket.txt": "Account owner disputes step-up U-93.",
            "auth.log": "09:10:01 U-90 s-71 accepted\n09:16:14 U-93 s-74 accepted",
            "actions.log": "09:16:35 s-74 recovery-email-change rejected\n09:17:42 s-74 "
            "recovery-email-change accepted\n09:20:41 s-71 password-change accepted",
        },
        tools=("open", "search"),
    ),
    web(
        "policy-regression-review",
        "Policy Regression Review",
        "hard",
        "A staging release regressed credentialed report access and shared caching protections.",
        "Restore credentialed GET from https://partner.example only. Independently let personal "
        "browsers reuse the response for exactly 30 seconds, while preventing shared cache reuse.",
        [
            stage(
                "Restore credentialed requests",
                [
                    field("origins", "Allowed origins", "*"),
                    field("methods", "Allowed methods", "GET"),
                    field("headers", "Allowed headers", ""),
                    field("credentials", "Allow credentials", "no"),
                ],
                [
                    probe(
                        "Partner requests cached report",
                        "cors",
                        True,
                        origin=PARTNER,
                        method="get",
                        credentials=True,
                    ),
                    probe(
                        "Unrelated browser origin",
                        "cors",
                        False,
                        origin="https://other.example",
                        method="get",
                        visible=False,
                    ),
                ],
                "Check the credentialed request before investigating cache behavior.",
                "List the exact approved origin and enable credentialed access.",
            ),
            stage(
                "Restore private caching",
                [field("cache_control", "Cache-Control", "public")],
                [
                    probe("Browser after 29 seconds", "cache", True, shared=False, age=29),
                    probe("Shared cache after one second", "cache", False, shared=True, age=1),
                    probe(
                        "Browser at 30 seconds", "cache", False, shared=False, age=30, visible=False
                    ),
                ],
                "Origin permissions do not determine which cache can store a report.",
                "Use private freshness with the required lifetime.",
            ),
        ],
        "CORS and cache policy operate independently. Validate both for "
        "personalised cross-origin data.",
    ),
    web(
        "gateway-trace-reconstruction",
        "Gateway Trace Reconstruction",
        "hard",
        "A fictional billing team needs to determine which change reached its ledger.",
        "Correlate the gateway request with the upstream operation and ledger record. "
        "Record the upstream operation ID and final ledger revision. Do not count retries twice.",
        [
            stage(
                "Follow the accepted request",
                [field("operation", "Applied operation ID")],
                [finding("operation", "op-49")],
                "Locate trace R-104 at the edge.",
                "Distinguish the timeout from the operation accepted by the service.",
            ),
            stage(
                "Verify the durable revision",
                [field("revision", "Ledger revision")],
                [finding("revision", "rev-118")],
                "Search the ledger for the applied operation ID.",
                "A deduplication notice is not a second application.",
            ),
        ],
        "Correlating edge, application and ledger evidence separates "
        "attempted requests from durable effects.",
        files={
            "incident.txt": "Determine the final state for customer trace R-104.",
            "edge.log": "R-103 req-17 200\nR-104 req-18 504\nR-104 req-19 202",
            "service.log": "req-18 op-48 discarded\nreq-19 op-49 accepted",
            "ledger.log": "op-17 rev-117 applied\nop-49 rev-118 applied\nop-49 duplicate ignored",
        },
        tools=("open", "search"),
    ),
]
