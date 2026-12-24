from django.urls import path

from . import views

urlpatterns = [
    path('teacher/reviews/', views.review_queue, name='review_queue'),
    path('teacher/submissions/<int:pk>/', views.review_submission, name='review_submission'),
    path('student/submissions/<int:pk>/dispute/', views.dispute_submission, name='dispute_submission'),
    path('submissions/<int:pk>/file/', views.submission_file, name='submission_file'),
]
