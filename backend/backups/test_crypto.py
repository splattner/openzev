"""Encryption envelope and destination-secret tests (ADR 0024)."""

import base64
import hashlib
import io
import json
import os
import secrets
import subprocess
import sys

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.test import SimpleTestCase, override_settings

from backups import crypto

KEY_A = "A" * 40
KEY_B = "B" * 40

# Independent OZBK1 fixture generated with OpenSSL, KEY_A, prefix 01020304 and 16-byte chunks.
LEGACY = base64.b64decode(
    "T1pCSzEAAABxeyJhbGdvcml0aG0iOiAiQUVTLTI1Ni1HQ00iLCAiY2h1bmtfc2l6ZSI6IDE2LCAia2V5"
    "X2ZpbmdlcnByaW50IjogImYwYTJmYjgwYWMwNjk5MDciLCAibm9uY2VfcHJlZml4IjogIjAxMDIwMzA0"
    "In0AAAAg/4rlHcdDQsTIpEYceko0kzntYIjHxNqkh+35s7MrYOsAAAAVaIe6a9TpZ8BLjf22CeBy/oZ05T/t"
)


def split_envelope(raw: bytes) -> tuple[bytes, bytes]:
    start = 9 + int.from_bytes(raw[5:9], "big")
    return raw[:start], raw[start:]


def roundtrip(data: bytes, chunk_size: int = 16) -> bytes:
    sealed = io.BytesIO()
    crypto.encrypt_stream(io.BytesIO(data), sealed, chunk_size=chunk_size)
    sealed.seek(0)
    plain = io.BytesIO()
    crypto.decrypt_stream(sealed, plain)
    return plain.getvalue()


def seal(data: bytes, chunk_size: int = 16) -> bytes:
    sealed = io.BytesIO()
    crypto.encrypt_stream(io.BytesIO(data), sealed, chunk_size=chunk_size)
    return sealed.getvalue()


def unseal(raw: bytes) -> bytes:
    plain = io.BytesIO()
    crypto.decrypt_stream(io.BytesIO(raw), plain)
    return plain.getvalue()


@override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_A])
class EncryptionEnvelopeTests(SimpleTestCase):
    @override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_B, KEY_A])
    def test_ozbk1_decrypts_after_key_rotation(self):
        plain = io.BytesIO()
        fingerprint = crypto.decrypt_stream(io.BytesIO(LEGACY), plain)
        self.assertEqual(fingerprint, "f0a2fb80ac069907")
        self.assertEqual(plain.getvalue(), b"legacy OpenZEV backup")

    def test_fresh_archive_keys_and_authenticated_frames(self):
        # Verify the KDF, nonce sequence and associated data independently of the reader.
        keys = []
        chunk = b"same plaintext"
        for _ in range(2):
            preamble, frames = split_envelope(seal(chunk * 2, chunk_size=len(chunk)))
            self.assertEqual(preamble[:5], b"OZBK2")
            header = json.loads(preamble[9:])
            self.assertEqual(header["key_fingerprint"], "f0a2fb80ac069907")
            salt = bytes.fromhex(header["salt"])
            self.assertEqual(len(salt), 32)
            key = HKDF(
                algorithm=hashes.SHA256(), length=32, salt=salt, info=b"openzev-backup-archive-v2",
            ).derive(KEY_A.encode())
            keys.append(key)
            stream = io.BytesIO(frames)
            for counter, final in enumerate((b"\x00", b"\x01")):
                length = stream.read(4)
                self.assertEqual(int.from_bytes(length, "big"), len(chunk) + 16)
                aad = hashlib.sha256(preamble).digest() + counter.to_bytes(8, "big") + final + length
                frame = stream.read(len(chunk) + 16)
                self.assertEqual(AESGCM(key).decrypt(counter.to_bytes(12, "big"), frame, aad), chunk)
            self.assertEqual(stream.read(1), b"")
        self.assertNotEqual(keys[0], keys[1])

    def test_a_multi_chunk_archive_round_trips(self):
        data = os.urandom(1000)
        self.assertEqual(roundtrip(data), data)

    def test_an_exact_multiple_of_the_chunk_size_round_trips(self):
        """The last full chunk must still be marked final, not followed by an empty one."""
        data = os.urandom(64)
        self.assertEqual(roundtrip(data, chunk_size=16), data)

    def test_an_empty_archive_round_trips(self):
        self.assertEqual(roundtrip(b""), b"")

    def test_chunk_boundaries_have_exactly_one_final_frame_even_for_empty_input(self):
        for size in (0, 1, 15, 16, 17, 31, 32, 33):
            with self.subTest(size=size):
                data = bytes(range(size))
                sealed = seal(data, chunk_size=16)
                _, frames = split_envelope(sealed)
                count = max(1, (size + 15) // 16)
                self.assertEqual(len(frames), size + count * (4 + 16))
                self.assertEqual(unseal(sealed), data)

    def test_streams_use_bounded_reads_and_a_short_plaintext_read_is_not_eof(self):
        class GuardedReader(io.BytesIO):
            def __init__(self, data, limit, *, short=False):
                super().__init__(data)
                self.limit = limit
                self.short = short

            def read(self, size=-1):
                if not 0 < size <= self.limit:
                    raise AssertionError(f"Unexpected read of {size} bytes")
                return super().read(min(size, 31) if self.short else size)

        data = bytes(range(256)) * 8
        sealed, plain = io.BytesIO(), io.BytesIO()
        fingerprint = crypto.encrypt_stream(GuardedReader(data, 64, short=True), sealed, chunk_size=64)
        self.assertEqual(crypto.decrypt_stream(GuardedReader(sealed.getvalue(), 256), plain), fingerprint)
        self.assertEqual(plain.getvalue(), data)

    def test_ciphertext_does_not_contain_the_plaintext(self):
        secret = b"plaintext-client-secret-value"
        self.assertNotIn(secret, seal(secret * 4, chunk_size=64))

    def test_a_truncated_archive_fails_authentication(self):
        sealed = seal(os.urandom(200), chunk_size=16)
        # Drop the whole last chunk: every remaining chunk is individually valid,
        # so only the final-chunk flag can catch this.
        chunk_bytes = 4 + (200 % 16 or 16) + 16  # length prefix + last partial chunk + tag
        with self.assertRaises(crypto.BackupEnvelopeError):
            unseal(sealed[:-chunk_bytes])

    def test_both_versions_reject_every_truncation_and_appended_frames(self):
        for sealed in (LEGACY, seal(b"legacy OpenZEV backup")):
            for end in range(len(sealed)):
                with self.subTest(version=sealed[:5], end=end), self.assertRaises(crypto.BackupEnvelopeError):
                    unseal(sealed[:end])
            _, frames = split_envelope(sealed)
            with self.assertRaises(crypto.BackupEnvelopeError):
                unseal(sealed + frames)

    def test_a_reordered_chunk_fails_authentication(self):
        chunk_size = 16
        preamble, frames = split_envelope(seal(os.urandom(chunk_size * 4), chunk_size=chunk_size))
        stride = 4 + chunk_size + 16
        first, second = frames[:stride], frames[stride : 2 * stride]
        with self.assertRaises(crypto.BackupEnvelopeError):
            unseal(preamble + second + first + frames[2 * stride :])

    def test_a_flipped_bit_fails_authentication(self):
        sealed = bytearray(seal(os.urandom(64), chunk_size=16))
        sealed[-1] ^= 0x01
        with self.assertRaises(crypto.BackupEnvelopeError):
            unseal(bytes(sealed))

    def test_an_edited_header_fails_authentication(self):
        for sealed in (LEGACY, seal(b"secret data")):
            preamble, frames = split_envelope(sealed)
            # A larger chunk size is valid and leaves the key and nonce alone.
            edited = preamble.replace(b'"chunk_size": 16', b'"chunk_size": 17')
            self.assertNotEqual(edited, preamble)
            with self.assertRaisesRegex(crypto.BackupEnvelopeError, "authentication"):
                unseal(edited + frames)

    def test_a_changed_salt_or_frames_spliced_from_another_archive_fail(self):
        preamble, frames = split_envelope(seal(b"secret data"))
        _, other_frames = split_envelope(seal(b"secret data"))
        salt = json.loads(preamble[9:])["salt"].encode()
        edited = preamble.replace(salt, b"0" * 64)
        for raw in (edited + frames, preamble + other_frames):
            with self.assertRaisesRegex(crypto.BackupEnvelopeError, "authentication"):
                unseal(raw)

    def test_bad_header_fields_and_oversize_lengths_are_refused_before_authentication(self):
        preamble, frames = split_envelope(seal(b"abc"))
        meta = json.loads(preamble[9:])
        for changes in (
            {"salt": None}, {"salt": "ff" * 31}, {"salt": "ff" * 33}, {"salt": "zz" * 32},
            {"chunk_size": 0}, {"chunk_size": True}, {"chunk_size": 64 * 1024 * 1024 + 1},
            {"key_fingerprint": "invalid"}, {"algorithm": "unknown"},
        ):
            header = json.dumps(meta | changes).encode()
            with self.subTest(changes=changes), self.assertRaisesRegex(crypto.BackupEnvelopeError, "header|algorithm"):
                unseal(b"OZBK2" + len(header).to_bytes(4, "big") + header + frames)
        for raw in (b"OZBK2" + b"\xff" * 4, preamble + b"\xff" * 4, preamble + bytes(4)):
            with self.assertRaisesRegex(crypto.BackupEnvelopeError, "corrupt"):
                unseal(raw)
        with self.assertRaisesRegex(crypto.BackupEnvelopeError, "header is corrupt"):
            unseal(LEGACY.replace(b"01020304", b"010203  "))

    def test_the_writer_rejects_invalid_chunk_sizes_before_writing(self):
        for size in (True, 0, -1, 64 * 1024 * 1024 + 1):
            sealed = io.BytesIO()
            with self.subTest(size=size), self.assertRaises(ValueError):
                crypto.encrypt_stream(io.BytesIO(b"abc"), sealed, chunk_size=size)
            self.assertEqual(sealed.getvalue(), b"")

    def test_swapping_the_version_never_retries_with_a_different_format(self):
        for raw in (b"OZBK2" + LEGACY[5:], b"OZBK1" + seal(b"secret data")[5:]):
            with self.assertRaises(crypto.BackupEnvelopeError):
                unseal(raw)

    def test_not_an_envelope_is_refused(self):
        with self.assertRaises(crypto.BackupEnvelopeError):
            unseal(b"PK\x03\x04 a plain zip")

    def test_the_wrong_key_is_refused_and_the_required_fingerprint_named(self):
        sealed = seal(b"secret data")
        expected = crypto.key_fingerprint(KEY_A)
        with override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_B]):
            for raw in (LEGACY, sealed):
                with self.assertRaises(crypto.BackupKeyMissing) as raised:
                    unseal(raw)
                self.assertEqual(raised.exception.fingerprint, expected)
                self.assertIn(expected, str(raised.exception))

    def test_an_archive_written_with_an_old_key_still_opens_after_rotation(self):
        sealed = seal(b"written before the rotation")
        with override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_B, KEY_A]):
            self.assertEqual(unseal(sealed), b"written before the rotation")
            new = seal(b"after rotation")
        with override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_B]):
            self.assertEqual(unseal(new), b"after rotation")

    def test_no_key_configured_refuses_to_encrypt(self):
        with override_settings(BACKUP_ENCRYPTION_KEYS=[]):
            with self.assertRaises(crypto.BackupKeysNotConfigured):
                crypto.encrypt_stream(io.BytesIO(b"x"), io.BytesIO())

    def test_a_short_key_is_rejected(self):
        with override_settings(BACKUP_ENCRYPTION_KEYS=["too-short"]):
            with self.assertRaises(crypto.BackupKeyRejected):
                crypto.configured_keys()

    def test_is_encrypted_detects_the_magic_and_leaves_the_position(self):
        for raw, expected in ((LEGACY, True), (seal(b"abc"), True), (b"PK\x03\x04", False)):
            src = io.BytesIO(b"prefix" + raw)
            src.seek(6)
            self.assertEqual(crypto.is_encrypted(src), expected)
            self.assertEqual(src.tell(), 6)

    def test_an_unknown_version_cannot_fall_back_to_plain_zip(self):
        src = io.BytesIO(b"OZBK9" + LEGACY[5:])
        with self.assertRaises(crypto.BackupEnvelopeError):
            crypto.is_encrypted(src)
        self.assertEqual(src.tell(), 0)
        with self.assertRaises(crypto.BackupEnvelopeError):
            crypto.decrypt_stream(src, io.BytesIO())

    def test_a_key_that_encrypts_the_archive_derives_a_different_secret_key(self):
        """Domain separation: the same configured string must not produce the same
        key for archives and for destination secrets."""
        labels = (crypto._ARCHIVE_INFO, crypto._LEGACY_ARCHIVE_INFO, crypto._SECRET_INFO)
        self.assertEqual(len({crypto._derive(KEY_A, label, salt=None) for label in labels}), 3)


class KeyFingerprintTests(SimpleTestCase):
    def test_a_fingerprint_identifies_a_key_without_revealing_it(self):
        fingerprint = crypto.key_fingerprint(KEY_A)
        self.assertEqual(len(fingerprint), 16)
        self.assertNotIn(KEY_A, fingerprint)
        self.assertEqual(fingerprint, crypto.key_fingerprint(KEY_A))
        self.assertNotEqual(fingerprint, crypto.key_fingerprint(KEY_B))

    @override_settings(BACKUP_ENCRYPTION_KEYS=[])
    def test_no_active_fingerprint_without_a_key(self):
        self.assertEqual(crypto.active_fingerprint(), "")
        self.assertFalse(crypto.encryption_configured())


class BackupCreationPolicyTests(SimpleTestCase):
    """Valid keys allow creation under either flag; an empty list refuses only
    when required; a rejected entry always refuses, without leaking key material."""

    @override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_A], BACKUP_REQUIRE_ENCRYPTION=True)
    def test_valid_keys_are_allowed_when_encryption_is_required(self):
        crypto.ensure_backup_creation_allowed()

    @override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_A], BACKUP_REQUIRE_ENCRYPTION=False)
    def test_valid_keys_are_allowed_when_encryption_is_optional(self):
        crypto.ensure_backup_creation_allowed()

    @override_settings(BACKUP_ENCRYPTION_KEYS=[], BACKUP_REQUIRE_ENCRYPTION=True)
    def test_no_keys_are_refused_when_encryption_is_required(self):
        with self.assertRaises(crypto.BackupKeysNotConfigured) as raised:
            crypto.ensure_backup_creation_allowed()
        message = str(raised.exception)
        self.assertIn("BACKUP_ENCRYPTION_KEYS", message)

    @override_settings(BACKUP_ENCRYPTION_KEYS=[], BACKUP_REQUIRE_ENCRYPTION=False)
    def test_no_keys_are_allowed_when_encryption_is_optional(self):
        crypto.ensure_backup_creation_allowed()

    @override_settings(BACKUP_ENCRYPTION_KEYS=["too-short"], BACKUP_REQUIRE_ENCRYPTION=True)
    def test_a_rejected_key_refuses_even_when_encryption_is_required(self):
        with self.assertRaises(crypto.BackupKeyRejected):
            crypto.ensure_backup_creation_allowed()

    @override_settings(BACKUP_ENCRYPTION_KEYS=["too-short"], BACKUP_REQUIRE_ENCRYPTION=False)
    def test_a_rejected_key_refuses_even_when_encryption_is_optional(self):
        with self.assertRaises(crypto.BackupKeyRejected):
            crypto.ensure_backup_creation_allowed()

    @override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_A, "too-short"], BACKUP_REQUIRE_ENCRYPTION=False)
    def test_a_valid_first_key_followed_by_a_rejected_key_still_refuses(self):
        with self.assertRaises(crypto.BackupKeyRejected):
            crypto.ensure_backup_creation_allowed()

    @override_settings(BACKUP_ENCRYPTION_KEYS=["too-short"], BACKUP_REQUIRE_ENCRYPTION=True)
    def test_refusal_names_no_key_material(self):
        with self.assertRaises(crypto.BackupKeyRejected) as raised:
            crypto.ensure_backup_creation_allowed()
        self.assertNotIn("too-short", str(raised.exception))


class BackupRequireEncryptionDefaultTests(SimpleTestCase):
    """Required with DEBUG=False, permissive with DEBUG=True, explicit env wins either way.

    ``override_settings(DEBUG=...)`` cannot recalculate the already-imported
    default, so each case re-imports settings in an isolated process.
    """

    def setting_in_isolation(self, *, debug, require=None):
        from pathlib import Path

        backend = Path(__file__).resolve().parent.parent
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "PYTHONPATH": str(backend),
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "SECRET_KEY": secrets.token_urlsafe(50),
            "JWT_SIGNING_KEY": secrets.token_urlsafe(50),
            "DEBUG": debug,
            "DATABASE_URL": "postgresql://test:test@unused/test",
        }
        if require is not None:
            env["BACKUP_REQUIRE_ENCRYPTION"] = require
        # backend/.env would otherwise supply the "absent" variable via read_env.
        # Suppress it before settings import so the defaults are really tested.
        script = (
            "import environ; environ.Env.read_env = lambda *a, **k: None; "
            "import django; django.setup(); "
            "from django.conf import settings; "
            "print(settings.BACKUP_REQUIRE_ENCRYPTION)"
        )
        completed = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True, text=True, env=env, cwd=str(backend), timeout=60,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return completed.stdout.strip()

    def assert_setting(self, *, debug, require, expected):
        self.assertEqual(self.setting_in_isolation(debug=debug, require=require), expected)

    def test_required_by_default_in_production(self):
        self.assert_setting(debug="False", require=None, expected="True")

    def test_permissive_by_default_with_debug(self):
        self.assert_setting(debug="True", require=None, expected="False")

    def test_an_explicit_value_wins_in_production(self):
        self.assert_setting(debug="False", require="False", expected="False")

    def test_an_explicit_value_wins_with_debug(self):
        self.assert_setting(debug="True", require="True", expected="True")


@override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_A])
class DestinationSecretTests(SimpleTestCase):
    @override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_B, KEY_A])
    def test_a_pre_upgrade_destination_secret_still_opens_after_rotation(self):
        # Frozen Fernet token for KEY_A, independent of encrypt_secret.
        token = (
            b"gAAAAABlU_EAAQEBAQEBAQEBAQEBAQEBAbKiVx22WRYGUOmhk4Lvg_ZhJzNQMNl3"
            b"H-nEaeD7ZIgfmbiM8Kqt2wXWRMgiF7Z615fL_TZ2VqM8DYF7oDr6GYk="
        )
        self.assertEqual(crypto.decrypt_secret(token), "stored-destination-secret")

    def test_a_secret_round_trips(self):
        token = crypto.encrypt_secret("aws-secret-key")
        self.assertNotIn(b"aws-secret-key", token)
        self.assertEqual(crypto.decrypt_secret(token), "aws-secret-key")

    def test_a_secret_encrypted_under_a_retired_key_is_reported_not_garbled(self):
        token = crypto.encrypt_secret("aws-secret-key")
        with override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_B]):
            with self.assertRaises(crypto.BackupKeyMissing):
                crypto.decrypt_secret(token)

    def test_a_secret_survives_key_rotation(self):
        token = crypto.encrypt_secret("aws-secret-key")
        with override_settings(BACKUP_ENCRYPTION_KEYS=[KEY_B, KEY_A]):
            self.assertEqual(crypto.decrypt_secret(token), "aws-secret-key")

    @override_settings(BACKUP_ENCRYPTION_KEYS=[])
    def test_a_secret_cannot_be_stored_without_a_key(self):
        with self.assertRaises(crypto.BackupKeysNotConfigured):
            crypto.encrypt_secret("aws-secret-key")
