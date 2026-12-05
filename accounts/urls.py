from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('forgot-password/', views.forgot_password_view, name='forgot_password'),
    path('settings/', views.settings_view, name='settings'),
    path('contacts/<int:pk>/delete/', views.delete_emergency_contact_view, name='delete_contact'),
    path('contacts/<int:pk>/primary/', views.set_primary_contact_view, name='primary_contact'),
]
