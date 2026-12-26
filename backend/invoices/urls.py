from django.urls import path, re_path
from rest_framework.routers import DefaultRouter
from rest_framework.urlpatterns import format_suffix_patterns

from .annual_statement import ANNUAL_STATEMENT_TEMPLATE
from .contract_pdf import CONTRACT_TEMPLATE_NAME
from .credit_pdf import CREDIT_NOTE_TEMPLATE
from .pdf import TEMPLATE_NAME
from .views import CreditViewSet, InvoiceViewSet
from .views_bank import BankImportViewSet, BankTransactionViewSet
from .views_charges import ChargeViewSet
from .views_dashboard import InvoiceDashboardView
from .views_reports import (
    AncillaryCostsView,
    AnnualReportView,
    AnnualStatementView,
    FinancialSummaryView,
    TariffOverviewView,
)
from .views_templates import (
    EmailTemplateListView,
    EmailTemplateView,
    PdfTemplatePreviewView,
    PdfTemplateView,
)
from .views_readiness import AttentionView, ReadinessView

router = DefaultRouter()
router.register("invoices", InvoiceViewSet, basename="invoice")
router.register("credits", CreditViewSet, basename="credit")
router.register("charges", ChargeViewSet, basename="charge")
router.register("bank-imports", BankImportViewSet, basename="bank-import")
router.register("bank-transactions", BankTransactionViewSet, basename="bank-transaction")

# These endpoints used to be @action methods on InvoiceViewSet. They are listed
# explicitly here — ahead of router.urls, so they win over the viewset's
# `invoices/<pk>/` detail route — which keeps their URLs byte-identical to what
# the router generated for them.
extracted_urlpatterns = [
    path("invoices/readiness/", ReadinessView.as_view(), name="invoice-readiness"),
    path("invoices/attention/", AttentionView.as_view(), name="invoice-attention"),
    path("invoices/dashboard/", InvoiceDashboardView.as_view(), name="invoice-dashboard"),
    path("invoices/annual-report/", AnnualReportView.as_view(), name="invoice-annual-report"),
    path("invoices/ancillary-costs/", AncillaryCostsView.as_view(), name="invoice-ancillary-costs"),
    path("invoices/annual-statement/", AnnualStatementView.as_view(), name="invoice-annual-statement"),
    path("invoices/financial-summary/", FinancialSummaryView.as_view(), name="invoice-financial-summary"),
    path("invoices/tariff-overview/", TariffOverviewView.as_view(), name="invoice-tariff-overview"),
    path(
        "invoices/pdf-template/",
        PdfTemplateView.as_view(
            template_name=TEMPLATE_NAME, audit_action_prefix="template.invoice_pdf", template_type="invoice"
        ),
        name="invoice-pdf-template",
    ),
    path(
        "invoices/contract-pdf-template/",
        PdfTemplateView.as_view(
            template_name=CONTRACT_TEMPLATE_NAME,
            audit_action_prefix="template.contract_pdf",
            template_type="contract",
        ),
        name="invoice-contract-pdf-template",
    ),
    path(
        "invoices/annual-statement-pdf-template/",
        PdfTemplateView.as_view(
            template_name=ANNUAL_STATEMENT_TEMPLATE,
            audit_action_prefix="template.annual_statement_pdf",
            template_type="annual_statement",
        ),
        name="invoice-annual-statement-pdf-template",
    ),
    path(
        "invoices/credit-note-pdf-template/",
        PdfTemplateView.as_view(
            template_name=CREDIT_NOTE_TEMPLATE,
            audit_action_prefix="template.credit_note_pdf",
            template_type="credit_note",
        ),
        name="invoice-credit-note-pdf-template",
    ),
    path("invoices/preview-pdf-template/", PdfTemplatePreviewView.as_view(), name="invoice-preview-pdf-template"),
    path("invoices/email-templates/", EmailTemplateListView.as_view(), name="invoice-email-templates"),
    re_path(
        r"^invoices/email-template/(?P<template_key>[a-z_]+)/$",
        EmailTemplateView.as_view(),
        name="invoice-email-template",
    ),
]

# format_suffix_patterns restores the `.json`/`.api` variants the router used to
# generate for these endpoints, so the extraction removes no URL at all.
urlpatterns = format_suffix_patterns(extracted_urlpatterns) + router.urls
