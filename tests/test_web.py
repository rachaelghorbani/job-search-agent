import unittest
from unittest.mock import patch

import httpx

from tools.web import fetch_page, is_public_https_url

PUBLIC = "https://93.184.216.34"


class WebTest(unittest.TestCase):
    def test_public_https_is_allowed(self):
        self.assertTrue(is_public_https_url(PUBLIC))

    def test_private_or_insecure_links_are_refused(self):
        for url in (
            "http://93.184.216.34",
            "https://127.0.0.1",
            "https://10.0.0.1",
            "https://192.168.1.1",
            "https://169.254.169.254",
            "file:///etc/passwd",
        ):
            with self.subTest(url):
                self.assertFalse(is_public_https_url(url))

    def fetch_with_redirect_to(self, target):
        requested = []

        def respond(request):
            requested.append(request.url.host)
            return httpx.Response(302, headers={"location": target})

        fake_web = httpx.Client(transport=httpx.MockTransport(respond))
        with patch("tools.web.httpx.get", lambda url, timeout: fake_web.get(url)):
            with self.assertRaises(ValueError) as caught:
                fetch_page(PUBLIC)
        return requested, str(caught.exception)

    def test_redirect_to_a_private_address_is_refused(self):
        requested, error = self.fetch_with_redirect_to("https://127.0.0.1/admin")
        self.assertEqual(requested, ["93.184.216.34"])
        self.assertIn("public https", error)

    def test_endless_redirects_stop(self):
        requested, error = self.fetch_with_redirect_to(PUBLIC)
        self.assertEqual(len(requested), 5)
        self.assertIn("Too many redirects", error)
