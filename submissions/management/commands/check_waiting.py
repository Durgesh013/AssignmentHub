from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from submissions import services
from submissions.models import Submission


class Command(BaseCommand):
    help = 'Check submissions stuck on "Checking", for example after a crash.'

    def handle(self, *args, **options):
        # Skip very new uploads: the website may be checking them right now.
        waiting = Submission.objects.filter(
            status=Submission.Status.CHECKING,
            uploaded_at__lt=timezone.now() - timedelta(minutes=1),
        )
        count = 0
        for submission in waiting:
            services.check(submission)
            count += 1
            self.stdout.write(f'{submission}: {submission.get_status_display()}')
        self.stdout.write(self.style.SUCCESS(f'Checked {count} submission(s).'))
