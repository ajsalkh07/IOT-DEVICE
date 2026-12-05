from datetime import datetime, timedelta
import json
import random

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from alerts.models import EmergencyEvent, Notification
from alerts.services import trigger_emergency_event
from monitoring.models import DailyHealthReport, HealthReading, IoTDevice
from monitoring.services.ai_insights import HealthInsightEngine
from monitoring.services.pdf_report import generate_health_report_pdf
from monitoring.services.seed_service import sync_daily_reports_for_user


@login_required
def dashboard_view(request):
    user = request.user
    latest_reading = HealthReading.objects.filter(user=user).first()
    recent_readings = list(HealthReading.objects.filter(user=user)[:12])
    recent_readings.reverse()

    device = IoTDevice.objects.filter(user=user, connection_status='connected').first() or IoTDevice.objects.filter(user=user).first()
    recent_alerts = EmergencyEvent.objects.filter(user=user)[:4]
    active_alerts_count = EmergencyEvent.objects.filter(user=user, status='active').count()

    today = timezone.localdate()
    today_readings = HealthReading.objects.filter(user=user, recorded_at__date=today)
    if today_readings.exists():
        hrs = [r.heart_rate for r in today_readings]
        spo2s = [r.spo2 for r in today_readings]
        temps = [r.body_temperature for r in today_readings]
        daily_summary = {
            'avg_hr': round(sum(hrs) / len(hrs), 1),
            'min_hr': min(hrs),
            'max_hr': max(hrs),
            'avg_spo2': round(sum(spo2s) / len(spo2s), 1),
            'avg_temp': round(sum(temps) / len(temps), 1),
            'total_steps': max(r.steps for r in today_readings),
            'abnormal_count': today_readings.exclude(status='normal').count(),
            'packets_count': today_readings.count(),
        }
    else:
        latest_report = DailyHealthReport.objects.filter(user=user).first()
        daily_summary = {
            'avg_hr': latest_report.avg_heart_rate if latest_report else '--',
            'min_hr': latest_report.min_heart_rate if latest_report else '--',
            'max_hr': latest_report.max_heart_rate if latest_report else '--',
            'avg_spo2': latest_report.avg_spo2 if latest_report else '--',
            'avg_temp': latest_report.avg_temperature if latest_report else '--',
            'total_steps': latest_report.total_steps if latest_report else 0,
            'abnormal_count': latest_report.abnormal_count if latest_report else 0,
            'packets_count': 0,
        }

    overall_status = 'normal'
    if active_alerts_count > 0 or (latest_reading and latest_reading.status == 'critical'):
        overall_status = 'critical'
    elif latest_reading and latest_reading.status == 'warning':
        overall_status = 'warning'

    chart_payload = {
        'labels': [timezone.localtime(r.recorded_at).strftime('%H:%M') for r in recent_readings],
        'heart_rates': [r.heart_rate for r in recent_readings],
        'spo2': [r.spo2 for r in recent_readings],
        'temperatures': [r.body_temperature for r in recent_readings],
    }

    return render(request, 'monitoring/dashboard.html', {
        'latest_reading': latest_reading,
        'recent_activity': list(reversed(recent_readings))[:6],
        'device': device,
        'recent_alerts': recent_alerts,
        'daily_summary': daily_summary,
        'overall_status': overall_status,
        'chart_payload_json': json.dumps(chart_payload),
    })


@login_required
def live_monitoring_view(request):
    user = request.user
    device = IoTDevice.objects.filter(user=user, connection_status='connected').first() or IoTDevice.objects.filter(user=user).first()
    recent = list(HealthReading.objects.filter(user=user)[:18])
    recent.reverse()
    latest = recent[-1] if recent else None

    initial_payload = {
        'labels': [timezone.localtime(r.recorded_at).strftime('%H:%M:%S') for r in recent],
        'heart_rates': [r.heart_rate for r in recent],
        'spo2': [r.spo2 for r in recent],
        'temperatures': [r.body_temperature for r in recent],
        'latest': {
            'heart_rate': latest.heart_rate if latest else 72,
            'spo2': latest.spo2 if latest else 98.2,
            'body_temperature': latest.body_temperature if latest else 36.7,
            'systolic_bp': latest.systolic_bp if latest else 118,
            'diastolic_bp': latest.diastolic_bp if latest else 76,
            'steps': latest.steps if latest else 4200,
            'activity_status': latest.activity_status if latest else 'resting',
            'status': latest.status if latest else 'normal',
        },
        'device_connected': device.connection_status == 'connected' if device else False,
        'battery': device.battery_percentage if device else 85,
    }

    return render(request, 'monitoring/live_monitoring.html', {
        'device': device,
        'latest_reading': latest,
        'initial_payload_json': json.dumps(initial_payload),
    })


def _persist_reading(user, device, data, is_simulated=True):
    hr = int(data.get('heart_rate', 74))
    spo2 = round(float(data.get('spo2', 98.0)), 1)
    temp = round(float(data.get('body_temperature', 36.7)), 1)
    sys_bp = int(data.get('systolic_bp', 118))
    dia_bp = int(data.get('diastolic_bp', 76))
    steps = int(data.get('steps', 0))
    activity = data.get('activity_status', 'resting')
    if activity not in dict(HealthReading.ACTIVITY_CHOICES):
        activity = 'resting'

    status, reasons = HealthReading.evaluate_vitals(hr, spo2, temp, sys_bp, dia_bp)
    reading = HealthReading.objects.create(
        user=user,
        device=device,
        heart_rate=hr,
        spo2=spo2,
        body_temperature=temp,
        systolic_bp=sys_bp,
        diastolic_bp=dia_bp,
        steps=steps,
        activity_status=activity,
        status=status,
        is_simulated=is_simulated,
        notes='; '.join(reasons) if reasons else ('Simulated live stream' if is_simulated else 'ESP32 hardware telemetry'),
        recorded_at=timezone.now(),
    )

    if device:
        device.last_sync_at = timezone.now()
        if 'battery_percentage' in data:
            device.battery_percentage = max(1, min(100, int(data['battery_percentage'])))
        device.connection_status = 'connected'
        device.save(update_fields=['last_sync_at', 'battery_percentage', 'connection_status'])

    # Auto-create Notification on abnormal readings (throttled or on explicit save)
    emergency_triggered = None
    if status in ('warning', 'critical') and data.get('create_alert', True):
        prefix = '[SIMULATED] ' if is_simulated else ''
        Notification.objects.create(
            user=user,
            notification_type='abnormal_reading',
            severity=status,
            title=f'{prefix}{status.title()} Vitals Detected',
            message=f'{"; ".join(reasons)}. Recorded at {timezone.localtime(reading.recorded_at).strftime("%H:%M:%S")}.',
            is_simulated=is_simulated,
        )
        if status == 'critical' and data.get('auto_emergency', False):
            ev_type = 'low_spo2' if spo2 < 90 else ('high_temp' if temp >= 39.0 else 'abnormal_hr')
            ev, contacts, caregivers = trigger_emergency_event(
                user=user,
                event_type=ev_type,
                is_simulated=is_simulated,
                device=device,
                hr=hr,
                spo2=spo2,
                temp=temp,
            )
            emergency_triggered = {
                'id': ev.id,
                'title': ev.title,
                'contacts_count': len(contacts),
                'caregivers_count': len(caregivers),
            }

    return reading, status, reasons, emergency_triggered


@login_required
@require_POST
def ingest_reading_api(request):
    try:
        data = json.loads(request.body.decode('utf-8')) if request.body else request.POST
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON payload'}, status=400)

    device = None
    device_id = data.get('device_id')
    if device_id:
        device = IoTDevice.objects.filter(user=request.user, device_id=device_id).first()
    if not device:
        device = IoTDevice.objects.filter(user=request.user, connection_status='connected').first() or IoTDevice.objects.filter(user=request.user).first()

    is_simulated = data.get('is_simulated', True)
    if isinstance(is_simulated, str):
        is_simulated = is_simulated.lower() != 'false'

    reading, status, reasons, emergency_triggered = _persist_reading(
        request.user, device, data, is_simulated=is_simulated
    )

    return JsonResponse({
        'ok': True,
        'reading': {
            'id': reading.id,
            'heart_rate': reading.heart_rate,
            'spo2': reading.spo2,
            'body_temperature': reading.body_temperature,
            'systolic_bp': reading.systolic_bp,
            'diastolic_bp': reading.diastolic_bp,
            'steps': reading.steps,
            'activity_status': reading.activity_status,
            'status': status,
            'reasons': reasons,
            'is_simulated': reading.is_simulated,
            'recorded_at': timezone.localtime(reading.recorded_at).strftime('%H:%M:%S'),
        },
        'emergency': emergency_triggered,
    })


@csrf_exempt
@require_POST
def esp32_ingest_api(request):
    """Hardware-ready endpoint authenticated via X-Device-API-Key header for future ESP32 devices."""
    api_key = request.headers.get('X-Device-API-Key', '').strip()
    if not api_key:
        return JsonResponse({'error': 'Missing X-Device-API-Key header'}, status=401)

    device = IoTDevice.objects.filter(api_key=api_key).select_related('user').first()
    if not device:
        return JsonResponse({'error': 'Invalid device API key'}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON payload'}, status=400)

    reading, status, reasons, emergency_triggered = _persist_reading(
        device.user, device, data, is_simulated=False
    )
    return JsonResponse({
        'ok': True,
        'device_id': device.device_id,
        'reading_id': reading.id,
        'status': status,
        'reasons': reasons,
        'emergency': emergency_triggered,
    })


def _compute_analysis_context(user, period, start_str='', end_str=''):
    today = timezone.localdate()
    if period == 'today':
        start_date = today
        end_date = today
        period_label = 'Today'
        prev_days = 1
    elif period == '30d':
        start_date = today - timedelta(days=29)
        end_date = today
        period_label = 'Last 30 Days'
        prev_days = 30
    elif period == 'custom' and start_str and end_str:
        try:
            start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
            if start_date > end_date:
                start_date, end_date = end_date, start_date
            period_label = f'{start_date.strftime("%b %d")} – {end_date.strftime("%b %d, %Y")}'
            prev_days = max(1, (end_date - start_date).days + 1)
        except ValueError:
            start_date = today - timedelta(days=6)
            end_date = today
            period_label = 'Last 7 Days'
            prev_days = 7
    else:
        period = '7d'
        start_date = today - timedelta(days=6)
        end_date = today
        period_label = 'Last 7 Days'
        prev_days = 7

    readings = list(
        HealthReading.objects.filter(
            user=user,
            recorded_at__date__gte=start_date,
            recorded_at__date__lte=end_date,
        ).order_by('recorded_at')
    )

    prev_start = start_date - timedelta(days=prev_days)
    prev_end = start_date - timedelta(days=1)
    prev_readings = list(
        HealthReading.objects.filter(
            user=user,
            recorded_at__date__gte=prev_start,
            recorded_at__date__lte=prev_end,
        )
    )

    if readings:
        hrs = [r.heart_rate for r in readings]
        spo2s = [r.spo2 for r in readings]
        temps = [r.body_temperature for r in readings]
        syss = [r.systolic_bp for r in readings]
        dias = [r.diastolic_bp for r in readings]
        # Sum max steps per day
        steps_by_day = {}
        for r in readings:
            d = timezone.localtime(r.recorded_at).date()
            steps_by_day[d] = max(steps_by_day.get(d, 0), r.steps)

        summary = {
            'total_readings': len(readings),
            'avg_hr': round(sum(hrs) / len(hrs), 1),
            'min_hr': min(hrs),
            'max_hr': max(hrs),
            'avg_spo2': round(sum(spo2s) / len(spo2s), 1),
            'min_spo2': min(spo2s),
            'avg_temp': round(sum(temps) / len(temps), 1),
            'max_temp': max(temps),
            'avg_bp': f'{round(sum(syss) / len(syss))}/{round(sum(dias) / len(dias))}',
            'total_steps': sum(steps_by_day.values()),
            'abnormal_count': sum(1 for r in readings if r.status != 'normal'),
        }
    else:
        summary = {
            'total_readings': 0,
            'avg_hr': 0, 'min_hr': 0, 'max_hr': 0,
            'avg_spo2': 0, 'min_spo2': 0,
            'avg_temp': 0, 'max_temp': 0,
            'avg_bp': '0/0',
            'total_steps': 0,
            'abnormal_count': 0,
        }

    # Previous period comparison
    if prev_readings and readings:
        prev_avg_hr = sum(r.heart_rate for r in prev_readings) / len(prev_readings)
        prev_avg_spo2 = sum(r.spo2 for r in prev_readings) / len(prev_readings)
        comparison = {
            'has_prev': True,
            'hr_delta': round(summary['avg_hr'] - prev_avg_hr, 1),
            'spo2_delta': round(summary['avg_spo2'] - prev_avg_spo2, 2),
            'prev_abnormal': sum(1 for r in prev_readings if r.status != 'normal'),
        }
    else:
        comparison = {'has_prev': False, 'hr_delta': 0, 'spo2_delta': 0, 'prev_abnormal': 0}

    # Sample readings for time-series charts (up to 40 evenly distributed points for clean rendering)
    step = max(1, len(readings) // 40)
    sampled = readings[::step]
    ts_labels = [
        timezone.localtime(r.recorded_at).strftime('%H:%M' if period == 'today' else '%b %d %H:%M')
        for r in sampled
    ]

    # Daily aggregation for Activity & Weekly comparison charts
    daily_map = {}
    for r in readings:
        d = timezone.localtime(r.recorded_at).date()
        bucket = daily_map.setdefault(d, {'hrs': [], 'steps': 0})
        bucket['hrs'].append(r.heart_rate)
        bucket['steps'] = max(bucket['steps'], r.steps)

    sorted_days = sorted(daily_map.keys())
    daily_labels = [d.strftime('%a %d') for d in sorted_days]
    daily_steps = [daily_map[d]['steps'] for d in sorted_days]
    daily_avg_hr = [round(sum(daily_map[d]['hrs']) / len(daily_map[d]['hrs']), 1) for d in sorted_days]

    # Weekly comparison (last 7 days vs prior 7 days)
    cur_week_hr = []
    prev_week_hr = []
    week_labels = []
    for i in range(6, -1, -1):
        d_cur = today - timedelta(days=i)
        d_prev = today - timedelta(days=i + 7)
        week_labels.append(d_cur.strftime('%a'))
        cur_qs = HealthReading.objects.filter(user=user, recorded_at__date=d_cur)
        prev_qs = HealthReading.objects.filter(user=user, recorded_at__date=d_prev)
        cur_week_hr.append(round(sum(r.heart_rate for r in cur_qs) / cur_qs.count(), 1) if cur_qs.exists() else None)
        prev_week_hr.append(round(sum(r.heart_rate for r in prev_qs) / prev_qs.count(), 1) if prev_qs.exists() else None)

    charts = {
        'ts_labels': ts_labels,
        'hr_series': [r.heart_rate for r in sampled],
        'spo2_series': [r.spo2 for r in sampled],
        'temp_series': [r.body_temperature for r in sampled],
        'daily_labels': daily_labels,
        'daily_steps': daily_steps,
        'daily_avg_hr': daily_avg_hr,
        'week_labels': week_labels,
        'cur_week_hr': cur_week_hr,
        'prev_week_hr': prev_week_hr,
    }

    return {
        'period': period,
        'period_label': period_label,
        'start_date': start_date.strftime('%Y-%m-%d'),
        'end_date': end_date.strftime('%Y-%m-%d'),
        'summary': summary,
        'comparison': comparison,
        'readings': list(reversed(readings)),
        'charts_json': json.dumps(charts),
    }


@login_required
def health_analysis_view(request):
    period = request.GET.get('period', '7d')
    start_str = request.GET.get('start_date', '')
    end_str = request.GET.get('end_date', '')
    sync_daily_reports_for_user(request.user, days=7)
    ctx = _compute_analysis_context(request.user, period, start_str, end_str)
    ctx['daily_reports'] = DailyHealthReport.objects.filter(user=request.user)[:14]
    return render(request, 'monitoring/health_analysis.html', ctx)


@login_required
def download_health_pdf_view(request):
    period = request.GET.get('period', '7d')
    start_str = request.GET.get('start_date', '')
    end_str = request.GET.get('end_date', '')
    ctx = _compute_analysis_context(request.user, period, start_str, end_str)
    insights = HealthInsightEngine(request.user).generate_insights(days=7 if period != '30d' else 30)

    pdf_buffer = generate_health_report_pdf(
        user=request.user,
        readings=ctx['readings'],
        summary_stats=ctx['summary'],
        period_label=ctx['period_label'],
        ai_insights=insights,
    )
    filename = f'HeaLU_Health_Report_{request.user.username}_{timezone.localdate()}.pdf'
    response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
def ai_insights_view(request):
    days = int(request.GET.get('days', 7))
    if days not in (1, 7, 14, 30):
        days = 7
    engine = HealthInsightEngine(request.user)
    insights = engine.generate_insights(days=days)
    return render(request, 'monitoring/ai_insights.html', {
        'insights': insights,
        'selected_days': days,
    })


@login_required
def devices_view(request):
    if request.method == 'POST' and request.POST.get('action') == 'register_device':
        name = request.POST.get('name', '').strip() or 'HeaLU Wearable Node'
        device_type = request.POST.get('device_type', '').strip() or 'HeaLU Band Pro (ESP32-S3)'
        mac_address = request.POST.get('mac_address', '').strip() or ':'.join(f'{random.randint(0, 255):02X}' for _ in range(6))
        device_id = request.POST.get('device_id', '').strip() or f'HLU-ESP32-{random.randint(4000, 9999)}'

        if IoTDevice.objects.filter(device_id=device_id).exists():
            messages.error(request, f'Device ID "{device_id}" is already registered.')
        else:
            device = IoTDevice.objects.create(
                user=request.user,
                device_id=device_id,
                name=name,
                device_type=device_type,
                mac_address=mac_address,
                connection_status='connected',
                battery_percentage=96,
                signal_strength=-48,
                last_sync_at=timezone.now(),
            )
            device.append_history('Device registered & paired (Simulated ESP32)', 'connected')
            device.save(update_fields=['connection_history'])
            messages.success(request, f'Device "{device.name}" ({device.device_id}) registered successfully.')
        return redirect('monitoring:devices')

    devices = IoTDevice.objects.filter(user=request.user)
    return render(request, 'monitoring/devices.html', {'devices': devices})


@login_required
@require_POST
def device_action_view(request, pk):
    device = get_object_or_404(IoTDevice, pk=pk, user=request.user)
    action = request.POST.get('action')

    if action == 'toggle_connect':
        if device.connection_status == 'connected':
            device.connection_status = 'disconnected'
            device.append_history('Simulated disconnection triggered', 'disconnected')
            Notification.objects.create(
                user=request.user,
                notification_type='device_disconnected',
                severity='warning',
                title=f'[SIMULATED] {device.name} Disconnected',
                message=f'IoT wearable {device.device_id} went offline. Reconnect to resume live telemetry.',
                is_simulated=True,
            )
            messages.warning(request, f'{device.name} disconnected (simulated). Alert logged.')
        else:
            device.connection_status = 'connected'
            device.last_sync_at = timezone.now()
            device.signal_strength = -50
            device.append_history('Simulated reconnection established', 'connected')
            messages.success(request, f'{device.name} reconnected and syncing.')
        device.save()

    elif action == 'sync_now':
        device.connection_status = 'connected'
        device.last_sync_at = timezone.now()
        device.battery_percentage = max(5, device.battery_percentage - 1)
        device.append_history('Manual telemetry sync completed', 'connected')
        device.save()
        HealthReading.objects.create(
            user=request.user,
            device=device,
            heart_rate=random.randint(68, 82),
            spo2=round(random.uniform(97.2, 99.1), 1),
            body_temperature=round(random.uniform(36.5, 36.9), 1),
            systolic_bp=random.randint(114, 124),
            diastolic_bp=random.randint(74, 82),
            steps=random.randint(2500, 5800),
            activity_status='resting',
            status='normal',
            is_simulated=True,
            notes=f'Manual sync from {device.device_id}',
            recorded_at=timezone.now(),
        )
        messages.success(request, f'Synchronized fresh simulated reading from {device.name}.')

    elif action == 'simulate_low_battery':
        device.battery_percentage = 14
        device.append_history('Low battery warning threshold reached (14%)', device.connection_status)
        device.save()
        Notification.objects.create(
            user=request.user,
            notification_type='low_battery',
            severity='warning',
            title=f'[SIMULATED] Low Battery on {device.name} (14%)',
            message=f'Device {device.device_id} battery is critically low. Charge soon to prevent monitoring gaps.',
            is_simulated=True,
        )
        messages.warning(request, f'Simulated low battery (14%) for {device.name}. Notification dispatched.')

    elif action == 'delete':
        name = device.name
        device.delete()
        messages.info(request, f'Removed device "{name}".')

    return redirect('monitoring:devices')
