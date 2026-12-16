import json
import os
import time
import logging
from django.core.management.base import BaseCommand
from django.db import close_old_connections, connection
from django.db.models import F
from core.credits import expire
from core.showreel import prepare
from core.operations import Clip, archives, backups, backup, optimize

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Daily application snapshots and serial video compression"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        failed = False
        retry = 0
        next_cleanup = 0
        while True:
            try:
                close_old_connections()
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_try_advisory_lock(74305127)")
                    locked = cursor.fetchone()[0]
                if locked:
                    try:
                        expire()
                        if time.time() >= next_cleanup:
                            from datetime import timedelta
                            from django.utils import timezone
                            from django.contrib.sessions.models import Session
                            from core.models import Reach

                            Reach.objects.filter(
                                day__lt=timezone.localdate() - timedelta(days=89)
                            ).delete()
                            Session.objects.filter(
                                expire_date__lt=timezone.now()
                            ).delete()
                            next_cleanup = time.time() + 86400
                        copies = archives()
                        if time.time() > retry and (
                            not copies
                            or time.time() - copies[0].stat().st_mtime >= 86400
                        ):
                            try:
                                backup()
                                failed = False
                            except Exception:
                                failed = True
                                retry = time.time() + 3600
                                log.exception("Backup failed")
                                if options["once"]:
                                    raise
                        clips = list(
                            Clip.objects.exclude(processed_name=F("video"))
                            .exclude(processed_name="!failed")
                            .order_by("pk")[:2]
                        )
                        for clip in clips:
                            try:
                                optimize(clip)
                            except Exception:
                                log.exception(
                                    "Video processing failed for clip %s", clip.pk
                                )
                                Clip.objects.filter(
                                    pk=clip.pk, video=clip.video.name
                                ).update(processed_name="!failed")
                        prepare()
                        root = backups()
                        (root / "status.tmp").write_text(
                            json.dumps(
                                dict(heartbeat=time.time(), backup_failed=failed)
                            )
                        )
                        os.replace(root / "status.tmp", root / "status.json")
                    finally:
                        with connection.cursor() as cursor:
                            cursor.execute("SELECT pg_advisory_unlock(74305127)")
            except Exception:
                if options["once"]:
                    raise
                log.exception("Maintenance cycle failed")
            if options["once"]:
                break
            time.sleep(20)
