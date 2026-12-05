from django.urls import path
from . import views

app_name = 'alerts'

urlpatterns = [
    path('emergency/', views.emergency_center_view, name='emergency'),
    path('api/simulate/', views.simulate_emergency_api, name='simulate_api'),
    path('emergency/<int:pk>/status/', views.update_emergency_status_view, name='update_status'),
    path('notifications/', views.notifications_center_view, name='notifications'),
    path('notifications/<int:pk>/read/', views.mark_notification_read_view, name='mark_read'),
    path('notifications/read-all/', views.mark_all_notifications_read_view, name='mark_all_read'),
    path('notifications/<int:pk>/delete/', views.delete_notification_view, name='delete_notification'),
]
