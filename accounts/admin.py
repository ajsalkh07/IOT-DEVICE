from django.contrib import admin
from .models import CaregiverRelationship, EmergencyContact, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'blood_group', 'theme_preference', 'updated_at')
    list_filter = ('role', 'theme_preference')
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name')


@admin.register(EmergencyContact)
class EmergencyContactAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'relationship', 'phone', 'is_primary', 'notify_on_emergency')
    list_filter = ('is_primary', 'notify_on_emergency')


@admin.register(CaregiverRelationship)
class CaregiverRelationshipAdmin(admin.ModelAdmin):
    list_display = ('caregiver', 'patient', 'relationship_label', 'access_level', 'is_active', 'created_at')
    list_filter = ('access_level', 'is_active')
