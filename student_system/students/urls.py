from django.urls import path
from django.contrib.auth.views import LogoutView, PasswordChangeView, PasswordChangeDoneView

from . import views

urlpatterns = [
    path('sign-in/', views.CampusLoginView.as_view(), name='login'),
    path('sign-out/', LogoutView.as_view(), name='logout'),
    path('profile/', views.my_profile, name='my_profile'),
    path('accounts/', views.account_list, name='account_list'),
    path('accounts/add/', views.account_create, name='account_create'),
    path('password/change/', PasswordChangeView.as_view(template_name='students/password_change.html', success_url='/students/password/changed/'), name='password_change'),
    path('password/changed/', PasswordChangeDoneView.as_view(template_name='students/password_change_done.html'), name='password_change_done'),
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('courses/', views.catalog_list, {'kind': 'course'}, name='course_list'),
    path('courses/add/', views.catalog_create, {'kind': 'course'}, name='course_create'),
    path('subjects/', views.catalog_list, {'kind': 'subject'}, name='subject_list'),
    path('subjects/add/', views.catalog_create, {'kind': 'subject'}, name='subject_create'),
    path('list/', views.student_list, name='student_list'),
    path('add/', views.student_create, name='student_create'),
    path('<int:pk>/', views.student_detail, name='student_detail'),
    path('<int:pk>/edit/', views.student_update, name='student_update'),
    path('<int:pk>/delete/', views.student_delete, name='student_delete'),
    path('teachers/', views.teacher_list, name='teacher_list'),
    path('teachers/add/', views.teacher_create, name='teacher_create'),
    path('teachers/<int:pk>/', views.teacher_detail, name='teacher_detail'),
    path('teachers/<int:pk>/edit/', views.teacher_update, name='teacher_update'),
    path('teachers/<int:pk>/delete/', views.teacher_delete, name='teacher_delete'),
]
