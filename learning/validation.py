"""Explicit answer checks. Never executes submitted code or expressions."""

from django.contrib.auth.hashers import check_password

from .workspace import checks_pass, validate_input


def normalise_answer(answer):
    return answer.strip().casefold()


def step_keys(task_data):
    steps = task_data.get("steps", [])
    if not isinstance(steps, list) or not 2 <= len(steps) <= 5:
        return []
    keys = []
    for index, step in enumerate(steps, start=1):
        expected_key = f"step_{index}"
        if not isinstance(step, dict) or step.get("key") != expected_key:
            return []
        keys.append(step["key"])
    return keys


def validate_payload(challenge, answer):
    if challenge.exercise_format == "workspace":
        validate_input(challenge.validation_data, answer)
        return
    if challenge.exercise_format == "investigation":
        keys = step_keys(challenge.task_data)
        if not keys or not isinstance(answer, dict) or set(answer) != set(keys):
            raise ValueError("Submit every investigation step.")
        findings = answer.values()
    else:
        if not isinstance(answer, str):
            raise ValueError("Submit a text answer.")
        findings = [answer]
    for finding in findings:
        if not isinstance(finding, str) or not finding.strip() or len(finding) > 200:
            raise ValueError("Each answer must contain 1 to 200 characters.")


def hashed_text(challenge, answer):
    if not challenge.answer_hash:
        return False
    return check_password(normalise_answer(answer), challenge.answer_hash)


def hashed_choice(challenge, answer):
    choices = challenge.task_data.get("choices", [])
    allowed_answers = {normalise_answer(choice["value"]) for choice in choices}
    if normalise_answer(answer) not in allowed_answers:
        return False
    return hashed_text(challenge, answer)


def hashed_steps(challenge, answer):
    hashes = challenge.validation_data
    keys = step_keys(challenge.task_data)
    if not isinstance(hashes, dict) or set(hashes) != set(keys):
        return False
    # Evaluate all steps; provide only overall feedback, never partial answer disclosures.
    matches = []
    for key in keys:
        answer_hash = hashes[key]
        matches.append(
            bool(answer_hash) and check_password(normalise_answer(answer[key]), answer_hash)
        )
    return bool(matches) and all(matches)


def answer_is_correct(challenge, answer):
    validate_payload(challenge, answer)
    if challenge.exercise_format == "workspace":
        return all(checks_pass(stage, answer) for stage in challenge.validation_data["stages"])
    if challenge.exercise_format == "multiple_choice":
        return hashed_choice(challenge, answer)
    if challenge.exercise_format == "investigation":
        return hashed_steps(challenge, answer)
    if challenge.exercise_format in {"terminal", "forensics", "text", "decoding", "log", "http"}:
        return hashed_text(challenge, answer)
    return False
