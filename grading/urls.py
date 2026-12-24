from django.urls import path

from . import views

urlpatterns = [
    path('teacher/submissions/<int:pk>/marks/', views.grade_submission, name='grade_submission'),
    path('teacher/assignments/<int:pk>/publish-marks/', views.publish_marks, name='publish_marks'),
    path('teacher/assignments/<int:pk>/marks.csv', views.export_marks, name='export_marks'),
    path('student/marks/', views.student_marks, name='student_marks'),
]
