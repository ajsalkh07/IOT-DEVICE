from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import CaregiverRelationship
from alerts.models import EmergencyEvent, Notification
from monitoring.models import HealthReading, IoTDevice
from monitoring.services.seed_service import seed_demo_accounts

User = get_user_model()


class HeaLUPlatformIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_demo_accounts()

    def test_unauthenticated_redirects_to_login(self):
        for name in [
            'monitoring:dashboard',
            'monitoring:live_monitoring',
            'monitoring:health_analysis',
            'monitoring:ai_insights',
            'monitoring:devices',
            'alerts:emergency',
            'alerts:notifications',
            'caregiver:dashboard',
            'accounts:settings',
        ]:
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302, f'{name} should redirect when logged out')

    def test_all_authenticated_pages_render_for_arjun(self):
        self.assertTrue(self.client.login(username='arjun', password='healu2026'))
        pages = [
            ('monitoring:dashboard', 200),
            ('monitoring:live_monitoring', 200),
            ('monitoring:health_analysis', 200),
            ('monitoring:ai_insights', 200),
            ('monitoring:devices', 200),
            ('alerts:emergency', 200),
            ('alerts:notifications', 200),
            ('caregiver:dashboard', 200),
            ('accounts:settings', 200),
        ]
        for url_name, expected in pages:
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, expected, f'Failed on {url_name}')

    def test_pdf_report_download(self):
        self.client.login(username='arjun', password='healu2026')
        resp = self.client.get(reverse('monitoring:download_pdf') + '?period=7d')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertTrue(resp.content.startswith(b'%PDF'))

    def test_live_reading_ingest_and_abnormal_alert(self):
        self.client.login(username='arjun', password='healu2026')
        before_count = HealthReading.objects.filter(user__username='arjun').count()
        resp = self.client.post(
            reverse('monitoring:ingest_reading_api'),
            data={
                'heart_rate': 142,
                'spo2': 89.0,
                'body_temperature': 38.2,
                'systolic_bp': 148,
                'diastolic_bp': 92,
                'steps': 5000,
                'activity_status': 'resting',
                'is_simulated': True,
            },
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['reading']['status'], 'critical')
        self.assertEqual(HealthReading.objects.filter(user__username='arjun').count(), before_count + 1)

    def test_esp32_api_key_ingest(self):
        device = IoTDevice.objects.get(device_id='HLU-ESP32-1042')
        resp = self.client.post(
            reverse('monitoring:esp32_ingest_api'),
            data={'heart_rate': 75, 'spo2': 98.5, 'body_temperature': 36.6, 'battery_percentage': 83},
            content_type='application/json',
            HTTP_X_DEVICE_API_KEY=device.api_key,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])

    def test_emergency_simulation_notifies_contacts_and_caregiver(self):
        self.client.login(username='arjun', password='healu2026')
        priya = User.objects.get(username='priya')
        priya_notifs_before = Notification.objects.filter(user=priya).count()

        resp = self.client.post(
            reverse('alerts:simulate_api'),
            data={'event_type': 'fall_detected', 'is_simulated': True},
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])
        self.assertIn('[SIMULATED]', data['event']['title'])
        self.assertGreaterEqual(len(data['contacts_notified']), 1)
        self.assertGreaterEqual(len(data['caregivers_notified']), 1)
        self.assertEqual(Notification.objects.filter(user=priya).count(), priya_notifs_before + 1)
        self.assertTrue(EmergencyEvent.objects.filter(id=data['event']['id']).exists())

    def test_caregiver_rbac_blocks_unlinked_patient(self):
        arjun = User.objects.get(username='arjun')
        outsider = User.objects.create_user(username='outsider', password='password123')
        self.client.login(username='outsider', password='password123')

        resp = self.client.get(reverse('caregiver:patient_detail', args=[arjun.id]))
        self.assertEqual(resp.status_code, 403)

        # Now test authorized caregiver Priya
        self.client.logout()
        self.client.login(username='priya', password='healu2026')
        resp_ok = self.client.get(reverse('caregiver:patient_detail', args=[arjun.id]))
        self.assertEqual(resp_ok.status_code, 200)

    def test_registration_device_actions_and_settings(self):
        resp = self.client.post(reverse('accounts:register'), {
            'username': 'newstudent',
            'first_name': 'Meera',
            'last_name': 'K',
            'email': 'meera@healu.demo',
            'role': 'both',
            'phone': '+91 98000 11111',
            'password1': 'StrongPass99!',
            'password2': 'StrongPass99!',
        })
        self.assertEqual(resp.status_code, 302)
        new_user = User.objects.get(username='newstudent')
        device = IoTDevice.objects.filter(user=new_user).first()
        self.assertIsNotNone(device)

        # Simulate device disconnect & low battery
        r1 = self.client.post(reverse('monitoring:device_action', args=[device.id]), {'action': 'toggle_connect'})
        self.assertEqual(r1.status_code, 302)
        device.refresh_from_db()
        self.assertEqual(device.connection_status, 'disconnected')

        r2 = self.client.post(reverse('monitoring:device_action', args=[device.id]), {'action': 'simulate_low_battery'})
        self.assertEqual(r2.status_code, 302)
        device.refresh_from_db()
        self.assertEqual(device.battery_percentage, 14)

        # Add emergency contact in settings
        r3 = self.client.post(reverse('accounts:settings') + '?tab=contacts', {
            'action': 'add_contact',
            'name': 'Kiran K',
            'relationship': 'Parent',
            'phone': '+91 98111 22222',
            'email': 'kiran@healu.demo',
            'is_primary': 'on',
            'notify_on_emergency': 'on',
        })
        self.assertEqual(r3.status_code, 302)
        self.assertTrue(new_user.emergency_contacts.filter(name='Kiran K', is_primary=True).exists())
