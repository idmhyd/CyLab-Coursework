# CyLab

CyLab is a cybersecurity learning platform for university coursework. It offers
five learning paths and 83 labs covering web security, cryptography,
network fundamentals, digital forensics and OSINT.

- Register, sign in and personalise your profile.
- Practise in configuration workspaces, cryptographic tools, simulated terminals and staged investigations.
- Track progress, XP, levels, achievements and streaks on the dashboard and leaderboard.
- Search for CVEs using the NVD Vulnerability Explorer.

CyLab uses Python 3.12–3.14, Django 5.2, PostgreSQL 17, Docker Compose, Django
templates, CSS and vanilla JavaScript.

## Project structure

| Path | Purpose |
| --- | --- |
| accounts/ | Authentication, profiles and avatars |
| config/ | Django settings and root URLs |
| core/ | Home page, error handling and sitemap |
| learning/ | Learning paths, lab content and answer validation |
| progress/ | Lab state, completions, XP, dashboard and leaderboard |
| vulnerabilities/ | NVD lookup and result validation |
| static/, templates/ | Styles, client-side scripts and page templates |

Migrations and tests live with the apps they cover.

## First launch on Windows

Install **Python** and Docker **Desktop**, then **start **Docker Desktop with its Linux
engine. **Run** these PowerShell commands from this project folder. The coursework
database uses port 62445 and its own Compose project and volume.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) {
    Copy-Item .env.example .env
    .\.venv\Scripts\python.exe -c "from pathlib import Path; import secrets; p=Path('.env'); s=p.read_text(encoding='utf-8'); s=s.replace('DJANGO_SECRET_KEY=', 'DJANGO_SECRET_KEY='+secrets.token_urlsafe(48), 1); s=s.replace('POSTGRES_PASSWORD=', 'POSTGRES_PASSWORD='+secrets.token_urlsafe(32), 1); p.write_text(s, encoding='utf-8')"
}
docker compose -p cylab-coursework up -d --wait
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_challenges
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8007
```

Open <http://127.0.0.1:8007/> and register. Keep the local .env and PostgreSQL
volume for subsequent launches. The NVD API key is optional.

## Populate the practical catalogue

See the [complete catalogue](docs/lab-catalogue.md) for all 83 labs and the objectives
of the 43 practical workspaces. Authenticated learners can run the tools and bounded
simulation checks, then submit their work for server validation and one-time XP.

After deploying an approved release, use its application environment to run:

```bash
python manage.py migrate --noinput
python manage.py seed_challenges
python manage.py shell -c 'from django.db.models import Count; from learning.models import Challenge; print(list(Challenge.objects.filter(is_published=True).order_by().values("path__slug").annotate(total=Count("pk")).order_by("path__slug")))'
```

The managed counts are Web Security 23, Cryptography 18, Network Fundamentals 17,
Digital Forensics 14 and OSINT Basics 11. The seed can be rerun and retains challenge
IDs, completions, XP and custom labs. Custom published labs contribute to the live
totals if present. Reset inputs reloads the supplied starting configuration without
clearing earned XP. Workspace inputs are kept during form actions, and a refresh
from the lab link starts a new workspace attempt. Stage checks do not award XP.

## Tests

With PostgreSQL running, execute these commands from the project folder.

```powershell
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
```


