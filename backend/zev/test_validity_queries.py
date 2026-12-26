from datetime import date

import pytest
from django.db.models import Exists, OuterRef

from testing import factories
from zev.models import Participant


def january(day):
    return date(2026, 1, day)


@pytest.mark.django_db
def test_validity_filters_resolve_dates_from_the_outer_query():
    member = factories.ParticipantFactory(valid_from=january(14), valid_to=january(16))
    same_member = Participant.objects.filter(pk=OuterRef("pk"))
    first, last = OuterRef("valid_from"), OuterRef("valid_to")

    row = Participant.objects.annotate(
        active_at_end=Exists(same_member.active_on(last)),
        overlaps=Exists(same_member.active_during(first, last)),
        reversed_overlap=Exists(same_member.active_during(last, first)),
        literal_start=Exists(same_member.active_during(january(16), last)),
        literal_end=Exists(same_member.active_during(last, january(14))),
    ).get(pk=member.pk)

    assert row.active_at_end
    assert row.overlaps
    assert not row.reversed_overlap
    assert row.literal_start
    assert not row.literal_end


@pytest.mark.django_db
def test_validity_filters_preserve_related_manager_scope():
    zev = factories.ZevFactory(owner=None)
    member = factories.ParticipantFactory(zev=zev, valid_from=january(1))
    factories.ParticipantFactory(zev=factories.ZevFactory(owner=None), valid_from=january(1))
    meter = factories.MeteringPointFactory(zev=zev)
    assignment = factories.MeteringPointAssignmentFactory(
        metering_point=meter, participant=member, valid_from=january(1),
    )
    factories.MeteringPointAssignmentFactory(
        metering_point=factories.MeteringPointFactory(zev=zev), participant=member, valid_from=january(1),
    )

    for relation, expected in ((zev.participants, member), (meter.assignments, assignment)):
        assert list(relation.active_on(january(1))) == [expected]
        assert list(relation.active_during(january(1), january(2))) == [expected]


@pytest.mark.django_db
def test_filters_include_boundary_days_and_skip_empty_windows():
    zev = factories.ZevFactory(owner=None)
    ending = factories.ParticipantFactory(zev=zev, valid_from=january(1), valid_to=january(14))
    starting = factories.ParticipantFactory(zev=zev, valid_from=january(16))
    legacy = factories.ParticipantFactory(zev=zev, valid_from=january(16))
    zev.participants.filter(pk=legacy.pk).update(valid_to=january(14))

    members = zev.participants
    assert list(members.active_on(january(14))) == [ending]
    assert not members.active_on(january(15)).exists()
    assert list(members.active_on(january(16))) == [starting]
    assert set(members.active_during(january(14), january(16))) == {ending, starting}
    assert list(members.active_during(january(15), None)) == [starting]
    assert not members.active_during(january(18), january(17)).exists()
