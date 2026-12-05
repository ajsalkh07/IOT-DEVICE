from django.core.management.base import BaseCommand
from monitoring.services.seed_service import seed_demo_accounts


class Command(BaseCommand):
    help = 'Seed realistic demonstration users, IoT devices, health readings, reports, and alerts for HeaLU.'

    def handle(self, *args, **options):
        seed_demo_accounts()
        self.stdout.write(self.style.SUCCESS(
            'Successfully seeded HeaLU demo data! '
            'Accounts: arjun / healu2026 (Patient & Caregiver), priya / healu2026 (Caregiver), ramesh / healu2026 (Patient).'
        ))
