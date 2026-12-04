"""Verify approved AoN address advertisements and stage them for publication."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .peer_directory import _endpoint_is_public


SCHEMA = "axonic-peer-advertisement-v1"
MAX_REQUEST_BYTES = 2048


def authenticate_advertisement(body, audience, approved, now):
    if not isinstance(body, dict) or body.keys() != {"root", "endpoint", "issuedAt", "signature"}:
        raise ValueError("invalid_advertisement")
    root, endpoint, issued, signature = (body[key] for key in ("root", "endpoint", "issuedAt", "signature"))
    if (not isinstance(root, str) or not re.fullmatch(r"[0-9a-f]{64}", root)
            or not isinstance(signature, str) or not re.fullmatch(r"[0-9a-f]{128}", signature)
            or type(issued) is not int or not now - 300_000 <= issued <= now + 30_000
            or not _endpoint_is_public(endpoint)):
        raise ValueError("invalid_advertisement")
    identity = json.dumps(["axonic-account-v1", root], separators=(",", ":")).encode("ascii")
    account = "axonic:1:" + hashlib.sha256(identity).hexdigest()
    if account not in approved:
        raise PermissionError("unapproved_peer")
    signed = json.dumps([SCHEMA, audience, account, endpoint, issued], separators=(",", ":")).encode("ascii")
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(root)).verify(bytes.fromhex(signature), signed)
    except InvalidSignature as error:
        raise PermissionError("invalid_signature") from error
    return account, endpoint, issued


def stage_advertisement(filename, account, endpoint, issued):
    with closing(sqlite3.connect(filename, timeout=2)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS advertisements (
            account TEXT PRIMARY KEY, endpoint TEXT NOT NULL, issued INTEGER NOT NULL
        )""")
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute(
            "SELECT endpoint, issued FROM advertisements WHERE account = ?", (account,),
        ).fetchone()
        if previous == (endpoint, issued):
            return "unchanged"
        if previous and issued <= previous[1]:
            return "stale_advertisement"
        db.execute("""INSERT INTO advertisements VALUES (?, ?, ?)
            ON CONFLICT(account) DO UPDATE SET endpoint = excluded.endpoint, issued = excluded.issued
        """, (account, endpoint, issued))
        return "staged"


def staged_addresses(filename):
    uri = Path(filename).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        return dict(db.execute("SELECT account, endpoint FROM advertisements"))
