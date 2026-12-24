from django.urls import path

from . import views

urlpatterns = [
    path('submissions/<int:pk>/file/', views.submission_file, name='submission_file'),
]
