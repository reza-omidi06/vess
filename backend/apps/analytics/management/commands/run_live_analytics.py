import signal
from threading import Event

from django.core.management.base import BaseCommand

from apps.analytics.live import LIVE_FPS, analyze_live_streams


class Command(BaseCommand):
    help = "Analyze streams for enabled motion and directional crossing rules."

    def handle(self, *args, **options):
        stop = Event()

        def shutdown(signum, frame):
            stop.set()

        signal.signal(signal.SIGINT, shutdown)
        signal.signal(signal.SIGTERM, shutdown)
        self.stdout.write(f"Live motion and crossing analysis at up to {LIVE_FPS} frames per second.")
        analyze_live_streams(stop)
