import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from .peer_directory import SCHEMA, sign_catalog


class PeerDirectoryTests(SimpleTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name) / "peers.json"
        self.key = Ed25519PrivateKey.generate()
        self.now = int(time.time())
        self.payload = {
            "schema": SCHEMA, "revision": 1, "issuedAt": self.now - 1,
            "expiresAt": self.now + 600,
            "peers": [{
                "name": "Test AoN", "account": "axonic:1:" + "a" * 64,
                "endpoint": "wss://aon.example.com/v2/axon",
                "capabilities": ["message-relay"],
            }],
        }
        self.envelope = sign_catalog(self.payload, self.key, self.now)
        self.file.write_text(json.dumps(self.envelope), encoding="utf-8")
        self.enterContext(override_settings(
            AXONIC_PEER_DIRECTORY_FILE=str(self.file),
            AXONIC_PEER_DIRECTORY_PUBLIC_KEY=self.key.public_key().public_bytes_raw().hex(),
        ))
        self.url = reverse("peer-directory")

    def test_serves_exact_signed_bytes_without_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), self.envelope)
        self.key.public_key().verify(
            bytes.fromhex(response.json()["signature"]), response.json()["payload"].encode("utf-8"),
        )
        self.assertIn("max-age=300", response["Cache-Control"])
        self.assertEqual(self.client.head(self.url).status_code, 200)
        self.assertEqual(self.client.post(self.url).status_code, 405)
        self.assertContains(self.client.get(reverse("public-network")), "Test AoN")

    def test_invalid_expired_and_missing_catalogs_are_unavailable(self):
        expired = {**self.payload, "issuedAt": self.now - 60, "expiresAt": self.now - 1}
        stale = sign_catalog(expired, self.key, self.now - 2)
        for body in [
            {**self.envelope, "payload": self.envelope["payload"].replace("Test AoN", "Injected AoN")},
            stale,
            {"payload": "[none]", "signature": self.envelope["signature"]},
        ]:
            with self.subTest(body=body):
                self.file.write_text(json.dumps(body), encoding="utf-8")
                response = self.client.get(self.url)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response["Cache-Control"], "no-store")
                self.assertNotContains(self.client.get(reverse("public-network")), "Injected AoN")
        self.file.unlink()
        self.assertEqual(self.client.get(self.url).status_code, 503)
        self.assertEqual(self.client.get(reverse("privacy")).status_code, 200)

    def test_inline_catalog_uses_the_same_verification(self):
        with override_settings(AXONIC_PEER_DIRECTORY_FILE="", AXONIC_PEER_DIRECTORY_DOCUMENT=json.dumps(self.envelope)):
            self.assertEqual(self.client.get(self.url).json(), self.envelope)
        with override_settings(AXONIC_PEER_DIRECTORY_DOCUMENT=json.dumps(self.envelope)):
            self.file.unlink()
            self.assertEqual(self.client.get(self.url).status_code, 503)

    def test_signing_rejects_unsafe_endpoints_and_duplicate_identities(self):
        for endpoint in [
            "ws://example.com/v2/axon", "wss://127.0.0.1/v2/axon", "wss://10.0.0.1/v2/axon",
            "wss://239.0.0.1/v2/axon", "wss://aon.local/v2/axon", "wss://example.com/v2/axon?next=x",
        ]:
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                sign_catalog({**self.payload, "peers": [{**self.payload["peers"][0], "endpoint": endpoint}]}, self.key, self.now)
        with self.assertRaises(ValueError):
            sign_catalog({**self.payload, "peers": self.payload["peers"] * 2}, self.key, self.now)
