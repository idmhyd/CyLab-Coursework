from django import forms

from .validators import MAX_PAGES, clean_query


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
