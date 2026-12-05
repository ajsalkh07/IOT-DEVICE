from django.utils import timezone

from accounts.models import CaregiverRelationship, EmergencyContact
from alerts.models import EmergencyEvent, Notification
from monitoring.models import HealthReading, IoTDevice


EVENT_PRESETS = {
    'fall_detected': {
        'title': 'Fall Impact Detected by 6-Axis IMU',
        'description': 'Sudden high-G acceleration followed by horizontal stillness detected by MPU6050 IMU sensor.',
        'severity': 'critical',
        'default_hr': 118,
        'default_spo2': 95.5,
        'default_temp': 36.8,
    },
    'fainting': {
        'title': 'Possible Fainting / Unconsciousness Event',
        'description': 'Sudden posture drop accompanied by erratic heart rate variability and lack of movement response.',
        'severity': 'critical',
        'default_hr': 46,
        'default_spo2': 92.4,
        'default_temp': 36.4,
    },
    'abnormal_hr': {
        'title': 'Abnormal Heart Rate Threshold Exceeded',
        'description': 'Sustained heart rate anomaly outside safe resting/exertion boundaries.',
        'severity': 'critical',
        'default_hr': 142,
        'default_spo2': 96.0,
        'default_temp': 37.1,
    },
    'low_spo2': {
        'title': 'Low Blood Oxygen Saturation (SpO2) Alert',
        'description': 'Optical pulse oximeter detected SpO2 falling below safe 90% critical threshold.',
        'severity': 'critical',
        'default_hr': 106,
        'default_spo2': 88.5,
        'default_temp': 36.7,
    },
    'high_temp': {
        'title': 'Abnormal Body Temperature Alert',
        'description': 'Infrared skin temperature sensor recorded fever-range thermal elevation.',
        'severity': 'warning',
        'default_hr': 102,
        'default_spo2': 97.1,
        'default_temp': 39.2,
    },
    'manual_sos': {
        'title': 'Manual SOS Emergency Triggered',
        'description': 'User activated the emergency SOS alert button requesting immediate caregiver attention.',
        'severity': 'critical',
        'default_hr': None,
        'default_spo2': None,
        'default_temp': None,
    },
}


def trigger_emergency_event(
    user,
    event_type,
    is_simulated=True,
    device=None,
    hr=None,
    spo2=None,
    temp=None,
    custom_description=None,
):
    """Create an EmergencyEvent, log notified contacts, and dispatch caregiver + user notifications."""
    preset = EVENT_PRESETS.get(event_type, EVENT_PRESETS['manual_sos'])
    if device is None:
        device = IoTDevice.objects.filter(user=user, connection_status='connected').first() or IoTDevice.objects.filter(user=user).first()

    latest_reading = HealthReading.objects.filter(user=user).first()

    final_hr = hr if hr is not None else (preset['default_hr'] or (latest_reading.heart_rate if latest_reading else 88))
    final_spo2 = spo2 if spo2 is not None else (preset['default_spo2'] or (latest_reading.spo2 if latest_reading else 97.5))
    final_temp = temp if temp is not None else (preset['default_temp'] or (latest_reading.body_temperature if latest_reading else 36.8))

    prefix = '[SIMULATED] ' if is_simulated else ''
    title = f"{prefix}{preset['title']}"
    description = custom_description or preset['description']

    contacts = list(EmergencyContact.objects.filter(user=user, notify_on_emergency=True))
    contacts_payload = [
        {
            'name': c.name,
            'relationship': c.relationship,
            'phone': c.phone,
            'email': c.email,
            'channel': 'Simulated Emergency Dispatch' if is_simulated else 'In-App Emergency Dispatch',
        }
        for c in contacts
    ]

    caregiver_links = list(
        CaregiverRelationship.objects.filter(patient=user, is_active=True).select_related('caregiver')
    )
    caregiver_notified = len(caregiver_links) > 0

    event = EmergencyEvent.objects.create(
        user=user,
        device=device,
        event_type=event_type,
        severity=preset['severity'],
        status='active',
        title=title,
        description=description,
        heart_rate_at_event=final_hr,
        spo2_at_event=final_spo2,
        temp_at_event=final_temp,
        is_simulated=is_simulated,
        contacts_notified=contacts_payload,
        caregiver_notified=caregiver_notified,
        triggered_at=timezone.now(),
    )

    # Also log a corresponding HealthReading if this was a sensor simulation
    if is_simulated and event_type != 'manual_sos':
        r_status, _ = HealthReading.evaluate_vitals(final_hr, final_spo2, final_temp)
        HealthReading.objects.create(
            user=user,
            device=device,
            heart_rate=final_hr,
            spo2=final_spo2,
            body_temperature=final_temp,
            systolic_bp=latest_reading.systolic_bp if latest_reading else 122,
            diastolic_bp=latest_reading.diastolic_bp if latest_reading else 80,
            steps=latest_reading.steps if latest_reading else 3200,
            activity_status='resting',
            status=r_status,
            is_simulated=True,
            notes=f'Triggered during {preset["title"]}',
            recorded_at=timezone.now(),
        )

    # User notification
    Notification.objects.create(
        user=user,
        notification_type='emergency',
        severity=preset['severity'],
        title=title,
        message=(
            f'{description} Vitals snapshot: {final_hr} BPM, {final_spo2}% SpO2, {final_temp}°C. '
            f'{len(contacts_payload)} emergency contact(s) displayed & {len(caregiver_links)} caregiver(s) notified.'
        ),
        is_simulated=is_simulated,
        related_event=event,
    )

    # Caregiver notifications
    patient_name = user.get_full_name() or user.username
    for link in caregiver_links:
        Notification.objects.create(
            user=link.caregiver,
            notification_type='emergency',
            severity=preset['severity'],
            title=f'{prefix}Caregiver Alert: {patient_name} — {event.get_event_type_display()}',
            message=(
                f'{patient_name} triggered "{preset["title"]}". '
                f'Vitals at event: HR {final_hr} BPM, SpO2 {final_spo2}%, Temp {final_temp}°C.'
            ),
            is_simulated=is_simulated,
            related_event=event,
        )

    return event, contacts_payload, [
        {'username': l.caregiver.username, 'name': l.caregiver.get_full_name() or l.caregiver.username}
        for l in caregiver_links
    ]
