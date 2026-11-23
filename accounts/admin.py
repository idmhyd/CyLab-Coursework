from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CyLabUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("CyLab profile", {"fields": ("display_name", "bio", "preferred_path")}),
    )
