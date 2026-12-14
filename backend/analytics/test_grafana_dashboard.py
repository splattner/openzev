import json
from collections import defaultdict
from pathlib import Path

from analytics.dataset import MAX_SPAN_DAYS

DASHBOARD = Path(__file__).resolve().parents[2] / "deploy/grafana/dashboards/openzev-analytics.json"


def test_hourly_panels_show_a_week_and_monthly_panels_follow_the_dashboard():
    dashboard = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    overrides = defaultdict(set)
    for panel in dashboard["panels"]:
        for target in panel.get("targets", []):
            params = {p["key"]: p["value"] for p in target["url_options"]["params"]}
            assert params["from"] == "${__from:date:YYYY-MM-DD}"
            assert params["to"] == "${__to:date:YYYY-MM-DD}"
            overrides[params["granularity"]].add(panel.get("timeFrom"))

    assert overrides["month"] == {None}
    assert overrides["hour"] == {"7d"}
    # A rolling week can span eight inclusive dates.
    assert MAX_SPAN_DAYS["hour"] >= 8
