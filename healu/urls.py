from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path


def root_redirect(request):
    if request.user.is_authenticated:
        return redirect('monitoring:dashboard')
    return redirect('accounts:login')


urlpatterns = [
    path('admin/', admin.site.urls),
    path('', root_redirect, name='home'),
    path('accounts/', include('accounts.urls')),
    path('', include('monitoring.urls')),
    path('alerts/', include('alerts.urls')),
    path('caregiver/', include('caregiver.urls')),
]
