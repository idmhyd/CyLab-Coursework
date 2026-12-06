"""Normalise optional NVD metadata without evaluating applicability against an inventory."""

import math
import re
from urllib.parse import urlsplit

from django.utils.dateparse import parse_date, parse_datetime

CVSS_KEYS = (
    ("cvssMetricV40", "4.0"),
    ("cvssMetricV31", "3.1"),
    ("cvssMetricV30", "3.0"),
    ("cvssMetricV2", "2.0"),
)
CPE_FIELDS = re.compile(r"(?:\\.|[^:\\])+")
CWE_ID = re.compile(r"CWE-([1-9][0-9]{0,9})\Z")
BOUNDARIES = {
    "versionStartIncluding": "From, inclusive",
    "versionStartExcluding": "After, exclusive",
    "versionEndIncluding": "Through, inclusive",
    "versionEndExcluding": "Before, exclusive",
}


def text(value, limit=10000):
    return value[:limit] if isinstance(value, str) else ""


def objects(value):
    return (entry for entry in value if isinstance(entry, dict)) if isinstance(value, list) else ()


def strings(value, limit=512):
    return (
        [entry[:limit] for entry in value if isinstance(entry, str) and entry]
        if isinstance(value, list)
        else []
    )


def score(value):
    # Check bounds first so excessively large JSON integers never reach math.isfinite.
    if type(value) in (int, float) and 0 <= value <= 10 and math.isfinite(value):
        return value
    return None


def severity_for(value, version):
    if version != "2.0" and value >= 9:
        return "CRITICAL"
    if value >= 7:
        return "HIGH"
    if value >= 4:
        return "MEDIUM"
    return "LOW" if value or version == "2.0" else "NONE"


def fields(data, labels):
    return [
        {"label": label, "value": text(data.get(key), 256).replace("_", " ").capitalize()}
        for key, label in labels
        if key and isinstance(data.get(key), str) and data[key]
    ]


def metrics(data):
    if not isinstance(data, dict):
        return []
    assessments = []
    for key, version in CVSS_KEYS:
        entries = sorted(
            objects(data.get(key)),
            key=lambda item: (item.get("source") != "nvd@nist.gov", item.get("type") != "Primary"),
        )
        for item in entries:
            values = item.get("cvssData")
            if not isinstance(values, dict):
                continue
            base = score(values.get("baseScore"))
            if base is None or values.get("version", version) != version:
                continue
            reported = text(values.get("baseSeverity") or item.get("baseSeverity"), 20).upper()
            v2, v4 = version == "2.0", version == "4.0"
            valid_labels = (
                {"LOW", "MEDIUM", "HIGH"}
                if v2
                else {
                    "NONE",
                    "LOW",
                    "MEDIUM",
                    "HIGH",
                    "CRITICAL",
                }
            )
            derived = reported not in valid_labels
            access = fields(
                values,
                [
                    (
                        "accessVector" if v2 else "attackVector",
                        "Access vector" if v2 else "Attack vector",
                    ),
                    ("accessComplexity" if v2 else "attackComplexity", "Attack complexity"),
                    ("attackRequirements", "Attack requirements") if v4 else ("", ""),
                    (
                        "authentication" if v2 else "privilegesRequired",
                        "Authentication" if v2 else "Privileges required",
                    ),
                    ("userInteraction", "User interaction") if not v2 else ("", ""),
                    ("scope", "Scope") if not v2 and not v4 else ("", ""),
                ],
            )
            if v2 and isinstance(item.get("userInteractionRequired"), bool):
                access.append(
                    {
                        "label": "User interaction (NVD indicator)",
                        "value": "Required" if item["userInteractionRequired"] else "Not required",
                    }
                )
            impacts = []
            for prefix, label in (
                [("vuln", "Vulnerable system"), ("sub", "Subsequent system")]
                if v4
                else [("", "Impact")]
            ):
                rows = fields(
                    values,
                    [
                        (
                            prefix + "ConfidentialityImpact" if v4 else "confidentialityImpact",
                            "Confidentiality",
                        ),
                        (prefix + "IntegrityImpact" if v4 else "integrityImpact", "Integrity"),
                        (
                            prefix + "AvailabilityImpact" if v4 else "availabilityImpact",
                            "Availability",
                        ),
                    ],
                )
                if rows:
                    impacts.append({"label": label, "rows": rows})
            assessments.append(
                {
                    "score": base,
                    "severity": severity_for(base, version) if derived else reported,
                    "severity_derived": derived,
                    "version": version,
                    "source": text(item.get("source"), 200),
                    "type": text(item.get("type"), 30),
                    "vector": text(values.get("vectorString"), 512),
                    "access": access,
                    "impacts": impacts,
                    "exploitability": None if v4 else score(item.get("exploitabilityScore")),
                    "impact": None if v4 else score(item.get("impactScore")),
                }
            )
    return assessments


def _cpe_match(item):
    criteria = text(item.get("criteria"), 4096)
    if not criteria:
        return None
    parts = CPE_FIELDS.findall(criteria)
    valid = len(parts) == 13 and parts[:2] == ["cpe", "2.3"] and ":".join(parts) == criteria
    vendor, product, version = parts[3:6] if valid else ("", "", "")
    return {
        "criteria": criteria,
        "id": text(item.get("matchCriteriaId"), 64),
        "vendor": vendor,
        "product": product,
        "version": version,
        "vulnerable": item.get("vulnerable") if isinstance(item.get("vulnerable"), bool) else None,
        "bounds": [
            {"label": label, "value": text(item[key], 512)}
            for key, label in BOUNDARIES.items()
            if text(item.get(key), 512)
        ],
    }


def _config_group(data, depth=0):
    operator = data.get("operator")
    return {
        "operator": operator if operator in ("AND", "OR") else "",
        "negate": data.get("negate") is True,
        "matches": [m for item in objects(data.get("cpeMatch")) if (m := _cpe_match(item))],
        "groups": [
            _config_group(group, depth + 1)
            for key in ("nodes", "children")
            for group in objects(data.get(key))
        ]
        if depth < 8
        else [],
        "truncated": depth == 8 and bool(data.get("nodes") or data.get("children")),
    }


def configurations(value):
    return [_config_group(config) for config in objects(value)]


def _candidate_products(groups, negated=False):
    for group in groups:
        excluded = negated != group["negate"]
        if not excluded:
            for match in group["matches"]:
                if match["vulnerable"] and match["product"] not in ("", "*", "-"):
                    yield match["vendor"], match["product"]
        yield from _candidate_products(group["groups"], excluded)


def affected_products(value):
    return [
        {
            "source": text(entry.get("source"), 200),
            "vendor": text(item.get("vendor"), 512),
            "product": text(item.get("product") or item.get("packageName"), 2048),
            "package": text(item.get("packageName"), 2048),
            "platforms": strings(item.get("platforms"), 1024),
            "modules": strings(item.get("modules"), 4096),
            "cpes": strings(item.get("cpes"), 4096),
            "default_status": text(item.get("defaultStatus"), 40),
            "versions": [
                {
                    "version": text(version.get("version"), 512),
                    "less_than": text(version.get("lessThan"), 512),
                    "at_most": text(version.get("lessThanOrEqual"), 512),
                    "kind": text(version.get("versionType"), 80),
                    "status": text(version.get("status"), 40),
                    "changes": [
                        {
                            "at": text(change.get("at"), 512),
                            "status": text(change.get("status"), 40),
                        }
                        for change in objects(version.get("changes"))
                        if text(change.get("at"))
                    ],
                }
                for version in objects(item.get("versions"))
                if text(version.get("version"))
            ],
        }
        for entry in objects(value)
        for item in objects(entry.get("affectedData"))
        if text(item.get("product")) or text(item.get("packageName")) or text(item.get("vendor"))
    ]


def product_summary(affected, groups):
    products = (
        (row["vendor"], row["product"])
        for row in affected
        if row["product"]
        and (
            row["default_status"] == "affected"
            or any(
                v["status"] == "affected" or any(c["status"] == "affected" for c in v["changes"])
                for v in row["versions"]
            )
        )
    )
    names = {}
    for entries in (products, _candidate_products(groups)):
        for vendor, product in entries:
            names.setdefault(
                (vendor, product),
                " ".join(part for part in (vendor, product) if part not in ("", "*", "-")),
            )
    return list(names.values())


def ssvc(data):
    assessments = []
    for entry in objects(data.get("ssvcV203") if isinstance(data, dict) else None):
        values = entry.get("ssvcData")
        if not isinstance(values, dict):
            continue
        options = []
        for option in objects(values.get("options")):
            options.extend(
                {
                    "label": re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text(key, 150)).capitalize(),
                    "value": text(value, 256),
                }
                for key, value in option.items()
                if isinstance(value, str) and value
            )
        decision = text(values.get("computed"), 256)
        if decision or options:
            assessments.append(
                {
                    "version": text(values.get("version"), 30) or "2.0.3",
                    "source": text(entry.get("source"), 200),
                    "role": text(values.get("role"), 100),
                    "decision": decision,
                    "options": options,
                    "timestamp": _parse_iso(values.get("timestamp"), parse_datetime),
                }
            )
    return assessments


def _parse_iso(value, parser):
    try:
        return parser(value) if isinstance(value, str) and len(value) <= 64 else None
    except (ValueError, OverflowError):
        return None


def kev(data):
    entry = {
        "name": text(data.get("cisaVulnerabilityName"), 500),
        "added": _parse_iso(data.get("cisaExploitAdd"), parse_date),
        "due": _parse_iso(data.get("cisaActionDue"), parse_date),
        "action": text(data.get("cisaRequiredAction"), 4096),
    }
    return entry if any(entry.values()) else {}


def references(value):
    links = []
    for item in objects(value):
        url = item.get("url")
        if (
            not isinstance(url, str)
            or len(url) > 2048
            or any(
                character.isspace() or ord(character) < 32 or character == "\\" for character in url
            )
        ):
            continue
        try:
            parsed = urlsplit(url)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username is not None
            ):
                continue
            if parsed.password is not None:
                continue
        except ValueError:
            continue
        tags = strings(item.get("tags"), 100)
        if "exploit" in {tag.casefold() for tag in tags}:
            continue
        links.append(
            {
                "url": url,
                "host": parsed.hostname,
                "source": text(item.get("source"), 200),
                "tags": tags,
            }
        )
    # Put upstream-tagged vendor advisories and patches first while preserving their labels.
    return sorted(
        links, key=lambda link: not {"Vendor Advisory", "Patch"}.intersection(link["tags"])
    )


def weakness_links(weaknesses):
    return [
        {"id": weakness, "url": "https://cwe.mitre.org/data/definitions/" + match[1] + ".html"}
        for weakness in weaknesses
        if (match := CWE_ID.fullmatch(weakness))
    ]
