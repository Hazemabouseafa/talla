import http.client
import os
import sys

client = http.client.HTTPConnection("127.0.0.1", 8000, timeout=5)
client.request(
    "GET",
    "/health/",
    headers={"Host": os.environ["HOSTNAME_PUBLIC"], "X-Forwarded-Proto": "https"},
)
sys.exit(0 if client.getresponse().status == 200 else 1)
