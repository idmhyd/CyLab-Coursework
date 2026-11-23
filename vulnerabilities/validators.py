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
