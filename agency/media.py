"""Import a public, explicitly permitted media file into the local library."""
from http.client import HTTPSConnection, HTTPException
from io import BytesIO
from ipaddress import ip_address
import os
from pathlib import PurePosixPath
import socket
import ssl
from tempfile import SpooledTemporaryFile
from time import monotonic
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit

from .store import StudioError, upload


PUBLIC_HOSTS = {"upload.wikimedia.org", "images.pexels.com", "videos.pexels.com",
                "cdn.pixabay.com", "videos.pixabay.com"}
FORMATS = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
    "video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm",
    "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3", "audio/mp4": ".m4a",
}
LIMIT = 48_000_000


def target(url, allowed):
    try:
        parts = urlsplit(url)
        hostname = (parts.hostname or "").lower()
        if (parts.scheme != "https" or hostname not in allowed or parts.port not in (None, 443)
                or parts.username is not None or parts.password is not None or parts.fragment
                or any(character.isspace() or ord(character) < 32 for character in url)):
            raise ValueError
        return parts, hostname
    except ValueError as exc:
        raise StudioError("İzin verilen bir alan adından doğrudan HTTPS medya adresi gir.") from exc


def public_address(hostname):
    records = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    if not records:
        raise StudioError("Medya sunucusunun adresi bulunamadı.")
    addresses = [ip_address(record[4][0]) for record in records]
    for address in addresses:
        normalized = getattr(address, "ipv4_mapped", None) or address
        if not normalized.is_global or normalized.is_multicast or normalized.is_reserved:
            raise StudioError("Medya adresi genel bir ağ adresi olmalı.")
    return str(addresses[0])


class PinnedHTTPS(HTTPSConnection):
    def __init__(self, host, address, timeout):
        super().__init__(host, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def file_signature(suffix, stream):
    first = stream.read(32)
    stream.seek(0)
    if suffix in {".jpg", ".png", ".webp"}:
        from PIL import Image
        try:
            with Image.open(BytesIO(stream.read())) as picture:
                expected = {".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[suffix]
                if picture.format != expected:
                    return False
                picture.verify()
        except (OSError, ValueError, Image.DecompressionBombError):
            return False
        stream.seek(0)
        return True
    if suffix in {".mp4", ".mov", ".m4a"}:
        return first[4:8] == b"ftyp"
    if suffix == ".webm":
        return first.startswith(b"\x1a\x45\xdf\xa3")
    if suffix == ".wav":
        return first.startswith(b"RIFF") and first[8:12] == b"WAVE"
    return first.startswith(b"ID3") or len(first) >= 2 and first[0] == 255 and first[1] & 224 == 224


def import_url(store, kind, title, url, source, license_name):
    allowed = PUBLIC_HOSTS | {host.strip().lower() for host in os.environ.get("AGENCY_MEDIA_HOSTS", "").split(",")}
    entered, _ = target(url, allowed)
    deadline = monotonic() + 40
    try:
        for _ in range(4):
            parts, hostname = target(url, allowed)
            connection = PinnedHTTPS(hostname, public_address(hostname), 10)
            try:
                path = urlunsplit(("", "", parts.path or "/", parts.query, ""))
                connection.request("GET", path, headers={"User-Agent": "LocalVideoStudio/2.0", "Accept": "image/*,video/*,audio/*"})
                reply = connection.getresponse()
                if reply.status in {301, 302, 303, 307, 308} and reply.getheader("Location"):
                    url = urljoin(url, reply.getheader("Location"))
                    continue
                if reply.status != 200:
                    raise StudioError(f"Medya sunucusu HTTP {reply.status} yanıtı verdi.")
                mime = reply.getheader("Content-Type", "").split(";", 1)[0].lower().strip()
                suffix = FORMATS.get(mime)
                if mime == "application/octet-stream":
                    extension = PurePosixPath(unquote(parts.path)).suffix.lower()
                    suffix = ".jpg" if extension == ".jpeg" else extension
                if suffix not in FORMATS.values():
                    raise StudioError("Bağlantı desteklenen bir görsel, video veya ses dosyası olmalı.")
                if int(reply.getheader("Content-Length", "0")) > LIMIT:
                    raise StudioError("Medya 48 MB veya daha küçük olmalı.")
                with SpooledTemporaryFile(max_size=2_000_000) as file:
                    while chunk := reply.read1(64 * 1024):
                        file.write(chunk)
                        if file.tell() > LIMIT or monotonic() > deadline:
                            raise StudioError("Medya indirme boyut veya süre sınırını aştı.")
                    file.seek(0)
                    if not file_signature(suffix, file):
                        raise StudioError("Bağlantıdaki dosya beklenen medya biçiminde değil.")
                    file.filename = "media" + suffix
                    attribution = source or urlunsplit(entered._replace(query="", fragment=""))
                    return upload(store, kind, title, attribution, license_name, file)
            finally:
                connection.close()
    except (OSError, HTTPException, ValueError) as exc:
        if isinstance(exc, StudioError):
            raise
        raise StudioError("Medya bağlantısı okunamadı.") from exc
    raise StudioError("Medya bağlantısında çok fazla yönlendirme var.")
