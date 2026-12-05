from django.contrib import admin
from .models import DailyHealthReport, HealthReading, IoTDevice


@admin.register(IoTDevice)
class IoTDeviceAdmin(admin.ModelAdmin):
    list_display = ('name', 'device_id', 'user', 'connection_status', 'battery_percentage', 'last_sync_at')
    list_filter = ('connection_status',)
    search_fields = ('device_id', 'name', 'user__username')


@admin.register(HealthReading)
class HealthReadingAdmin(admin.ModelAdmin):
    list_display = ('user', 'heart_rate', 'spo2', 'body_temperature', 'systolic_bp', 'diastolic_bp', 'status', 'is_simulated', 'recorded_at')
    list_filter = ('status', 'activity_status', 'is_simulated')


@admin.register(DailyHealthReport)
class DailyHealthReportAdmin(admin.ModelAdmin):
    list_display = ('user', 'report_date', 'avg_heart_rate', 'avg_spo2', 'health_score', 'abnormal_count')
    list_filter = ('report_date',)
