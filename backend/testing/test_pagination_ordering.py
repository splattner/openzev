"""Require a unique tie-breaker in paginated lists (#489).

Separate LIMIT/OFFSET queries can repeat or skip tied rows. Check model
ordering and explicit view ordering because ``order_by()`` replaces the
model default.
"""

from django.apps import apps
from django.db.models import F
from django.test import TestCase

from tariffs.models import TariffPeriod

# Apps whose models we do not own; their ordering is not ours to change.
THIRD_PARTY_APP_LABELS = {
    "admin",
    "auth",
    "contenttypes",
    "sessions",
    "django_celery_beat",
    "django_celery_results",
    "token_blacklist",
}


def _ordered_field_names(ordering):
    """Extract the column even when an ordering expression specifies NULL placement.

    TariffPeriod uses this to select the same first band on every database.
    """
    for entry in ordering:
        if isinstance(entry, str):
            yield entry.lstrip("-")
            continue
        expression = getattr(entry, "expression", None)
        name = getattr(expression, "name", None)
        if name:
            yield name


def _is_total_order(model, ordering) -> bool:
    """True when *ordering* can never tie, i.e. it reaches a unique column."""
    for field_name in _ordered_field_names(ordering):
        if field_name in ("pk", model._meta.pk.name):
            return True
        try:
            field = model._meta.get_field(field_name)
        except Exception:  # noqa: BLE001 - related lookups like "provider__name"
            continue
        if getattr(field, "unique", False):
            return True
    return False


class OrderingParsingTests(TestCase):
    """The check above is only worth anything if it can read every shape of
    ordering entry. An expression it silently skipped would make a partial
    ordering look total."""

    def test_an_expression_ordering_is_read_through_to_its_column(self):
        self.assertFalse(_is_total_order(TariffPeriod, [F("time_from").asc(nulls_first=True)]))

    def test_a_unique_column_still_counts_after_an_expression(self):
        self.assertTrue(_is_total_order(TariffPeriod, [F("time_from").asc(nulls_first=True), "id"]))


class ModelOrderingIsTotalTests(TestCase):
    def test_every_model_ordering_reaches_a_unique_column(self):
        offenders = []
        for model in apps.get_models():
            if model._meta.app_label in THIRD_PARTY_APP_LABELS:
                continue
            ordering = list(model._meta.ordering or [])
            if not ordering:
                # No Meta.ordering means no implied cross-page promise; DRF
                # warns about unordered pagination separately.
                continue
            if not _is_total_order(model, ordering):
                offenders.append(
                    f"{model._meta.app_label}.{model.__name__} ordering={ordering} "
                    "— append 'id' so paginated walks cannot drop or duplicate rows"
                )
        self.assertEqual(offenders, [])


class ViewOrderingIsTotalTests(TestCase):
    """``.order_by()`` in a view *replaces* ``Meta.ordering``.

    So a model-level tiebreaker does not protect a list view that sorts for
    itself. These are the paginated list views that do; each is driven through
    a real request so the assertion covers the queryset the view actually
    paginates, not one reconstructed here.
    """

    def _ordering_for(self, view_class, user, path):
        from rest_framework.test import APIRequestFactory, force_authenticate

        request = APIRequestFactory().get(path)
        force_authenticate(request, user=user)
        view = view_class()
        view.request = view.initialize_request(request)
        view.format_kwarg = None
        return list(view.get_queryset().query.order_by)

    def setUp(self):
        from accounts.models import User, UserRole

        self.admin = User.objects.create_user(
            username="ordering_admin", password="pass1234", role=UserRole.ADMIN
        )

    def test_vat_rate_list_orders_by_a_unique_trailing_key(self):
        from accounts.views import VatRateListCreateView

        ordering = self._ordering_for(VatRateListCreateView, self.admin, "/api/v1/auth/vat-rates/")
        self.assertEqual(ordering[-1], "id", f"ordering={ordering}")

    def test_admin_api_key_list_orders_by_a_unique_trailing_key(self):
        from accounts.views import AdminApiKeyListView

        ordering = self._ordering_for(AdminApiKeyListView, self.admin, "/api/v1/auth/admin/api-keys/")
        self.assertEqual(ordering[-1], "id", f"ordering={ordering}")

    def test_user_list_orders_by_a_unique_column(self):
        """``username`` is unique, so this one is already a total order and
        needs no trailing id — asserted so a later rename cannot silently drop
        the guarantee."""
        from accounts.models import User
        from accounts.views import UserListCreateView

        ordering = self._ordering_for(UserListCreateView, self.admin, "/api/v1/auth/users/")
        self.assertEqual(ordering, ["username"])
        self.assertTrue(User._meta.get_field("username").unique)
