"""``mcp.tool.call`` audit coverage (SPEC-2026-mcp-server §8)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from audit.models import AuditEvent, AuditEventSource, AuditEventStatus
from mcp_server.views import McpView
from testing.factories import ZevFactory
from zev.models import Team, TeamMembership, ZevAccessGrant

from .conftest import MCP_URL, call_tool, client_for, rpc

pytestmark = pytest.mark.django_db


class TestToolCallAudit:
    def test_successful_call_is_recorded(self, zev, owner_mcp_client):
        call_tool(owner_mcp_client, "list_zevs")

        event = AuditEvent.objects.get(action_type="mcp.tool.call")
        assert event.source == AuditEventSource.MCP
        assert event.status == AuditEventStatus.SUCCESS
        assert event.target_type == "mcp.Tool"
        assert event.target_id == "list_zevs"
        assert event.metadata_json["tool"] == "list_zevs"
        assert "api_key_prefix" in event.metadata_json
        assert "duration_ms" in event.metadata_json
        assert "subrequests" in event.metadata_json

    def test_zev_id_argument_is_attached_when_visible(self, owner_mcp_client, owner_user):
        zev = ZevFactory(owner=owner_user)
        call_tool(owner_mcp_client, "period_readiness", {"zev_id": str(zev.id)})

        event = AuditEvent.objects.filter(action_type="mcp.tool.call").latest("created_at")
        assert event.zev_id == zev.id

    @pytest.mark.parametrize("midnight", ["before_audit", "between_calls"])
    @pytest.mark.parametrize("direct_viewer", [True, False])
    def test_batch_rechecks_team_paths_for_each_call_after_midnight(self, owner_user, midnight, direct_viewer):
        day = timezone.localdate()
        zev = ZevFactory()
        team = Team.objects.create(name="Agency")
        TeamMembership.objects.create(team=team, user=owner_user)
        if direct_viewer:
            ZevAccessGrant.objects.create(zev=zev, user=owner_user, role="viewer")
        ZevAccessGrant.objects.create(zev=zev, team=team, role="viewer", valid_from=day, valid_to=day)
        client = client_for(owner_user)
        batch = []
        for i in (1, 2):
            params = {"name": "list_participants", "arguments": {"zev_id": str(zev.pk), "limit": i}}
            batch.append({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": params})

        audit = McpView._audit_tool_call

        def audit_around_midnight(*args, **kwargs):
            if midnight == "before_audit":
                today.return_value = day + timedelta(days=1)
            audit(*args, **kwargs)
            today.return_value = day + timedelta(days=1)

        with patch("zev.access._today", return_value=day) as today:
            with patch.object(McpView, "_audit_tool_call", audit_around_midnight):
                response = client.post(MCP_URL, batch, format="json")

        assert response.status_code == 200
        events = AuditEvent.objects.filter(action_type="mcp.tool.call")
        first, second = events.order_by("metadata_json__arguments__limit")
        assert first.status == AuditEventStatus.SUCCESS
        if midnight == "before_audit" and not direct_viewer:
            assert first.zev_id is None
            assert "via_teams" not in first.metadata_json
        else:
            assert first.zev_id == zev.pk
            assert first.metadata_json["via_teams"][0]["team"] == str(team.pk)
        assert second.status == (AuditEventStatus.SUCCESS if direct_viewer else AuditEventStatus.DENIED)
        assert second.zev_id == (zev.pk if direct_viewer else None)
        assert "via_teams" not in second.metadata_json

    def test_zev_not_visible_to_caller_is_not_attached(self, zev, owner_mcp_client, owner_user):
        other_owner_zev = ZevFactory()  # a different owner
        call_tool(owner_mcp_client, "period_readiness", {"zev_id": str(other_owner_zev.id)})

        event = AuditEvent.objects.filter(action_type="mcp.tool.call").latest("created_at")
        assert event.zev_id is None
        # The tool call itself still resolves to isError, not a leak.
        assert event.status == AuditEventStatus.DENIED

    def test_failed_tool_call_is_recorded_as_denied_or_failed(self, zev, owner_mcp_client, owner_user):
        call_tool(owner_mcp_client, "explain_invoice", {"invoice_id": str(uuid.uuid4())})
        event = AuditEvent.objects.filter(action_type="mcp.tool.call").latest("created_at")
        assert event.status in (AuditEventStatus.FAILED, AuditEventStatus.DENIED)

    def test_tools_list_does_not_write_an_audit_event(self, owner_mcp_client):
        rpc(owner_mcp_client, "tools/list")
        assert not AuditEvent.objects.filter(action_type="mcp.tool.call").exists()

    def test_initialize_does_not_write_an_audit_event(self, owner_mcp_client):
        rpc(owner_mcp_client, "initialize")
        assert not AuditEvent.objects.filter(action_type="mcp.tool.call").exists()
