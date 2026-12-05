from django.urls import path
from . import views

app_name = 'caregiver'

urlpatterns = [
    path('', views.caregiver_dashboard_view, name='dashboard'),
    path('patient/<int:patient_id>/', views.caregiver_patient_detail_view, name='patient_detail'),
]
