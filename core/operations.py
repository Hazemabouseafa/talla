import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.db import connection, transaction
from django.db.models import F
from django.utils import timezone
from PIL import Image, ImageOps

from .models import Profile, Campaign, Clip, Payment


def compress_photo(file):
    try:
        file.seek(0)
        with Image.open(io.BytesIO(file.read())) as image:
            if (
                getattr(image, "is_animated", False)
                or image.width * image.height > 32000000
            ):
                return file
            image.thumbnail((1600, 1600))
            image = ImageOps.exif_transpose(image)
            data = io.BytesIO()
            image.save(data, "WEBP", quality=84, method=4)
            if 0 < data.tell() < file.size:
                return ContentFile(data.getvalue(), name="photo.webp")
    except (ValueError, OSError):
        pass
    finally:
        file.seek(0)
    return file


def optimize(clip):
    source = clip.video.name
    with tempfile.TemporaryDirectory() as tmp:
        result = Path(tmp) / "clip.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-protocol_whitelist",
                "file",
                "-f",
                "mov" if source.lower().endswith(".mp4") else "matroska",
                "-threads",
                "1",
                "-i",
                clip.video.path,
                "-map",
                "0:v:0",
                "-map",
                "0:a:0?",
                "-vf",
                "scale=w='min(1280,iw)':h='min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "veryfast",
                "-crf",
                "24",
                "-threads",
                "2",
                "-c:a",
                "aac",
                "-b:a",
                "112k",
                "-movflags",
                "+faststart",
                "-map_metadata",
                "-1",
                str(result),
            ],
            timeout=900,
            check=True,
            stderr=subprocess.DEVNULL,
        )
        with transaction.atomic():
            current = (
                Clip.objects.select_for_update()
                .filter(pk=clip.pk, video=source)
                .first()
            )
            if not current:
                return
            if 0 < result.stat().st_size < current.video.size:
                from django.core.files import File

                with result.open("rb") as f:
                    current.video = File(f, name="compressed.mp4")
                    current.save(update_fields=["video"])
            Clip.objects.filter(pk=current.pk).update(processed_name=current.video.name)


def backups():
    return Path(settings.BACKUP_ROOT)


def archives():
    return sorted(backups().glob("talla-????????-??????.zip"), reverse=True)


def backup():
    root = backups()
    root.mkdir(parents=True, exist_ok=True)
    now = timezone.now()
    name = root / now.strftime("talla-%Y%m%d-%H%M%S.zip")
    pending = root / "snapshot.partial"
    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
                )
            with zipfile.ZipFile(pending, "w", allowZip64=True) as archive:
                with archive.open(
                    zipfile.ZipInfo("data.json"), "w", force_zip64=True
                ) as out:
                    with io.TextIOWrapper(out, encoding="utf8") as stream:
                        call_command(
                            "dumpdata",
                            stdout=stream,
                            format="json",
                            use_natural_foreign_keys=True,
                            use_base_manager=True,
                            exclude=["sessions", "contenttypes", "auth.permission"],
                            verbosity=0,
                        )
                paths = set()
                for model, field in [
                    (Profile, "photo"),
                    (Campaign, "photo"),
                    (Clip, "video"),
                    (Payment, "receipt"),
                ]:
                    paths.update(
                        model.objects.exclude(**{field: ""}).values_list(
                            field, flat=True
                        )
                    )
                for path in sorted(paths):
                    target = Path(settings.MEDIA_ROOT) / path
                    if not target.resolve().is_relative_to(
                        Path(settings.MEDIA_ROOT).resolve()
                    ):
                        raise ValueError("Unexpected upload location")
                    if (
                        shutil.disk_usage(root).free
                        < target.stat().st_size + 128 * 1024**2
                    ):
                        raise OSError("Insufficient backup space")
                    archive.write(target, "uploads/" + path)
        with zipfile.ZipFile(pending) as archive:
            if archive.testzip() is not None:
                raise OSError("Backup archive failed integrity check")
        os.replace(pending, name)
        for old in archives()[3:]:
            old.unlink()
        return name
    finally:
        pending.unlink(missing_ok=True)


def storage_report():
    root = Path(settings.MEDIA_ROOT)
    usage = shutil.disk_usage(root if root.exists() else root.parent)
    buckets = {"صور": 0, "فيديوهات": 0, "إيصالات": 0}
    for folder in ("portfolio", "proofs"):
        for f in (root / folder).glob("*"):
            if not f.is_file():
                continue
            key = (
                "إيصالات"
                if folder == "proofs"
                else ("فيديوهات" if f.suffix.lower() in (".mp4", ".webm") else "صور")
            )
            try:
                buckets[key] += f.stat().st_size
            except FileNotFoundError:
                pass
    copies = archives()
    try:
        status = json.loads((backups() / "status.json").read_text())
    except (OSError, ValueError):
        status = {}
    return dict(
        total=usage.total,
        free=usage.free,
        used=round(100 * usage.used / usage.total),
        categories=buckets.items(),
        copies=[(p.name, p.stat().st_size) for p in copies if p.exists()],
        worker=time.time() - status.get("heartbeat", 0) < 1800,
        failed=status.get("backup_failed", False),
        video_failed=Clip.objects.filter(processed_name="!failed").count(),
        waiting=Clip.objects.exclude(processed_name=F("video"))
        .exclude(processed_name="!failed")
        .count(),
    )
