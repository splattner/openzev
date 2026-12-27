# ADR 0069: Verify the client address across the trusted proxy chain

- Status: Accepted
- Date: 2026-12-27

## Context

Bundled nginx previously overwrote the address supplied by the TLS edge.
Everyone using that proxy shared its rate limits and audit address. Counting
hops alone assumes every sender is a proxy. Django can also accept the first
scheme in a list, and DRF can use a malformed address as a throttle key.

## Decision

The public edge replaces client-supplied forwarding information. Internal
nginx appends its peer. Before audit and security, Django checks each proxy
from the socket outward against operator-supplied IPs or networks, stopping
at the configured hop count. It gives audit and DRF one normalized address
and conveys verified HTTPS through a private request metadata key.
[Production hardening](../specs/2026-09-production-hardening.md#2-transport-settings-and-proxy-trust)
specifies the algorithm and deployment settings.

## Consequences

Proxy deployments must identify and isolate the actual proxy sources. An
untrusted or incomplete path cannot assert HTTPS, so a mismatch can cause
redirect loops. Operators must upgrade images and proxy settings together.
A client IP can still represent a shared gateway or VPN. It never grants
access. Keep addresses in the existing scoped audit stream and out of
operational logs and metrics under [ADR 0051](0051-operational-logs-and-metrics-boundary.md).
A bounded warning identifies a rejected hop by ordinal and reason only.

Existing audit readers may now see the actual client IP where they saw
a proxy. Keep the audit scope and export exclusions. Operators should review
access and [retention](../specs/2026-05-audit-log-and-operational-traceability.md#91-operational-retention-guidance).
Self-service security notices can include the account holder's own address.
Administrator-triggered notices omit the administrator's IP from both the
queued task and the message to the affected account holder.

Per-IP throttles use the full verified address. Clients with multiple IPv6
addresses can therefore have multiple buckets. Prefix aggregation would
group other clients too. The choice of prefix and additional account limits
belongs to the separate authentication budget design.

## Alternatives considered

- Increasing the hop count alone cannot recover an overwritten address.
- Accepting the leftmost header trusts unverified input. Independent parsers
  for audit and throttling can disagree on malformed or equivalent addresses.
- Inferring trust from private address space would include unrelated workloads.

## References

- [OWASP ASVS 5.0.0, 15.3.4](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x24-V15-Secure-Coding-and-Architecture.md)
- [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html#event-collection)
- [Django proxy scheme settings](https://docs.djangoproject.com/en/6.0/ref/settings/#secure-proxy-ssl-header)
- [DRF client identification](https://www.django-rest-framework.org/api-guide/throttling/#how-clients-are-identified)
- [nginx proxy variables](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#var_proxy_add_x_forwarded_for)
