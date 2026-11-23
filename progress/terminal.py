from django.db import transaction

from learning.models import Challenge
from learning.terminal import MAX_COMMAND, MAX_HISTORY, MAX_OUTPUT, execute

from .models import TerminalState


@transaction.atomic
def run_command(*, user, challenge_id, command):
    if not user.is_authenticated or not user.is_active:
        raise ValueError("An active authenticated user is required.")
    if not isinstance(command, str) or not command.strip() or len(command) > MAX_COMMAND:
        raise ValueError("Enter a command of 1–200 characters.")
    # Use the same lock as answer submissions so simultaneous commands cannot lose history.
    challenge = Challenge.objects.select_for_update().get(
        pk=challenge_id, is_published=True, exercise_format=Challenge.Format.TERMINAL
    )
    state, _ = TerminalState.objects.get_or_create(user=user, challenge=challenge)
    try:
        current_directory, output = execute(challenge.terminal_data, state.cwd, command)
    except ValueError:
        current_directory = "/"
        output = "This virtual filesystem is unavailable. Try another lab."
    output = output[:MAX_OUTPUT]
    state.cwd = current_directory
    recent_history = state.history[-(MAX_HISTORY - 1) :]
    recent_history.append({"command": command, "output": output})
    state.history = recent_history
    state.save()
    return state, output
