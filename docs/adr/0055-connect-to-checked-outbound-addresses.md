# ADR 0055: Connect to the addresses checked for each outbound request

- Status: Accepted
- Date: 2026-12-12

## Context

Tariff downloads use operator URLs supplied by users. OAuth sends a client
secret or bearer token to an admin-configured provider. Both paths checked the
destination before handing the hostname to an HTTP client that could resolve
it again. A forward proxy could make its own independent choice of address.

## Decision

For these two paths, resolve once per request and check the complete TCP
answer before connecting. Use the resulting socket addresses in resolver
order. Keep the URL authority for the HTTP Host header and the original
hostname for TLS and certificate verification. Repeat the entire process on
each tariff redirect. OAuth refuses redirects.

Refuse a request that requires a forward proxy. An operator can explicitly
authorize direct access to specific hosts with `NO_PROXY`. The private IdP
setting changes only which addresses OAuth accepts.

## Consequences

The connection uses a checked address even if DNS changes. Deployments that
require a forward proxy for these destinations cannot use these features
until they permit direct access. Keep network egress controls in place.
The standard library integration uses the per-connection socket factory in
`http.client`. Socket-level tests must continue to cover both HTTP and HTTPS
when upgrading Python.

## Alternatives considered

Replacing the URL hostname with an IP also changes the HTTP and TLS identities.
A process-wide resolver override could affect unrelated concurrent requests.
Ignoring proxy settings would bypass deployment policy, and forwarding the
hostname would lose control of the destination.
