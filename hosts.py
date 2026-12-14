import os
from urllib.parse import urlsplit

from django.http.request import split_domain_port


def hostname(value):
    value = value.strip()
    try:
        url = urlsplit(value if "://" in value else "//" + value)
        domain, _ = split_domain_port(url.netloc)
        if (
            domain
            and not domain.startswith(".")
            and url.scheme in ("", "http", "https")
        ):
            return domain
    except ValueError:
        pass
    return None


def deployment_hosts():
    secure, unspecified, plain = [], [], []
    for key in (
        "COOLIFY_URL",
        "SERVICE_URL_WEB",
        "COOLIFY_FQDN",
        "SERVICE_FQDN_WEB",
        "TALLA_EXTRA_HOSTS",
    ):
        for value in os.getenv(key, "").split(","):
            value = value.strip().lower()
            domain = hostname(value)
            if not domain:
                continue
            if value.startswith("https://"):
                secure.append(domain)
            elif value.startswith("http://"):
                plain.append(domain)
            else:
                unspecified.append(domain)
    hosts = list(dict.fromkeys(secure + unspecified + plain))
    return hosts or ["localhost"], set(plain) - set(secure)
