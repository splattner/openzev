"""Check a proposed community against the shared account before importing or restoring it."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Q, Sum

from zev.locks import lock_bank_accounts

from .models import BankTransaction, ItemisedBankEntry

CENT = Decimal("0.01")


@dataclass
class BankSnapshot:
    """The bank rows that would replace one community's current rows."""

    rows: dict[str, dict] = field(default_factory=dict)
    payments: Counter = field(default_factory=Counter)
    details: set[tuple[str, str, bool]] = field(default_factory=set)
    restored_shares: dict[str, tuple[Decimal, Decimal]] = field(default_factory=dict)

    @classmethod
    def from_zev(cls, zev):
        snapshot = cls()
        snapshot.details.update(zev.itemised_bank_entries.values_list("entry_key", "detail_key", "transferred_cover"))
        for row in _rows(zev.bank_transactions.all()):
            snapshot.rows[str(row["pk"])] = row
            snapshot.payments[str(row["pk"])] = row["spent"].quantize(CENT)
        return snapshot

    def conflicts(self, zev_id, *, lock=False) -> bool:
        self.restored_shares.clear()
        # An older snapshot can remove a restriction even when it contains no bank rows.
        current = BankTransaction.objects.filter(zev_id=zev_id)
        existing_links = ItemisedBankEntry.objects.filter(zev_id=zev_id)
        keys = set(current.values_list("dedupe_key", flat=True))
        keys.update(key for pair in existing_links.values_list("entry_key", "detail_key") for key in pair)
        keys.update(row["dedupe_key"] for row in self.rows.values())
        keys.update(key for entry, detail, _ in self.details for key in (entry, detail))
        if not keys:
            return False
        if lock:
            # Serialize first imports too. A snapshot can carry a batch link
            # whose credit only exists in another community.
            accounts = {row["account"] for row in self.rows.values()}
            accounts.update(BankTransaction.objects.filter(dedupe_key__in=keys).values_list("account", flat=True))
            lock_bank_accounts(accounts)

        links = ItemisedBankEntry.objects.exclude(zev_id=zev_id).filter(
            Q(entry_key__in=keys) | Q(detail_key__in=keys),
        )
        pairs = self.details.union(links.values_list("entry_key", "detail_key", "transferred_cover"))
        keys.update(key for entry, detail, _ in pairs for key in (entry, detail))
        copies = BankTransaction.objects.filter(dedupe_key__in=keys)
        if lock:
            list(copies.select_for_update().order_by("pk").values_list("pk", flat=True))

        grouped = defaultdict(list)
        for row in _rows(copies.exclude(zev_id=zev_id)):
            grouped[row["dedupe_key"]].append(row)
        shared = set(grouped)
        incoming = {row["dedupe_key"]: row for row in self.rows.values()}
        for live in current:
            key = live.dedupe_key
            replacement = incoming.get(key, {})
            if key in shared:
                if live.status == BankTransaction.Status.REVERSED and replacement.get("status") != live.status:
                    return True
                if live.transferred_total_chf > Decimal(replacement.get("transferred_total_chf", 0)):
                    # Losing the only record of a reservation can free another community's money.
                    if all(peer["transferred_total_chf"] < live.transferred_total_chf for peer in grouped[key]):
                        return True
            if live.purged_shares and live.purged_shares != replacement.get("purged_shares"):
                return True
        for entry, detail, covered in existing_links.values_list("entry_key", "detail_key", "transferred_cover"):
            if (entry in shared or detail in shared) and (entry, detail, covered) not in pairs:
                return True
        for pk, row in self.rows.items():
            members = grouped[row["dedupe_key"]]
            restored = {**row, "spent": self.payments[pk]}
            # Count the returning row in the same snapshot as its surviving peers.
            # Only the restored community changes, never another community's records.
            for peer in members:
                if pk in peer["purged_shares"]:
                    total = peer["transferred_total_chf"]
                    local = Decimal(peer["purged_shares"][pk])
                    self.restored_shares[pk] = (total, local)
                    restored.update(transferred_total_chf=total, transferred_local_chf=local)
                    break
            members.append(restored)

        used = {entry for entry, _, covered in pairs if covered}
        for key, rows in grouped.items():
            if len({(row["account"], Decimal(row["amount"]), row["currency"], row["is_reversal"]) for row in rows}) > 1:
                return True
            if any(row["spent"] and (row["currency"] != "CHF" or row["is_entry_total"]) for row in rows):
                return True
            spent = sum(Decimal(row["spent"]) for row in rows).quantize(CENT)
            total = max(Decimal(row["transferred_total_chf"]) for row in rows)
            local = sum(Decimal(row["transferred_local_chf"]) for row in rows)
            reserved = max(0, total - local)
            reversed_credit = any(row["status"] == BankTransaction.Status.REVERSED for row in rows)
            if spent and (reversed_credit or any(row["is_reversal"] for row in rows)):
                return True
            if spent + reserved > min(Decimal(row["amount"]) for row in rows):
                return True
            if spent or reserved or reversed_credit:
                used.add(key)
            elif total:
                # The transferred total is here and its last booking was removed.
                used.discard(key)
        # Another community may still have the same link. Keeping the link
        # alone would not preserve the spending that currently covers it.
        covered = ItemisedBankEntry.covered().filter(detail_key__in=shared)
        if covered.exclude(entry_key__in=used).exists():
            return True
        return any(entry in used and detail in used for entry, detail, _ in pairs)


def _rows(query):
    return query.order_by().values(
        "pk", "dedupe_key", "account", "amount", "currency", "status", "is_reversal", "is_entry_total", "purged_shares",
        "transferred_total_chf", "transferred_local_chf",
    ).annotate(spent=Sum("payments__amount_chf", default=0))


def preserve_shared_balances(zev) -> None:
    """Before purge, carry spending and reversals forward on surviving copies."""
    keys = set(zev.bank_transactions.values_list("dedupe_key", flat=True))
    links = ItemisedBankEntry.objects.filter(
        Q(zev=zev) | Q(entry_key__in=keys) | Q(detail_key__in=keys),
    )
    pairs = set(links.values_list("entry_key", "detail_key"))
    connected = keys | {key for pair in pairs for key in pair}
    if not connected:
        return
    copies = BankTransaction.objects.filter(dedupe_key__in=connected)
    lock_bank_accounts(set(copies.values_list("account", flat=True)))
    owners = defaultdict(set)
    for key, owner in copies.select_for_update().order_by("pk").values_list("dedupe_key", "zev_id"):
        if owner != zev.pk:
            owners[key].add(owner)

    # A surviving total or detail still needs its link even if only this
    # community received the breakdown. Do not copy payer or invoice data.
    covered = set(ItemisedBankEntry.covered().filter(entry_key__in=keys).values_list("entry_key", flat=True))
    covered.update(links.filter(transferred_cover=True).values_list("entry_key", flat=True))
    ItemisedBankEntry.objects.bulk_create([
        ItemisedBankEntry(zev_id=owner, entry_key=entry, detail_key=detail, transferred_cover=entry in covered)
        for entry, detail in pairs for owner in owners[entry] | owners[detail]
    ], ignore_conflicts=True)
    ItemisedBankEntry.objects.filter(entry_key__in=covered).exclude(zev=zev).update(transferred_cover=True)

    shares = defaultdict(dict)
    live_ids = set()
    for row in _rows(copies):
        shares[row["dedupe_key"]].update(row["purged_shares"])
        live_ids.add(str(row["pk"]))
    for key in shares:
        shares[key] = {pk: amount for pk, amount in shares[key].items() if pk not in live_ids}
    for row in _rows(zev.bank_transactions.all()):
        if row["spent"]:
            shares[row["dedupe_key"]][str(row["pk"])] = str(row["spent"].quantize(CENT))

    peers = BankTransaction.with_spending().exclude(zev=zev).filter(dedupe_key__in=keys)
    survivors = list(peers.annotate(local_spent=Sum("payments__amount_chf")))
    for row in survivors:
        # As in a transfer, the missing community's share stays reserved.
        row.purged_shares = shares[row.dedupe_key]
        row.transferred_local_chf = (row.local_spent or Decimal(0)).quantize(CENT)
        row.transferred_total_chf = min(row.shared_spending, row.amount)
        if row.reversed_copy:
            row.status, row.reason = BankTransaction.Status.REVERSED, ""
    BankTransaction.objects.bulk_update(
        survivors, ["transferred_total_chf", "transferred_local_chf", "purged_shares", "status", "reason"],
    )
