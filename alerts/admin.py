from django.contrib import admin
from .models import EmergencyEvent, Notification


@admin.register(EmergencyEvent)
class EmergencyEventAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'event_type', 'severity', 'status', 'is_simulated', 'triggered_at')
    list_filter = ('event_type', 'severity', 'status', 'is_simulated')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'notification_type', 'severity', 'is_read', 'is_simulated', 'created_at')
    list_filter = ('notification_type', 'severity', 'is_read', 'is_simulated')
