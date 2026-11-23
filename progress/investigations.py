"""Only validated step identifiers persist; raw submitted findings never do."""

import hashlib
import json

from django.contrib.auth.hashers import check_password

from learning.validation import normalise_answer, step_keys

from .models import Completion, InvestigationProgress


def definition_digest(challenge):
    # Stable key order keeps the fingerprint unchanged if only JSON ordering changes.
    encoded_definition = json.dumps(challenge.validation_data, sort_keys=True).encode()
    return hashlib.sha256(encoded_definition).hexdigest()


def saved_steps(user, challenge):
    if not user.is_authenticated:
        return []
    progress = InvestigationProgress.objects.filter(user=user, challenge=challenge).first()
    if progress is None:
        if Completion.objects.filter(user=user, challenge=challenge).exists():
            return step_keys(challenge.task_data)
        return []
    if not isinstance(progress.completed_steps, list):
        return []
    # A new answer definition requires the findings to be checked again.
    if progress.definition_digest != definition_digest(challenge):
        return []
    keys = step_keys(challenge.task_data)
    return [key for key in keys if key in progress.completed_steps]


def validate_findings(challenge, answer, previously_confirmed_steps, stage=None):
    ordered_step_keys = step_keys(challenge.task_data)
    answer_hashes = challenge.validation_data
    all_steps = set(ordered_step_keys)
    if (
        not ordered_step_keys
        or not isinstance(answer_hashes, dict)
        or set(answer_hashes) != all_steps
    ):
        raise ValueError("The investigation configuration is unavailable.")
    if not isinstance(answer, dict) or not answer:
        raise ValueError("Provide a finding.")
    submitted_steps = set(answer)
    if stage is not None:
        if stage not in ordered_step_keys:
            raise ValueError("Unknown stage.")
        valid_submission = submitted_steps == {stage}
    else:
        remaining_steps = all_steps - set(previously_confirmed_steps)
        valid_submission = submitted_steps == remaining_steps or submitted_steps == all_steps
    if not valid_submission:
        raise ValueError("Submit every remaining finding or one named stage.")
    for finding in answer.values():
        if not isinstance(finding, str) or not finding.strip() or len(finding) > 200:
            raise ValueError("Each finding must contain 1–200 characters.")
    matches = {}
    for key, finding in answer.items():
        answer_hash = answer_hashes[key]
        matches[key] = (
            isinstance(answer_hash, str)
            and bool(answer_hash)
            and check_password(normalise_answer(finding), answer_hash)
        )
    confirmed_steps = [
        key for key in ordered_step_keys if key in previously_confirmed_steps or matches.get(key)
    ]
    submitted_findings_correct = all(matches.values())
    investigation_complete = (
        len(confirmed_steps) == len(ordered_step_keys) and submitted_findings_correct
    )
    return confirmed_steps, investigation_complete, submitted_findings_correct
