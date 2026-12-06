from django import forms
from django.contrib.auth.forms import UserCreationForm

from .avatars import normalise_avatar
from .models import User


class RegistrationForm(UserCreationForm):
    username = forms.CharField(
        max_length=30,
        label="Username",
        help_text="Maximum 30 characters.",
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")


class ProfileForm(forms.ModelForm):
    display_name = forms.CharField(
        max_length=30,
        required=False,
        help_text="Up to 30 characters. Leave blank to use your username.",
        widget=forms.TextInput(attrs={"autocomplete": "nickname"}),
    )
    avatar_file = forms.FileField(
        label="Upload or replace photo",
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/jpeg,image/png"}),
        help_text="JPEG or PNG, up to 2 MB and 16 megapixels (4096 pixels per side). "
        "Saved as a small 256-pixel image; original metadata is removed.",
    )
    remove_avatar = forms.BooleanField(
        label="Remove current photo and use initials", required=False
    )
    featured_achievements = forms.MultipleChoiceField(
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Choose up to 3 earned achievements to display on your profile. "
        "Leave all unchecked to hide them.",
    )

    class Meta:
        model = User
        fields = ("display_name", "bio", "preferred_path", "featured_achievements")
        labels = {"bio": "Short bio", "preferred_path": "Current learning focus"}
        help_texts = {
            "bio": "Up to 280 characters. Plain text only.",
            "preferred_path": "Optional: choose the Learning Path you want to focus on.",
        }
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4, "maxlength": 280}),
        }

    def __init__(self, *args, achievements, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["preferred_path"].empty_label = "No focus selected"
        # Only earned keys are valid POST choices, even if a client forges the form.
        self.fields["featured_achievements"].choices = [
            (badge["key"], badge["name"]) for badge in achievements
        ]

    def clean_featured_achievements(self):
        selected = list(dict.fromkeys(self.cleaned_data["featured_achievements"]))
        if len(selected) > 3:
            raise forms.ValidationError("Choose at most 3 featured achievements.")
        return selected

    def clean_avatar_file(self):
        upload = self.cleaned_data["avatar_file"]
        return normalise_avatar(upload) if upload else None

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("avatar_file") and cleaned.get("remove_avatar"):
            raise forms.ValidationError("Choose either a replacement photo or removal, not both.")
        return cleaned
