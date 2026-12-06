import re
import unicodedata

from django.core.exceptions import ValidationError

CVE_PATTERN = re.compile(r"CVE-[0-9]{4}-[0-9]{4,19}\Z")
PAGE_SIZE = 10
MAX_PAGES = 20


def clean_query(value):
    if not isinstance(value, str) or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValidationError("Use printable text without control characters.")
    value = " ".join(value.split())
    if not 2 <= len(value) <= 100:
        raise ValidationError("Enter a keyword or CVE ID between 2 and 100 characters.")
    if value.upper().startswith("CVE-"):
        value = value.upper()
        if not CVE_PATTERN.fullmatch(value):
            raise ValidationError("Use a CVE ID such as CVE-2021-44228.")
    return value


SEVERITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
CVSS_FAMILIES = {"2.0": "2", "3.0": "3", "3.1": "3", "3.x": "3", "4.0": "4"}


def search_parameters(query, *, severity="", version="", published_from=None, published_to=None):
    """Build only supported NVD filters from validated user selections."""
    if version and version not in CVSS_FAMILIES:
        raise ValidationError("Choose a supported CVSS version.")
    if severity and severity not in SEVERITIES:
        raise ValidationError("Choose a supported severity.")
    if CVE_PATTERN.fullmatch(query) and (severity or published_from or published_to):
        raise ValidationError("Use a keyword search to filter by severity or publication date.")
    family = CVSS_FAMILIES.get(version, "3")
    if severity == "CRITICAL" and family == "2":
        raise ValidationError("Critical severity is unavailable for CVSS 2.0.")
    params = {f"cvssV{family}Severity": severity} if severity else {}
    if published_from or published_to:
        if not published_from or not published_to:
            raise ValidationError("Choose both publication dates.")
        if not 0 <= (published_to - published_from).days < 120:
            raise ValidationError("Choose a publication range of at most 120 days in date order.")
        params.update(
            {
                "pubStartDate": f"{published_from.isoformat()}T00:00:00.000Z",
                "pubEndDate": f"{published_to.isoformat()}T23:59:59.999Z",
            }
        )
    return params
