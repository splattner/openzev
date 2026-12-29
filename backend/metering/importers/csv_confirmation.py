"""Bind a CSV approval to its inputs and return the original result on retry."""

import hashlib
import json
import uuid
from datetime import timedelta

from django.core import signing

from metering.models import CsvConfirmation


SALT = "metering.csv.confirm.v1"
CONFIRMATION_SECONDS = 30 * 60


class PreviewChanged(Exception):
    """The caller must load another preview before importing."""


def fingerprint(file, user, zev, settings):
    file.seek(0)
    checksum = hashlib.sha256()
    for chunk in iter(lambda: file.read(65536), b""):
        checksum.update(chunk)
    digest = checksum.hexdigest()
    file.seek(0)
    body = [digest, getattr(file, "name", ""), str(user.pk), str(zev.pk), settings]
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def sign_preview(request_digest, state):
    return signing.dumps([str(uuid.uuid4()), request_digest, state], salt=SALT)


def verify_preview(token, request_digest):
    if token:
        try:
            key, digest, state = signing.loads(token, salt=SALT, max_age=CONFIRMATION_SECONDS)
            if digest == request_digest:
                return key, state
        except signing.BadSignature:
            pass
    return None, None


def prior_import(key):
    receipt = CsvConfirmation.objects.select_related("log").filter(pk=key).first()
    if receipt is None:
        return None
    if receipt.log is None:
        raise PreviewChanged
    return receipt.log


def consume(key, log):
    receipt = CsvConfirmation.objects.create(pk=key, log=log)
    cutoff = receipt.consumed_at - timedelta(seconds=CONFIRMATION_SECONDS)
    CsvConfirmation.objects.filter(consumed_at__lt=cutoff).delete()
