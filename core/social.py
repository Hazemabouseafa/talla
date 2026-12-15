import re
from urllib.parse import parse_qs, urlsplit, urlunsplit

from django import forms

NETWORKS = {
    "instagram": ("Instagram", "instagram.com", ""),
    "tiktok": ("TikTok", "tiktok.com", "@"),
    "facebook": ("Facebook", "facebook.com", ""),
    "youtube": ("YouTube", "youtube.com", "@"),
}


class SocialLink(forms.CharField):
    def __init__(self, key):
        label, self.domain, self.prefix = NETWORKS[key]
        super().__init__(
            label=label,
            required=False,
            max_length=400,
            widget=forms.TextInput(
                attrs={
                    "dir": "ltr",
                    "placeholder": "@username",
                    "autocapitalize": "none",
                    "spellcheck": "false",
                    "autocomplete": "off",
                }
            ),
        )

    def to_python(self, value):
        raw = super().to_python(value)
        if not raw:
            return ""
        if re.fullmatch(r"@?[\w.\-]{1,100}", raw) and (
            raw.startswith("@") or "." not in raw
        ):
            raw = f"https://www.{self.domain}/{self.prefix}{raw.removeprefix('@')}"
        elif "://" not in raw:
            raw = "https://" + raw
        error = forms.ValidationError(
            f"اكتبي رابط حساب {self.label} أو اسم المستخدم مع @."
        )
        try:
            parsed = urlsplit(raw)
            host = parsed.hostname
        except ValueError:
            raise error
        if (
            parsed.scheme not in ("https", "http")
            or host not in {self.domain, "www." + self.domain, "m." + self.domain}
            or parsed.netloc.lower() != host
            or not parsed.path.strip("/")
            or "\\" in raw
            or re.search(r"\s", raw)
        ):
            raise error
        query = ""
        if self.domain == "facebook.com" and parsed.path == "/profile.php":
            profile_id = parse_qs(parsed.query).get("id", [""])[0]
            if not profile_id.isdecimal():
                raise error
            query = "id=" + profile_id
        if parsed.path.lower().startswith(("/l.php", "/redirect", "/login", "/logout")):
            raise error
        return urlunsplit(("https", host, parsed.path, query, ""))
