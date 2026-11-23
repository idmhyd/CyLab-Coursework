"""Shared metadata without content queries or external API calls."""

PAGE_METADATA = {
    "core:home": (
        "Learn cybersecurity — CyLab",
        "Build cybersecurity skills with five learning paths, controlled practical labs "
        "and public vulnerability information.",
    ),
    "learning:library": (
        "Challenge library — CyLab",
        "Find controlled cybersecurity labs in web security, cryptography, networking, "
        "digital forensics and OSINT.",
    ),
    "accounts:login": (
        "Log in — CyLab",
        "Log in to CyLab to practise cybersecurity labs and view your learning progress.",
    ),
    "accounts:register": (
        "Create an account — CyLab",
        "Create a CyLab account to save your completed cybersecurity labs and earned XP.",
    ),
    "accounts:profile": (
        "My profile — CyLab",
        "Your CyLab learning identity, focus, featured achievements and compact summary.",
    ),
    "accounts:edit_profile": (
        "Edit profile — CyLab",
        "Personalise your display name, biography, learning focus and featured achievements.",
    ),
    "progress:dashboard": (
        "Dashboard — CyLab",
        "Your cybersecurity learning overview, recent milestones and recommended next labs.",
    ),
    "progress:overview": (
        "My progress — CyLab",
        "Review learning-path statistics, completed labs, attempt history and achievements.",
    ),
    "progress:leaderboard": (
        "Leaderboard — CyLab",
        "CyLab learner rankings based on XP earned from completed cybersecurity labs.",
    ),
    "vulnerabilities:explorer": (
        "Vulnerability Explorer — CyLab",
        "Search public NVD vulnerability records by keyword or CVE ID, with severity "
        "scores and publication dates.",
    ),
}


def should_noindex(request):
    return (
        request.user.is_authenticated
        or request.path.startswith(("/accounts/", "/progress/", "/admin/"))
        or bool(request.GET)
        or request.method not in {"GET", "HEAD"}
    )


def site_metadata(request):
    match = request.resolver_match
    view_name = match.view_name if match else ""
    title, description = PAGE_METADATA.get(view_name, PAGE_METADATA["core:home"])
    return {
        "page_title": title,
        "page_description": description,
        "canonical_url": request.build_absolute_uri(request.path),
        "robots_directive": "noindex, nofollow" if should_noindex(request) else "index, follow",
        "current_view": view_name,
    }
