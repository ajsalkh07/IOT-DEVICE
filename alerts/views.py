import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import CaregiverRelationship, EmergencyContact
from alerts.models import EmergencyEvent, Notification
from alerts.services import EVENT_PRESETS, trigger_emergency_event


@login_required
def emergency_center_view(request):
    user = request.user
    active_events = EmergencyEvent.objects.filter(user=user, status='active')
    event_history = EmergencyEvent.objects.filter(user=user)[:30]
    contacts = EmergencyContact.objects.filter(user=user)
    caregivers = CaregiverRelationship.objects.filter(patient=user, is_active=True).select_related('caregiver')

    return render(request, 'alerts/emergency.html', {
        'active_events': active_events,
        'event_history': event_history,
        'contacts': contacts,
        'caregivers': caregivers,
        'event_presets': EVENT_PRESETS,
    })


@login_required
@require_POST
def simulate_emergency_api(request):
    try:
        data = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except json.JSONDecodeError:
        data = request.POST

    event_type = data.get('event_type', 'fall_detected')
    if event_type not in EVENT_PRESETS:
        return JsonResponse({'error': 'Invalid emergency event type'}, status=400)

    is_simulated = data.get('is_simulated', True)
    if isinstance(is_simulated, str):
        is_simulated = is_simulated.lower() != 'false'

    hr = data.get('heart_rate')
    spo2 = data.get('spo2')
    temp = data.get('body_temperature')

    event, contacts_payload, caregivers_notified = trigger_emergency_event(
        user=request.user,
        event_type=event_type,
        is_simulated=is_simulated,
        hr=int(hr) if hr not in (None, '') else None,
        spo2=float(spo2) if spo2 not in (None, '') else None,
        temp=float(temp) if temp not in (None, '') else None,
        custom_description=data.get('description'),
    )

    return JsonResponse({
        'ok': True,
        'event': {
            'id': event.id,
            'title': event.title,
            'description': event.description,
            'event_type': event.event_type,
            'event_type_display': event.get_event_type_display(),
            'severity': event.severity,
            'status': event.status,
            'is_simulated': event.is_simulated,
            'heart_rate': event.heart_rate_at_event,
            'spo2': event.spo2_at_event,
            'temperature': event.temp_at_event,
            'triggered_at': timezone.localtime(event.triggered_at).strftime('%Y-%m-%d %H:%M:%S'),
        },
        'contacts_notified': contacts_payload,
        'caregivers_notified': caregivers_notified,
    })


@login_required
@require_POST
def update_emergency_status_view(request, pk):
    event = get_object_or_404(EmergencyEvent, pk=pk, user=request.user)
    new_status = request.POST.get('status')
    if new_status == 'acknowledged':
        event.status = 'acknowledged'
        event.acknowledged_at = timezone.now()
        event.save(update_fields=['status', 'acknowledged_at'])
        messages.info(request, f'Emergency "{event.title}" acknowledged.')
    elif new_status == 'resolved':
        event.status = 'resolved'
        event.resolved_at = timezone.now()
        if not event.acknowledged_at:
            event.acknowledged_at = event.resolved_at
        event.save(update_fields=['status', 'acknowledged_at', 'resolved_at'])
        messages.success(request, f'Emergency "{event.title}" marked as resolved.')

    next_url = request.POST.get('next') or 'alerts:emergency'
    return redirect(next_url)


@login_required
def notifications_center_view(request):
    filter_type = request.GET.get('filter', 'all')
    qs = Notification.objects.filter(user=request.user)

    if filter_type == 'unread':
        qs = qs.filter(is_read=False)
    elif filter_type in ('emergency', 'abnormal_reading', 'device_disconnected', 'low_battery', 'daily_report'):
        qs = qs.filter(notification_type=filter_type)

    notifications = qs[:60]
    unread_count = Notification.objects.filter(user=request.user, is_read=False).count()

    return render(request, 'alerts/notifications.html', {
        'notifications': notifications,
        'filter_type': filter_type,
        'unread_count': unread_count,
    })


@login_required
@require_POST
def mark_notification_read_view(request, pk):
    notif = get_object_or_404(Notification, pk=pk, user=request.user)
    notif.is_read = True
    notif.save(update_fields=['is_read'])
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True})
    return redirect('alerts:notifications')


@login_required
@require_POST
def mark_all_notifications_read_view(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    messages.success(request, 'All notifications marked as read.')
    return redirect('alerts:notifications')


@login_required
@require_POST
def delete_notification_view(request, pk):
    notif = get_object_or_404(Notification, pk=pk, user=request.user)
    notif.delete()
    return redirect('alerts:notifications')
