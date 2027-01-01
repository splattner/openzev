"""PostgreSQL transaction locks for billing, metering and restore (ADRs 0038, 0041, 0042, 0049)."""

import zlib
from uuid import UUID

from django.db import connection


BILLING_INPUT_LOCK_NAMESPACE = 1641412
METER_IDENTITY_LOCK_NAMESPACE = 1641413
PARTICIPANT_LINK_LOCK_NAMESPACE = 1641414
SDAT_CAPACITY_LOCK_NAMESPACE = 1641415
BANK_ACCOUNT_LOCK_NAMESPACE = 1641416
RESTORE_LOCK_NAMESPACE = 1641417


def lock_zev_key_share(zev_id: UUID) -> None:
    """Prevent live restore from replacing the community while we lock its children."""
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute('SELECT "id" FROM "zev_zev" WHERE "id" = %s FOR KEY SHARE', [zev_id])


def lock_restore_target(zev_id: UUID | str) -> None:
    """Serialize restore admission even if the target has already been purged."""
    _lock_advisory(RESTORE_LOCK_NAMESPACE, _lock_key(zev_id))


def lock_billing_inputs(zev_id: UUID) -> None:
    """Serialize pricing and changes to readings after taking ZEV key-share."""
    _lock_advisory(BILLING_INPUT_LOCK_NAMESPACE, _lock_key(zev_id))


def lock_participant_links(zev_id: UUID, *, shared: bool = False) -> None:
    """Generation and credit corrections share this lock. Link changes take it exclusively."""
    _lock_advisory(PARTICIPANT_LINK_LOCK_NAMESPACE, _lock_key(zev_id), shared=shared)


def lock_meter_identities() -> None:
    """Call inside the transaction before validating or locking a point."""
    _lock_advisory(METER_IDENTITY_LOCK_NAMESPACE, 0)


def lock_sdat_capacity() -> None:
    """Admit one SDAT receipt or inspection at a time. Take it before any row lock."""
    _lock_advisory(SDAT_CAPACITY_LOCK_NAMESPACE, 0)


def lock_bank_accounts(accounts: set[str]) -> None:
    """Serialize first imports even when the account serves several communities."""
    for key in sorted({_lock_key(account) for account in accounts}):
        _lock_advisory(BANK_ACCOUNT_LOCK_NAMESPACE, key)


def _lock_key(value: str | UUID) -> int:
    # PostgreSQL's two-key advisory locks take signed 32-bit integers.
    key = zlib.crc32(str(value).encode())
    return key if key < 2**31 else key - 2**32


def _lock_advisory(namespace: int, key: int, *, shared: bool = False) -> None:
    if connection.vendor != "postgresql":
        return
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock_shared(%s, %s)" if shared else "SELECT pg_advisory_xact_lock(%s, %s)",
            [namespace, key],
        )
