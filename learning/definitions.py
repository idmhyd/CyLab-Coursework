"""Declarative training fixtures. Answers are private seed inputs, never template data.

Add definitions here; the shared views/forms/validators need no per-exercise routes.
"""

from .advanced_definitions import ADVANCED_EXERCISES

EXERCISES = [
    {
        "path": "web-security",
        "slug": "cookie-inspection",
        "title": "Cookie Inspection",
        "description": "Inspect this simulated HTTPS response. The session cookie lacks the flag "
        "that restricts transmission to HTTPS. Submit the missing flag name.",
        "exercise_text": "HTTP/1.1 200 OK\n"
        "Content-Type: text/html\n"
        "Set-Cookie: sessionid=fictional-session; HttpOnly; SameSite=Lax\n"
        "Cache-Control: no-store",
        "hint": "HttpOnly restricts script access. Which separate flag protects the cookie during "
        "transport?",
        "answer": "secure",
        "difficulty": "easy",
        "exercise_format": "http",
        "expected_format": "Missing cookie flag, one word.",
    },
    {
        "path": "cryptography",
        "slug": "encoded-dispatch",
        "title": "Encoded Dispatch",
        "description": "A fictional training message was encoded with Base64. Decode the supplied "
        "value and submit the resulting two-word message. Encoding is reversible and "
        "is not encryption.",
        "exercise_text": "Encoding: Base64\nPayload: c3RheSBjdXJpb3Vz",
        "hint": "Base64 groups binary data into printable characters. You may use an offline "
        "decoder on this supplied training string.",
        "answer": "stay curious",
        "difficulty": "easy",
        "exercise_format": "decoding",
        "expected_format": "Decoded two-word message.",
    },
    {
        "path": "network-fundamentals",
        "slug": "dns-trail",
        "title": "DNS Trail",
        "description": "Read this artificial network log. Which destination IP receives the DNS "
        "query? Submit the IP address, not the source address or port.",
        "exercise_text": "TIME      SOURCE        DESTINATION    PROTOCOL  DETAILS\n"
        "09:00:01  192.0.2.20    192.0.2.53     UDP       dst_port=53 "
        "query=training.example\n"
        "09:00:02  192.0.2.53    192.0.2.20     UDP       src_port=53 response\n"
        "09:00:03  192.0.2.20    198.51.100.8   TCP       dst_port=443",
        "hint": "DNS commonly uses port 53. Read the destination column on the query row.",
        "answer": "192.0.2.53",
        "difficulty": "easy",
        "exercise_format": "log",
        "expected_format": "Destination IPv4 address.",
    },
    {
        "path": "digital-forensics",
        "slug": "after-hours-access",
        "title": "After-hours Access",
        "description": "The authorised maintenance window is 09:00–17:00 UTC. "
        "Review this fictional "
        "audit log and find the account that successfully accessed the backup "
        "archive outside that window. Submit its account name.",
        "exercise_text": "2026-01-14T09:15:00Z user=casey action=login outcome=success\n"
        "2026-01-14T14:20:00Z user=river action=read file=backup.zip "
        "outcome=success\n"
        "2026-01-14T23:41:00Z user=night_fox action=read file=backup.zip "
        "outcome=success\n"
        "2026-01-14T23:42:00Z user=alex action=login outcome=failed",
        "hint": "Look for a successful archive read after 17:00, rather than a failed login.",
        "answer": "night_fox",
        "difficulty": "easy",
        "exercise_format": "log",
        "expected_format": "Account name exactly as shown.",
    },
    {
        "path": "osint-basics",
        "slug": "public-profile-clue",
        "title": "Public Profile Clue",
        "description": "Use only this fictional public profile. Which organisation hosts Morgan's "
        "Saturday workshop? Submit the organisation name. No real-person searches "
        "are needed.",
        "exercise_text": "FICTIONAL PUBLIC PROFILE\n"
        "Name: Morgan Vale\n"
        "Bio: Hobby electronics learner.\n"
        "Post: Saturday's repair workshop at Cedar Makers is fully booked. Thanks "
        "to everyone helping!\n"
        "Post: My favourite project this month is a solar-powered lamp.",
        "hint": "The workshop post names its host directly. The person's name is not the requested "
        "answer.",
        "answer": "cedar makers",
        "difficulty": "easy",
        "exercise_format": "text",
        "expected_format": "Organisation name, two words.",
    },
]

ADDITIONAL_EXERCISES = [
    {
        "path": "web-security",
        "slug": "cache-leak",
        "title": "Cache Leak",
        "difficulty": "easy",
        "exercise_format": "http",
        "description": "Review the simulated response from a private account page. Which "
        "Cache-Control directive would prevent storing this sensitive response? "
        "Submit the directive name, without a header name.",
        "exercise_text": "HTTP/1.1 200 OK\n"
        "Content-Type: text/html\n"
        "Cache-Control: public, max-age=3600\n"
        "\n"
        "<body>Account recovery codes: [redacted training data]</body>\n"
        "\n"
        "Policy: this page must never be stored in any cache.",
        "answer": "no-store",
        "hint": "The required policy prohibits storage entirely, rather than merely requiring "
        "revalidation.",
        "expected_format": "A single Cache-Control directive.",
    },
    {
        "path": "web-security",
        "slug": "script-source-policy",
        "title": "Script Source Policy",
        "difficulty": "medium",
        "exercise_format": "multiple_choice",
        "description": "Compare the response policy with the deployment notes. Which proposed "
        "script-src directive allows only scripts served by the same origin and "
        "blocks inline script execution? Choose the replacement.",
        "exercise_text": "HTTP/1.1 200 OK\n"
        "Content-Security-Policy: script-src * 'unsafe-inline'\n"
        "\n"
        "Deployment: JavaScript is served from /static/ on this origin.\n"
        "There are no required inline scripts or third-party script hosts.",
        "answer": "same-origin",
        "hint": "A wildcard allows arbitrary hosts; unsafe-inline permits code embedded in the "
        "page.",
        "expected_format": "Select one policy from the evidence-based choices.",
        "choices": [
            {"value": "wildcard", "label": "script-src *"},
            {"value": "same-origin", "label": "script-src 'self'"},
            {"value": "inline", "label": "script-src 'self' 'unsafe-inline'"},
        ],
    },
    {
        "path": "web-security",
        "slug": "request-trace",
        "title": "Request Trace Investigation",
        "difficulty": "hard",
        "exercise_format": "investigation",
        "description": "Correlate the request IDs with the authorisation audit. Identify the "
        "request that improperly accessed another account, then name the missing "
        "ownership check. All records are synthetic.",
        "exercise_text": "ACCESS LOG\n"
        "req=r17 actor=ava GET /accounts/ava/export status=200\n"
        "req=r18 actor=ava GET /accounts/milo/export status=200\n"
        "req=r19 actor=milo GET /accounts/milo/export status=200\n"
        "\n"
        "AUDIT\n"
        "r17 session=valid owner_check=pass\n"
        "r18 session=valid owner_check=skipped\n"
        "r19 session=valid owner_check=pass\n"
        "\n"
        "Invariant: account owner must equal the authenticated actor.",
        "answer": {"step_1": "r18", "step_2": "owner_check"},
        "hint": "A valid session proves identity; it does not establish ownership of the requested "
        "account.",
        "expected_format": "Complete both findings. XP is awarded only when both are correct.",
        "steps": [
            {
                "key": "step_1",
                "label": "1. Request ID with cross-account access",
                "format": "Request ID, for example r17.",
            },
            {
                "key": "step_2",
                "label": "2. Skipped audit check",
                "format": "Audit field name, including the underscore.",
            },
        ],
    },
    {
        "path": "cryptography",
        "slug": "caesar-dispatch",
        "title": "Caesar Dispatch",
        "difficulty": "easy",
        "exercise_format": "decoding",
        "description": "Decode the training message. The sender shifted each "
        "plaintext letter three "
        "positions forward in the alphabet. Reverse that shift; preserve the space.",
        "exercise_text": "Cipher: Caesar, forward shift = 3\n"
        "Ciphertext: vhfxuh ode\n"
        "Alphabet: abcdefghijklmnopqrstuvwxyz",
        "answer": "secure lab",
        "hint": "Move each ciphertext letter three places backwards, wrapping around the alphabet.",
        "expected_format": "Decoded two-word phrase.",
    },
    {
        "path": "cryptography",
        "slug": "hex-dispatch",
        "title": "Hex Dispatch",
        "difficulty": "medium",
        "exercise_format": "decoding",
        "description": "Convert the supplied hexadecimal byte pairs into ASCII text. Submit the "
        "resulting phrase, including its space.",
        "exercise_text": "Hex bytes: 74 72 75 73 74 20 62 75 74 20 76 65 72 69 66 79\n"
        "Encoding: ASCII\n"
        "Note: 20 is the hexadecimal byte for a space.",
        "answer": "trust but verify",
        "hint": "Each pair is one byte. Convert the hexadecimal value to its ASCII character.",
        "expected_format": "Decoded three-word phrase.",
    },
    {
        "path": "cryptography",
        "slug": "layered-dispatch",
        "title": "Layered Dispatch",
        "difficulty": "hard",
        "exercise_format": "investigation",
        "description": "A fictional dispatch has two encoding layers. First "
        "decode Base64 to obtain "
        "a continuous hexadecimal string. Then decode that hex as ASCII. Supply both "
        "intermediate and final findings.",
        "exercise_text": "Outer encoding: Base64\n"
        "Payload: NjM2ZjY0NjUyMDcyNjU3NjY5NjU3Nw==\n"
        "Inner encoding: hexadecimal ASCII bytes",
        "answer": {"step_1": "636f646520726576696577", "step_2": "code review"},
        "hint": "The first decode should still look encoded. Group that result into two-character "
        "byte pairs.",
        "expected_format": "Continuous hexadecimal string, then the decoded phrase.",
        "steps": [
            {
                "key": "step_1",
                "label": "1. Base64-decoded hexadecimal string",
                "format": "Hexadecimal characters only; no spaces.",
            },
            {
                "key": "step_2",
                "label": "2. Final ASCII message",
                "format": "Two words separated by one space.",
            },
        ],
    },
    {
        "path": "network-fundamentals",
        "slug": "private-route",
        "title": "Private Route",
        "difficulty": "easy",
        "exercise_format": "text",
        "description": "An inventory policy marks addresses in 10.0.0.0/8 as internal. From the "
        "supplied inventory, identify the host address that belongs to that range. "
        "Submit the IP address.",
        "exercise_text": "Host       Address\n"
        "relay      192.0.2.40\n"
        "workshop   10.4.2.8\n"
        "archive    198.51.100.22\n"
        "\n"
        "Internal range: 10.0.0.0 through 10.255.255.255",
        "answer": "10.4.2.8",
        "hint": "Compare the first octet with the internal range.",
        "expected_format": "IPv4 address, without the host name.",
    },
    {
        "path": "network-fundamentals",
        "slug": "blocked-flows",
        "title": "Blocked Flows",
        "difficulty": "medium",
        "exercise_format": "log",
        "description": "Inspect the synthetic firewall log. Which destination IP is blocked "
        "repeatedly on port 22? A single blocked connection is not enough evidence.",
        "exercise_text": "10:00 src=192.0.2.10 dst=198.51.100.5 port=443 action=allow\n"
        "10:01 src=192.0.2.10 dst=198.51.100.9 port=22 action=deny\n"
        "10:02 src=192.0.2.11 dst=198.51.100.9 port=22 action=deny\n"
        "10:03 src=192.0.2.12 dst=198.51.100.8 port=22 action=deny\n"
        "10:04 src=192.0.2.10 dst=198.51.100.9 port=22 action=deny",
        "answer": "198.51.100.9",
        "hint": "Group denied port-22 rows by destination; do not group by source.",
        "expected_format": "Destination IPv4 address.",
    },
    {
        "path": "network-fundamentals",
        "slug": "egress-case",
        "title": "Egress Case",
        "difficulty": "hard",
        "exercise_format": "investigation",
        "description": "Correlate the alert and connection timeline. Identify the source host that "
        "received the sensitive file immediately before connecting outside the "
        "training network. Then report its outbound destination port.",
        "exercise_text": "ALERT\n"
        "12:05 file=case-notes.txt copied_to=192.0.2.31\n"
        "\n"
        "CONNECTIONS\n"
        "12:04 src=192.0.2.32 dst=198.51.100.7 dst_port=443\n"
        "12:06 src=192.0.2.31 dst=198.51.100.44 dst_port=8443\n"
        "12:07 src=192.0.2.30 dst=198.51.100.44 dst_port=443\n"
        "\n"
        "All addresses and files are educational fixtures.",
        "answer": {"step_1": "192.0.2.31", "step_2": "8443"},
        "hint": "Match the copied_to address to a later connection source before reading the "
        "destination port.",
        "expected_format": "Source IPv4 address and numeric destination port.",
        "steps": [
            {
                "key": "step_1",
                "label": "1. Source host receiving the file",
                "format": "IPv4 address.",
            },
            {
                "key": "step_2",
                "label": "2. Outbound destination port",
                "format": "Decimal port number only.",
            },
        ],
    },
    {
        "path": "digital-forensics",
        "slug": "file-signature",
        "title": "File Signature",
        "difficulty": "easy",
        "exercise_format": "text",
        "description": "A recovered file is named holiday.txt, but its header may tell a different "
        "story. Use the supplied signature reference to identify its actual file "
        "format.",
        "exercise_text": "Recovered header: 89 50 4E 47 0D 0A 1A 0A\n"
        "\n"
        "REFERENCE\n"
        "PNG: 89 50 4E 47 0D 0A 1A 0A\n"
        "JPEG: FF D8 FF\n"
        "PDF: 25 50 44 46\n"
        "\n"
        "Do not trust the filename extension.",
        "answer": "png",
        "hint": "Compare the bytes, not the extension.",
        "expected_format": "File format abbreviation, without a dot.",
    },
    {
        "path": "digital-forensics",
        "slug": "checksum-drift",
        "title": "Checksum Drift",
        "difficulty": "medium",
        "exercise_format": "log",
        "description": "Compare the trusted manifest with the observed checksums. Which filename "
        "changed? The digests are shortened educational fingerprints; no real "
        "filesystem access is required.",
        "exercise_text": "TRUSTED MANIFEST\n"
        "notes.txt a17c\n"
        "policy.txt b290\n"
        "roster.csv c881\n"
        "\n"
        "OBSERVED\n"
        "notes.txt a17c\n"
        "policy.txt f042\n"
        "roster.csv c881",
        "answer": "policy.txt",
        "hint": "Compare each file with its own manifest entry.",
        "expected_format": "Filename, including the extension.",
    },
    {
        "path": "digital-forensics",
        "slug": "archive-case",
        "title": "Archive Case",
        "difficulty": "hard",
        "exercise_format": "investigation",
        "description": "Follow the session IDs across these fictional audit streams. Identify the "
        "account and archive filename associated with the successful export outside "
        "the 09:00–17:00 maintenance window.",
        "exercise_text": "AUTHENTICATION\n"
        "16:20 session=s8 user=casey outcome=success\n"
        "22:14 session=s9 user=river outcome=success\n"
        "22:15 session=s10 user=alex outcome=failed\n"
        "\n"
        "EXPORT AUDIT\n"
        "16:25 session=s8 file=notes.zip outcome=success\n"
        "22:16 session=s9 file=project-backup.zip outcome=success\n"
        "22:17 session=s10 file=roster.zip outcome=denied",
        "answer": {"step_1": "river", "step_2": "project-backup.zip"},
        "hint": "A successful export matters more than a failed authentication. Correlate the "
        "shared session ID.",
        "expected_format": "Account name and full archive filename.",
        "steps": [
            {
                "key": "step_1",
                "label": "1. Account responsible for the export",
                "format": "Account name.",
            },
            {
                "key": "step_2",
                "label": "2. Exported archive",
                "format": "Full filename with extension.",
            },
        ],
    },
    {
        "path": "osint-basics",
        "slug": "event-timeline",
        "title": "Event Timeline",
        "difficulty": "easy",
        "exercise_format": "log",
        "description": "Use only these fictional public event posts. The organisers moved the "
        "workshop after the initial announcement. Where will it take place according "
        "to the latest organiser update?",
        "exercise_text": "FICTIONAL PUBLIC POSTS\n"
        "1 April, organiser @cedar: Workshop at North Room on Saturday.\n"
        "2 April, attendee @morgan: Looking forward to North Room!\n"
        "3 April, organiser @cedar: Venue update: Saturday workshop moves to West "
        "Hall.\n"
        "4 April, attendee @river: I saved the original poster yesterday.",
        "answer": "west hall",
        "hint": "Use the most recent organiser announcement rather than an attendee repeating old "
        "information.",
        "expected_format": "Venue name, two words.",
    },
    {
        "path": "osint-basics",
        "slug": "source-corroboration",
        "title": "Source Corroboration",
        "difficulty": "medium",
        "exercise_format": "multiple_choice",
        "description": "A fictional community event has conflicting "
        "announcements. Choose the venue "
        "supported by the latest official schedule and the host organisation notice. "
        "Use only the supplied evidence.",
        "exercise_text": "FICTIONAL EVIDENCE\n"
        "Old poster (1 May): Birch Room\n"
        "Official schedule (5 May): Elm Studio\n"
        "Host notice (6 May): Event moved to Elm Studio\n"
        "Unverified repost (7 May): Pine Hall",
        "answer": "elm",
        "hint": "Recency alone is insufficient. Look for independent agreement between identified "
        "official sources.",
        "expected_format": "Select the corroborated venue.",
        "choices": [
            {"value": "birch", "label": "Birch Room"},
            {"value": "elm", "label": "Elm Studio"},
            {"value": "pine", "label": "Pine Hall"},
        ],
    },
    {
        "path": "osint-basics",
        "slug": "profile-crosscheck",
        "title": "Profile Cross-check",
        "difficulty": "hard",
        "exercise_format": "investigation",
        "description": "Correlate these fictional public records to identify the workshop "
        "coordinator handle and their organisation. Names alone are ambiguous; use "
        "the event reference shared across records.",
        "exercise_text": "FICTIONAL PUBLIC DIRECTORY\n"
        "Morgan Vale | @morgan_c | Cedar Makers | event=CM-42\n"
        "Morgan Vale | @morgan_h | Harbor Club | event=HC-11\n"
        "River Lane | @river_c | Cedar Makers | event=CM-18\n"
        "\n"
        "OFFICIAL FICTIONAL PROGRAMME\n"
        "Repair workshop | event=CM-42 | coordinator=Morgan Vale\n"
        "\n"
        "No real-person searches are necessary.",
        "answer": {"step_1": "@morgan_c", "step_2": "cedar makers"},
        "hint": "Use the programme event reference to select the directory row; do not infer "
        "identity from the name alone.",
        "expected_format": "Public handle including @, and organisation name.",
        "steps": [
            {
                "key": "step_1",
                "label": "1. Coordinator public handle",
                "format": "Include the leading @ symbol.",
            },
            {
                "key": "step_2",
                "label": "2. Coordinator organisation",
                "format": "Organisation name, two words.",
            },
        ],
    },
]

PHASE_FOUR_LIBRARY = EXERCISES + ADDITIONAL_EXERCISES
CHALLENGE_LIBRARY = PHASE_FOUR_LIBRARY + ADVANCED_EXERCISES
