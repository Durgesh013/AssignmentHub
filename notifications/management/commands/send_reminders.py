from django.core.management.base import BaseCommand

from notifications.services import send_reminders


class Command(BaseCommand):
    help = 'Remind students about work due within 3 days. Safe to run often.'

    def handle(self, *args, **options):
        created, emailed, failed = send_reminders()
        self.stdout.write(
            self.style.SUCCESS(f'{created} new reminder(s), {emailed} email(s) sent.')
        )
        if failed:
            self.stderr.write(f'{failed} email(s) failed. Run this again to retry.')
