"""Serializers for bank files and the payments in them (SPEC-2026-12-bank-reconciliation-camt054)."""

from decimal import Decimal

from rest_framework import serializers

from zev.models import Zev

from .models import BankImport, BankTransaction


def _name_of(user) -> str | None:
    return (user.get_full_name() or user.email) if user is not None else None


class BankImportSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = BankImport
        fields = [
            "id", "zev", "file_name", "booked_count", "review_count",
            "reversed_count", "duplicate_count", "skipped_count", "created_by_name", "created_at",
        ]
        read_only_fields = fields

    def get_created_by_name(self, obj) -> str | None:
        return _name_of(obj.created_by)


class BankFileUploadSerializer(serializers.Serializer):
    zev = serializers.PrimaryKeyRelatedField(queryset=Zev.objects.all())
    file = serializers.FileField()


class OtherZevPaymentsSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    count = serializers.IntegerField()


class BankImportResultSerializer(BankImportSerializer):
    """Include counts for other communities the importer manages."""

    other_zevs = OtherZevPaymentsSerializer(many=True, read_only=True)

    class Meta(BankImportSerializer.Meta):
        fields = [*BankImportSerializer.Meta.fields, "other_zevs"]
        read_only_fields = fields


class BankTransactionPaymentSerializer(serializers.Serializer):
    invoice_id = serializers.UUIDField()
    invoice_number = serializers.CharField(source="invoice.invoice_number")
    amount_chf = serializers.DecimalField(max_digits=10, decimal_places=2)


class BankTransactionSerializer(serializers.ModelSerializer):
    reason = serializers.SerializerMethodField()
    remaining = serializers.SerializerMethodField()
    payments = BankTransactionPaymentSerializer(many=True, read_only=True)
    invoice_number = serializers.CharField(read_only=True, allow_null=True)
    resolved_by_name = serializers.SerializerMethodField()

    class Meta:
        model = BankTransaction
        fields = [
            "id", "zev", "booked_on", "amount", "currency", "is_reversal", "remaining",
            "reference", "debtor_name", "remittance", "status", "reason", "note", "payments", "invoice_number",
            "resolved_by_name", "created_at",
        ]
        read_only_fields = fields

    def get_reason(self, obj) -> str:
        if obj.status == BankTransaction.Status.OPEN and not obj.is_reversal and not obj.remaining():
            return BankTransaction.Reason.BATCH_WITHOUT_DETAILS if obj.itemised else BankTransaction.Reason.USED_ELSEWHERE
        return obj.reason

    def get_remaining(self, obj) -> str:
        return f"{obj.remaining():.2f}"

    def get_resolved_by_name(self, obj) -> str | None:
        return _name_of(obj.resolved_by)


class AssignBankTransactionSerializer(serializers.Serializer):
    invoice = serializers.UUIDField()
    expected_remaining = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal(0), required=False)
    # Default: everything the invoice still needs, up to what is left of the payment.
    amount_chf = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01"), required=False,
    )


class DismissBankTransactionSerializer(serializers.Serializer):
    expected_remaining = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal(0))
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
