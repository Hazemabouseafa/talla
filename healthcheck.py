import http.client
import sys

from hosts import deployment_hosts

client = http.client.HTTPConnection("127.0.0.1", 8000, timeout=5)
client.request(
    "GET",
    "/health/",
    headers={"Host": deployment_hosts()[0][0], "X-Forwarded-Proto": "https"},
)
sys.exit(0 if client.getresponse().status == 200 else 1)
