from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import get_object_or_404, redirect, render

from monitoring.services.seed_service import provision_starter_device_for_user
from .forms import (
    AccountBasicForm,
    EmergencyContactForm,
    ForgotPasswordDemoForm,
    HeaLULoginForm,
    HeaLURegisterForm,
    NotificationThemeForm,
    UserProfileForm,
)
from .models import EmergencyContact, UserProfile

User = get_user_model()


def login_view(request):
    if request.user.is_authenticated:
        return redirect('monitoring:dashboard')

    form = HeaLULoginForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        login(request, user)
        messages.success(request, f'Welcome back to HeaLU, {user.first_name or user.username}.')
        next_url = request.GET.get('next')
        if next_url:
            return redirect(next_url)
        if getattr(user, 'profile', None) and user.profile.role == 'caregiver':
            return redirect('caregiver:dashboard')
        return redirect('monitoring:dashboard')

    return render(request, 'accounts/login.html', {'form': form})


def register_view(request):
    if request.user.is_authenticated:
        return redirect('monitoring:dashboard')

    form = HeaLURegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.role = form.cleaned_data['role']
        profile.phone = form.cleaned_data.get('phone', '')
        profile.save()

        if profile.role in ('patient', 'both'):
            provision_starter_device_for_user(user)

        login(request, user)
        messages.success(request, 'Your HeaLU account has been created and paired with a starter simulated IoT band.')
        return redirect('monitoring:dashboard')

    return render(request, 'accounts/register.html', {'form': form})


def logout_view(request):
    if request.method == 'POST' or request.user.is_authenticated:
        logout(request)
        messages.info(request, 'You have been securely signed out of HeaLU.')
    return redirect('accounts:login')


def forgot_password_view(request):
    form = ForgotPasswordDemoForm(request.POST or None)
    reset_sent = False
    matched_account = None

    if request.method == 'POST' and form.is_valid():
        identifier = form.cleaned_data['email_or_username'].strip()
        matched_account = (
            User.objects.filter(email__iexact=identifier).first()
            or User.objects.filter(username__iexact=identifier).first()
        )
        reset_sent = True

    return render(request, 'accounts/forgot_password.html', {
        'form': form,
        'reset_sent': reset_sent,
        'matched_account': matched_account,
    })


@login_required
def settings_view(request):
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)

    basic_form = AccountBasicForm(instance=user)
    profile_form = UserProfileForm(instance=profile)
    prefs_form = NotificationThemeForm(instance=profile)
    password_form = PasswordChangeForm(user)
    for field in password_form.fields.values():
        field.widget.attrs.update({'class': 'form-control'})
    contact_form = EmergencyContactForm()

    active_tab = request.GET.get('tab', 'profile')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'update_profile':
            active_tab = 'profile'
            basic_form = AccountBasicForm(request.POST, instance=user)
            profile_form = UserProfileForm(request.POST, instance=profile)
            if basic_form.is_valid() and profile_form.is_valid():
                basic_form.save()
                profile_form.save()
                messages.success(request, 'Personal profile and health information updated.')
                return redirect(f"{request.path}?tab=profile")

        elif action == 'update_preferences':
            active_tab = 'preferences'
            prefs_form = NotificationThemeForm(request.POST, instance=profile)
            if prefs_form.is_valid():
                prefs_form.save()
                messages.success(request, 'Notification preferences and interface theme saved.')
                return redirect(f"{request.path}?tab=preferences")

        elif action == 'change_password':
            active_tab = 'security'
            password_form = PasswordChangeForm(user, request.POST)
            for field in password_form.fields.values():
                field.widget.attrs.update({'class': 'form-control'})
            if password_form.is_valid():
                updated_user = password_form.save()
                update_session_auth_hash(request, updated_user)
                messages.success(request, 'Password updated successfully.')
                return redirect(f"{request.path}?tab=security")

        elif action == 'add_contact':
            active_tab = 'contacts'
            contact_form = EmergencyContactForm(request.POST)
            if contact_form.is_valid():
                contact = contact_form.save(commit=False)
                contact.user = user
                if contact.is_primary:
                    EmergencyContact.objects.filter(user=user, is_primary=True).update(is_primary=False)
                contact.save()
                messages.success(request, f'Emergency contact "{contact.name}" added.')
                return redirect(f"{request.path}?tab=contacts")

    contacts = EmergencyContact.objects.filter(user=user)
    return render(request, 'accounts/settings.html', {
        'active_tab': active_tab,
        'basic_form': basic_form,
        'profile_form': profile_form,
        'prefs_form': prefs_form,
        'password_form': password_form,
        'contact_form': contact_form,
        'contacts': contacts,
        'profile': profile,
    })


@login_required
def delete_emergency_contact_view(request, pk):
    if request.method == 'POST':
        contact = get_object_or_404(EmergencyContact, pk=pk, user=request.user)
        name = contact.name
        contact.delete()
        messages.info(request, f'Removed emergency contact "{name}".')
    return redirect('/accounts/settings/?tab=contacts')


@login_required
def set_primary_contact_view(request, pk):
    if request.method == 'POST':
        contact = get_object_or_404(EmergencyContact, pk=pk, user=request.user)
        EmergencyContact.objects.filter(user=request.user).update(is_primary=False)
        contact.is_primary = True
        contact.save(update_fields=['is_primary'])
        messages.success(request, f'"{contact.name}" is now your primary emergency contact.')
    return redirect('/accounts/settings/?tab=contacts')
