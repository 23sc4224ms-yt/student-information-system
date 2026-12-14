from django.urls import include, path
from django.contrib.auth.views import LogoutView

from . import views

urlpatterns = [
    path('sign-in/', views.CampusLoginView.as_view(), name='login'),
    path('sign-out/', LogoutView.as_view(), name='logout'),
    path('profile/', views.my_profile, name='my_profile'),
    path('accounts/', views.account_list, name='account_list'),
    path('accounts/add/', views.account_create, name='account_create'),
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('courses/', views.academic_list, {'kind': 'course'}, name='course_list'),
    path('courses/add/', views.academic_create, {'kind': 'course'}, name='course_create'),
    path('subjects/', views.academic_list, {'kind': 'subject'}, name='subject_list'),
    path('subjects/add/', views.academic_create, {'kind': 'subject'}, name='subject_create'),
    path('list/', views.student_list, name='student_list'),
    path('add/', views.student_form, name='student_create'),
    path('<int:pk>/', views.student_detail, name='student_detail'),
    path('<int:pk>/edit/', views.student_form, name='student_update'),
    path('<int:pk>/delete/', views.student_delete, name='student_delete'),
    path('teachers/', include('teacher.urls')),
]
