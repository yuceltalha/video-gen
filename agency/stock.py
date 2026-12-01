"""Pexels material selection, adapted from MoneyPrinterTurbo (MIT, see docs)."""
from hashlib import file_digest
import math
import os
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener

from .db import RuleError
from .providers import NoRedirect, request_json


LICENSE = "Pexels License · https://www.pexels.com/license/"


def pexels_candidate(videos, duration):
    # Prefer the smallest portrait rendition that fills the B-roll window.
    for video in videos:
        length = video.get("duration")
        if type(length) not in {int, float} or not math.isfinite(length) or length < min(duration, 3):
            continue
        source = urlsplit(str(video.get("url", "")))
        creator = video.get("user", {}).get("name")
        if not creator or source.scheme != "https" or source.netloc not in {"www.pexels.com", "pexels.com"}:
            continue
        renditions = []
        for rendition in video.get("video_files") or []:
            width, height = rendition.get("width"), rendition.get("height")
            link = urlsplit(str(rendition.get("link", "")))
            if (type(width) is int and type(height) is int and 608 <= width <= 1440 and
                    width < height <= 2560 and link.scheme == "https" and
                    link.netloc in {"videos.pexels.com", "www.pexels.com"} and
                    rendition.get("file_type") == "video/mp4"):
                renditions.append((width * height, link.geturl()))
        if renditions:
            return min(renditions)[1], {"provider": "Pexels", "source": source.geturl(),
                                       "creator": str(creator)[:250], "license": LICENSE,
                                       "asset_id": str(video.get("id", ""))}
    return None


def stock_clip(query, duration, destination):
    key = os.environ.get("AGENCY_PEXELS_KEY")
    if not key:
        raise RuleError("Stok görüntülü ön ayar için AGENCY_PEXELS_KEY gerekli.")
    try:
        root = "https://api.pexels.com/v1/videos/search?"
        response = request_json(root + urlencode({"query": query, "orientation": "portrait", "per_page": 8}),
                                headers={"Authorization": key})
        choice = pexels_candidate(response.get("videos") or [], duration)
        if not choice:
            return None, None
        url, info = choice
        with build_opener(NoRedirect()).open(Request(url, headers={"Accept": "video/mp4"}), timeout=40) as stream:
            data = stream.read(25_000_001)
        if not 0 < len(data) <= 25_000_000 or data[4:8] != b"ftyp":
            raise RuleError("Stok video beklenen MP4 biçiminde değil veya 25 MB’ı aşıyor.")
        destination.write_bytes(data)
        with destination.open("rb") as stream:
            info["sha256"] = file_digest(stream, "sha256").hexdigest()
        return destination, info
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        raise RuleError("Pexels stok görüntüsü alınamadı.") from exc
