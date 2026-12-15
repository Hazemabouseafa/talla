from django import template
from core.moderation import public_issues

register = template.Library()


@register.simple_tag(takes_context=True)
def public_field(context, obj, field, short=False):
    """Hide legacy contact text without changing stored profiles or campaigns."""
    value = getattr(obj, field, "") or ""
    if not context.get("manager"):
        cfg = context["site"]
        if cfg.filter_chat:
            keys = (
                ("name", "bio", "city")
                if field in ("name", "bio") or hasattr(obj, "bio")
                else ("title", "description", "kind", "city", "note")
            )
            fields = {k: getattr(obj, k, "") for k in keys}
            if field in public_issues(fields, cfg):
                return "بيانات محجوبة"
    if short and value:
        return value.split()[0] if value.strip() else ""
    return value
