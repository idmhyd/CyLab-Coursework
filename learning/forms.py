from django import forms

from .models import Challenge, LearningPath
from .terminal import MAX_COMMAND
from .validation import step_keys
from .workspace import MAX_ENTRY, MAX_TOOL_INPUT


class AnswerForm(forms.Form):
    answer = forms.CharField(
        label="Your answer",
        max_length=200,
        widget=forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false"}),
        help_text="Answers ignore surrounding whitespace and letter case. Maximum 200 characters.",
    )

    def __init__(self, *args, challenge=None, saved_steps=(), selected_stage=None, **kwargs):
        super().__init__(*args, **kwargs)
        challenge = challenge or {}
        self.saved_steps = list(saved_steps)
        self.selected_stage = selected_stage
        self.exercise_format = challenge.get("exercise_format", "text")
        self.keys = []
        task_data = challenge.get("task_data", {})
        if self.exercise_format == "multiple_choice":
            self.fields["answer"] = forms.ChoiceField(
                label="Your finding",
                widget=forms.RadioSelect,
                choices=[
                    (choice["value"], choice["label"]) for choice in task_data.get("choices", [])
                ],
            )
        elif self.exercise_format == "investigation":
            self.fields.pop("answer")
            self.keys = step_keys(task_data)
            if not self.keys:
                return
            has_remaining_steps = len(self.saved_steps) < len(self.keys)
            for step in task_data["steps"]:
                step_key = step["key"]
                if step_key in self.saved_steps and has_remaining_steps and not selected_stage:
                    continue
                self.fields[step_key] = forms.CharField(
                    required=not selected_stage or step_key == selected_stage,
                    label=step["label"],
                    max_length=200,
                    help_text=step["format"],
                    widget=forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false"}),
                )

    def clean(self):
        cleaned = super().clean()
        if self.selected_stage is not None and (
            self.exercise_format != "investigation" or self.selected_stage not in self.keys
        ):
            raise forms.ValidationError("Unknown investigation stage.")
        return cleaned

    def submission(self):
        if self.selected_stage is not None:
            return {self.selected_stage: self.cleaned_data[self.selected_stage]}
        if "answer" in self.cleaned_data:
            return self.cleaned_data["answer"]
        return dict(self.cleaned_data)


class ChallengeFilterForm(forms.Form):
    q = forms.CharField(
        label="Search titles",
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"type": "search", "placeholder": "Find a lab"}),
    )
    path = forms.ModelChoiceField(
        label="Learning path",
        queryset=LearningPath.objects.all(),
        required=False,
        to_field_name="slug",
        empty_label="All paths",
    )
    difficulty = forms.ChoiceField(
        label="Difficulty",
        required=False,
        choices=[("", "All difficulties"), *Challenge.Difficulty.choices],
    )
    exercise_format = forms.ChoiceField(
        label="Lab format",
        required=False,
        choices=[("", "All formats"), *Challenge.Format.choices],
    )
    completion = forms.ChoiceField(
        label="Completion",
        required=False,
        choices=[("", "All labs"), ("completed", "Completed"), ("incomplete", "Not completed")],
    )

    def __init__(self, *args, user=None, fixed_path=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if fixed_path:
            self.fields["path"].widget = forms.HiddenInput()

    def clean_completion(self):
        value = self.cleaned_data["completion"]
        if value and (not self.user or not self.user.is_authenticated):
            raise forms.ValidationError("Log in to filter your completion status.")
        return value


class TerminalCommandForm(forms.Form):
    command = forms.CharField(
        label="Virtual command",
        max_length=MAX_COMMAND,
        help_text="Up/Down recalls commands. Tab moves to the next control.",
        widget=forms.TextInput(
            attrs={
                "autocomplete": "off",
                "spellcheck": "false",
                "placeholder": "ls",
            }
        ),
    )


class WorkspaceForm(forms.Form):
    def __init__(self, *args, workspace, clear=False, **kwargs):
        super().__init__(*args, **kwargs)
        for stage in workspace["stages"]:
            for spec in stage["fields"]:
                widget = (
                    forms.Textarea(attrs={"rows": 4}) if spec["multiline"] else forms.TextInput()
                )
                self.fields[spec["key"]] = forms.CharField(
                    label=spec["label"],
                    initial="" if clear else spec["initial"],
                    help_text=spec["help_text"],
                    widget=widget,
                    required=False,
                    max_length=MAX_ENTRY,
                    strip=False,
                )


class WorkspaceToolForm(forms.Form):
    operation = forms.ChoiceField()
    filename = forms.ChoiceField(label="Evidence file", required=False)
    value = forms.CharField(
        label="Tool input",
        required=False,
        max_length=MAX_TOOL_INPUT,
        strip=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    key = forms.CharField(
        label="Key or shift (if required)", required=False, max_length=128, strip=False
    )

    def __init__(self, *args, workspace, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["operation"].choices = workspace["tools"]
        self.fields["filename"].choices = [
            ("", "Choose a file"),
            *((name, name) for name in workspace["files"]),
        ]
        if not workspace["files"]:
            del self.fields["filename"]
        operations = {operation for operation, _ in workspace["tools"]}
        if operations <= {"open", "sha256-file", "hex-file", "crc32"}:
            del self.fields["value"]
        if not operations & {"caesar", "vigenere", "xor", "hmac"}:
            del self.fields["key"]
