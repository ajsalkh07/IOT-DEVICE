from alerts.models import EmergencyEvent, Notification
from monitoring.models import IoTDevice


def healu_global_context(request):
    """Inject global HeaLU navigation badges, active device summary, and theme."""
    context = {
        'unread_notifications_count': 0,
        'recent_notifications': [],
        'active_emergency_count': 0,
        'active_emergencies': [],
        'primary_device': None,
        'healu_theme': 'navy',
        'caregiver_patients_count': 0,
    }
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return context

    user = request.user
    profile = getattr(user, 'profile', None)
    if profile:
        context['healu_theme'] = profile.theme_preference or 'navy'

    unread_qs = Notification.objects.filter(user=user, is_read=False)
    context['unread_notifications_count'] = unread_qs.count()
    context['recent_notifications'] = list(Notification.objects.filter(user=user)[:5])

    active_em_qs = EmergencyEvent.objects.filter(user=user, status='active')
    context['active_emergency_count'] = active_em_qs.count()
    context['active_emergencies'] = list(active_em_qs[:3])

    context['primary_device'] = IoTDevice.objects.filter(user=user).first()
    context['caregiver_patients_count'] = user.caregiving_for.filter(is_active=True).count()
    return context
