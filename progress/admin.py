from django.contrib import admin

from .models import Attempt, Completion

admin.site.register([Attempt, Completion])
