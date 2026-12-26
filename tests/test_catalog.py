from email.message import Message
import io
import unittest
from unittest.mock import patch

from sbg import catalog
from sbg.errors import SbgError

from helpers import picture_bytes


class Response(io.BytesIO):
    def __init__(self, status, data=b"", **headers):
        super().__init__(data)
        self.status = status
        self.headers = Message()
        for name, value in headers.items():
            self.headers[name.replace("_", "-")] = value

    def getheader(self, name):
        return self.headers.get(name)


class CatalogTests(unittest.TestCase):
    def test_source_only_accepts_https_sound_pages(self):
        self.assertEqual(
            catalog.sound_url(" https://soundboardguys.com/de/sound/my-sound/?shared=1#play "),
            "https://soundboardguys.com/de/sound/my-sound",
        )
        self.assertEqual(catalog.sound_identity("https://soundboardguys.com/sound/my-sound"), "my-sound")
        for url in [
            "http://soundboardguys.com/sound/a", "https://soundboardguys.com.evil.example/sound/a",
            "https://soundboardguys.com:443/sound/a", "https://soundboardguys.com@evil.example/sound/a",
            "https://soundboardguys.com/sound/../a", "https://soundboardguys.com/sound/%2E%2E",
            "https://soundboardguys.com/config/sound/a", "https://soundboardguys.com/de",
        ]:
            with self.subTest(url=url), self.assertRaisesRegex(SbgError, "invalidUrl"):
                catalog.sound_url(url)

    def test_challenge_stops_request(self):
        with patch.object(catalog.http.client, "HTTPSConnection") as https:
            https.return_value.getresponse.return_value = Response(403, cf_mitigated="challenge")
            with self.assertRaises(SbgError) as caught:
                catalog.lookup("https://soundboardguys.com/de/sound/a")
            self.assertEqual(caught.exception.code, "siteBlocked")
            https.assert_called_once()

    def test_redirect_is_validated_before_network_access(self):
        with patch.object(catalog.http.client, "HTTPSConnection") as https:
            https.return_value.getresponse.return_value = Response(
                302, Location="https://other.example/sound/a"
            )
            with self.assertRaisesRegex(SbgError, "invalidUrl"):
                catalog.lookup("https://soundboardguys.com/de/sound/a")
            https.assert_called_once()

    def test_rejects_wrong_content_and_oversized_body(self):
        with patch.object(catalog.http.client, "HTTPSConnection") as https:
            https.return_value.getresponse.return_value = Response(200, Content_Type="audio/mpeg")
            with self.assertRaisesRegex(SbgError, "siteUnavailable"):
                catalog.lookup("https://soundboardguys.com/de/sound/a")
            https.return_value.getresponse.return_value = Response(
                200, b"12345", Content_Type="text/html"
            )
            with self.assertRaisesRegex(SbgError, "fileTooLarge"):
                catalog.get_public("https://soundboardguys.com/sound/a", catalog.sound_url, {"text/html"}, 4)

    def test_extracts_only_title_and_image(self):
        html = (b'<meta property="og:image" content="https://media.soundboardguys.com/covers/a.png">'
                b'<h1>Test &amp; fixture</h1><audio src="https://soundboardguys.com/audio/private.mp3"></audio>')
        with patch.object(catalog, "get_public", side_effect=[
            ("https://soundboardguys.com/de/sound/a", html),
            ("https://media.soundboardguys.com/covers/a.png", picture_bytes()),
        ]) as get:
            result = catalog.lookup("https://soundboardguys.com/de/sound/a")
        self.assertEqual(result.title, "Test & fixture")
        self.assertTrue(result.image.startswith(b"\x89PNG"))
        self.assertEqual(get.call_count, 2)
        self.assertIn("/covers/a.png", get.call_args.args[0])

    def test_removed_and_offline_have_distinct_codes(self):
        with patch.object(catalog.http.client, "HTTPSConnection") as https:
            connection = https.return_value
            connection.getresponse.return_value = Response(410)
            with self.assertRaisesRegex(SbgError, "soundRemoved"):
                catalog.lookup("https://soundboardguys.com/sound/a")
            connection.request.side_effect = catalog.socket.gaierror()
            with self.assertRaisesRegex(SbgError, "networkFailed"):
                catalog.lookup("https://soundboardguys.com/sound/a")
