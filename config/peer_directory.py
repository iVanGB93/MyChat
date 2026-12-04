"""Validate and sign the public bootstrap catalog without contacting any peer."""

import argparse
import ipaddress
import json
import re
import sqlite3
import time
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


SCHEMA = "axonic-peer-directory-v1"
MAX_BYTES = 64 * 1024
MAX_AGE = 7 * 24 * 60 * 60
ACCOUNT = re.compile(r"axonic:1:[0-9a-f]{64}")
ENDPOINT = re.compile(r"wss://([a-z0-9.-]{1,253})/v2/axon")
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
CAPABILITIES = {"message-relay", "media-relay", "push"}


def _endpoint_is_public(endpoint):
    match = ENDPOINT.fullmatch(endpoint) if isinstance(endpoint, str) else None
    if not match:
        return False
    host = match[1]
    try:
        address = ipaddress.IPv4Address(host)
    except ValueError:
        labels = host.split(".")
        return (
            len(labels) > 1
            and labels[-1].isalpha()
            and labels[-1] not in {"local", "localhost", "internal", "test", "invalid"}
            and all(LABEL.fullmatch(label) for label in labels)
        )
    return address.is_global and not address.is_multicast


def validate_payload(payload, now):
    if not isinstance(payload, dict) or payload.keys() != {
        "schema", "revision", "issuedAt", "expiresAt", "peers"
    } or payload["schema"] != SCHEMA:
        raise ValueError("Invalid directory schema")

    revision, issued, expires = (payload[field] for field in ("revision", "issuedAt", "expiresAt"))
    if (any(type(value) is not int for value in (revision, issued, expires))
            or not 0 < revision <= 2**53 - 1
            or not 0 < issued <= now < expires
            or expires - issued > MAX_AGE):
        raise ValueError("Invalid or expired directory revision")

    peers = payload["peers"]
    if not isinstance(peers, list) or len(peers) > 100:
        raise ValueError("Invalid peer list")
    accounts = set()
    for peer in peers:
        if not isinstance(peer, dict) or peer.keys() != {"name", "account", "endpoint", "capabilities"}:
            raise ValueError("Invalid peer fields")
        name, account, endpoint, capabilities = (peer[key] for key in ("name", "account", "endpoint", "capabilities"))
        if (not isinstance(name, str) or not 0 < len(name) <= 80 or name != name.strip() or not name.isprintable()
                or not isinstance(account, str) or not ACCOUNT.fullmatch(account) or account in accounts
                or not _endpoint_is_public(endpoint)
                or not isinstance(capabilities, list)
                or not all(isinstance(item, str) and item in CAPABILITIES for item in capabilities)
                or len(set(capabilities)) != len(capabilities)):
            raise ValueError("Invalid peer identity, address or capabilities")
        accounts.add(account)


def sign_catalog(payload, key, now):
    validate_payload(payload, now)
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return {"payload": encoded, "signature": key.sign(encoded.encode("utf-8")).hex()}


def read_catalog(filename, public_key, now):
    with Path(filename).open("rb") as source:
        encoded = source.read(MAX_BYTES + 1)
    return verify_catalog(encoded, public_key, now)


def verify_catalog(encoded, public_key, now):
    if not re.fullmatch(r"[0-9a-f]{64}", public_key):
        raise ValueError("Directory is not configured")
    if len(encoded) > MAX_BYTES:
        raise ValueError("Directory document is too large")
    envelope = json.loads(encoded.decode("utf-8"))
    if not isinstance(envelope, dict) or envelope.keys() != {"payload", "signature"}:
        raise ValueError("Invalid directory envelope")
    payload, signature = envelope["payload"], envelope["signature"]
    if not isinstance(payload, str) or not isinstance(signature, str) or not re.fullmatch(r"[0-9a-f]{128}", signature):
        raise ValueError("Invalid directory signature format")
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key))
    try:
        key.verify(bytes.fromhex(signature), payload.encode("utf-8"))
    except InvalidSignature as error:
        raise ValueError("Directory signature verification failed") from error
    parsed = json.loads(payload)
    validate_payload(parsed, now)
    return envelope, parsed


def main():
    parser = argparse.ArgumentParser(description="Sign a versioned Axonic peer catalog offline")
    parser.add_argument("payload", type=Path)
    parser.add_argument("--key", required=True, type=Path, help="Operator's Ed25519 PEM private key")
    parser.add_argument("--output", required=True, type=Path, help="New file for the signed document")
    parser.add_argument("--staged", type=Path, help="Use staged addresses for peers already listed in the payload")
    args = parser.parse_args()
    try:
        key = load_pem_private_key(args.key.read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("The signing key must be Ed25519")
        now = int(time.time())
        payload = json.loads(args.payload.read_text(encoding="utf-8"))
        if args.staged:
            from .peer_advertisement import staged_addresses

            validate_payload(payload, now)
            addresses = staged_addresses(args.staged)
            for peer in payload["peers"]:
                if peer["account"] in addresses:
                    peer["endpoint"] = addresses[peer["account"]]
        envelope = sign_catalog(payload, key, now)
        encoded = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")) + "\n"
        if len(encoded.encode("utf-8")) > MAX_BYTES:
            raise ValueError("Directory document is too large")
        with args.output.open("x", encoding="utf-8") as output:
            output.write(encoded)
    except (OSError, ValueError, TypeError, sqlite3.Error) as error:
        parser.exit(1, f"Could not sign directory: {error}\n")
    print(f"Directory public key: {key.public_key().public_bytes_raw().hex()}")


if __name__ == "__main__":
    main()
