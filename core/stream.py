import re

from django.http import FileResponse, HttpResponse, StreamingHttpResponse


def clip_response(request, file):
    """Serve single byte ranges so mobile players can seek without downloading the whole clip."""
    size = file.size
    mime = "video/webm" if file.name.lower().endswith(".webm") else "video/mp4"
    match = re.fullmatch(
        r"bytes=([0-9]{0,18})-([0-9]{0,18})", request.headers.get("Range", "")
    )
    if match and any(match.groups()):
        first, last = match.groups()
        start = int(first) if first else max(size - int(last), 0)
        end = min(int(last), size - 1) if first and last else size - 1
        if not 0 <= start <= end < size:
            return HttpResponse(
                status=416, headers={"Content-Range": f"bytes */{size}"}
            )

        def stream():
            with file.open("rb") as f:
                f.seek(start)
                remain = end - start + 1
                while remain:
                    chunk = f.read(min(remain, 65536))
                    if not chunk:
                        return
                    remain -= len(chunk)
                    yield chunk

        response = StreamingHttpResponse(stream(), status=206, content_type=mime)
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
        response["Content-Length"] = str(end - start + 1)
    else:
        response = FileResponse(file.open("rb"), content_type=mime)
    response["Accept-Ranges"] = "bytes"
    response["Cache-Control"] = "private, no-store"
    return response
