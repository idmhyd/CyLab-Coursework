from django.contrib import admin

from .models import Challenge, LearningPath

admin.site.register([LearningPath, Challenge])
