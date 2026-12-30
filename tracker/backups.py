"""Encrypted off-site backups. Only the owner's private key, kept off this server, opens them."""

import hashlib
import hmac
import os
import subprocess
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

import pyrage
from django.conf import settings
from django.db import connection

from .models import AdoptionRequest, MaintenanceRecord, Note, Planting, Tree, User, Zone

FOLDER = "database/"
MODELS = [User, Tree, Zone, AdoptionRequest, Planting, MaintenanceRecord, Note]


class BackupError(Exception):
    pass


def back_up():
    """Dump the database, check the dump, encrypt it and store it. Returns the file's name."""
    dump = dump_database()
    check_dump(dump)
    name = f"{FOLDER}richmond-trees-{datetime.now(UTC):%Y-%m-%dT%H%M%SZ}.dump.age"
    encrypted = encrypt(dump)
    send("PUT", name, body=encrypted)
    if [size for _, _, size in stored_backups(name)] != [len(encrypted)]:
        raise BackupError(f"The storage did not keep all of {name}.")
    return name


def dump_database():
    database = connection.settings_dict
    environment = os.environ | {
        "PGHOST": database["HOST"],
        "PGPORT": str(database["PORT"] or 5432),
        "PGUSER": database["USER"],
        "PGPASSWORD": database["PASSWORD"],
        "PGDATABASE": database["NAME"],
    }
    if sslmode := database["OPTIONS"].get("sslmode"):
        environment["PGSSLMODE"] = sslmode
    # Sessions only keep people signed in, so they don't belong in a backup.
    command = ["pg_dump", "--format=custom", "--exclude-table-data=django_session"]
    return run(command, env=environment)


def check_dump(dump):
    contents = run(["pg_restore", "--list"], input=dump).decode()
    for model in MODELS:
        table = model._meta.db_table
        if f" TABLE DATA public {table} " not in contents:
            raise BackupError(f"The dump has no data for the table {table}.")


def run(command, **options):
    result = subprocess.run(command, capture_output=True, timeout=600, check=False, **options)
    if result.returncode:
        raise BackupError(f"{command[0]} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def public_key():
    try:
        return pyrage.x25519.Recipient.from_str(settings.BACKUP_PUBLIC_KEY.strip())
    except pyrage.RecipientError:
        raise BackupError(
            "BACKUP_PUBLIC_KEY can't be used. It must be a standard age public key, which "
            "age-keygen makes with the option -pq=false."
        ) from None


def encrypt(data):
    return pyrage.encrypt(data, [public_key()])


def newest_backup():
    """Return the newest backup's (name, time, size in bytes), or None if there are none."""
    return max(stored_backups(FOLDER), key=lambda backup: backup[1], default=None)


def stored_backups(prefix):
    """Yield (name, time, size in bytes) for each stored file whose name starts with prefix."""
    query = {"list-type": "2", "prefix": prefix}
    while True:
        page = ElementTree.fromstring(send("GET", query=query))
        for item in page.iterfind("{*}Contents"):
            yield (
                item.findtext("{*}Key"),
                datetime.fromisoformat(item.findtext("{*}LastModified")),
                int(item.findtext("{*}Size")),
            )
        token = page.findtext("{*}NextContinuationToken")
        if not token:
            return
        query["continuation-token"] = token


def send(method, name="", query=None, body=b""):
    """Make a request to the bucket, signed with AWS Signature Version 4."""
    path = f"/{settings.BACKUP_BUCKET}/{quote(name)}"
    query_string = "&".join(
        f"{quote(key, safe='')}={quote(value, safe='')}"
        for key, value in sorted((query or {}).items())
    )
    headers = signed_headers(method, path, query_string, body, datetime.now(UTC))
    url = f"{settings.BACKUP_ENDPOINT}{path}{f'?{query_string}' if query_string else ''}"
    headers["Content-Type"] = "application/octet-stream"
    data = body if method == "PUT" else None
    with urlopen(Request(url, data=data, headers=headers, method=method), timeout=60) as response:
        return response.read()


def signed_headers(method, path, query_string, body, now):
    time = f"{now:%Y%m%dT%H%M%SZ}"
    scope = f"{now:%Y%m%d}/auto/s3/aws4_request"
    content_hash = hashlib.sha256(body).hexdigest()
    headers = {
        "host": urlsplit(settings.BACKUP_ENDPOINT).netloc,
        "x-amz-content-sha256": content_hash,
        "x-amz-date": time,
    }
    names = ";".join(headers)
    lines = "".join(f"{key}:{value}\n" for key, value in headers.items())
    request = "\n".join([method, path, query_string, lines, names, content_hash])
    request_hash = hashlib.sha256(request.encode()).hexdigest()
    key = f"AWS4{settings.BACKUP_SECRET_KEY}".encode()
    for part in scope.split("/"):
        key = hmac.digest(key, part.encode(), "sha256")
    signature = hmac.new(
        key, "\n".join(["AWS4-HMAC-SHA256", time, scope, request_hash]).encode(), "sha256"
    ).hexdigest()
    headers["Authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={settings.BACKUP_ACCESS_KEY}/{scope}, "
        f"SignedHeaders={names}, Signature={signature}"
    )
    return headers
