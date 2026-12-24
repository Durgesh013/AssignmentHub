"""The main list of web addresses. Each app keeps its own list too."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('accounts.urls')),
    path('', include('assignments.urls')),
    path('', include('submissions.urls')),
    path('', include('grading.urls')),
    path('', include('notifications.urls')),
]
