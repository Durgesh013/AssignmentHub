from django.urls import path

from . import views

urlpatterns = [
    path('student/notices/<int:pk>/dismiss/', views.dismiss_notice, name='dismiss_notice'),
]
