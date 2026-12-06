import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

if os.environ.get("RENDER_EXTERNAL_HOSTNAME") == "cylab-coursework.onrender.com":
    from .render_catalogue_release import apply_catalogue_release

    apply_catalogue_release()
