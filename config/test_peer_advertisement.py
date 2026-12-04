import hashlib
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from .peer_advertisement import SCHEMA, staged_addresses


class PeerAdvertisementTests(SimpleTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "advertisements.sqlite3"
        self.key = Ed25519PrivateKey.generate()
        self.root = self.key.public_key().public_bytes_raw().hex()
        identity = json.dumps(["axonic-account-v1", self.root], separators=(",", ":")).encode("ascii")
        self.account = "axonic:1:" + hashlib.sha256(identity).hexdigest()
        self.now = time.time_ns() // 1_000_000
        self.audience = "https://staging.example.com"
        self.old = "wss://old.example.com/v2/axon"
        self.new = "wss://new.example.com/v2/axon"
        self.url = reverse("peer-advertisement")
        self.enterContext(override_settings(
            AXONIC_PEER_ADVERTISEMENT_DB=str(self.database),
            AXONIC_PEER_ADVERTISEMENT_AUDIENCE=self.audience,
            AXONIC_PEER_ADVERTISEMENT_ACCOUNTS={self.account},
        ))

    def advertisement(self, endpoint, at, audience=None):
        message = [SCHEMA, audience or self.audience, self.account, endpoint, at]
        signature = self.key.sign(json.dumps(message, separators=(",", ":")).encode("ascii")).hex()
        return {"root": self.root, "endpoint": endpoint, "issuedAt": at, "signature": signature}

    def post(self, body):
        return self.client.post(self.url, body, content_type="application/json", secure=True)

    def test_address_changes_stage_without_changing_published_directory(self):
        published = reverse("peer-directory")
        saved = self.client.get(published)
        old = self.advertisement(self.old, self.now - 1000)
        new = self.advertisement(self.new, self.now)
        self.assertEqual(self.post(old).json(), {"status": "staged"})
        self.assertEqual(self.post(new).json(), {"status": "staged"})
        self.assertEqual(self.post(new).json(), {"status": "unchanged"})
        self.assertEqual(self.post(old).status_code, 409)
        self.assertEqual(self.post(self.advertisement(self.old, self.now)).status_code, 409)
        self.assertEqual(self.post({**new, "endpoint": self.old}).status_code, 403)
        self.assertEqual(staged_addresses(self.database), {self.account: self.new})
        self.assertEqual(self.client.get(published).content, saved.content)

    def test_requires_approved_identity_fresh_signature_and_https_before_storage(self):
        valid = self.advertisement(self.old, self.now)
        with override_settings(AXONIC_PEER_ADVERTISEMENT_ACCOUNTS={"axonic:1:" + "f" * 64}):
            self.assertEqual(self.post(valid).status_code, 403)
        wrong_audience = self.advertisement(self.old, self.now, "https://other.example.com")
        self.assertEqual(self.post(wrong_audience).status_code, 403)
        self.assertEqual(self.post(self.advertisement(self.old, self.now - 301_000)).status_code, 400)
        self.assertEqual(self.post(self.advertisement("wss://10.0.0.1/v2/axon", self.now)).status_code, 400)
        with override_settings(AXONIC_PEER_ADVERTISEMENT_DB=""):
            self.assertEqual(self.post(valid).status_code, 404)
        self.assertEqual(self.client.post(self.url, valid, content_type="application/json").status_code, 400)
        self.assertFalse(self.database.exists())
