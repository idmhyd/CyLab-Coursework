from django import forms

from .validators import CVSS_FAMILIES, MAX_PAGES, SEVERITIES, clean_query, search_parameters


class SearchForm(forms.Form):
    q = forms.CharField(
        label="Keyword or CVE ID",
        max_length=100,
        strip=False,
        widget=forms.TextInput(
            attrs={"placeholder": "e.g. Django or CVE-2021-44228", "type": "search"}
        ),
        help_text="Search public CVE descriptions or enter one complete CVE ID.",
    )
    page = forms.IntegerField(
        required=False, min_value=1, max_value=MAX_PAGES, widget=forms.HiddenInput
    )

    def clean_q(self):
        return clean_query(self.cleaned_data["q"])

    def clean_page(self):
        return self.cleaned_data.get("page") or 1

    severity = forms.ChoiceField(
        required=False,
        choices=[("", "Any severity"), *((value, value.title()) for value in SEVERITIES)],
        help_text="Uses CVSS 3.x unless you select another version.",
    )
    version = forms.ChoiceField(
        label="CVSS version",
        required=False,
        choices=[("", "Any version"), *((v, v) for v in CVSS_FAMILIES)],
        help_text="Filters the current page. Severity uses the matching version family at NVD.",
    )
    published_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        input_formats=["%Y-%m-%d"],
    )
    published_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        input_formats=["%Y-%m-%d"],
        help_text="Both dates are required, up to 120 days (UTC).",
    )
    order = forms.ChoiceField(
        label="Order on this page",
        required=False,
        choices=[
            ("", "NVD order (oldest first)"),
            ("newest", "Newest first"),
            ("score", "Highest score first"),
        ],
    )

    def clean(self):
        data = super().clean()
        if not self.errors:
            search_parameters(
                data["q"],
                severity=data["severity"],
                version=data["version"],
                published_from=data["published_from"],
                published_to=data["published_to"],
            )
        return data
