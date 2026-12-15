import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from core.whatsapp import deliver


class Command(BaseCommand):
    help = "Send queued ArabyBot messages"

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            time.sleep(0.25 if deliver() else 5)
