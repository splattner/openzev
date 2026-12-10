from datetime import date

import pytest

from allocation.validity import active_during
from testing import factories
from zev.models import Participant


def january(day):
    return date(2026, 1, day)


@pytest.mark.django_db
def test_validity_filters_preserve_related_manager_scope():
    zev = factories.ZevFactory(owner=None)
    alice = factories.ParticipantFactory(zev=zev, valid_from=january(1), valid_to=january(14))
    bob = factories.ParticipantFactory(zev=zev, valid_from=january(16))
    factories.ParticipantFactory(zev=factories.ZevFactory(owner=None), valid_from=january(1))
    legacy = factories.ParticipantFactory(zev=zev, valid_from=january(1))
    Participant.objects.filter(pk=legacy.pk).update(valid_from=january(16), valid_to=january(14))

    meter = factories.MeteringPointFactory(zev=zev)
    first = factories.MeteringPointAssignmentFactory(
        metering_point=meter, participant=alice, valid_from=january(1), valid_to=january(14),
    )
    second = factories.MeteringPointAssignmentFactory(
        metering_point=meter, participant=bob, valid_from=january(16),
    )
    factories.MeteringPointAssignmentFactory(
        metering_point=factories.MeteringPointFactory(zev=zev),
        participant=alice, valid_from=january(1), valid_to=january(14),
    )

    for relation, ending_id, starting_id in (
        (zev.participants, alice.pk, bob.pk),
        (meter.assignments, first.pk, second.pk),
    ):
        assert set(relation.active_on(january(14)).values_list("pk", flat=True)) == {ending_id}
        assert not relation.active_on(january(15)).exists()
        assert set(relation.active_on(january(16)).values_list("pk", flat=True)) == {starting_id}
        during = relation.active_during(january(14), january(16))
        assert set(during.values_list("pk", flat=True)) == {ending_id, starting_id}
        assert set(relation.active_during(january(15)).values_list("pk", flat=True)) == {starting_id}
        assert set(active_during(relation, january(15)).values_list("pk", flat=True)) == {starting_id}
        assert not relation.active_during(january(18), january(17)).exists()
