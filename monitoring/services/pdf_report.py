from io import BytesIO
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_health_report_pdf(user, readings, summary_stats, period_label, ai_insights):
    """Build a polished medical-style PDF health summary using ReportLab."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'HeaLUTitle',
        parent=styles['Heading1'],
        fontSize=20,
        textColor=colors.HexColor('#0e7490'),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        'HeaLUSubtitle',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.HexColor('#475569'),
        spaceAfter=14,
    )
    section_style = ParagraphStyle(
        'HeaLUSection',
        parent=styles['Heading2'],
        fontSize=13,
        textColor=colors.HexColor('#0f172a'),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        'HeaLUBody',
        parent=styles['Normal'],
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor('#1e293b'),
    )
    disclaimer_style = ParagraphStyle(
        'HeaLUDisclaimer',
        parent=styles['Normal'],
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor('#64748b'),
    )

    elements = []
    full_name = user.get_full_name() or user.username
    profile = getattr(user, 'profile', None)
    generated_str = timezone.localtime(timezone.now()).strftime('%Y-%m-%d %H:%M %Z')

    elements.append(Paragraph('HeaLU — Smart IoT Health Monitoring Report', title_style))
    elements.append(Paragraph(
        f'<b>Stay Connected. Stay Protected.</b> &nbsp;|&nbsp; Subject: {full_name} ({user.username}) '
        f'&nbsp;|&nbsp; Period: {period_label} &nbsp;|&nbsp; Generated: {generated_str}',
        subtitle_style,
    ))

    # Patient Info Summary
    if profile:
        info_data = [
            ['Blood Group', profile.blood_group, 'Resting HR Baseline', f'{profile.resting_hr_baseline} BPM'],
            ['Height / Weight', f'{profile.height_cm or "--"} cm / {profile.weight_kg or "--"} kg', 'Phone', profile.phone or '--'],
            ['Known Conditions', profile.medical_conditions or 'None listed', 'Data Source', 'IoT Prototype (Simulated Telemetry)'],
        ]
        info_table = Table(info_data, colWidths=[34 * mm, 54 * mm, 38 * mm, 48 * mm])
        info_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f1f5f9')),
            ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#f1f5f9')),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('PADDING', (0, 0), (-1, -1), 5),
        ]))
        elements.append(info_table)
        elements.append(Spacer(1, 8))

    # Key Vitals Summary Table
    elements.append(Paragraph('Period Health Summary', section_style))
    summary_data = [
        ['Metric', 'Average', 'Range / Peak', 'Status Assessment'],
        ['Heart Rate (BPM)', f'{summary_stats["avg_hr"]} BPM', f'{summary_stats["min_hr"]} – {summary_stats["max_hr"]} BPM', 'Monitored'],
        ['Blood Oxygen (SpO2)', f'{summary_stats["avg_spo2"]}%', f'Min {summary_stats["min_spo2"]}%', 'Monitored'],
        ['Body Temperature', f'{summary_stats["avg_temp"]} °C', f'Max {summary_stats["max_temp"]} °C', 'Monitored'],
        ['Blood Pressure', f'{summary_stats["avg_bp"]} mmHg', 'Oscillometric Est.', 'Monitored'],
        ['Abnormal Packets', f'{summary_stats["abnormal_count"]}', f'Out of {summary_stats["total_readings"]}', 'Flagged Automatically'],
    ]
    summary_table = Table(summary_data, colWidths=[45 * mm, 35 * mm, 45 * mm, 49 * mm])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(summary_table)

    # AI Insights
    if ai_insights:
        elements.append(Paragraph(f'AI Wellness Insights ({ai_insights.get("mode_label", "Demo Mode")})', section_style))
        elements.append(Paragraph(ai_insights.get('summary', ''), body_style))
        elements.append(Spacer(1, 4))
        for rec in ai_insights.get('recommendations', [])[:4]:
            elements.append(Paragraph(f'• {rec}', body_style))

    # Recent Readings Table
    elements.append(Paragraph('Recent Telemetry Readings (Latest 15)', section_style))
    table_rows = [['Timestamp', 'HR (BPM)', 'SpO2 (%)', 'Temp (°C)', 'BP (mmHg)', 'Activity', 'Status']]
    for r in readings[:15]:
        ts = timezone.localtime(r.recorded_at).strftime('%m-%d %H:%M')
        table_rows.append([
            ts,
            str(r.heart_rate),
            f'{r.spo2:.1f}',
            f'{r.body_temperature:.1f}',
            f'{r.systolic_bp}/{r.diastolic_bp}',
            r.get_activity_status_display(),
            f'{r.get_status_display()}{" (Sim)" if r.is_simulated else ""}',
        ])
    readings_table = Table(table_rows, colWidths=[28 * mm, 20 * mm, 20 * mm, 22 * mm, 24 * mm, 28 * mm, 32 * mm])
    readings_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0e7490')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('PADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(readings_table)
    elements.append(Spacer(1, 14))

    elements.append(Paragraph(
        '<b>Disclaimer:</b> This report was generated by the HeaLU IoT Smart Health Monitoring prototype. '
        'Simulated sensor readings and AI wellness insights are provided for demonstration and educational purposes only and are not a medical diagnosis.',
        disclaimer_style,
    ))

    doc.build(elements)
    buffer.seek(0)
    return buffer
