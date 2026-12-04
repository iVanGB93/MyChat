import json
import sqlite3
import time
from datetime import UTC, datetime

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_safe

from .peer_advertisement import MAX_REQUEST_BYTES, authenticate_advertisement, stage_advertisement
from .peer_directory import read_catalog, verify_catalog


def _catalog(now):
    try:
        filename = settings.AXONIC_PEER_DIRECTORY_FILE
        key = settings.AXONIC_PEER_DIRECTORY_PUBLIC_KEY
        if filename:
            return read_catalog(filename, key, now)
        document = settings.AXONIC_PEER_DIRECTORY_DOCUMENT
        if document:
            return verify_catalog(document.encode("utf-8"), key, now)
    except (OSError, ValueError, RecursionError):
        return None


@require_safe
def peer_directory(request):
    now = int(time.time())
    catalog = _catalog(now)
    if catalog is None:
        return JsonResponse(
            {"error": "directory_unavailable"}, status=503,
            headers={"Cache-Control": "no-store"},
        )
    envelope, payload = catalog
    age = min(300, payload["expiresAt"] - now)
    return JsonResponse(envelope, headers={"Cache-Control": f"public, max-age={age}, must-revalidate"})


@require_safe
def public_network(request):
    catalog = _catalog(int(time.time()))
    payload = catalog[1] if catalog else None
    published_at = datetime.fromtimestamp(payload["issuedAt"], UTC) if payload else None
    return render(request, "peer_directory.html", {"catalog": payload, "published_at": published_at})


@csrf_exempt  # The signed advertisement, rather than a browser session, authorizes this write.
@require_POST
def peer_advertisement(request):
    def result(status, code):
        return JsonResponse({"status": status}, status=code, headers={"Cache-Control": "no-store"})

    audience = settings.AXONIC_PEER_ADVERTISEMENT_AUDIENCE
    filename = settings.AXONIC_PEER_ADVERTISEMENT_DB
    accounts = settings.AXONIC_PEER_ADVERTISEMENT_ACCOUNTS
    if not audience or not filename or not accounts:
        return result("unavailable", 404)
    if not request.is_secure():
        return result("https_required", 400)
    if request.content_type != "application/json":
        return result("unsupported_content_type", 415)
    data = request.read(MAX_REQUEST_BYTES + 1)
    if len(data) > MAX_REQUEST_BYTES:
        return result("advertisement_too_large", 413)
    try:
        advertisement = authenticate_advertisement(
            json.loads(data.decode("utf-8")), audience, accounts, time.time_ns() // 1_000_000,
        )
    except (ValueError, RecursionError):
        return result("invalid_advertisement", 400)
    except PermissionError as error:
        return result(str(error), 403)
    try:
        status = stage_advertisement(filename, *advertisement)
    except sqlite3.Error:
        return result("staging_unavailable", 503)
    return result(status, 409 if status == "stale_advertisement" else 200)
