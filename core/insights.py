from datetime import timedelta
from urllib.parse import urlsplit
from uuid import uuid4
import re
from django.db.models import Count, Sum, Q
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone
from .models import Reach, Payment, Campaign, Impression, CATEGORIES


def track(request, action, brand=None):
    if (
        request.headers.get("DNT") == "1"
        or request.headers.get("Sec-GPC") == "1"
        or re.search(
            "bot|crawler|spider|preview", request.headers.get("User-Agent", ""), re.I
        )
    ):
        return
    today = timezone.localdate()
    state = request.session.get("traffic", {})
    if not state or state["until"] < today.isoformat():
        try:
            host = urlsplit(request.headers.get("Referer", "")).hostname
        except ValueError:
            host = None
        if host in {"talla.cc", "www.talla.cc"}:
            host = None

        def tag(k):
            return re.sub(
                r"[^\w .+-]", "", request.GET.get("utm_" + k, "")[:80]
            ).strip()

        state = dict(
            visitor=uuid4().hex,
            source=tag("source") or (host or "مباشر")[:80],
            medium=tag("medium"),
            campaign=tag("campaign"),
            until=(today + timedelta(days=29)).isoformat(),
        )
    if action == "signup":
        identity = "brand-" + str(brand.pk)
    else:
        identity = state["visitor"]
        if state.get(action) == today.isoformat():
            return
    Reach.objects.get_or_create(
        day=today,
        visitor=identity,
        action=action,
        defaults=dict(
            brand=brand,
            source=state["source"],
            medium=state["medium"],
            campaign=state["campaign"],
        ),
    )
    state[action] = today.isoformat()
    request.session["traffic"] = state


class PublicVisits:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, r):
        response = self.get_response(r)
        if (
            r.method == "GET"
            and response.status_code == 200
            and (r.path == "/" or r.path.startswith("/ugc/"))
            and not r.user.is_staff
        ):
            track(r, "visit")
        return response


def report(r):
    days = {"7": 7, "30": 30, "90": 90}.get(r.GET.get("days"), 30)
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    traffic = Reach.objects.filter(day__gte=start)
    money = Payment.objects.filter(status="approved", reviewed__date__gte=start)
    orders = Campaign.objects.filter(created__date__gte=start)
    views = Impression.objects.filter(day__gte=start, clip=None)
    measures = {
        k: Count("visitor", filter=Q(action=k), distinct=True)
        for k in ("visit", "click", "signup")
    }
    summary = traffic.aggregate(**measures)
    totals = money.aggregate(
        revenue=Sum("egp"),
        buyers=Count("profile", distinct=True, filter=Q(credits__gt=0)),
    )
    metrics = [
        ("زوار فريدون", summary["visit"]),
        ("بدؤوا تسجيل براند", summary["click"]),
        ("براندات سجّلت", summary["signup"]),
        (
            "براندات أرسلت دعوات",
            orders.filter(direct=True).values("brand").distinct().count(),
        ),
        (
            "استخدموا رصيد التوثيق",
            Reach.objects.filter(action="gift", day__gte=start).count(),
        ),
        ("براندات اشترت رصيد", totals["buyers"]),
        ("إيراد الفترة بالجنيه", totals["revenue"] or 0),
    ]
    daily = {x["day"]: x for x in traffic.values("day").annotate(**measures)}
    income = {
        x["d"]: x["total"]
        for x in money.annotate(d=TruncDate("reviewed"))
        .values("d")
        .annotate(total=Sum("egp"))
    }
    rows = []
    peak = max([1] + [x["visit"] for x in daily.values()])
    for i in range(days):
        day = today - timedelta(days=i)
        row = daily.get(day, {})
        rows.append(
            dict(
                day=day,
                amount=income.get(day, 0),
                width=round(row.get("visit", 0) * 100 / peak),
                **{k: row.get(k, 0) for k in measures},
            )
        )
    months = (
        Payment.objects.filter(status="approved", reviewed__isnull=False)
        .annotate(month=TruncMonth("reviewed"))
        .values("month")
        .annotate(total=Sum("egp"))
        .order_by("-month")[:12]
    )
    demand = [
        (dict(CATEGORIES).get(x["category"]), x["n"])
        for x in orders.filter(state="published")
        .values("category")
        .annotate(n=Count("pk"))
        .order_by("-n")
    ]
    popular = (
        views.values("creator_id", "creator__name")
        .annotate(n=Count("pk"))
        .order_by("-n")[:10]
    )
    sources = (
        traffic.exclude(action="gift")
        .values("source", "medium", "campaign")
        .annotate(**measures)
        .order_by("-visit", "-signup")[:40]
    )
    return dict(
        days=days,
        metrics=metrics,
        rows=rows,
        months=months,
        demand=demand,
        popular=popular,
        sources=sources,
    )
