import uuid
from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('patient', 'Monitored Individual'),
        ('caregiver', 'Caregiver / Family'),
        ('both', 'Both Individual & Caregiver'),
    ]
    GENDER_CHOICES = [
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
        ('prefer_not', 'Prefer not to say'),
    ]
    BLOOD_GROUP_CHOICES = [
        ('A+', 'A+'), ('A-', 'A-'),
        ('B+', 'B+'), ('B-', 'B-'),
        ('AB+', 'AB+'), ('AB-', 'AB-'),
        ('O+', 'O+'), ('O-', 'O-'),
        ('Unknown', 'Unknown'),
    ]
    THEME_CHOICES = [
        ('navy', 'Deep Navy (Default)'),
        ('obsidian', 'Midnight Obsidian'),
        ('slate', 'Clinical Slate'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='both')
    phone = models.CharField(max_length=24, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, choices=GENDER_CHOICES, default='prefer_not')
    blood_group = models.CharField(max_length=10, choices=BLOOD_GROUP_CHOICES, default='Unknown')
    height_cm = models.FloatField(null=True, blank=True)
    weight_kg = models.FloatField(null=True, blank=True)
    medical_conditions = models.TextField(blank=True, help_text='Comma-separated conditions or notes')
    allergies = models.TextField(blank=True)
    resting_hr_baseline = models.PositiveIntegerField(default=72)
    theme_preference = models.CharField(max_length=20, choices=THEME_CHOICES, default='navy')

    # Notification preferences
    notify_emergency = models.BooleanField(default=True)
    notify_abnormal = models.BooleanField(default=True)
    notify_device = models.BooleanField(default=True)
    notify_daily_report = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.get_full_name() or self.user.username} ({self.get_role_display()})'

    @property
    def initials(self):
        first = (self.user.first_name or '').strip()[:1]
        last = (self.user.last_name or '').strip()[:1]
        if first or last:
            return f'{first}{last}'.upper()
        return self.user.username[:2].upper()

    @property
    def bmi(self):
        if self.height_cm and self.weight_kg and self.height_cm > 0:
            height_m = self.height_cm / 100.0
            return round(self.weight_kg / (height_m * height_m), 1)
        return None


class EmergencyContact(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='emergency_contacts',
    )
    name = models.CharField(max_length=120)
    relationship = models.CharField(max_length=60)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)
    is_primary = models.BooleanField(default=False)
    notify_on_emergency = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_primary', 'name']

    def __str__(self):
        return f'{self.name} ({self.relationship}) - {self.user.username}'


def generate_invite_code():
    return uuid.uuid4().hex[:10].upper()


class CaregiverRelationship(models.Model):
    ACCESS_CHOICES = [
        ('full', 'Full Health & Alerts Access'),
        ('vitals_only', 'Vitals & Daily Reports'),
        ('alerts_only', 'Emergency Alerts Only'),
    ]

    caregiver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='caregiving_for',
    )
    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='caregivers',
    )
    relationship_label = models.CharField(max_length=60, default='Family Caregiver')
    access_level = models.CharField(max_length=20, choices=ACCESS_CHOICES, default='full')
    is_active = models.BooleanField(default=True)
    invite_code = models.CharField(max_length=16, default=generate_invite_code, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('caregiver', 'patient')
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.caregiver.username} -> {self.patient.username} ({self.access_level})'
