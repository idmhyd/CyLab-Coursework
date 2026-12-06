"""Cryptographic tools work on exact bytes or explicitly labelled historical ciphers."""

import base64
import binascii
import hashlib
import hmac

from learning.workspace_definitions import field, finding, lab, stage

PATH = "cryptography"


def crypto(slug, title, difficulty, description, objective, stages, feedback, files, tools):
    return lab(
        PATH,
        slug,
        title,
        difficulty,
        description,
        objective,
        stages,
        feedback,
        files=files,
        tools=tools,
    )


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


RECEIPT = "receipt=83;copies=02"
VIG_CIPHER = "FHXFK ULRVK DHRR"
XOR_CIPHER = bytes(byte ^ (0x4A, 0x11)[i % 2] for i, byte in enumerate(b"vault ledger"))
POSTCARD = "Card 19\nDispatch accepted.\n"
FRAME_GOOD = "seq=72;station=Birch"
FRAME_ALT = "seq=72;station=Bircl"
MAC_KEY = "lesson-key-7"
ORDER = "order=391;copies=12"
BUNDLE = "BUNDLE=AC-49\nSTATE=SEALED"
RAW_ENVELOPE = "cut=103\x1fsegment=amber"


CRYPTO = [
    crypto(
        "museum-shift-proof",
        "Museum Shift Proof",
        "easy",
        "A museum demonstration pairs a known plaintext label with a Caesar-encrypted caption.",
        "Derive the shift from the known label, then decrypt the caption with the tool. "
        "Submit the shift as an integer and the full caption.",
        [
            stage(
                "Recover the caption",
                [field("shift", "Shift"), field("message", "Caption")],
                [finding("shift", "7"), finding("message", "north gate")],
                "Look up the pair in label.txt.",
                "Count forward from A to H.",
            )
        ],
        "A Caesar shift is reversible and easy to infer from a known letter. "
        "It is a historical cipher.",
        {"label.txt": "Plain label: ARCHIVE\nCipher label: HYJOPCL", "caption.txt": "uvyao nhal"},
        ("open", "caesar"),
    ),
    crypto(
        "vigenere-provenance",
        "Vigenère Provenance",
        "medium",
        "A teaching archive includes a handwritten key card and a transcribed exhibit label.",
        "Reconstruct the repeated-letter key from key-card.txt and decrypt the full label. "
        "Submit the recovered plaintext, including the spaces.",
        [
            stage(
                "Reconstruct the historical message",
                [field("message", "Recovered label")],
                [finding("message", "CHECK BIRCH DOOR")],
                "The two key pieces are listed in reading order.",
                "Use the Vigenère tool; spaces in the ciphertext do not advance the key.",
            )
        ],
        "Vigenère varies the shift by letter position but repeating keys expose patterns. "
        "It is not modern encryption.",
        {
            "key-card.txt": "Key prefix: D\nKey suffix: AT\nJoin without spaces.",
            "label.txt": VIG_CIPHER,
        },
        ("open", "vigenere"),
    ),
    crypto(
        "xor-key-strip",
        "XOR Key Strip",
        "medium",
        "An old training recorder used a repeating two-byte mask on a status line.",
        "Use the key-strip order to join both key bytes, decode the hexadecimal capture, "
        "then submit the key and plaintext.",
        [
            stage(
                "Decode the masked record",
                [
                    field("key_hex", "Key (four hexadecimal digits)"),
                    field("message", "Recovered record"),
                ],
                [finding("key_hex", "4a11"), finding("message", "vault ledger")],
                "Read the key-strip left to right.",
                "Paste both hex bytes into the Key or shift input of the XOR tool.",
            )
        ],
        "XORing the ciphertext with the same mask restores the bytes. A repeating mask offers "
        "no production-grade confidentiality.",
        {"key-strip.txt": "First strip: 4a\nSecond strip: 11", "capture.txt": XOR_CIPHER.hex(" ")},
        ("open", "xor"),
    ),
    crypto(
        "receipt-canonical-bytes",
        "Receipt Canonical Bytes",
        "easy",
        "A checksum ledger assumes a canonical receipt with no final line break.",
        "Read the receipt specification and compute the SHA-256 digest of the canonical "
        "UTF-8 text. Submit the full digest.",
        [
            stage(
                "Calculate the exact digest",
                [field("digest", "SHA-256 digest")],
                [finding("digest", sha(RECEIPT))],
                "Spaces, line endings and padding change the bytes.",
                "Use two digits for the copies field and omit the final newline.",
            )
        ],
        "SHA-256 hashes the bytes supplied. Canonical serialisation makes "
        "independent checks agree.",
        {
            "receipt.txt": "Record number 83, two copies. Format: receipt=<number>;copies=<two "
            "digits>. "
            "No spaces or line ending."
        },
        ("open", "sha256"),
    ),
    crypto(
        "radio-crc-audit",
        "Radio CRC Audit",
        "medium",
        "Two captures from a fictional instrument disagree after a noisy transfer.",
        "Use the recorded CRC-32 value to select the capture that survived intact. "
        "Submit its file name and the checksum you computed for the other capture.",
        [
            stage(
                "Compare capture checksums",
                [
                    field("filename", "Intact capture file name"),
                    field("damaged", "CRC-32 of the other capture"),
                ],
                [
                    finding("filename", "capture-b.txt"),
                    finding("damaged", f"{binascii.crc32(FRAME_ALT.encode()):08x}"),
                ],
                "Run CRC-32 on each capture as a file, without retyping the evidence.",
                "The source record is the reference for comparison.",
            )
        ],
        "CRC-32 is useful for accidental transfer errors. It does not authenticate a sender.",
        {
            "source.txt": f"Reference CRC-32: {binascii.crc32(FRAME_GOOD.encode()):08x}",
            "capture-a.txt": FRAME_ALT,
            "capture-b.txt": FRAME_GOOD,
        },
        ("open", "crc32"),
    ),
    crypto(
        "order-authentication",
        "Order Authentication",
        "hard",
        "A fictional print queue received conflicting copies of an order "
        "from an authenticated channel.",
        "Use the HMAC tool and the exercise key to decide which copy matches the expected MAC. "
        "Record the accepted copy and its copy count. Use the exact message bytes.",
        [
            stage(
                "Verify the MAC",
                [field("filename", "Authentic file name")],
                [finding("filename", "copy-a.txt")],
                "Read the key and expected MAC in receipt.txt.",
                "Hashing alone cannot reproduce a keyed MAC. Use the HMAC tool.",
            ),
            stage(
                "Record verified contents",
                [field("copies", "Authenticated copy count")],
                [finding("copies", "12")],
                "Read the contents of the accepted copy.",
                "The value after copies= is the count.",
            ),
        ],
        "A valid HMAC under a shared key authenticates the exact message "
        "bytes. It does not encrypt them.",
        {
            "receipt.txt": f"Training key: {MAC_KEY}\nExpected HMAC: "
            + hmac.new(MAC_KEY.encode(), ORDER.encode(), hashlib.sha256).hexdigest(),
            "copy-a.txt": ORDER,
            "copy-b.txt": "order=391;copies=21",
        },
        ("open", "hmac"),
    ),
    crypto(
        "certificate-renewal-window",
        "Certificate Renewal Window",
        "hard",
        "A fictional archive service is scheduling a certificate rollover across two DNS names.",
        "Inspect the exported certificate reports. Identify the only usable serial number at "
        "the handoff time, and record the served DNS name absent from the tempting wildcard "
        "candidate. Do not fetch certificates from the network.",
        [
            stage(
                "Select by UTC validity and coverage",
                [field("serial", "Usable certificate serial")],
                [finding("serial", "c4-03")],
                "Check validity and all required names.",
                "A wildcard for one label does not cover the parent name.",
            ),
            stage(
                "Report the missing name",
                [field("name", "Name not matched by the wildcard")],
                [finding("name", "archives.example")],
                "Compare the names in handoff.txt with the SAN list.",
                "The wildcard candidate has no separate SAN for the bare domain.",
            ),
        ],
        "Certificate selection requires time validity, coverage and a trusted chain. These reports "
        "cover the first two checks and are not live trust-chain validation.",
        {
            "handoff.txt": "Handoff: 2030-07-14 08:00 UTC. Required: archives.example, "
            "api.archives.example.",
            "certificates.txt": "c4-01 | 2030-07-01 to 2030-07-10 UTC | "
            "archives.example, api.archives.example\nc4-02 | 2030-07-01 to 2030-08-01 UTC | "
            "*.archives.example\nc4-03 | 2030-07-12 to 2030-08-01 UTC | "
            "archives.example, api.archives.example",
        },
        ("open", "search"),
    ),
    crypto(
        "binary-sensor-frame",
        "Binary Sensor Frame",
        "easy",
        "A training sensor exported two bytes in binary notation rather than readable text.",
        "Use the binary decoder to read the frame. Use the protocol note to report the "
        "zone and state word, not the raw bytes.",
        [
            stage(
                "Interpret decoded frame",
                [field("zone", "Zone number"), field("state", "State word")],
                [finding("zone", "7"), finding("state", "ready")],
                "The bit groups are 8-bit ASCII.",
                "The second decoded character is a digit.",
            )
        ],
        "Binary notation and ASCII are representations, not encryption.",
        {
            "frame.txt": "01010010 00110111",
            "protocol.txt": "First ASCII byte: R means ready, H means hold. Second byte: zone "
            "digit.",
        },
        ("open", "binary"),
    ),
    crypto(
        "base64-transfer-receipt",
        "Base64 Transfer Receipt",
        "medium",
        "A document system stored its binary-safe transfer as Base64, but "
        "its ledger hashes raw text.",
        "Decode the transport envelope, identify the bundle identifier and compute SHA-256 "
        "of the decoded text, including its internal line break and no trailing newline.",
        [
            stage(
                "Verify decoded transport bytes",
                [field("bundle", "Bundle identifier"), field("digest", "SHA-256 of decoded text")],
                [finding("bundle", "AC-49"), finding("digest", sha(BUNDLE))],
                "Decode first, then hash the output.",
                "Do not hash the printable Base64 envelope.",
            )
        ],
        "Encoding preserves the original bytes. An integrity check should cover the same bytes "
        "as the source ledger.",
        {"envelope.txt": base64.b64encode(BUNDLE.encode()).decode()},
        ("open", "base64", "sha256"),
    ),
    crypto(
        "separator-fingerprint",
        "Separator Fingerprint",
        "medium",
        "An ingest report has a hidden separator that distinguishes two archive formats.",
        "Use the hex view of packet.bin to find the byte separating the fields. Decode "
        "the hexadecimal copy to recover the segment name. Submit the separator's two "
        "lowercase hexadecimal digits and the segment.",
        [
            stage(
                "Inspect byte-level structure",
                [field("separator", "Separator byte (hex)"), field("segment", "Segment name")],
                [finding("separator", "1f"), finding("segment", "amber")],
                "The separator is the non-printing byte after the first field.",
                "In the hex view the first digit group ends with the ASCII bytes for 103.",
            )
        ],
        "Human-readable views can obscure control characters; raw bytes preserve them.",
        {
            "packet.bin": {"hex": RAW_ENVELOPE.encode().hex()},
            "hex-copy.txt": RAW_ENVELOPE.encode().hex(" "),
        },
        ("open", "hex-file", "hex"),
    ),
]
