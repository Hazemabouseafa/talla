import os
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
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


def public_host():
    host = hostname(os.getenv("HOSTNAME_PUBLIC", "talla.cc"))
    if not host:
        raise ImproperlyConfigured("Invalid HOSTNAME_PUBLIC")
    return host


def configured_hosts(primary):
    hosts = [primary]
    if primary == "talla.cc":
        hosts.append("www.talla.cc")
    for key in (
        "COOLIFY_URL",
        "COOLIFY_FQDN",
        "SERVICE_FQDN_WEB",
        "SERVICE_URL_WEB",
        "TALLA_EXTRA_HOSTS",
    ):
        for value in os.getenv(key, "").split(","):
            domain = hostname(value)
            if domain and domain not in hosts:
                hosts.append(domain)
    return hosts
