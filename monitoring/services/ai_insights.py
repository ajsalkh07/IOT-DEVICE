import json
import os
from datetime import timedelta
from django.utils import timezone

from alerts.models import EmergencyEvent
from monitoring.models import HealthReading


class HealthInsightEngine:
    """Modular AI health insight generator with optional Gemini API and deterministic Demo Mode."""

    DISCLAIMER = (
        'AI-generated insights are for wellness awareness and IoT prototype demonstration only. '
        'They do not constitute a medical diagnosis, clinical advice, or treatment recommendation.'
    )

    def __init__(self, user):
        self.user = user
        self.api_key = os.environ.get('GEMINI_API_KEY', '').strip()

    def build_metrics_snapshot(self, days=7):
        cutoff = timezone.now() - timedelta(days=days)
        readings = list(HealthReading.objects.filter(user=self.user, recorded_at__gte=cutoff).order_by('recorded_at'))
        if not readings:
            readings = list(HealthReading.objects.filter(user=self.user).order_by('-recorded_at')[:24])
            readings.reverse()

        if not readings:
            return None

        hrs = [r.heart_rate for r in readings]
        spo2s = [r.spo2 for r in readings]
        temps = [r.body_temperature for r in readings]
        syss = [r.systolic_bp for r in readings]
        dias = [r.diastolic_bp for r in readings]
        abnormals = [r for r in readings if r.status != 'normal']
        latest = readings[-1]

        recent_slice = readings[-min(6, len(readings)):]
        earlier_slice = readings[:max(1, len(readings) - len(recent_slice))]
        hr_delta = round(
            (sum(r.heart_rate for r in recent_slice) / len(recent_slice))
            - (sum(r.heart_rate for r in earlier_slice) / len(earlier_slice)),
            1,
        )
        spo2_delta = round(
            (sum(r.spo2 for r in recent_slice) / len(recent_slice))
            - (sum(r.spo2 for r in earlier_slice) / len(earlier_slice)),
            2,
        )

        recent_alerts = EmergencyEvent.objects.filter(user=self.user, triggered_at__gte=cutoff).count()

        return {
            'count': len(readings),
            'days': days,
            'latest': latest,
            'avg_hr': round(sum(hrs) / len(hrs), 1),
            'min_hr': min(hrs),
            'max_hr': max(hrs),
            'avg_spo2': round(sum(spo2s) / len(spo2s), 1),
            'min_spo2': min(spo2s),
            'avg_temp': round(sum(temps) / len(temps), 1),
            'max_temp': max(temps),
            'avg_bp': f'{round(sum(syss) / len(syss))}/{round(sum(dias) / len(dias))}',
            'abnormal_count': len(abnormals),
            'hr_delta': hr_delta,
            'spo2_delta': spo2_delta,
            'recent_alerts': recent_alerts,
            'max_steps': max(r.steps for r in readings),
        }

    def generate_insights(self, days=7):
        snapshot = self.build_metrics_snapshot(days=days)
        if not snapshot:
            return {
                'mode': 'demo',
                'mode_label': 'Demo AI Mode (No Readings Yet)',
                'disclaimer': self.DISCLAIMER,
                'summary': 'No sensor readings recorded yet. Start the Live Monitor stream or sync your simulated IoT wearable to generate personalized pattern analysis.',
                'patterns': [],
                'changes': [],
                'recommendations': [
                    'Open Live Monitoring and stream simulated sensor packets for 15–30 seconds.',
                    'Verify your resting heart rate baseline and emergency contacts in Settings.',
                ],
                'concerns': [],
                'snapshot': None,
            }

        if self.api_key:
            ai_result = self._try_gemini_insights(snapshot)
            if ai_result:
                ai_result['snapshot'] = snapshot
                ai_result['disclaimer'] = self.DISCLAIMER
                return ai_result

        return self._generate_demo_insights(snapshot)

    def _try_gemini_insights(self, snapshot):
        try:
            from google import genai

            client = genai.Client(api_key=self.api_key)
            prompt = (
                'You are HeaLU AI Wellness Assistant analyzing simulated IoT wearable vitals. '
                'Do NOT diagnose any medical condition. Return strict JSON with keys: '
                'summary (string), patterns (list of {title, detail, severity}), '
                'changes (list of {metric, change_text, explanation}), '
                'recommendations (list of strings), concerns (list of strings).\n'
                f'Metrics over {snapshot["days"]} days ({snapshot["count"]} packets): '
                f'Avg HR {snapshot["avg_hr"]} BPM (min {snapshot["min_hr"]}, max {snapshot["max_hr"]}), '
                f'Avg SpO2 {snapshot["avg_spo2"]}% (min {snapshot["min_spo2"]}%), '
                f'Avg Temp {snapshot["avg_temp"]}C (max {snapshot["max_temp"]}C), '
                f'Avg BP {snapshot["avg_bp"]} mmHg, Abnormal readings: {snapshot["abnormal_count"]}, '
                f'HR recent shift: {snapshot["hr_delta"]} BPM, SpO2 shift: {snapshot["spo2_delta"]}%, '
                f'Emergency events: {snapshot["recent_alerts"]}.'
            )
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
            )
            text = (response.text or '').strip()
            if text.startswith('```'):
                text = text.strip('`')
                if text.startswith('json'):
                    text = text[4:].strip()
            parsed = json.loads(text)
            return {
                'mode': 'live_ai',
                'mode_label': 'Live Gemini AI Engine',
                'summary': parsed.get('summary', ''),
                'patterns': parsed.get('patterns', []),
                'changes': parsed.get('changes', []),
                'recommendations': parsed.get('recommendations', []),
                'concerns': parsed.get('concerns', []),
            }
        except Exception:
            return None

    def _generate_demo_insights(self, s):
        latest = s['latest']
        hr_trend_word = 'increased' if s['hr_delta'] > 2 else ('decreased' if s['hr_delta'] < -2 else 'remained steady')

        summary = (
            f'Over the past {s["days"]} days ({s["count"]} simulated sensor packets), your cardiovascular and '
            f'respiratory vitals stayed largely within expected wellness ranges. Average heart rate was '
            f'{s["avg_hr"]} BPM, blood oxygen averaged {s["avg_spo2"]}%, and skin temperature averaged '
            f'{s["avg_temp"]}°C. Your most recent reading ({latest.heart_rate} BPM, {latest.spo2}% SpO2) '
            f'is classified as {latest.get_status_display()}.'
        )

        patterns = [
            {
                'title': 'Circadian Heart Rate Rhythm',
                'detail': f'Heart rate ranged between {s["min_hr"]} BPM during rest/sleep and {s["max_hr"]} BPM during active intervals, demonstrating healthy autonomic variability.',
                'severity': 'normal',
            },
            {
                'title': 'Oxygen Saturation Stability',
                'detail': f'Mean SpO2 held at {s["avg_spo2"]}% with a lowest recorded dip of {s["min_spo2"]}%. '
                          + ('Minor transient dips were flagged for observation.' if s['min_spo2'] < 95 else 'All packets remained within optimal 95–100% range.'),
                'severity': 'warning' if s['min_spo2'] < 95 else 'normal',
            },
            {
                'title': 'Thermal & Blood Pressure Profile',
                'detail': f'Average skin temperature was {s["avg_temp"]}°C (peak {s["max_temp"]}°C) and estimated blood pressure averaged {s["avg_bp"]} mmHg.',
                'severity': 'warning' if s['max_temp'] >= 37.6 else 'normal',
            },
        ]

        changes = [
            {
                'metric': 'Heart Rate Trajectory',
                'change_text': f'{s["hr_delta"]:+.1f} BPM recent shift',
                'explanation': f'Recent readings {hr_trend_word} compared to your earlier baseline window, typically reflecting posture, hydration, or physical exertion changes.',
            },
            {
                'metric': 'Blood Oxygen (SpO2) Delta',
                'change_text': f'{s["spo2_delta"]:+.2f}% recent shift',
                'explanation': 'Minor SpO2 fluctuations (±1%) are normal on wearable optical PPG sensors due to wrist movement or ambient temperature.',
            },
        ]

        concerns = []
        if s['abnormal_count'] > 0:
            concerns.append(
                f'{s["abnormal_count"]} reading(s) in this window crossed warning or critical thresholds. '
                'Review the timestamped log in Health Analysis to correlate with activity.'
            )
        if s['min_spo2'] < 95:
            concerns.append(
                f'Minimum SpO2 reached {s["min_spo2"]}%. Ensure wearable strap fit is snug and observe if dips recur during sleep.'
            )
        if s['max_temp'] >= 37.6:
            concerns.append(
                f'Peak simulated temperature reached {s["max_temp"]}°C. Monitor hydration and rest if elevated readings persist.'
            )
        if s['recent_alerts'] > 0:
            concerns.append(
                f'{s["recent_alerts"]} emergency/alert event(s) were logged in this period. Verify caregiver acknowledgment status.'
            )

        recommendations = [
            'Maintain consistent hydration and light aerobic movement to support steady resting heart rate recovery.',
            'Keep the HeaLU wearable snug (about 1–2 cm above the wrist bone) to minimize optical SpO2 motion artifacts.',
            'Review weekly PDF health summaries with your caregiver or healthcare professional during routine check-ins.',
        ]
        if s['max_steps'] < 4000:
            recommendations.append('Daily step count is moderate; short 15-minute walking breaks can improve daily cardiovascular score.')

        return {
            'mode': 'demo',
            'mode_label': 'Demo AI Mode — Sample Insights (No External API Key Configured)',
            'disclaimer': self.DISCLAIMER,
            'summary': summary,
            'patterns': patterns,
            'changes': changes,
            'recommendations': recommendations,
            'concerns': concerns,
            'snapshot': s,
        }
