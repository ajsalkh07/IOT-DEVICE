from django.conf import settings
from django.db import models
from django.utils import timezone


class EmergencyEvent(models.Model):
    EVENT_TYPE_CHOICES = [
        ('fall_detected', 'Fall Detected'),
        ('fainting', 'Possible Fainting / Unconsciousness'),
        ('abnormal_hr', 'Abnormal Heart Rate'),
        ('low_spo2', 'Low Blood Oxygen (SpO2)'),
        ('high_temp', 'Abnormal Body Temperature'),
        ('manual_sos', 'Manual SOS Triggered'),
    ]
    SEVERITY_CHOICES = [
        ('warning', 'Warning'),
        ('critical', 'Critical'),
    ]
    STATUS_CHOICES = [
        ('active', 'Active Emergency'),
        ('acknowledged', 'Acknowledged'),
        ('resolved', 'Resolved'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='emergency_events',
    )
    device = models.ForeignKey(
        'monitoring.IoTDevice',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='emergency_events',
    )
    event_type = models.CharField(max_length=30, choices=EVENT_TYPE_CHOICES)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='critical')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    title = models.CharField(max_length=160)
    description = models.TextField()
    heart_rate_at_event = models.PositiveIntegerField(null=True, blank=True)
    spo2_at_event = models.FloatField(null=True, blank=True)
    temp_at_event = models.FloatField(null=True, blank=True)
    is_simulated = models.BooleanField(default=True)
    contacts_notified = models.JSONField(default=list)
    caregiver_notified = models.BooleanField(default=False)
    triggered_at = models.DateTimeField(default=timezone.now, db_index=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-triggered_at']

    def __str__(self):
        mode = 'SIMULATED' if self.is_simulated else 'LIVE'
        return f'[{mode}] {self.title} - {self.user.username} ({self.status})'


class Notification(models.Model):
    TYPE_CHOICES = [
        ('emergency', 'Emergency Alert'),
        ('abnormal_reading', 'Abnormal Health Reading'),
        ('device_disconnected', 'Device Disconnected'),
        ('low_battery', 'Low Battery Warning'),
        ('daily_report', 'Daily Health Report'),
        ('system', 'System Notice'),
    ]
    SEVERITY_CHOICES = [
        ('info', 'Info'),
        ('warning', 'Warning'),
        ('critical', 'Critical'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    notification_type = models.CharField(max_length=30, choices=TYPE_CHOICES)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='info')
    title = models.CharField(max_length=160)
    message = models.TextField()
    is_read = models.BooleanField(default=False, db_index=True)
    is_simulated = models.BooleanField(default=True)
    related_event = models.ForeignKey(
        EmergencyEvent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} -> {self.user.username} (read={self.is_read})'
