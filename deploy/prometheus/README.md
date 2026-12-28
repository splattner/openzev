# Security alerts for openZEV

The [private instance exporter](../../docs/user-guide/01-getting-started.md#private-prometheus-metrics)
counts committed audit events across all communities. Prometheus evaluates
the optional rules and Alertmanager routes notifications. Metrics alone send
nothing. Job failure emails and account notices work independently.

## Install and verify

1. Start in isolated staging. Restrict the unauthenticated HTTP exporter to
   scrapers on a private network. Use authenticated, encrypted transport
   across hosts and protect monitoring separately.
2. Upgrade the exporter and scrape one target every 30 seconds. Reserve one
   stable, non-personal `job` per installation across all clusters sharing
   Alertmanager. The example uses `openzev`. The Helm ServiceMonitor normally
   uses the [Service name](https://prometheus-operator.dev/docs/api-reference/api/#monitoring.coreos.com/v1.ServiceMonitorSpec),
   such as `openzev-metrics`. Check the actual job after discovery. Replace
   `job="openzev"` in rules, fixtures and routes and `job: openzev` in the
   `&warning` and `&critical` fixture anchors. Group names must be unique within
   each rule file.
3. Even when idle, check for ten `openzev_security_events_last_10m` series
   and two `openzev_security_events_last_hour` series for this job.
   `openzev_metrics_collection_success{collector="database"}` must be 1.
   Run both checks offline in this directory with Prometheus 3.13 LTS.

   ```sh
   promtool check rules security.rules.yml
   promtool test rules security.test.yml
   ```

4. Add [security.rules.yml](security.rules.yml) to Prometheus
   [`rule_files`](https://prometheus.io/docs/prometheus/latest/configuration/configuration/)
   and configure a private Alertmanager under `alerting.alertmanagers`.
   With Prometheus Operator, place `groups` under `spec` of a selected
   `PrometheusRule`. On [sharded installations](https://prometheus-operator.dev/docs/platform/sharding/#scraping-a-target-from-all-the-shards),
   evaluate centrally or ensure every evaluating shard scrapes the exporter.
   A shard without the target will report missing data.
5. Add a child route under `route.routes` before broader matches. Define
   the receiver separately and keep credentials in the monitoring secret store.

   ```yaml
   - matchers:
       - 'team="security"'
       - 'job="openzev"'
     receiver: security-on-call
     group_by: [job, alertname]
     group_wait: 10s
     group_interval: 5m
     repeat_interval: 1h
   ```

   Anonymous traffic can trigger `OpenZEVLoginFailures`, `OpenZEVOAuthFailures`
   and `OpenZEVUnresolvedChallenges`. For noisy alerts, put a narrower route
   first with the same filters, grouping and timers plus the selected alert
   names. Give that triage queue an owner and an escalation deadline.

   Set [`send_resolved: false`](https://prometheus.io/docs/alerting/latest/configuration/#receiver)
   on each dedicated integration. Require manual incident closure and track
   acknowledgement and backup escalation independently. A single event can
   clear after about twelve minutes, before the first hourly repeat.

   The rules take the maximum across replicas and keep only the job label.
   Keep external labels stable and non-sensitive. Drop replica labels via
   `alert_relabel_configs` on redundant Prometheus servers. Retain Alertmanager
   state beyond the repeat interval. Losing it can cause duplicates.
6. Run `promtool check config` and `amtool check-config` before reload.
   Check targets, rules, routes and silences afterwards. Monitor evaluation,
   delivery failures and monitoring availability independently.

## Drill before enabling notifications

Use synthetic data and a local capture receiver that cannot forward messages.
Never send a drill to real recipients.

- Replay the fixture thresholds on two targets under one job. Confirm one
  alert per rule and no identifiers, secrets or raw events. Verify backup
  escalation on missed acknowledgement and manual closure after resolution.
- Replay a passkey regression immediately after the rule clears. The same
  labels can share a notification if Alertmanager misses the clear between
  [group checks](https://prometheus.io/docs/alerting/latest/configuration/#route).
  Verify the open incident covers both events. Repeat after a full quiet
  group interval and verify a fresh notification.
- Omit one named signal from **all** targets until the receiver captures
  the missing-data alert. Allow for scraping, the two-minute hold and grouping.
  Restore the signal, confirm recovery and promote reviewed settings separately.

## Triage and escalation

Tune thresholds and fixture samples together for usual traffic, enrolments
and rotations. The [signal mapping and thresholds](../../docs/specs/2026-09-observability-logging-and-metrics.md#74-security-alerts)
apply across the installation. Rules evaluate every 30 seconds and keep
event alerts firing for two minutes after the condition clears.

| Signal | First check |
|---|---|
| `login_failure`, `oauth_failure` | Later successful sign-ins, provider health and account links |
| `mfa_failure`, `unresolved_challenge` | Identified accounts, expired challenges, rejected passkeys, clock drift and MFA keys |
| `reauth_failure` | Wrong passwords on email changes, active sessions and later address changes |
| `access_denied` | Denied account actions, impersonation, links, imports, governance and MCP calls, then any successes |
| `credential_change`, `privileged_change` | Approved rotations, enrolments, administrator grants, MFA policy and identity provider edits |
| `account_recovery` | Verify resets and recovery code use through a trusted second channel |
| `passkey_regression` | Verify the refused assertion with the authenticator owner |

Review warnings promptly. Escalate passkey regressions and missing data to
the incident lead immediately. Page the backup if the primary misses the
acknowledgement deadline. Involve the privacy contact for possible disclosure.

Record job, alert name and UTC start time. Have an authorised admin inspect
the [audit log](../../docs/user-guide/14-admin-console.md#audit-logs) from one hour
before onset through recovery, including both Swiss dates around midnight.
Keep personal details out of chat and ordinary tickets. Preserve evidence,
revoke affected sessions and credentials, and verify identity before re-enrolment.
Keep the incident assigned for at least one full group interval after the
rule clears. Recheck the rule, audit log and legitimate access before closure.

## Coverage, retention and recovery

- Throttling, unaudited reads, invalid links and failures before audit can
  leave gaps. Review successful impersonations separately. A failed current
  password check on the password change form has no matching audit event.
- Low rates can stay below threshold. Default budgets are 40 password attempts
  per IP per hour and 10 TOTP or recovery attempts per resolved account per
  hour. Identified passkey failures count toward the MFA alert but passkeys
  use a separate 30-request hourly IP budget. Correlate with private throttle
  metrics and provider logs. Alerts never block accounts.
- Monitor clock offset independently. An application clock ahead of the
  exporter delays detection. A clock ten minutes behind can hide new events
  from the short window even when every series looks healthy.
- **OpenZEVSecurityMetricsMissing** fires after two minutes with any required
  series missing. Check the job, exporter version, network, database collector
  and route. Restore the last working configuration. After any scrape, rule,
  Alertmanager or receiver outage, review the whole gap plus the preceding hour.
- Forward allowlisted logs and alert history over authenticated, encrypted
  transport to a separate security account. Archive audit evidence or keep
  encrypted backups. Filtered exports omit fields and stop at 5,000 events.
  Use a write-only sender, restrict and audit reads, monitor gaps, and
  verify integrity and isolated restores from immutable storage.
- Set expiry and verify deletion for each store, replica, export and backup.
  Document incident holds. The [local privacy sweep](../../docs/user-guide/14-admin-console.md#how-long-ip-addresses-are-kept)
  clears audit IPs and user agents after 365 days by default (`0` disables it).
  Audit rows, free text and external copies remain.
- Roll back the rules and dedicated routes before reverting the exporter.
  Keep shared routes, audit history and retention intact. Assign manual
  review until monitoring is restored.
