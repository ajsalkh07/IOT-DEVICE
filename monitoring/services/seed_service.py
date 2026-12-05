from datetime import date, datetime, time, timedelta
import random
from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import CaregiverRelationship, EmergencyContact, UserProfile
from alerts.models import EmergencyEvent, Notification
from monitoring.models import DailyHealthReport, HealthReading, IoTDevice

User = get_user_model()


def provision_starter_device_for_user(user):
    """Give a newly registered user a simulated ESP32 starter device & baseline reading."""
    if not IoTDevice.objects.filter(user=user).exists():
        short_id = f'HLU-ESP32-{user.id:03d}{random.randint(10, 99)}'
        device = IoTDevice.objects.create(
            user=user,
            device_id=short_id,
            name='HeaLU Smart Band (Simulated)',
            device_type='HeaLU Band Pro (ESP32-S3)',
            firmware_version='v2.4.1-esp32',
            mac_address=f'A4:CF:12:8B:{user.id:02X}:4E',
            connection_status='connected',
            battery_percentage=91,
            signal_strength=-52,
            last_sync_at=timezone.now(),
        )
        device.append_history('Initial simulated device pairing complete', 'connected')
        device.save(update_fields=['connection_history'])

        HealthReading.objects.create(
            user=user,
            device=device,
            heart_rate=74,
            spo2=98.2,
            body_temperature=36.7,
            systolic_bp=118,
            diastolic_bp=76,
            steps=1240,
            activity_status='resting',
            status='normal',
            is_simulated=True,
            notes='Baseline simulated initialization reading',
            recorded_at=timezone.now(),
        )


def _generate_readings_for_user(user, device, days=14, hr_base=72, bp_sys_base=118, bp_dia_base=76):
    """Create realistic circadian IoT sensor readings over N days."""
    if HealthReading.objects.filter(user=user).exists():
        return

    rng = random.Random(f'healu-{user.username}-seed')
    now = timezone.localtime(timezone.now())
    readings_to_create = []

    for day_offset in range(days - 1, -1, -1):
        target_date = (now - timedelta(days=day_offset)).date()
        # Every 2 hours up to current time on today
        hours = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22]
        daily_steps = 0
        for h in hours:
            dt = timezone.make_aware(datetime.combine(target_date, time(h, rng.randint(5, 45))))
            if dt > now:
                continue

            if h < 6:
                activity = 'sleeping'
                hr = hr_base - rng.randint(8, 14)
                spo2 = round(rng.uniform(96.8, 98.8), 1)
                temp = round(rng.uniform(36.2, 36.6), 1)
                step_inc = rng.randint(0, 40)
            elif h in (7, 8, 17, 18):
                activity = 'active' if rng.random() > 0.35 else 'walking'
                hr = hr_base + rng.randint(18, 36)
                spo2 = round(rng.uniform(97.0, 99.4), 1)
                temp = round(rng.uniform(36.8, 37.3), 1)
                step_inc = rng.randint(900, 2100)
            else:
                activity = 'walking' if rng.random() > 0.55 else 'resting'
                hr = hr_base + rng.randint(-4, 14)
                spo2 = round(rng.uniform(96.6, 99.2), 1)
                temp = round(rng.uniform(36.5, 37.0), 1)
                step_inc = rng.randint(250, 850)

            daily_steps += step_inc
            sys_bp = bp_sys_base + rng.randint(-6, 10)
            dia_bp = bp_dia_base + rng.randint(-5, 7)

            # Inject occasional realistic anomalies for demonstration
            notes = ''
            if day_offset == 2 and h == 14:
                hr = 114
                spo2 = 94.2
                notes = 'Simulated afternoon exertion & mild SpO2 dip'
            elif day_offset == 5 and h == 20:
                temp = 37.8
                hr = 98
                notes = 'Simulated mild temperature elevation'

            status, _ = HealthReading.evaluate_vitals(hr, spo2, temp, sys_bp, dia_bp)
            readings_to_create.append(
                HealthReading(
                    user=user,
                    device=device,
                    heart_rate=hr,
                    spo2=spo2,
                    body_temperature=temp,
                    systolic_bp=sys_bp,
                    diastolic_bp=dia_bp,
                    steps=daily_steps,
                    activity_status=activity,
                    status=status,
                    is_simulated=True,
                    notes=notes,
                    recorded_at=dt,
                )
            )

    # Add a fresh reading 2 minutes ago
    fresh_hr = hr_base + 3
    fresh_spo2 = 98.4
    fresh_temp = 36.7
    fresh_status, _ = HealthReading.evaluate_vitals(fresh_hr, fresh_spo2, fresh_temp, bp_sys_base, bp_dia_base)
    readings_to_create.append(
        HealthReading(
            user=user,
            device=device,
            heart_rate=fresh_hr,
            spo2=fresh_spo2,
            body_temperature=fresh_temp,
            systolic_bp=bp_sys_base,
            diastolic_bp=bp_dia_base,
            steps=4860,
            activity_status='resting',
            status=fresh_status,
            is_simulated=True,
            notes='Latest simulated telemetry packet',
            recorded_at=now - timedelta(minutes=2),
        )
    )
    HealthReading.objects.bulk_create(readings_to_create)


def sync_daily_reports_for_user(user, days=14):
    """Aggregate HealthReading rows into DailyHealthReport objects."""
    today = timezone.localdate()
    for offset in range(days - 1, -1, -1):
        d = today - timedelta(days=offset)
        day_readings = HealthReading.objects.filter(user=user, recorded_at__date=d)
        if not day_readings.exists():
            continue

        hrs = [r.heart_rate for r in day_readings]
        spo2s = [r.spo2 for r in day_readings]
        temps = [r.body_temperature for r in day_readings]
        syss = [r.systolic_bp for r in day_readings]
        dias = [r.diastolic_bp for r in day_readings]
        abnormal_cnt = day_readings.exclude(status='normal').count()
        max_steps = max(r.steps for r in day_readings)

        avg_hr = round(sum(hrs) / len(hrs), 1)
        avg_spo2 = round(sum(spo2s) / len(spo2s), 1)
        avg_temp = round(sum(temps) / len(temps), 1)
        avg_sys = round(sum(syss) / len(syss), 1)
        avg_dia = round(sum(dias) / len(dias), 1)

        score = max(62, min(98, 95 - abnormal_cnt * 6 - (4 if avg_spo2 < 96 else 0)))
        summary = (
            f'Recorded {len(hrs)} telemetry packets on {d.strftime("%b %d, %Y")}. '
            f'Average heart rate was {avg_hr} BPM (range {min(hrs)}–{max(hrs)} BPM), '
            f'mean SpO2 {avg_spo2}%, and mean temperature {avg_temp}°C with {max_steps:,} steps.'
        )

        DailyHealthReport.objects.update_or_create(
            user=user,
            report_date=d,
            defaults={
                'avg_heart_rate': avg_hr,
                'min_heart_rate': min(hrs),
                'max_heart_rate': max(hrs),
                'avg_spo2': avg_spo2,
                'min_spo2': min(spo2s),
                'avg_temperature': avg_temp,
                'max_temperature': max(temps),
                'avg_systolic_bp': avg_sys,
                'avg_diastolic_bp': avg_dia,
                'total_steps': max_steps,
                'abnormal_count': abnormal_cnt,
                'health_score': score,
                'summary_text': summary,
                'is_ai_demo': True,
            },
        )


def seed_demo_accounts():
    """Idempotently populate realistic demo accounts, devices, readings, alerts, and caregiver links."""
    # 1. Primary Demo Patient: Arjun Mehta
    arjun, created_arjun = User.objects.get_or_create(
        username='arjun',
        defaults={
            'first_name': 'Arjun',
            'last_name': 'Mehta',
            'email': 'arjun.mehta@healu.demo',
        },
    )
    if created_arjun:
        arjun.set_password('healu2026')
        arjun.save()

    arjun_profile, _ = UserProfile.objects.get_or_create(user=arjun)
    arjun_profile.role = 'both'
    arjun_profile.phone = '+91 98450 21490'
    arjun_profile.date_of_birth = date(1999, 5, 14)
    arjun_profile.gender = 'male'
    arjun_profile.blood_group = 'O+'
    arjun_profile.height_cm = 176.0
    arjun_profile.weight_kg = 71.5
    arjun_profile.medical_conditions = 'Mild exercise-induced asthma (monitored)'
    arjun_profile.allergies = 'Dust pollen'
    arjun_profile.resting_hr_baseline = 70
    arjun_profile.save()

    # 2. Secondary Monitored Individual: Ramesh Nair (senior citizen monitored by Priya)
    ramesh, created_ramesh = User.objects.get_or_create(
        username='ramesh',
        defaults={
            'first_name': 'Ramesh',
            'last_name': 'Nair',
            'email': 'ramesh.nair@healu.demo',
        },
    )
    if created_ramesh:
        ramesh.set_password('healu2026')
        ramesh.save()

    ramesh_profile, _ = UserProfile.objects.get_or_create(user=ramesh)
    ramesh_profile.role = 'patient'
    ramesh_profile.phone = '+91 98450 77812'
    ramesh_profile.date_of_birth = date(1958, 11, 2)
    ramesh_profile.gender = 'male'
    ramesh_profile.blood_group = 'B+'
    ramesh_profile.height_cm = 169.0
    ramesh_profile.weight_kg = 74.0
    ramesh_profile.medical_conditions = 'Stage 1 Hypertension, Nocturnal SpO2 monitoring'
    ramesh_profile.allergies = 'Penicillin'
    ramesh_profile.resting_hr_baseline = 76
    ramesh_profile.save()

    # 3. Demo Caregiver: Dr. Priya Mehta
    priya, created_priya = User.objects.get_or_create(
        username='priya',
        defaults={
            'first_name': 'Priya',
            'last_name': 'Mehta',
            'email': 'priya.caregiver@healu.demo',
        },
    )
    if created_priya:
        priya.set_password('healu2026')
        priya.save()

    priya_profile, _ = UserProfile.objects.get_or_create(user=priya)
    priya_profile.role = 'caregiver'
    priya_profile.phone = '+91 98450 99011'
    priya_profile.blood_group = 'A+'
    priya_profile.save()

    # Caregiver relationships
    CaregiverRelationship.objects.get_or_create(
        caregiver=priya,
        patient=arjun,
        defaults={'relationship_label': 'Primary Family Caregiver', 'access_level': 'full'},
    )
    CaregiverRelationship.objects.get_or_create(
        caregiver=priya,
        patient=ramesh,
        defaults={'relationship_label': 'Attending Caregiver', 'access_level': 'full'},
    )
    # Give Arjun caregiver visibility for Ramesh too (since role='both') for smooth demo
    CaregiverRelationship.objects.get_or_create(
        caregiver=arjun,
        patient=ramesh,
        defaults={'relationship_label': 'Family Guardian', 'access_level': 'full'},
    )

    # Emergency Contacts
    if not EmergencyContact.objects.filter(user=arjun).exists():
        EmergencyContact.objects.create(
            user=arjun,
            name='Dr. Priya Mehta',
            relationship='Sister / Primary Caregiver',
            phone='+91 98450 99011',
            email='priya.caregiver@healu.demo',
            is_primary=True,
        )
        EmergencyContact.objects.create(
            user=arjun,
            name='Suresh Mehta',
            relationship='Father',
            phone='+91 98450 11223',
            email='suresh.mehta@healu.demo',
            is_primary=False,
        )

    if not EmergencyContact.objects.filter(user=ramesh).exists():
        EmergencyContact.objects.create(
            user=ramesh,
            name='Dr. Priya Mehta',
            relationship='Caregiver',
            phone='+91 98450 99011',
            email='priya.caregiver@healu.demo',
            is_primary=True,
        )

    # IoT Devices
    arjun_band, _ = IoTDevice.objects.get_or_create(
        device_id='HLU-ESP32-1042',
        defaults={
            'user': arjun,
            'name': 'HeaLU Band Pro S3',
            'device_type': 'HeaLU Band Pro (ESP32-S3)',
            'firmware_version': 'v2.4.1-esp32',
            'mac_address': 'A4:CF:12:8B:19:4E',
            'connection_status': 'connected',
            'battery_percentage': 86,
            'signal_strength': -51,
            'connection_history': [
                {'timestamp': 'Today 09:12:04', 'event': 'Telemetry heartbeat synchronized', 'status': 'connected', 'battery': 86},
                {'timestamp': 'Today 06:00:11', 'event': 'Sleep-to-wake profile switched', 'status': 'connected', 'battery': 89},
                {'timestamp': 'Yesterday 22:15:40', 'event': 'Firmware integrity check passed', 'status': 'connected', 'battery': 94},
            ],
        },
    )
    IoTDevice.objects.get_or_create(
        device_id='HLU-PATCH-2089',
        defaults={
            'user': arjun,
            'name': 'HeaLU ECG Chest Patch',
            'device_type': 'HeaLU Patch V2 (BLE 5.0)',
            'firmware_version': 'v1.9.0-ble',
            'mac_address': 'B8:27:EB:44:02:9A',
            'connection_status': 'disconnected',
            'battery_percentage': 42,
            'signal_strength': -82,
            'connection_history': [
                {'timestamp': 'Yesterday 19:30:00', 'event': 'Patch placed in charging dock', 'status': 'disconnected', 'battery': 42},
            ],
        },
    )
    ramesh_band, _ = IoTDevice.objects.get_or_create(
        device_id='HLU-GUARD-3011',
        defaults={
            'user': ramesh,
            'name': 'HeaLU Guardian Wristband',
            'device_type': 'HeaLU Guardian (ESP32 + IMU)',
            'firmware_version': 'v2.4.1-esp32',
            'mac_address': 'C0:49:EF:11:7C:3D',
            'connection_status': 'connected',
            'battery_percentage': 74,
            'signal_strength': -58,
            'connection_history': [
                {'timestamp': 'Today 08:45:19', 'event': 'Morning vitals batch uploaded', 'status': 'connected', 'battery': 74},
            ],
        },
    )

    _generate_readings_for_user(arjun, arjun_band, days=14, hr_base=72, bp_sys_base=118, bp_dia_base=76)
    _generate_readings_for_user(ramesh, ramesh_band, days=14, hr_base=78, bp_sys_base=134, bp_dia_base=84)

    sync_daily_reports_for_user(arjun, days=14)
    sync_daily_reports_for_user(ramesh, days=14)

    # Sample historical emergency events & notifications
    if not EmergencyEvent.objects.filter(user=arjun).exists():
        now = timezone.now()
        ev1 = EmergencyEvent.objects.create(
            user=arjun,
            device=arjun_band,
            event_type='abnormal_hr',
            severity='warning',
            status='resolved',
            title='[SIMULATED] Elevated Heart Rate During Exertion',
            description='Simulated tachycardia spike detected at 114 BPM with borderline SpO2 94.2%. Auto-recovered within 8 minutes.',
            heart_rate_at_event=114,
            spo2_at_event=94.2,
            temp_at_event=37.0,
            is_simulated=True,
            contacts_notified=[{'name': 'Dr. Priya Mehta', 'phone': '+91 98450 99011', 'channel': 'In-App Simulated Alert'}],
            caregiver_notified=True,
            triggered_at=now - timedelta(days=2, hours=3),
            resolved_at=now - timedelta(days=2, hours=2, minutes=45),
        )
        Notification.objects.create(
            user=arjun,
            notification_type='abnormal_reading',
            severity='warning',
            title='[SIMULATED] Elevated Heart Rate Detected',
            message='Heart rate reached 114 BPM while SpO2 dipped to 94.2%. Caregiver notification logged.',
            is_read=True,
            is_simulated=True,
            related_event=ev1,
        )
        Notification.objects.create(
            user=arjun,
            notification_type='daily_report',
            severity='info',
            title='Daily Health Summary Ready',
            message='Yesterday’s telemetry summary is available with a Health Score of 93/100.',
            is_read=False,
            is_simulated=True,
        )
        Notification.objects.create(
            user=arjun,
            notification_type='low_battery',
            severity='warning',
            title='[SIMULATED] ECG Chest Patch Battery at 42%',
            message='HeaLU ECG Chest Patch (HLU-PATCH-2089) was disconnected with 42% battery remaining.',
            is_read=False,
            is_simulated=True,
        )
        Notification.objects.create(
            user=priya,
            notification_type='daily_report',
            severity='info',
            title='Caregiver Digest: 2 Linked Profiles Active',
            message='Arjun Mehta and Ramesh Nair devices synced successfully today.',
            is_read=False,
            is_simulated=True,
        )

    if not EmergencyEvent.objects.filter(user=ramesh).exists():
        now = timezone.now()
        ev_r = EmergencyEvent.objects.create(
            user=ramesh,
            device=ramesh_band,
            event_type='low_spo2',
            severity='warning',
            status='acknowledged',
            title='[SIMULATED] Borderline Nocturnal SpO2 Dip',
            description='Simulated nocturnal oxygen saturation dipped to 93.1% for 4 minutes. Caregiver alerted.',
            heart_rate_at_event=84,
            spo2_at_event=93.1,
            temp_at_event=36.6,
            is_simulated=True,
            contacts_notified=[{'name': 'Dr. Priya Mehta', 'phone': '+91 98450 99011', 'channel': 'In-App Caregiver Feed'}],
            caregiver_notified=True,
            triggered_at=now - timedelta(hours=7),
            acknowledged_at=now - timedelta(hours=6, minutes=40),
        )
        Notification.objects.create(
            user=priya,
            notification_type='abnormal_reading',
            severity='warning',
            title='[SIMULATED] Ramesh Nair: SpO2 93.1% Alert',
            message='Simulated nocturnal SpO2 dip recorded on HeaLU Guardian Wristband.',
            is_read=False,
            is_simulated=True,
            related_event=ev_r,
        )
