import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


def default_sensors_status():
    return {
        'heart_rate_ppg': {'status': 'active', 'label': 'MAX30102 PPG Heart Rate'},
        'spo2_oximeter': {'status': 'active', 'label': 'Pulse Oximeter (SpO2)'},
        'temperature_ir': {'status': 'active', 'label': 'MLX90614 Skin Temp'},
        'imu_fall': {'status': 'active', 'label': 'MPU6050 6-Axis Fall IMU'},
        'bp_estimator': {'status': 'active', 'label': 'BP Oscillometric Estimator'},
    }


def generate_device_api_key():
    return f'hlu_{uuid.uuid4().hex[:24]}'


class IoTDevice(models.Model):
    CONNECTION_CHOICES = [
        ('connected', 'Connected'),
        ('disconnected', 'Disconnected'),
        ('syncing', 'Syncing'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='iot_devices',
    )
    device_id = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=100)
    device_type = models.CharField(max_length=80, default='HeaLU Band Pro (ESP32-S3)')
    firmware_version = models.CharField(max_length=32, default='v2.4.1-esp32')
    mac_address = models.CharField(max_length=24, blank=True)
    connection_status = models.CharField(max_length=20, choices=CONNECTION_CHOICES, default='connected')
    battery_percentage = models.PositiveIntegerField(default=88)
    signal_strength = models.IntegerField(default=-54, help_text='RSSI in dBm')
    sensors_status = models.JSONField(default=default_sensors_status)
    connection_history = models.JSONField(default=list)
    api_key = models.CharField(max_length=64, default=generate_device_api_key, editable=False)
    last_sync_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-last_sync_at', '-created_at']

    def __str__(self):
        return f'{self.name} ({self.device_id})'

    def append_history(self, event_label, status_str):
        history = list(self.connection_history or [])
        history.insert(0, {
            'timestamp': timezone.localtime(timezone.now()).strftime('%Y-%m-%d %H:%M:%S'),
            'event': event_label,
            'status': status_str,
            'battery': self.battery_percentage,
        })
        self.connection_history = history[:25]


class HealthReading(models.Model):
    ACTIVITY_CHOICES = [
        ('resting', 'Resting'),
        ('walking', 'Walking'),
        ('active', 'Active Exercise'),
        ('sleeping', 'Sleeping'),
    ]
    STATUS_CHOICES = [
        ('normal', 'Normal'),
        ('warning', 'Warning'),
        ('critical', 'Critical'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='health_readings',
    )
    device = models.ForeignKey(
        IoTDevice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='readings',
    )
    heart_rate = models.PositiveIntegerField(help_text='BPM')
    spo2 = models.FloatField(help_text='Blood oxygen %')
    body_temperature = models.FloatField(help_text='Celsius')
    systolic_bp = models.PositiveIntegerField(default=118)
    diastolic_bp = models.PositiveIntegerField(default=76)
    steps = models.PositiveIntegerField(default=0)
    activity_status = models.CharField(max_length=20, choices=ACTIVITY_CHOICES, default='resting')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='normal')
    is_simulated = models.BooleanField(default=True)
    notes = models.CharField(max_length=255, blank=True)
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at']

    def __str__(self):
        return f'{self.user.username} | HR:{self.heart_rate} SpO2:{self.spo2}% Temp:{self.body_temperature}C ({self.status})'

    @staticmethod
    def evaluate_vitals(heart_rate, spo2, body_temperature, systolic_bp=120, diastolic_bp=80):
        """Classify reading severity and return (status, list_of_reasons)."""
        reasons = []
        severity = 'normal'

        if heart_rate < 45 or heart_rate > 135:
            severity = 'critical'
            reasons.append(f'Critical heart rate ({heart_rate} BPM)')
        elif heart_rate < 55 or heart_rate > 105:
            if severity != 'critical':
                severity = 'warning'
            reasons.append(f'Elevated/low heart rate ({heart_rate} BPM)')

        if spo2 < 90:
            severity = 'critical'
            reasons.append(f'Critically low SpO2 ({spo2:.1f}%)')
        elif spo2 < 95:
            if severity != 'critical':
                severity = 'warning'
            reasons.append(f'Borderline SpO2 ({spo2:.1f}%)')

        if body_temperature >= 39.0 or body_temperature < 35.0:
            severity = 'critical'
            reasons.append(f'Critical body temperature ({body_temperature:.1f}°C)')
        elif body_temperature >= 37.6 or body_temperature < 35.8:
            if severity != 'critical':
                severity = 'warning'
            reasons.append(f'Abnormal body temperature ({body_temperature:.1f}°C)')

        if systolic_bp >= 160 or diastolic_bp >= 100:
            severity = 'critical'
            reasons.append(f'High blood pressure ({systolic_bp}/{diastolic_bp} mmHg)')
        elif systolic_bp >= 140 or diastolic_bp >= 90:
            if severity != 'critical':
                severity = 'warning'
            reasons.append(f'Elevated blood pressure ({systolic_bp}/{diastolic_bp} mmHg)')

        return severity, reasons


class DailyHealthReport(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='daily_reports',
    )
    report_date = models.DateField(db_index=True)
    avg_heart_rate = models.FloatField(default=72.0)
    min_heart_rate = models.PositiveIntegerField(default=60)
    max_heart_rate = models.PositiveIntegerField(default=98)
    avg_spo2 = models.FloatField(default=98.0)
    min_spo2 = models.FloatField(default=96.0)
    avg_temperature = models.FloatField(default=36.7)
    max_temperature = models.FloatField(default=37.1)
    avg_systolic_bp = models.FloatField(default=118.0)
    avg_diastolic_bp = models.FloatField(default=76.0)
    total_steps = models.PositiveIntegerField(default=0)
    abnormal_count = models.PositiveIntegerField(default=0)
    health_score = models.PositiveIntegerField(default=92)
    summary_text = models.TextField(blank=True)
    ai_insights_text = models.TextField(blank=True)
    is_ai_demo = models.BooleanField(default=True)
    generated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'report_date')
        ordering = ['-report_date']

    def __str__(self):
        return f'{self.user.username} Report {self.report_date} (Score: {self.health_score})'
