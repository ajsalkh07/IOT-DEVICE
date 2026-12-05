from django.urls import path
from . import views

app_name = 'monitoring'

urlpatterns = [
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('monitoring/live/', views.live_monitoring_view, name='live_monitoring'),
    path('monitoring/analysis/', views.health_analysis_view, name='health_analysis'),
    path('monitoring/analysis/pdf/', views.download_health_pdf_view, name='download_pdf'),
    path('monitoring/ai-insights/', views.ai_insights_view, name='ai_insights'),
    path('monitoring/devices/', views.devices_view, name='devices'),
    path('monitoring/devices/<int:pk>/action/', views.device_action_view, name='device_action'),
    path('api/readings/ingest/', views.ingest_reading_api, name='ingest_reading_api'),
    path('api/esp32/ingest/', views.esp32_ingest_api, name='esp32_ingest_api'),
]
