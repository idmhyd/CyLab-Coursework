from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from progress.services import personal_summary

from .forms import ProfileForm, RegistrationForm


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:profile")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("accounts:profile")
    return render(request, "accounts/register.html", {"form": form})


@login_required
@require_GET
def profile(request):
    summary = personal_summary(request.user, include_recommendations=False)
    name = request.user.display_name or request.user.username
    summary.update(
        profile_name=name,
        profile_initials="".join(word[0] for word in name.split()[:2]).upper(),
        featured_achievements=[
            badge
            for badge in summary["unlocked_achievements"]
            if badge["key"] in request.user.featured_achievements
        ][:3],
    )
    return render(request, "accounts/profile.html", summary)


@login_required
@require_http_methods(["GET", "POST"])
def edit_profile(request):
    summary = personal_summary(request.user, include_recommendations=False)
    form = ProfileForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=request.user,
        achievements=summary["unlocked_achievements"],
    )
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        fields = list(ProfileForm.Meta.fields)
        if form.cleaned_data["remove_avatar"]:
            user.avatar_data = b""
            fields.append("avatar_data")
        elif form.cleaned_data["avatar_file"] is not None:
            user.avatar_data = form.cleaned_data["avatar_file"]
            fields.append("avatar_data")
        # Update preferences only, without overwriting concurrent account/auth changes.
        user.save(update_fields=fields)
        messages.success(request, "Your profile has been updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/edit_profile.html", {"form": form})


@login_required
@require_GET
def avatar(request):
    if not request.user.avatar_data:
        raise Http404("No profile photo.")
    response = HttpResponse(bytes(request.user.avatar_data), content_type="image/jpeg")
    response["Content-Disposition"] = 'inline; filename="avatar.jpg"'
    return response
