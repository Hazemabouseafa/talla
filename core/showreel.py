from hashlib import sha256
from pathlib import Path
import logging
import subprocess
import tempfile
from uuid import uuid4

from django.contrib import messages
from django.core.files import File
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.http import Http404, FileResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.cache import never_cache

from .models import Clip, Site, Event
from .stream import clip_response

SELECTED = Q(hero_order__gt=0) | Q(gallery_order__gt=0)
SLOTS = {"hero": 3, "gallery": 12}


def available():
    return Clip.objects.filter(
        visible=True, creator__state="active", creator__role="creator"
    ).exclude(video="")


def key(clip):
    return f"{clip.pk}-" + sha256(clip.video.name.encode()).hexdigest()[:16]


def editor(r):
    library = []
    for c in (
        Clip.objects.select_related("creator")
        .filter(
            SELECTED | Q(visible=True, creator__state="active", creator__role="creator")
        )
        .order_by("creator__name", "pk")
    ):
        library.append(
            dict(
                key=key(c),
                id=c.pk,
                title=f"{c.creator.name} · {c.creator.get_category_display()} · #{c.pk}",
                hero=c.hero_order,
                gallery=c.gallery_order,
                state="مخفي"
                if not c.visible or c.creator.state != "active"
                else "تعذر التجهيز"
                if c.preview_name == "!"
                else "جاهز"
                if c.preview_name
                else "قيد التجهيز"
                if c.hero_order or c.gallery_order
                else "",
            )
        )
    return dict(library=library, hero_slots=range(1, 4), gallery_slots=range(1, 13))


@transaction.atomic
def curate(r):
    Site.objects.select_for_update().get(pk=1)
    choices = {}
    url = r.path + "#media"
    for group, limit in SLOTS.items():
        for n in range(1, limit + 1):
            field = f"{group}_{n}"
            if field not in r.POST:
                messages.error(r, "اختيارات الفيديوهات ناقصة. افتح الصفحة من جديد.")
                return redirect(url)
            value = r.POST[field]
            if not value:
                continue
            if group in choices.setdefault(value, {}):
                messages.error(r, "اختار كل فيديو مرة واحدة داخل القسم.")
                return redirect(url)
            choices[value][group] = n
    clips = list(
        Clip.objects.select_for_update()
        .filter(SELECTED | Q(pk__in=available().values("pk")))
        .order_by("pk")
    )
    if not choices.keys() <= {key(c) for c in clips}:
        messages.error(r, "فيديو اتغير أو اتمسح. راجع الاختيارات.")
        return redirect(url)
    for c in clips:
        order = choices.get(key(c), {})
        if not order and not (c.hero_order or c.gallery_order):
            continue
        c.hero_order = order.get("hero", 0)
        c.gallery_order = order.get("gallery", 0)
        if not order or c.preview_name == "!":
            retire(c.preview_name)
            c.preview_name = ""
        c.save(update_fields=["hero_order", "gallery_order", "preview_name"])
    Event.objects.create(
        actor=r.user, kind="log", title=f"تحديث فيديوهات الواجهة • {len(choices)}"
    )
    messages.success(
        r, "اتحفظ ترتيب الفيديوهات. المقاطع الجديدة هتظهر بعد تجهيز نسخة العرض."
    )
    return redirect(url)


def retire(name):
    if name.startswith("showcase/"):

        def clean():
            for ext in (".mp4", ".jpg"):
                default_storage.delete(name + ext)

        transaction.on_commit(clean, robust=True)


def prepare():
    for clip in available().filter(SELECTED).order_by("-hero_order", "gallery_order"):
        if clip.preview_name == "!":
            continue
        if clip.preview_name and all(
            default_storage.exists(clip.preview_name + ext) for ext in (".mp4", ".jpg")
        ):
            continue
        source = clip.video.name
        name = "showcase/" + uuid4().hex
        try:
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "preview.mp4"
                poster = Path(folder) / "poster.jpg"
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-v",
                        "error",
                        "-protocol_whitelist",
                        "file",
                        "-f",
                        "mov" if source.lower().endswith(".mp4") else "matroska",
                        "-threads",
                        "1",
                        "-i",
                        clip.video.path,
                        "-t",
                        "15",
                        "-map",
                        "0:v:0",
                        "-map",
                        "0:a:0?",
                        "-vf",
                        "fps=24,scale=432:768:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=432:768:(ow-iw)/2:(oh-ih)/2:color=0x201730,setsar=1",
                        "-c:v",
                        "libx264",
                        "-threads",
                        "2",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "26",
                        "-maxrate",
                        "750k",
                        "-bufsize",
                        "1500k",
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "64k",
                        "-movflags",
                        "+faststart",
                        "-map_metadata",
                        "-1",
                        str(dest),
                    ],
                    timeout=180,
                    check=True,
                    stderr=subprocess.DEVNULL,
                )
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-v",
                        "error",
                        "-i",
                        str(dest),
                        "-frames:v",
                        "1",
                        "-q:v",
                        "5",
                        str(poster),
                    ],
                    timeout=20,
                    check=True,
                    stderr=subprocess.DEVNULL,
                )
                with transaction.atomic():
                    current = (
                        Clip.objects.select_for_update()
                        .filter(SELECTED, pk=clip.pk, video=source)
                        .first()
                    )
                    if current:
                        for f, ext in [(dest, ".mp4"), (poster, ".jpg")]:
                            with f.open("rb") as stream:
                                default_storage.save(name + ext, File(stream))
                        retire(current.preview_name)
                        current.preview_name = name
                        current.save(update_fields=["preview_name"])
        except (OSError, subprocess.SubprocessError):
            retire(name)
            Clip.objects.filter(SELECTED, pk=clip.pk, video=source).update(
                preview_name="!"
            )
            logging.exception("Cannot prepare selected clip %s", clip.pk)
        break


@never_cache
def sample(r, pk, kind, version):
    opts = get_object_or_404(Site, pk=1).landing
    c = get_object_or_404(available().filter(SELECTED), pk=pk)
    if not (
        c.hero_order
        and opts.get("hero_on", True)
        or c.gallery_order
        and opts.get("gallery_on", True)
    ):
        raise Http404
    if kind not in ("jpg", "mp4") or c.preview_name != "showcase/" + version:
        raise Http404
    path = c.preview_name + "." + kind
    if not default_storage.exists(path):
        raise Http404
    if kind == "jpg":
        return FileResponse(default_storage.open(path, "rb"), content_type="image/jpeg")
    return clip_response(r, default_storage.open(path, "rb"))
