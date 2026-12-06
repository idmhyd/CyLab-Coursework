"""Fictional, versioned training fixtures. Expected results are server-only."""

from .workspace import TOOLS


def field(key, label, initial="", help_text="", multiline=False):
    return {
        "key": key,
        "label": label,
        "initial": initial,
        "help_text": help_text,
        "multiline": multiline,
    }


def probe(label, engine, expected, *, visible=True, **case):
    return {
        "label": label,
        "engine": engine,
        "case": case,
        "expected": expected,
        "visible": visible,
    }


def finding(key, expected, *, exact=False):
    return {"field": key, "expected": expected, "exact": exact}


def stage(title, fields, rules, hint, next_hint):
    return {"title": title, "fields": fields, "rules": rules, "hints": [hint, next_hint]}


def lab(
    path, slug, title, difficulty, description, objective, stages, feedback, *, files=None, tools=()
):
    return {
        "path": path,
        "slug": slug,
        "title": title,
        "difficulty": difficulty,
        "description": description,
        "exercise_text": objective,
        "exercise_format": "workspace",
        "workspace": {
            "files": {
                name: value if isinstance(value, dict) else {"text": value}
                for name, value in (files or {}).items()
            },
            "tools": list(tools),
            "stages": stages,
            "feedback": feedback,
        },
    }


def public_workspace(workspace):
    return {
        "files": list(workspace["files"]),
        "tools": [(operation, TOOLS[operation]) for operation in workspace["tools"]],
        "stages": [
            {
                "title": stage["title"],
                "fields": stage["fields"],
                "hints": stage["hints"],
                "cases": [rule["label"] for rule in stage["rules"] if rule.get("visible")],
            }
            for stage in workspace["stages"]
        ],
    }
