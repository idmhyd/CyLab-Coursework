from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import InvalidPage, Paginator
from django.db.models import Sum
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from progress.investigations import saved_steps
from progress.models import TerminalState
from progress.services import submit_answer
from progress.terminal import run_command

from .forms import (
    AnswerForm,
    ChallengeFilterForm,
    TerminalCommandForm,
    WorkspaceForm,
    WorkspaceToolForm,
)
from .models import Challenge, LearningPath
from .services import filter_challenges, public_challenges
from .terminal import MAX_REQUESTS
from .workspace import checks_pass, run_tool, simulate


def filter_state(request, fixed_path=None):
    filter_inputs = request.GET.copy()
    if fixed_path:
        filter_inputs["path"] = fixed_path.slug
    form = ChallengeFilterForm(filter_inputs, user=request.user, fixed_path=fixed_path)
    valid = form.is_valid()
    parameters = {}
    if valid:
        for key, value in form.cleaned_data.items():
            if value:
                parameters[key] = value.slug if key == "path" else value
    return form, parameters, valid


def listing(request, path=None):
    form, parameters, valid = filter_state(request, path)
    queryset = public_challenges(request.user)
    if valid:
        queryset = filter_challenges(queryset, form.cleaned_data)
    else:
        queryset = queryset.none()
    uncompleted = queryset.filter(completed=False) if request.user.is_authenticated else queryset
    available_xp = uncompleted.aggregate(total=Sum("xp_reward"))["total"] or 0
    paginator = Paginator(queryset, 12)
    page_number = request.GET.get("page", "1")
    if len(page_number) > 6 or not page_number.isdecimal():
        raise Http404("Invalid page.")
    try:
        page = paginator.page(page_number)
    except InvalidPage as error:
        raise Http404("Page not found.") from error
    state = {**parameters, "page": page.number, "scope": "path" if path else "library"}
    return render(
        request,
        "learning/path.html",
        {
            "page_title": f"{path.title if path else 'Challenge library'} — CyLab",
            "page_description": (
                f"Practise {path.title} with controlled CyLab exercises. {path.description}"
                if path
                else "Find controlled cybersecurity labs across five learning paths."
            ),
            "path": path,
            "filter_form": form,
            "challenges": page,
            "page_obj": page,
            "available_xp": available_xp,
            "filter_query": urlencode(parameters),
            "state_query": urlencode(state),
        },
        status=200 if valid else 400,
    )


@require_GET
def library(request):
    return listing(request)


@require_GET
def path_detail(request, slug):
    return listing(request, get_object_or_404(LearningPath, slug=slug))


def lab_context(request, challenge, form):
    _, parameters, valid = filter_state(request)
    parameters = parameters if valid else {}
    page = request.GET.get("page", "1")
    if len(page) > 6 or not page.isdecimal() or not 1 <= int(page) <= 999999:
        page = "1"
    scope = "library" if request.GET.get("scope") == "library" else "path"
    if scope == "path":
        parameters["path"] = challenge["path__slug"]
    state = {**parameters, "page": page, "scope": scope}
    back = (
        reverse("learning:library")
        if scope == "library"
        else reverse("learning:path", args=[challenge["path__slug"]])
    )
    stages = []
    if challenge["exercise_format"] == "investigation":
        for step in challenge["task_data"].get("steps", []):
            field = None
            if step["key"] in form.fields:
                field = form[step["key"]]
            stages.append(
                {
                    **step,
                    "confirmed": step["key"] in form.saved_steps,
                    "field": field,
                }
            )
    terminal = None
    if challenge["exercise_format"] == "terminal" and request.user.is_authenticated:
        terminal = TerminalState.objects.filter(
            user=request.user, challenge_id=challenge["id"]
        ).first()
    return {
        "page_title": f"{challenge['title']} — CyLab Lab",
        "page_description": challenge["description"][:160],
        "stages": stages,
        "saved_count": len(form.saved_steps),
        "total_steps": len(stages),
        "terminal": terminal,
        "command_form": TerminalCommandForm(),
        "challenge": challenge,
        "form": form,
        "state_query": urlencode(state),
        "back_url": back + "?" + urlencode({**parameters, "page": page}),
        "back_label": "Challenge library" if scope == "library" else challenge["path__title"],
        "login_next": request.path + "?" + urlencode(state),
    }


def investigation_steps(request, challenge):
    if challenge["exercise_format"] != "investigation":
        return []
    challenge_definition = Challenge.objects.only("task_data", "validation_data").get(
        pk=challenge["id"]
    )
    return saved_steps(request.user, challenge_definition)


def _completion_banner(request, result):
    if result.created:
        messages.success(request, f"Challenge completed! You earned {result.xp_awarded} XP.")
    else:
        messages.success(
            request, "Correct again. This challenge is already completed; no additional XP awarded."
        )


def _lab_redirect(challenge, context, *, clear_workspace=False):
    url = reverse("learning:challenge", args=[challenge["slug"]])
    clear = "&submitted=1" if clear_workspace else ""
    return redirect(f"{url}?{context['state_query']}{clear}#lab-feedback")


def _workspace_context(request, challenge, definition, data=None):
    workspace = challenge["task_data"]["workspace"]
    clear = data is None and challenge.get("completed") and request.GET.get("submitted") == "1"
    form = WorkspaceForm(data, workspace=workspace, clear=clear)
    tool_data = data if data is not None and data.get("action") == "tool" else None
    tools = WorkspaceToolForm(tool_data, workspace=workspace, prefix="tool")
    context = lab_context(request, challenge, AnswerForm(challenge=challenge))
    context.update(
        form=form,
        tool_form=tools,
        has_tools=bool(workspace["tools"]),
        workspace_stages=[
            {**stage, "inputs": [form[field["key"]] for field in stage["fields"]]}
            for stage in workspace["stages"]
        ],
        educational_feedback=definition["feedback"] if challenge.get("completed") else "",
    )
    return context


def _workspace_definition(challenge):
    return Challenge.objects.values_list("validation_data", flat=True).get(pk=challenge["id"])


def _preview_workspace(definition, values):
    results = []
    unlocked = True
    for stage in definition["stages"]:
        if not unlocked:
            results.append({"title": stage["title"], "locked": True})
            continue
        observations = []
        for rule in stage["rules"]:
            if not rule.get("visible"):
                continue
            try:
                value = simulate(rule, values)
                output = (
                    ("Allowed / yes" if value else "Blocked / no")
                    if isinstance(value, bool)
                    else value
                )
            except ValueError as error:
                output = str(error)
            observations.append({"label": rule["label"], "output": output})
        unlocked = checks_pass(stage, values)
        results.append({"title": stage["title"], "observations": observations, "passed": unlocked})
    return results


def _workspace_submit(request, challenge):
    definition = _workspace_definition(challenge)
    context = _workspace_context(request, challenge, definition, request.POST)
    form, tools = context["form"], context["tool_form"]
    action = request.POST.get("action")
    status = 200
    if action == "tool" and context["has_tools"]:
        if tools.is_valid():
            try:
                context["tool_output"] = (
                    run_tool(definition, **tools.cleaned_data) or "(empty result)"
                )
            except ValueError as error:
                tools.add_error(None, str(error))
        status = 400 if tools.errors else 200
    elif action in {"preview", "submit"}:
        if not form.is_valid():
            if action == "submit":
                messages.error(request, "Check the highlighted fields and try again.")
            status = 400
        elif action == "preview":
            context["workspace_results"] = _preview_workspace(definition, form.cleaned_data)
        else:
            try:
                result = submit_answer(
                    user=request.user,
                    challenge_id=challenge["id"],
                    answer=form.cleaned_data,
                )
            except Challenge.DoesNotExist as error:
                raise Http404("This workspace is no longer available.") from error
            except ValueError:
                form.add_error(None, "The workspace changed. Reload the page and try again.")
                messages.error(request, "Reload the workspace and try again.")
                status = 400
            else:
                if result.is_correct:
                    _completion_banner(request, result)
                    return _lab_redirect(challenge, context, clear_workspace=True)
                context["workspace_results"] = _preview_workspace(definition, form.cleaned_data)
                messages.error(
                    request,
                    "The workspace is incomplete. Use the evidence and stage checks, "
                    "then try again.",
                )
    else:
        return HttpResponseBadRequest("Unknown workspace action.")
    return render(request, "learning/challenge.html", context, status=status)


@require_GET
def challenge_detail(request, slug):
    challenge = get_object_or_404(public_challenges(request.user), slug=slug)
    if challenge["exercise_format"] == "workspace":
        return render(
            request,
            "learning/challenge.html",
            _workspace_context(request, challenge, _workspace_definition(challenge)),
        )
    return render(
        request,
        "learning/challenge.html",
        lab_context(
            request,
            challenge,
            AnswerForm(challenge=challenge, saved_steps=investigation_steps(request, challenge)),
        ),
    )


@login_required
@require_POST
def challenge_submit(request, slug):
    challenge = get_object_or_404(public_challenges(request.user), slug=slug)
    if challenge["exercise_format"] == "workspace":
        return _workspace_submit(request, challenge)
    form = AnswerForm(
        request.POST,
        challenge=challenge,
        saved_steps=investigation_steps(request, challenge),
        selected_stage=request.POST.get("stage"),
    )
    context = lab_context(request, challenge, form)
    if not form.is_valid():
        messages.error(request, "Check the highlighted fields and try again.")
        return render(request, "learning/challenge.html", context, status=400)
    try:
        submission_result = submit_answer(
            user=request.user,
            challenge_id=challenge["id"],
            answer=form.submission(),
            stage=form.selected_stage,
        )
    except Challenge.DoesNotExist:
        messages.error(request, "This challenge is no longer available.")
        return redirect(context["back_url"])
    except ValueError:
        form.add_error(None, "The exercise changed. Reload this page and submit every field.")
        return render(request, "learning/challenge.html", context, status=400)
    if submission_result.is_correct:
        _completion_banner(request, submission_result)
    elif submission_result.stage_correct and submission_result.steps_saved:
        confirmed_count = submission_result.steps_saved
        total_steps = context["total_steps"]
        messages.success(
            request,
            f"Stage saved — {confirmed_count}/{total_steps} findings confirmed. "
            "No XP until all stages are complete.",
        )
    else:
        messages.error(
            request, "That answer does not match. Check the exercise data and try again."
        )
        return render(request, "learning/challenge.html", context)
    return _lab_redirect(challenge, context)


@login_required
@require_POST
def terminal_command(request, slug):
    challenge = get_object_or_404(
        public_challenges(request.user), slug=slug, exercise_format="terminal"
    )
    form = TerminalCommandForm(request.POST)
    wants_json = request.headers.get("Accept") == "application/json"
    if not form.is_valid():
        if wants_json:
            return JsonResponse({"error": "Enter a command of 1–200 characters."}, status=400)
        context = lab_context(request, challenge, AnswerForm(challenge=challenge))
        context["command_form"] = form
        return render(request, "learning/challenge.html", context, status=400)
    command_budget_key = f"terminal-budget:{request.user.pk}"
    cache.add(command_budget_key, 0, timeout=60)
    try:
        request_count = cache.incr(command_budget_key)
    except ValueError:
        cache.set(command_budget_key, 1, timeout=60)
        request_count = 1
    if request_count > MAX_REQUESTS:
        if wants_json:
            response = JsonResponse(
                {"error": "Command limit reached. Wait one minute."}, status=429
            )
        else:
            context = lab_context(request, challenge, AnswerForm(challenge=challenge))
            context["command_error"] = "Command limit reached. Wait one minute."
            response = render(request, "learning/challenge.html", context, status=429)
        response["Retry-After"] = "60"
        return response
    command = form.cleaned_data["command"]
    try:
        state, output = run_command(
            user=request.user, challenge_id=challenge["id"], command=command
        )
    except Challenge.DoesNotExist:
        raise Http404("This terminal lab is no longer available.") from None
    if wants_json:
        return JsonResponse({"command": command, "output": output, "cwd": state.cwd})
    context = lab_context(request, challenge, AnswerForm(challenge=challenge))
    return redirect(reverse("learning:challenge", args=[slug]) + "?" + context["state_query"])
