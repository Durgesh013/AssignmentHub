from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import Group

from .models import User

# We use roles instead of Django's permission groups.
admin.site.unregister(Group)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ('username', 'first_name', 'last_name', 'role', 'is_active')
    list_filter = ('role', 'is_active')
    filter_horizontal = ()
    # Staff and superuser boxes are left out because the role controls them.
    fieldsets = (
        (None, {'fields': ('username', 'password', 'role', 'is_active')}),
        ('Personal details', {'fields': ('first_name', 'last_name', 'email')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ('AssignmentHub', {'fields': ('role', 'first_name', 'last_name', 'email')}),
    )
