import json
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import CaregiverRelationship, UserProfile
from alerts.models import EmergencyEvent
from monitoring.models import DailyHealthReport, HealthReading, IoTDevice

User = get_user_model()


def _is_caregiver_enabled(user):
    profile = getattr(user, 'profile', None)
    if not profile:
        return True
    return profile.role in ('caregiver', 'both') or user.caregiving_for.filter(is_active=True).exists()


@login_required
def caregiver_dashboard_view(request):
    user = request.user

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'link_patient':
            target_username = request.POST.get('patient_username', '').strip()
            rel_label = request.POST.get('relationship_label', '').strip() or 'Family Caregiver'
            access_level = request.POST.get('access_level', 'full')
            patient = User.objects.filter(username__iexact=target_username).first()
            if not patient:
                messages.error(request, f'No user found with username "{target_username}".')
            elif patient == user:
                messages.warning(request, 'You cannot add yourself as a monitored individual.')
            else:
                CaregiverRelationship.objects.update_or_create(
                    caregiver=user,
                    patient=patient,
                    defaults={
                        'relationship_label': rel_label,
                        'access_level': access_level,
                        'is_active': True,
                    },
                )
                profile, _ = UserProfile.objects.get_or_create(user=user)
                if profile.role == 'patient':
                    profile.role = 'both'
                    profile.save(update_fields=['role'])
                messages.success(request, f'Linked {patient.get_full_name() or patient.username} to your caregiver roster.')
            return redirect('caregiver:dashboard')

        elif action == 'revoke_caregiver':
            rel_id = request.POST.get('relationship_id')
            rel = get_object_or_404(CaregiverRelationship, pk=rel_id, patient=user)
            rel.is_active = False
            rel.save(update_fields=['is_active'])
            messages.info(request, f'Revoked caregiver access for {rel.caregiver.username}.')
            return redirect('caregiver:dashboard')

    links = list(
        CaregiverRelationship.objects.filter(caregiver=user, is_active=True)
        .select_related('patient', 'patient__profile')
    )

    monitored_cards = []
    patient_ids = []
    for link in links:
        p = link.patient
        patient_ids.append(p.id)
        latest = HealthReading.objects.filter(user=p).first()
        device = IoTDevice.objects.filter(user=p).first()
        active_alerts = EmergencyEvent.objects.filter(user=p, status='active').count()
        latest_report = DailyHealthReport.objects.filter(user=p).first()
        monitored_cards.append({
            'link': link,
            'patient': p,
            'profile': getattr(p, 'profile', None),
            'latest_reading': latest if link.access_level != 'alerts_only' else None,
            'device': device,
            'active_alerts': active_alerts,
            'latest_report': latest_report if link.access_level != 'alerts_only' else None,
        })

    caregiver_alerts = EmergencyEvent.objects.filter(user_id__in=patient_ids).select_related('user')[:10]
    my_caregivers = CaregiverRelationship.objects.filter(patient=user, is_active=True).select_related('caregiver')

    return render(request, 'caregiver/dashboard.html', {
        'is_caregiver_enabled': _is_caregiver_enabled(user),
        'monitored_cards': monitored_cards,
        'caregiver_alerts': caregiver_alerts,
        'my_caregivers': my_caregivers,
    })


@login_required
def caregiver_patient_detail_view(request, patient_id):
    link = CaregiverRelationship.objects.filter(
        caregiver=request.user,
        patient_id=patient_id,
        is_active=True,
    ).select_related('patient', 'patient__profile').first()

    if not link:
        raise PermissionDenied('You do not have caregiver authorization to view this individual’s health profile.')

    patient = link.patient
    devices = IoTDevice.objects.filter(user=patient)
    events = EmergencyEvent.objects.filter(user=patient)[:20]

    readings = []
    reports = []
    chart_json = json.dumps({'labels': [], 'hr': [], 'spo2': [], 'temp': []})

    if link.access_level != 'alerts_only':
        cutoff = timezone.now() - timedelta(days=7)
        readings = list(HealthReading.objects.filter(user=patient, recorded_at__gte=cutoff)[:40])
        ordered = list(reversed(readings[:20]))
        chart_json = json.dumps({
            'labels': [timezone.localtime(r.recorded_at).strftime('%b %d %H:%M') for r in ordered],
            'hr': [r.heart_rate for r in ordered],
            'spo2': [r.spo2 for r in ordered],
            'temp': [r.body_temperature for r in ordered],
        })
        reports = DailyHealthReport.objects.filter(user=patient)[:7]

    return render(request, 'caregiver/patient_detail.html', {
        'link': link,
        'patient': patient,
        'patient_profile': getattr(patient, 'profile', None),
        'devices': devices,
        'events': events,
        'readings': readings,
        'reports': reports,
        'latest_reading': readings[0] if readings else None,
        'chart_json': chart_json,
    })
