"""Encryption for backup artifacts and stored destination secrets.

Everything here hangs off ``settings.BACKUP_ENCRYPTION_KEYS``, a dedicated,
rotatable key list that is deliberately independent of
``MFA_ENCRYPTION_KEYS`` and ``SECRET_KEY`` — see ADR 0024. The first key
encrypts; every key can decrypt, so a rotation is: add the new key first, take
fresh backups, retire the old key once no retained archive or stored
destination secret still needs it.
Whether an empty list still permits plaintext is creation policy
(``settings.BACKUP_REQUIRE_ENCRYPTION``, enforced by
``ensure_backup_creation_allowed``).

Two different things are encrypted, with keys derived from the same
configured string under different HKDF ``info`` labels so a value encrypted
for one purpose can never be presented as the other:

* **Destination secrets** (an S3 secret access key stored on a
  ``BackupDestination`` row) — short, so Fernet is fine.
* **Archives** — arbitrarily large, so they are encrypted as a stream in
  authenticated chunks (AES-256-GCM). Fernet needs the whole message in
  memory to encrypt or decrypt and cannot be used here.

Envelope layout of a new encrypted archive::

    b"OZBK2"                          5-byte magic
    <uint32 header length><header>    JSON: algorithm, key fingerprint,
                                      chunk size, random HKDF salt
    (<uint32 length><ciphertext+tag>)+   one per chunk

OZBK2 derives a fresh archive key before starting the nonce counter at zero.
Each chunk authenticates the magic, framed header, position, final flag and
frame length. OZBK1 remains readable with its original key, nonce prefix
and associated data.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import struct
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

MAGIC = b"OZBK2"
_LEGACY_MAGIC = b"OZBK1"
ALGORITHM = "AES-256-GCM"
DEFAULT_CHUNK_SIZE = 1024 * 1024
# A key shorter than this is a passphrase, not a key. HKDF stretches entropy, it
# cannot create it, so a short human-chosen string would make the whole scheme
# guessable.
MIN_KEY_LENGTH = 32

_ARCHIVE_INFO = b"openzev-backup-archive-v2"
_LEGACY_ARCHIVE_INFO = b"openzev-backup-archive-v1"
_SECRET_INFO = b"openzev-backup-destination-secret-v1"

_GCM_TAG_LENGTH = 16
_MAX_HEADER_BYTES = 64 * 1024
_MAX_CHUNK_SIZE = 64 * 1024 * 1024
_SALT_BYTES = 32
_ZERO_PREFIX = bytes(4)
_CORRUPT_HEADER = "The encrypted archive header is corrupt."


class BackupCryptoError(Exception):
    """Base class; ``str(exc)`` is safe to show an administrator."""


class BackupKeysNotConfigured(BackupCryptoError):
    """``BACKUP_ENCRYPTION_KEYS`` is empty and something needs a key."""


class BackupKeyRejected(BackupCryptoError):
    """A configured key is unusable (for example too short to be a key)."""


class BackupKeyMissing(BackupCryptoError):
    """The archive or secret was encrypted under a key this instance lacks."""

    def __init__(self, message: str, *, fingerprint: str = ""):
        super().__init__(message)
        self.fingerprint = fingerprint


class BackupEnvelopeError(BackupCryptoError):
    """The encrypted archive is corrupt, truncated or has been tampered with."""


# ── keys ─────────────────────────────────────────────────────────────────────

def configured_keys() -> tuple[str, ...]:
    """The configured keys, validated. Empty when encryption is not set up."""
    keys = tuple(key for key in settings.BACKUP_ENCRYPTION_KEYS if key)
    for key in keys:
        if len(key) < MIN_KEY_LENGTH:
            raise BackupKeyRejected(
                f"A BACKUP_ENCRYPTION_KEYS entry is shorter than {MIN_KEY_LENGTH} characters. "
                "Generate one with "
                '`python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`.'
            )
    return keys


def encryption_configured() -> bool:
    return bool(configured_keys())


def ensure_backup_creation_allowed() -> None:
    """Refuse to create a new backup when policy requires encryption but no usable key exists.

    Keys are validated first, so a rejected entry raises ``BackupKeyRejected``
    even when the flag is off; an empty list raises ``BackupKeysNotConfigured``
    only when ``BACKUP_REQUIRE_ENCRYPTION`` is true. Decryption is unchanged.
    Safety backups follow this creation policy.
    """
    keys = configured_keys()
    if keys:
        return
    if settings.BACKUP_REQUIRE_ENCRYPTION:
        raise BackupKeysNotConfigured(
            "Backups require encryption on this instance. Configure BACKUP_ENCRYPTION_KEYS "
            "and restart the backend and workers before retrying."
        )


def key_fingerprint(key: str) -> str:
    """Identify ``key`` without revealing it: the first 16 hex of its SHA-256.

    Recorded in manifests so a restore can name the key it needs. A fingerprint
    identifies a key; it does not help anyone recover one.
    """
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def active_fingerprint() -> str:
    """Fingerprint of the key that encrypts new archives, or ``""`` if none."""
    keys = configured_keys()
    return key_fingerprint(keys[0]) if keys else ""


def _derive(key: str, info: bytes, *, salt: bytes | None) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=salt, info=info,
    ).derive(key.encode("utf-8"))


# ── destination secrets ──────────────────────────────────────────────────────

def _secret_fernet() -> MultiFernet:
    keys = configured_keys()
    if not keys:
        raise BackupKeysNotConfigured(
            "BACKUP_ENCRYPTION_KEYS is not configured, so a secret cannot be stored. "
            "Set the key, or supply the credentials through BACKUP_S3_ACCESS_KEY_ID / "
            "BACKUP_S3_SECRET_ACCESS_KEY instead."
        )
    return MultiFernet([
        Fernet(base64.urlsafe_b64encode(_derive(key, _SECRET_INFO, salt=None))) for key in keys
    ])


def encrypt_secret(value: str) -> bytes:
    """Encrypt ``value`` under the first configured key."""
    return _secret_fernet().encrypt(value.encode("utf-8"))


def decrypt_secret(token: bytes) -> str:
    """Decrypt ``token`` under any configured key."""
    try:
        return _secret_fernet().decrypt(bytes(token)).decode("utf-8")
    except InvalidToken as exc:
        raise BackupKeyMissing(
            "No configured BACKUP_ENCRYPTION_KEYS key can decrypt the stored secret. "
            "If a key was rotated out, restore it, or enter the secret again."
        ) from exc


# ── archive envelope ─────────────────────────────────────────────────────────

def _valid_chunk_size(size: int) -> bool:
    return type(size) is int and 0 < size <= _MAX_CHUNK_SIZE


def _aad(header_digest: bytes, counter: int, final: bool, frame_length: bytes) -> bytes:
    return header_digest + struct.pack(">QB", counter, 1 if final else 0) + frame_length


def _nonce(prefix: bytes, counter: int) -> bytes:
    return prefix + counter.to_bytes(8, "big")


def _read_exactly(src: BinaryIO, size: int) -> bytes:
    data = src.read(size)
    if len(data) != size:
        raise BackupEnvelopeError("The encrypted archive is truncated.")
    return data


def _read_magic(src: BinaryIO) -> bytes | None:
    magic = src.read(len(MAGIC))
    if magic in (MAGIC, _LEGACY_MAGIC):
        return magic
    if magic.startswith(b"OZBK"):
        # ZIP readers can skip arbitrary leading bytes. Never fall back to
        # treating an unknown envelope version as a plaintext archive.
        raise BackupEnvelopeError("Unsupported encrypted OpenZEV backup version.")
    return None


def is_encrypted(src: BinaryIO) -> bool:
    """Recognise both envelopes, rejecting unknown versions without moving the cursor."""
    position = src.tell()
    try:
        return _read_magic(src) is not None
    finally:
        src.seek(position)


def encrypt_stream(src: BinaryIO, dst: BinaryIO, *, chunk_size: int = DEFAULT_CHUNK_SIZE) -> str:
    """Encrypt ``src`` into ``dst`` under the first configured key.

    Read up to ``chunk_size`` bytes per frame. Look ahead for EOF because a
    short read can precede more data. Empty input produces one final frame.
    Returns the key fingerprint.
    """
    keys = configured_keys()
    if not keys:
        raise BackupKeysNotConfigured("BACKUP_ENCRYPTION_KEYS is not configured.")
    if not _valid_chunk_size(chunk_size):
        raise ValueError("chunk_size out of range")

    key = keys[0]
    fingerprint = key_fingerprint(key)
    salt = os.urandom(_SALT_BYTES)
    aead = AESGCM(_derive(key, _ARCHIVE_INFO, salt=salt))
    header = json.dumps(
        {
            "algorithm": ALGORITHM,
            "key_fingerprint": fingerprint,
            "chunk_size": chunk_size,
            "salt": salt.hex(),
        },
        sort_keys=True,
    ).encode("utf-8")
    preamble = MAGIC + struct.pack(">I", len(header)) + header
    header_digest = hashlib.sha256(preamble).digest()
    dst.write(preamble)

    counter = 0
    pending = src.read(chunk_size)
    while True:
        following = src.read(chunk_size)
        final = not following
        frame_length = struct.pack(">I", len(pending) + _GCM_TAG_LENGTH)
        aad = _aad(header_digest, counter, final, frame_length)
        sealed = aead.encrypt(_nonce(_ZERO_PREFIX, counter), pending, aad)
        dst.write(frame_length)
        dst.write(sealed)
        if final:
            return fingerprint
        pending = following
        counter += 1


def decrypt_stream(src: BinaryIO, dst: BinaryIO) -> str:
    """Decrypt ``src`` into ``dst``; returns the fingerprint of the key that opened it.

    Raises ``BackupKeyMissing`` (naming the required fingerprint) when this
    instance holds no matching key, and ``BackupEnvelopeError`` for anything
    that fails authentication — including a truncated or reordered archive.
    """
    magic = _read_magic(src)
    if magic is None:
        raise BackupEnvelopeError("This file is not an encrypted OpenZEV backup.")
    raw_length = _read_exactly(src, 4)
    (header_length,) = struct.unpack(">I", raw_length)
    if not 0 < header_length <= _MAX_HEADER_BYTES:
        raise BackupEnvelopeError(_CORRUPT_HEADER)
    header = _read_exactly(src, header_length)
    try:
        meta = json.loads(header)
        if meta["algorithm"] != ALGORITHM:
            raise BackupEnvelopeError("Unsupported backup encryption algorithm.")
        fingerprint = meta["key_fingerprint"]
        chunk_size = meta["chunk_size"]
        if not re.fullmatch(r"[0-9a-f]{16}", fingerprint):
            raise BackupEnvelopeError(_CORRUPT_HEADER)
        if not _valid_chunk_size(chunk_size):
            raise BackupEnvelopeError(_CORRUPT_HEADER)
        if magic == MAGIC:
            salt = bytes.fromhex(meta["salt"])
            if len(salt) != _SALT_BYTES:
                raise BackupEnvelopeError(_CORRUPT_HEADER)
            info = _ARCHIVE_INFO
            prefix = _ZERO_PREFIX
            header_digest = hashlib.sha256(magic + raw_length + header).digest()
        else:
            # OZBK1 used an unsalted key and authenticated only the JSON
            # header, counter and final flag. Never retry this on a v2 error.
            salt = None
            info = _LEGACY_ARCHIVE_INFO
            prefix = bytes.fromhex(meta["nonce_prefix"])
            if len(prefix) != 4:
                raise BackupEnvelopeError(_CORRUPT_HEADER)
            header_digest = hashlib.sha256(header).digest()
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise BackupEnvelopeError(_CORRUPT_HEADER) from exc

    key = next((k for k in configured_keys() if key_fingerprint(k) == fingerprint), None)
    if key is None:
        raise BackupKeyMissing(
            f"This backup is encrypted under a key this instance does not have "
            f"(fingerprint {fingerprint}). Add it to BACKUP_ENCRYPTION_KEYS.",
            fingerprint=fingerprint,
        )
    aead = AESGCM(_derive(key, info, salt=salt))
    max_sealed = chunk_size + _GCM_TAG_LENGTH

    def read_sealed() -> bytes | None:
        raw = src.read(4)
        if not raw:
            return None
        if len(raw) != 4:
            raise BackupEnvelopeError("The encrypted archive is truncated.")
        (length,) = struct.unpack(">I", raw)
        if not _GCM_TAG_LENGTH <= length <= max_sealed:
            raise BackupEnvelopeError("The encrypted archive is corrupt.")
        return _read_exactly(src, length)

    counter = 0
    current = read_sealed()
    if current is None:
        raise BackupEnvelopeError("The encrypted archive contains no data.")
    while current is not None:
        following = read_sealed()
        final = following is None
        frame_length = struct.pack(">I", len(current)) if magic == MAGIC else b""
        aad = _aad(header_digest, counter, final, frame_length)
        try:
            dst.write(aead.decrypt(_nonce(prefix, counter), current, aad))
        except InvalidTag as exc:
            raise BackupEnvelopeError(
                "The encrypted archive failed authentication: it is corrupted, truncated "
                "or has been tampered with."
            ) from exc
        current = following
        counter += 1
    return fingerprint
