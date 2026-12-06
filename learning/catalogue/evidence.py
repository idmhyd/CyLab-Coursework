"""Internally consistent fictional evidence sets for two investigation paths."""

import hashlib

from learning.workspace_definitions import field, finding, lab, stage

FORENSICS = "digital-forensics"
OSINT = "osint-basics"
SEALED = b"lot=R41\ncount=19\n"
ALTERED = b"lot=R41\ncount=91\n"
SEALED_HASH = hashlib.sha256(SEALED).hexdigest()


EVIDENCE = [
    lab(
        FORENSICS,
        "signature-versus-suffix",
        "Signature Versus Suffix",
        "easy",
        "A seized training archive contains a file whose extension disagrees with the intake note.",
        "Use the hex viewer to identify the actual format of drawing.dat. Record the format "
        "and the first four signature bytes in unbroken hexadecimal.",
        [
            stage(
                "Identify the file signature",
                [
                    field("format", "Detected format"),
                    field("signature", "First four bytes (hex)"),
                ],
                [finding("format", "png"), finding("signature", "89504e47")],
                "Start at offset zero, not the filename extension.",
                "Compare the first four bytes with the reference card.",
            )
        ],
        "The signature identifies a candidate format. It does not prove that "
        "the entire file is valid.",
        files={
            "drawing.dat": {"hex": "89504e470d0a1a0a0000000d49484452"},
            "signatures.txt": "PNG: 89 50 4e 47\nPDF: 25 50 44 46\nZIP: 50 4b 03 04",
        },
        tools=("open", "hex-file"),
    ),
    lab(
        FORENSICS,
        "seal-manifest-audit",
        "Seal Manifest Audit",
        "medium",
        "Evidence intake sealed a shipment ledger before two working copies were produced.",
        "Find which working copy still matches the intake SHA-256 digest. Enter the matching "
        "file name and the digest you computed for the altered copy.",
        [
            stage(
                "Verify both working copies",
                [
                    field("filename", "Matching file"),
                    field("changed_digest", "Altered copy SHA-256"),
                ],
                [
                    finding("filename", "copy-2.bin"),
                    finding("changed_digest", hashlib.sha256(ALTERED).hexdigest()),
                ],
                "Use the file hash tool so exact evidence bytes are hashed.",
                "The intake manifest is authoritative for this exercise.",
            )
        ],
        "Hashes let you detect changes to a known evidence artifact without relying on filenames.",
        files={
            "intake.txt": f"Original ledger SHA-256: {SEALED_HASH}",
            "copy-1.bin": {"hex": ALTERED.hex()},
            "copy-2.bin": {"hex": SEALED.hex()},
        },
        tools=("open", "sha256-file", "hex-file"),
    ),
    lab(
        FORENSICS,
        "clock-offset-timeline",
        "Clock Offset Timeline",
        "hard",
        "A training sensor had a clock offset when a cabinet was opened.",
        "Translate the sensor's open event to UTC using the calibration note, then "
        "correlate it with the closest preceding authorised door access event.",
        [
            stage(
                "Normalise the event timestamp",
                [field("time", "Opening time UTC (HH:MM:SS)")],
                [finding("time", "10:27:04")],
                "Read the time calibration note.",
                "Subtract the stated positive clock offset from the sensor reading.",
            ),
            stage(
                "Correlate the preceding access",
                [field("badge", "Badge identifier")],
                [finding("badge", "B52")],
                "Compare UTC door times before the opening.",
                "Ignore the rejected swipe and later authorised events.",
            ),
        ],
        "Normalise clock offsets before constructing a timeline. Temporal correlation alone "
        "does not establish who handled an item.",
        files={
            "calibration.txt": "Sensor clock = UTC + 90 seconds. Door log already UTC.",
            "sensor.log": "10:28:34 cabinet=open\n10:29:16 cabinet=closed",
            "door.log": "10:26:37 B52 allowed\n10:27:01 B79 rejected\n10:27:10 B13 allowed",
        },
        tools=("open", "search"),
    ),
    lab(
        FORENSICS,
        "missing-draft-index",
        "Missing Draft Index",
        "medium",
        "The current filesystem index lost the visible entry for one production draft.",
        "Use the snapshots to locate the draft's original inode and find its surviving "
        "hard-link path. Record the inode number and full surviving path.",
        [
            stage(
                "Recover the reference",
                [
                    field("inode", "Inode number"),
                    field("path", "Surviving absolute path"),
                ],
                [
                    finding("inode", "4826"),
                    finding("path", "/handoff/waves-copy"),
                ],
                "Compare the old directory entry with the currently visible paths.",
                "A hard link shares the same inode while another file may share a similar name.",
            )
        ],
        "Removing one directory entry does not remove file data referenced by another hard link.",
        files={
            "ticket.txt": "Recover the former /drafts/waves entry.",
            "old-index.tsv": "/drafts/waves 4826\n/drafts/waves-v2 5901",
            "current-index.tsv": "/handoff/waves-copy 4826\n/handoff/waves-v2 5901",
        },
        tools=("open", "search"),
    ),
    lab(
        FORENSICS,
        "photo-export-provenance",
        "Photo Export Provenance",
        "medium",
        "A fictional photo intake conflicts with an export folder timestamp.",
        "Compare the export log and the prepared metadata reports. Enter the original "
        "asset ID and the original camera time including the recorded offset, "
        "in YYYY-MM-DDTHH:MM:SS±HH:MM format.",
        [
            stage(
                "Identify the source asset",
                [
                    field("asset", "Original asset ID"),
                    field("time", "Original capture timestamp"),
                ],
                [finding("asset", "raw-31"), finding("time", "2030-06-05T07:14:08+02:00")],
                "Trace the exported file back through the export log.",
                "Use DateTimeOriginal and OffsetTimeOriginal from the source report.",
            )
        ],
        "Export times describe processing. Interpretation of capture time depends on its offset "
        "and the reliability of the source metadata.",
        files={
            "export.log": "preview-7.jpg source=raw-31 at=2030-06-05T08:18:00Z",
            "raw-31.metadata": "DateTimeOriginal=2030-06-05 07:14:08\nOffsetTimeOriginal=+02:00",
            "preview-7.metadata": "FileModifyTime=2030-06-05T08:18:00Z\nComment=preview",
        },
        tools=("open", "search"),
    ),
    lab(
        FORENSICS,
        "paired-ledger-recovery",
        "Paired Ledger Recovery",
        "hard",
        "A fictional transport ledger has a stale export and two candidate recovery images.",
        "Identify the valid recovery image by its eight-byte magic header and SHA-256 manifest. "
        "Then recover the batch ID from the accepted image using the hex view and decoder.",
        [
            stage(
                "Select matching evidence",
                [
                    field("filename", "Matching image file"),
                ],
                [finding("filename", "image-2.bin")],
                "Compare both the signature and the manifest.",
                "A header is not a substitute for checking the complete image hash.",
            ),
            stage(
                "Extract the shipment value",
                [field("batch", "Batch identifier")],
                [finding("batch", "T-81")],
                "Use the hex view on the verified file.",
                "Decode the bytes immediately after the eight-byte signature.",
            ),
        ],
        "Evidence format, integrity and recovered content are distinct checks that support "
        "a reproducible recovery.",
        files={
            "intake.txt": "Header: CYLABREC (eight ASCII bytes)\nSHA-256: "
            + hashlib.sha256(b"CYLABRECbatch=T-81").hexdigest(),
            "image-1.bin": {"hex": b"CYLABRECbatch=T-18".hex()},
            "image-2.bin": {"hex": b"CYLABRECbatch=T-81".hex()},
        },
        tools=("open", "sha256-file", "hex-file", "hex"),
    ),
    lab(
        OSINT,
        "archive-notice-correction",
        "Archive Notice Correction",
        "medium",
        "The fictional Ember Reading Festival published an event correction "
        "after an earlier mirror.",
        "Find the event identifier in the archived notice. Compare the publisher's correction "
        "with the mirror, then report the revised room and local start time (HH:MM).",
        [
            stage(
                "Resolve the public correction",
                [field("room", "Revised room"), field("time", "Local start time")],
                [finding("room", "Map Room"), finding("time", "16:40")],
                "Look up the shared event identifier rather than the event nickname.",
                "Use the newer first-party correction when it conflicts with the mirror.",
            )
        ],
        "Provenance and revision time explain why a mirror can accurately quote stale information.",
        files={
            "archive-03.txt": "ERF-21 | publisher | 2030-02-11 | Glass Room | 16:00",
            "mirror-04.txt": "ERF-21 | mirrored from archive-03 | Glass Room | 16:00",
            "correction-05.txt": "ERF-21 | publisher correction | 2030-02-13 | Map Room | 16:40",
        },
        tools=("open", "search"),
    ),
    lab(
        OSINT,
        "fictional-cooperative-register",
        "Fictional Cooperative Register",
        "hard",
        "Two fictional cooperative notices claim to belong to the same organisation.",
        "Match the programme entry to the official training register using the public organisation "
        "number. Then use the archived domain change log to report its current website hostname.",
        [
            stage(
                "Resolve the organisation",
                [field("reference", "Registry reference")],
                [finding("reference", "reg-614")],
                "Names can be similar. Start with the organisation number.",
                "Match the programme entry against the register, then record its reference.",
            ),
            stage(
                "Trace the published website",
                [field("hostname", "Current hostname")],
                [finding("hostname", "ember-harbour.example")],
                "Search the domain log for the registry reference.",
                "Choose the latest active entry; retired entries are historical.",
            ),
        ],
        "Tracking a stable public registration identifier avoids conflating "
        "similarly named organisations.",
        files={
            "programme.txt": "Seed swap host: Ember Harbour Co-op | organisation 07061",
            "register.csv": "07016 reg-416 Ember Harbor Association\n07061 reg-614 Ember Harbour "
            "Co-op",
            "domains.log": "2030-04-04 reg-614 harbour-old.example retired\n"
            "2030-04-05 reg-614 ember-harbour.example active\n"
            "2030-04-06 reg-416 ember-harbor.example active",
        },
        tools=("open", "search"),
    ),
    lab(
        OSINT,
        "bulletin-integrity-trail",
        "Bulletin Integrity Trail",
        "hard",
        "Two mirrors claim the same update from a fictional transit information desk.",
        "Locate the publisher's digest, hash both mirror files and identify the authentic copy. "
        "Report the revised service code printed inside that verified copy.",
        [
            stage(
                "Verify the mirror artifact",
                [field("file", "Verified mirror file")],
                [finding("file", "mirror-b.txt")],
                "Both copies share the same bulletin ID.",
                "Use the SHA-256 file tool against the publisher index.",
            ),
            stage(
                "Record the verified service",
                [field("service", "Revised service code")],
                [finding("service", "K-16")],
                "Read the matching mirror after the integrity check.",
                "Record the service code, not the bulletin ID.",
            ),
        ],
        "A digest helps compare exact copies when the reference itself has trusted provenance.",
        files={
            "publisher.txt": "Bulletin Q-3 SHA-256: "
            + hashlib.sha256(b"Q-3\nRevised service K-16").hexdigest(),
            "mirror-a.txt": "Q-3\nRevised service K-61",
            "mirror-b.txt": "Q-3\nRevised service K-16",
        },
        tools=("open", "search", "sha256-file"),
    ),
]
