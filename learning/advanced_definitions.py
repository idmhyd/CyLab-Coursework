"""Twenty additional, fictional, deterministic training cases for phase five."""


def lab(
    path,
    slug,
    title,
    difficulty,
    exercise_format,
    description,
    evidence,
    answer,
    hint,
    expected_format,
    **extra,
):
    return dict(
        path=path,
        slug=slug,
        title=title,
        difficulty=difficulty,
        exercise_format=exercise_format,
        description=description,
        exercise_text=evidence,
        answer=answer,
        hint=hint,
        expected_format=expected_format,
        **extra,
    )


def stages(*findings):
    return [
        dict(key=f"step_{index}", label=f"{index}. {label}", format=guide)
        for index, (label, guide) in enumerate(findings, 1)
    ]


ADVANCED_EXERCISES = [
    lab(
        "web-security",
        "csrf-gap",
        "CSRF Gap",
        "easy",
        "http",
        "Inspect this fictional state-changing request and middleware report. Which verification "
        "was skipped? Submit its report field name. A session cookie alone is insufficient.",
        "POST /account/email HTTP/1.1\nCookie: sessionid=training\n"
        "Content-Type: application/x-www-form-urlencoded\n\nemail=learner@training.example\n"
        "MIDDLEWARE: session_check=pass csrf_check=skipped\n"
        "Policy: state changes require a session and an anti-forgery token check.",
        "csrf_check",
        "Compare both middleware checks with the stated policy.",
        "Verification field name, including underscore.",
    ),
    lab(
        "web-security",
        "reflection-review",
        "Reflection Review",
        "medium",
        "http",
        "A fictional search page inserts a query into its response without escaping HTML. "
        "Classify the vulnerability using the two-word term. Analyse only the supplied text.",
        "REQUEST: GET /search?q=<img src=x onerror=alert(1)>\n"
        "RESPONSE SOURCE: <p>Results for <img src=x onerror=alert(1)></p>\n"
        "Trace: query copied directly into HTML; no output escaping.\n"
        "Glossary: reflected XSS echoes request input; stored XSS persists input; "
        "SQL injection changes database queries.",
        "reflected xss",
        "The input returns in the same response and is not stored.",
        "Two words: vulnerability type plus XSS abbreviation.",
    ),
    lab(
        "web-security",
        "query-pattern",
        "Query Pattern",
        "medium",
        "log",
        "Match the suspicious search request with the query audit. Identify the vulnerability "
        "class indicated by concatenated input changing a SQL predicate.",
        "req=q21 GET /catalog?q=lamp status=200\n"
        "req=q22 GET /catalog?q=' OR '1'='1 status=200\n"
        "QUERY AUDIT q22: SELECT * FROM catalog WHERE name = '' OR '1'='1'\n"
        "Audit note: the request parameter was concatenated into query text, not bound.",
        "sql injection",
        "Look at which language the input changes. No database query is executed here.",
        "Two-word vulnerability class.",
    ),
    lab(
        "web-security",
        "gateway-case",
        "Gateway Incident",
        "hard",
        "investigation",
        "Correlate requests, session failures and file-resolution traces. Report the source, "
        "successful request ID, attack class and missing containment check in four findings.",
        "ACCESS\nreq=g11 src=198.51.100.17 GET /download?file=guide.txt status=200\n"
        "req=g12 src=198.51.100.23 GET /download?file=../../vault/payroll.csv status=200\n"
        "req=g13 src=198.51.100.17 POST /login status=401\n"
        "TRACE\ng11 session_check=pass path_within_root=pass\n"
        "g12 session_check=pass path_within_root=skipped resolved=/vault/payroll.csv\n"
        "Allowed download root: /public. Attack glossary: leaving a permitted directory via "
        "parent segments is path traversal. All paths are fictional evidence.",
        {
            "step_1": "198.51.100.23",
            "step_2": "g12",
            "step_3": "path traversal",
            "step_4": "path_within_root",
        },
        "Separate the failed login from the successful download. Follow the matching request ID.",
        "Four findings; each can be checked and saved separately.",
        steps=stages(
            ("Source IP", "IPv4 address."),
            ("Successful request", "Request ID."),
            ("Attack class", "Two-word class."),
            ("Skipped containment check", "Trace field name."),
        ),
    ),
    lab(
        "cryptography",
        "rot13-note",
        "ROT13 Note",
        "easy",
        "decoding",
        "Decode the supplied ROT13 note. Shift each alphabetic character by thirteen positions; "
        "keep the word separation.",
        "Encoding: ROT13\nMessage: purpx bevtva\n"
        "Alphabet: abcdefghijklmnopqrstuvwxyz\nMapping starts: a->n, b->o, c->p.",
        "check origin",
        "ROT13 reverses itself; apply the same thirteen-place shift.",
        "Decoded two-word phrase.",
    ),
    lab(
        "cryptography",
        "xor-note",
        "XOR Note",
        "medium",
        "decoding",
        "Decode these four bytes by XORing every byte with hexadecimal key 2A, then converting "
        "the result to ASCII. Submit the four-letter word.",
        "Ciphertext hex: 46 45 49 41\nKey hex: 2A (decimal 42)\n"
        "Operation: ciphertext_byte XOR key -> ASCII byte.\n"
        "XOR returns 1 where corresponding input bits differ. ASCII: a=97 ... z=122.",
        "lock",
        "Use the same key for each byte. For example 46 XOR 2A is 6C in hex.",
        "Four lowercase letters; case is ignored.",
    ),
    lab(
        "cryptography",
        "hash-catalog",
        "Hash Catalogue",
        "medium",
        "multiple_choice",
        "Identify the compatible hash format using length and alphabet. The catalogue is a "
        "reference for this exercise; length alone does not prove an algorithm in a real case.",
        "Sample: 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08\n"
        "Observed length: 64 hexadecimal characters.\n"
        "CATALOGUE\nMD5: 32 hex characters\nSHA-1: 40 hex characters\n"
        "SHA-256: 64 hex characters\nNo claim about password strength follows from this format.",
        "sha256",
        "One hexadecimal character encodes four bits; compare the supplied catalogue.",
        "Select the compatible catalogue entry.",
        choices=[
            {"value": "md5", "label": "MD5"},
            {"value": "sha1", "label": "SHA-1"},
            {"value": "sha256", "label": "SHA-256"},
        ],
    ),
    lab(
        "cryptography",
        "recovery-bundle",
        "Recovery Bundle",
        "hard",
        "terminal",
        "Explore the virtual recovery bundle. Find two ordered ROT13 fragments, decode them, "
        "and join them with an underscore inside flag{...}. Commands only read fictional data.",
        "Virtual root: /\nStart with ls, then inspect the bundle.\n"
        "No real machine, shell or files are connected to this terminal.",
        "flag{rotate_keys}",
        "Read the manifest for fragment order. ROT13 each fragment before joining.",
        "flag{first_second}, using the two decoded fragments.",
        terminal_files={
            "/bundle/README.txt": "Recovery exercise. Read manifest.txt, "
            "then inspect the parts directory.",
            "/bundle/manifest.txt": "Encoding=ROT13\nOrder: part-a.txt "
            "then part-b.txt\nJoin decoded words with underscore.",
            "/bundle/parts/part-a.txt": "fragment=ebgngr",
            "/bundle/parts/part-b.txt": "fragment=xrlf",
            "/bundle/parts/old.txt": "Unused fragment: ner (not in the manifest).",
        },
    ),
    lab(
        "network-fundamentals",
        "service-map",
        "Service Map",
        "easy",
        "text",
        "Use the supplied service reference and packet metadata to identify the encrypted web "
        "service destination port. The other connection is unencrypted HTTP.",
        "SERVICE REFERENCE: HTTP=80, HTTPS=443, DNS=53\n"
        "FLOW a: src=192.0.2.14 dst=198.51.100.2 TCP dst_port=80 app=HTTP\n"
        "FLOW b: src=192.0.2.14 dst=198.51.100.3 TCP dst_port=443 app=TLS/HTTPS",
        "443",
        "Choose the flow whose application metadata indicates TLS.",
        "Decimal destination port only.",
    ),
    lab(
        "network-fundamentals",
        "tcp-reset-trail",
        "TCP Reset Trail",
        "medium",
        "log",
        "Compare the two synthetic TCP traces. Which connection is reset before completing "
        "the three-way handshake? Submit its connection ID.",
        "c31 client->server SYN\nc31 server->client SYN,ACK\nc31 client->server ACK\n"
        "c32 client->server SYN\nc32 server->client RST,ACK\n"
        "Reference: successful setup is SYN, then SYN/ACK, then ACK; RST resets a connection.",
        "c32",
        "Group packets by connection ID and look for the reset flag.",
        "Connection ID, for example c31.",
    ),
    lab(
        "network-fundamentals",
        "subnet-boundary",
        "Subnet Boundary",
        "medium",
        "multiple_choice",
        "Choose the usable host address inside the supplied /27 subnet. Exclude the network "
        "and broadcast addresses, even though they fall within its numeric range.",
        "Training subnet: 192.0.2.64/27\n"
        "Range: 192.0.2.64 through 192.0.2.95\n"
        "Network address: 192.0.2.64; broadcast address: 192.0.2.95\n"
        "Usable hosts: 192.0.2.65 through 192.0.2.94",
        "host",
        "Apply both the range test and the exclusions.",
        "Select one usable host.",
        choices=[
            {"value": "network", "label": "192.0.2.64"},
            {"value": "host", "label": "192.0.2.78"},
            {"value": "broadcast", "label": "192.0.2.95"},
            {"value": "outside", "label": "192.0.2.96"},
        ],
    ),
    lab(
        "network-fundamentals",
        "resolver-console",
        "Resolver Console",
        "hard",
        "terminal",
        "Use the virtual inventory and connection audit. Identify the internal host name "
        "whose DNS-style training query used an unexpected destination port. Build a finding "
        "flag from its name and port; do not scan any address.",
        "Explore the virtual /network directory. Policy and logs are supplied there.\n"
        "Use ls, cd, cat and literal grep to correlate the files.",
        "flag{workshop_5353}",
        "Read the expected resolver policy, find its nonstandard-port flow, "
        "then map the source IP back to the inventory.",
        "flag{hostname_port}, with the inventory host name and observed port.",
        terminal_files={
            "/network/policy.txt": "Training DNS queries should use dst_port=53. "
            "Investigate deviations, not ordinary HTTPS.",
            "/network/inventory.txt": "relay 192.0.2.40\nworkshop 192.0.2.41\narchive 192.0.2.42",
            "/network/logs/flows.log": "src=192.0.2.40 dst=192.0.2.53 dst_port=53 kind=dns-query\n"
            "src=192.0.2.41 dst=192.0.2.99 dst_port=5353 kind=dns-query\n"
            "src=192.0.2.42 dst=198.51.100.8 dst_port=443 kind=https",
        },
    ),
    lab(
        "digital-forensics",
        "camera-metadata",
        "Camera Metadata",
        "easy",
        "forensics",
        "A fictional recovered image has contradictory filename and capture dates. Which "
        "UTC date does the supplied capture metadata report? Do not infer it from the filename.",
        "File: holiday-2024.jpg\nRecovered metadata (provided as text):\n"
        "CaptureDateUTC=2026-06-12\nExportDateUTC=2026-06-15\n"
        "This is a text-only training fixture; no image download is needed.",
        "2026-06-12",
        "Choose capture time, not export time or the name.",
        "YYYY-MM-DD.",
    ),
    lab(
        "digital-forensics",
        "erased-index",
        "Erased Index",
        "medium",
        "forensics",
        "Correlate the fictional deleted-file index with recovered fragments. Which filename "
        "belonged to record 73? Use the record identifier rather than a similar name.",
        "DELETED INDEX\nrecord=72 name=budget-draft.csv\nrecord=73 name=budget-final.csv\n"
        "record=74 name=roster.csv\nRECOVERED FRAGMENT\nrecord=73 content='approved totals, Q2'\n"
        "No real disk recovery or file execution is required.",
        "budget-final.csv",
        "Match the fragment record number to the deleted index.",
        "Full filename with extension.",
    ),
    lab(
        "digital-forensics",
        "browser-timeline",
        "Browser Timeline",
        "medium",
        "forensics",
        "Reconstruct the last completed browser visit before the synthetic export event. "
        "Submit the provided URL path, excluding scheme and host. A failed load does not count.",
        "BROWSER HISTORY (UTC)\n13:01 /training/login load=complete\n"
        "13:04 /training/case-notes load=complete\n13:05 /training/search load=failed\n"
        "EVENT 13:06: export case-notes.txt\n13:08 /training/help load=complete\n"
        "All paths are fictional and should not be visited.",
        "/training/case-notes",
        "Order the completed visits around 13:06, ignoring the failed entry.",
        "URL path including the leading slash.",
    ),
    lab(
        "digital-forensics",
        "incident-chain",
        "Incident Chain",
        "hard",
        "investigation",
        "Join the authentication, process and export evidence by session and process IDs. "
        "Identify the account, process ID, exported filename and export time for the out-of-hours "
        "chain. Report four findings; timestamps use UTC.",
        "Maintenance window: 09:00–17:00 UTC\nAUTH\n"
        "15:00 session=s20 user=casey outcome=success\n"
        "21:10 session=s21 user=alex outcome=failed\n"
        "21:11 session=s22 user=river outcome=success\nPROCESS\n"
        "15:02 session=s20 pid=410 action=export\n21:12 session=s22 pid=812 action=export\n"
        "EXPORT\n15:03 pid=410 file=public-notes.zip outcome=success\n"
        "21:14 pid=812 file=case-records.zip outcome=success\n"
        "All process events are static fictional evidence, never executable commands.",
        {"step_1": "river", "step_2": "812", "step_3": "case-records.zip", "step_4": "21:14"},
        "Start with the successful out-of-hours session, then follow session ID and PID.",
        "Account, PID, filename and HH:MM UTC; save each stage or submit together.",
        steps=stages(
            ("Account", "Account name."),
            ("Export process", "Numeric PID."),
            ("Exported file", "Filename with extension."),
            ("Export time", "HH:MM UTC."),
        ),
    ),
    lab(
        "osint-basics",
        "public-image-note",
        "Public Image Note",
        "easy",
        "forensics",
        "Read the provided fictional image metadata. Which event reference links it to the "
        "public programme? No real image, location or person needs investigating.",
        "FICTIONAL IMAGE METADATA\nCaption: spring workshop\nEventReference: CM-73\n"
        "Credit: Fictional Cedar Team\nFICTIONAL PROGRAMME\n"
        "CM-73: spring workshop\nCM-74: autumn talk",
        "cm-73",
        "Use the explicit event-reference field rather than the generic caption.",
        "Event code including the hyphen.",
    ),
    lab(
        "osint-basics",
        "domain-records",
        "Domain Records",
        "medium",
        "text",
        "Compare the supplied fictional WHOIS-style record with a mirror. Which organisation "
        "is listed as registrant in the newer official training record? These are supplied "
        "fixtures; perform no external lookup.",
        "FICTIONAL RECORD domain=cedar.training.example "
        "source=official-fixture updated=2026-05-08\n"
        "registrant=Cedar Learning Trust\n"
        "OLD MIRROR domain=cedar.training.example updated=2025-10-01\n"
        "registrant=Harbor Hobby Group\nDomains use the reserved .example namespace.",
        "cedar learning trust",
        "Separate the source identity and its update date from an old mirror.",
        "Registrant organisation name, three words.",
    ),
    lab(
        "osint-basics",
        "schedule-conflict",
        "Schedule Conflict",
        "medium",
        "investigation",
        "Resolve the fictional workshop schedule using official sources and a matching event "
        "code. Save the event reference, confirmed venue and local start time. A newer repost "
        "may still be unreliable.",
        "FICTIONAL SOURCES\nOld poster, 1 June: event=CM-73 venue=North Room start=10:00\n"
        "Organiser update, 4 June: event=CM-73 venue=Elm Studio start=11:30\n"
        "Venue notice, 5 June: event=CM-73 room=Elm Studio doors=11:00 start=11:30\n"
        "Unverified repost, 6 June: event=CM-74 venue=West Hall start=12:00\n"
        "Task scope: the CM-73 workshop. Times are local programme times.",
        {"step_1": "cm-73", "step_2": "elm studio", "step_3": "11:30"},
        "Match the event code first. Distinguish doors-open time from the agreed start time.",
        "Event reference, two-word venue, and HH:MM start time.",
        steps=stages(
            ("Event reference", "Event code."),
            ("Confirmed venue", "Venue name."),
            ("Start time", "HH:MM local programme time."),
        ),
    ),
    lab(
        "osint-basics",
        "archive-terminal",
        "Archive Terminal",
        "hard",
        "terminal",
        "Explore the fictional public-record archive. Correlate the updated programme's event "
        "with its coordinator in the directory. Use the public handle without @ and the event "
        "code without a hyphen to construct a finding flag. No real-person lookup is needed.",
        "Read the virtual /archive files. Similar names and an old programme are distractors.\n"
        "All identities, organisations and event records are fictional.",
        "flag{aurora_cm73}",
        "Follow the updated programme's event code to one directory row. "
        "Normalise the handle and event code only after correlating them.",
        "flag{handle_eventcode}, lowercase, removing @ and the event-code hyphen.",
        terminal_files={
            "/archive/README.txt": "Use programme-new.txt as the current record. "
            "Directory evidence is under records/.",
            "/archive/programme-old.txt": "Repair workshop event=CM-72 coordinator=Morgan Vale",
            "/archive/programme-new.txt": "Repair workshop event=CM-73 coordinator=Morgan Vale",
            "/archive/records/directory.txt": "Morgan Vale handle=@aurora "
            "organisation=Cedar Makers "
            "event=CM-73\n"
            "Morgan Vale handle=@harbor organisation=Harbor Club event=CM-72\n"
            "River Lane handle=@river organisation=Cedar Makers event=CM-74",
        },
    ),
]
