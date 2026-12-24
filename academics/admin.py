from django.contrib import admin

from .models import ClassGroup, Enrollment, Subject, TeachingAssignment


class TeachingAssignmentInline(admin.TabularInline):
    model = TeachingAssignment
    autocomplete_fields = ('subject', 'teacher')
    extra = 1


class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    autocomplete_fields = ('student',)
    extra = 1


@admin.register(ClassGroup)
class ClassGroupAdmin(admin.ModelAdmin):
    """A class page also lets you set its teachers and students."""

    list_display = ('name', 'academic_year')
    list_filter = ('academic_year',)
    search_fields = ('name', 'academic_year')
    inlines = (TeachingAssignmentInline, EnrollmentInline)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')
    search_fields = ('code', 'name')


@admin.register(TeachingAssignment)
class TeachingAssignmentAdmin(admin.ModelAdmin):
    list_display = ('class_group', 'subject', 'teacher')
    list_filter = ('class_group', 'subject')
    autocomplete_fields = ('class_group', 'subject', 'teacher')


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'class_group')
    list_filter = ('class_group',)
    search_fields = ('student__username', 'student__first_name', 'student__last_name')
    autocomplete_fields = ('student', 'class_group')
