from django.urls import path

from . import views

urlpatterns = [
    path('assignments/<int:pk>/questions/', views.question_file, name='question_file'),
    path('teacher/assignments/new/', views.create_assignment, name='create_assignment'),
    path('teacher/assignments/<int:pk>/', views.teacher_assignment, name='teacher_assignment'),
    path('teacher/assignments/<int:pk>/edit/', views.edit_assignment, name='edit_assignment'),
    path('teacher/assignments/<int:pk>/publish/', views.publish_assignment, name='publish_assignment'),
    path('student/assignments/<int:pk>/', views.student_assignment, name='student_assignment'),
]
