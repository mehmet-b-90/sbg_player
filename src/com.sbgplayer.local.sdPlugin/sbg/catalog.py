"""Read optional metadata from a public SoundboardGuys sound page."""

from dataclasses import dataclass
from html.parser import HTMLParser
import http.client
import re
import socket
import time
from urllib.parse import urljoin, urlsplit

from .errors import SbgError
from .media import IMAGE_LIMIT, as_tile

HOST = "soundboardguys.com"
IMAGE_HOSTS = {HOST, "media.soundboardguys.com"}
SOUND_PATH = re.compile(r"/(?:[a-z]{2}(?:-[a-z]{2})?/)?sound/([A-Za-z0-9_-]{1,160})/?")
HTML_LIMIT = 2 * 1024 * 1024


def clean_title(value: str) -> str:
    return " ".join(value.split())[:120]


def https_url(value: str, hosts: set[str]):
    if (not isinstance(value, str) or len(value) > 2048
            or any(ord(char) <= 32 or ord(char) == 127 for char in value)
            or "\\" in value):
        raise SbgError("invalidUrl")
    try:
        url = urlsplit(value)
        if url.scheme != "https" or url.netloc.lower() not in hosts or url.hostname is None:
            raise SbgError("invalidUrl")
        return url
    except ValueError as error:
        raise SbgError("invalidUrl") from error


def sound_url(value: str) -> str:
    url = https_url(value.strip() if isinstance(value, str) else value, {HOST, "www." + HOST})
    if not SOUND_PATH.fullmatch(url.path):
        raise SbgError("invalidUrl")
    return f"https://{HOST}{url.path.rstrip('/')}"


def browse_url(language: str) -> str:
    return f"https://{HOST}/de" if language == "de" else f"https://{HOST}/"


def sound_identity(url: str) -> str:
    return sound_url(url).rsplit("/", 1)[-1]


def image_url(value: str) -> str:
    url = https_url(value, IMAGE_HOSTS)
    if not re.fullmatch(r"/[A-Za-z0-9_./~-]+", url.path) or any(
        part.lower() in {".", "..", "auth", "config"} for part in url.path.split("/")
    ):
        raise SbgError("invalidUrl")
    return url._replace(fragment="").geturl()


class PageMetadata(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.heading = []
        self.in_heading = False
        self.found_heading = False

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            values = dict(attrs)
            prop = values.get("property")
            if prop in {"og:title", "og:image", "og:image:secure_url"} and values.get("content"):
                self.meta.setdefault(prop, values["content"])
        if tag == "h1" and not self.found_heading:
            self.in_heading = True
            self.found_heading = True

    def handle_endtag(self, tag):
        if tag == "h1":
            self.in_heading = False

    def handle_data(self, data):
        if self.in_heading:
            self.heading.append(data)


@dataclass(frozen=True)
class PublicMetadata:
    title: str
    image: bytes | None
    image_error: str | None = None


def get_public(url, validate, types, limit):
    """Bounded HTTPS GET, with each redirect checked before it is followed."""
    started = time.monotonic()
    try:
        for _ in range(3):
            url = validate(url)
            parts = urlsplit(url)
            target = parts.path or "/"
            if parts.query:
                target += "?" + parts.query
            connection = http.client.HTTPSConnection(parts.hostname, timeout=5)
            try:
                connection.request("GET", target, headers={
                    "User-Agent": "SBG-Player/1.0 (OpenDeck)",
                    "Accept": ", ".join(sorted(types)),
                })
                with connection.getresponse() as response:
                    status = response.status
                    if status in {301, 302, 303, 307, 308}:
                        location = response.getheader("Location")
                        if not location:
                            raise SbgError("siteUnavailable")
                        url = urljoin(url, location)
                        continue
                    if status in {401, 403, 429} or response.getheader("cf-mitigated") == "challenge":
                        raise SbgError("siteBlocked", f"HTTP {status}")
                    if status in {404, 410}:
                        raise SbgError("soundRemoved")
                    if status != 200:
                        raise SbgError("siteUnavailable", f"HTTP {status}")
                    content_type = response.headers.get_content_type()
                    if content_type not in types:
                        raise SbgError("imageFormat" if "text/html" not in types else "siteUnavailable")
                    length = response.getheader("Content-Length")
                    if length and length.isdecimal() and int(length) > limit:
                        raise SbgError("fileTooLarge")
                    data = bytearray()
                    while len(data) <= limit:
                        if time.monotonic() - started > 10:
                            raise SbgError("siteUnavailable", "read deadline exceeded")
                        chunk = response.read1(min(65536, limit + 1 - len(data)))
                        if not chunk:
                            return url, bytes(data)
                        data.extend(chunk)
                    raise SbgError("fileTooLarge")
            finally:
                connection.close()
        raise SbgError("siteUnavailable", "too many redirects")
    except (socket.gaierror, ConnectionError) as error:
        raise SbgError("networkFailed") from error
    except (OSError, http.client.HTTPException, UnicodeError) as error:
        raise SbgError("siteUnavailable") from error


def lookup(url: str) -> PublicMetadata:
    url, html = get_public(url, sound_url, {"text/html"}, HTML_LIMIT)
    document = PageMetadata()
    try:
        document.feed(html.decode("utf-8", errors="replace"))
        document.close()
    except (AssertionError, ValueError) as error:
        raise SbgError("siteUnavailable", "invalid HTML") from error
    title = clean_title("".join(document.heading) or document.meta.get("og:title", ""))
    if not title:
        raise SbgError("siteUnavailable", "no sound title in HTML")
    cover_url = document.meta.get("og:image:secure_url") or document.meta.get("og:image")
    if not cover_url:
        return PublicMetadata(title, None)
    try:
        _, cover = get_public(
            urljoin(url, cover_url), image_url, {"image/png", "image/jpeg", "image/webp"}, IMAGE_LIMIT
        )
        return PublicMetadata(title, as_tile(cover))
    except SbgError as error:
        return PublicMetadata(title, None, error.code)
