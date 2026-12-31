# SDAT transport adapters

23 December 2026. Companion to [automatic reception](2026-12-sdat-reception.md)
and [route evidence and decisions](2026-12-sdat-reception-sources.md).
Scope ends at the private receipt callback. No market ACK or source deletion.

## Operator contract

Bind each endpoint in `SDAT_TRANSPORTS` to one account and source directory.
Keep connection settings worker-only. Never accept them from web requests,
tenant records, uploaded XML or task arguments. Mount credentials read-only
outside the database. Rotate by replacing the secret and pins between polls.
Revoke compromised credentials at the server, disable the route and stop active
pickups. Use a new binding for a different source. Recheck authority at receipt.

| kind | Required options | Additional options |
| --- | --- | --- |
| `ftpes` | `host`, `username`, `password_file` | Port 21 and account root are fixed |
| `sftp` | `host`, `username`, `key_file`, `known_hosts` | `port` defaults to 22 and `directory` to the login directory |
| `gateway` | `protocol` of `ftpes` or `sftp`, absolute `directory` | `owner_uid` defaults to the worker's effective UID |

For pulls use a DNS hostname. Resolve once, reject the complete answer on
any non-public address and connect directly to a checked address per ADR 0055.
A proxy for the protocol or all protocols requires an explicit direct bypass.
Keep egress restricted to the peer and agreed ports. Connection and socket
operations use a 30 second timeout. Enforce a task deadline and concurrency
cap separately. Keep protocol debugging off.

### Swisseldex pickup

The [production manual, pp. 21–23](https://manuals.datahub.swisseldex.ch/production/user-manual-de.pdf#page=21)
describes hub pickup and recipient push. [Pages 57–58](https://manuals.datahub.swisseldex.ch/production/user-manual-de.pdf#page=57)
describe immutable root objects, commands and login limits. Use one schedule
per credential and space login attempts more than 60 seconds apart, including
retries. Each poll makes at most one login attempt. Use explicit AUTH TLS,
system CA and hostname checks on both channels, USER and PASS after TLS,
PBSZ 0 and PROT P. Pin passive transfers to the control peer on ports
40000–40249. Confirm that range with the operator before activation.
Require MLSD file size and modify facts, binary RETR and consistent SIZE and
MDTM after transfer. Refuse only the file if the listing omits either fact. Restart at byte zero after interruption. Arrange external
cleanup after confirmed custody and monitor the hub's 30-day expiry.
The hub closes connections after 10 idle seconds. Before activation confirm that
storing the largest expected file between two downloads stays below that, and that the
hub accepts data channels without TLS session reuse.

### Direct SFTP pickup

Use only by agreement. The worker uses [Paramiko](https://docs.paramiko.org/en/stable/api/transport.html)
with a dedicated private key. Verify the negotiated host key
against the dedicated OpenSSH known-hosts file before using the private key.
Use the bracketed hostname and port entry for nonstandard ports. Require an
isolated read-only account and immutable, uniquely named regular files published
by atomic rename. Compare the full listed `st_mode` (including permissions),
size and modification time with the opened handle and directory entry before
and after reading. Any change prevents handoff. The server must enforce the
directory boundary and prohibit link substitution.

### Authenticated gateway push

The operator's FTPES or SFTP server authenticates the configured peer.
Require TLS on both FTPES channels or pinned SSH client keys for SFTP.
The server enforces transport limits, records final receipt time in UTC,
overrides sender mtime with that time and moves the closed file atomically
from private staging to the final directory on the same filesystem.
Give the sender no filesystem access there. Mount only this endpoint's directory
read-only on the worker. The directory and files must belong to the configured
UID and grant no group or other access. Refuse directory symlinks throughout
the path. Skip symlinks, multiply linked files, special files and unsafe file
permissions. Compare device, inode, size, ctime and mtime through the open
descriptor before and after reading. Monitor skipped files at the gateway.

## Receipt, retry and capacity

`poll(config, receive, *, seen, failures)` returns the callback count on success.
Each poll lists at most 10,000 entries and hands off up to ten unseen objects.
Use visible single-component names of up to 256 characters ending in
`.xml` or `.xml.gz`. Require unique immutable names. The endpoint-scoped SHA-256
transport ID covers kind, name, length and source version. Source version
uses MLSD modify time, SFTP mtime or gateway mtime in nanoseconds.
`seen(transport_id)` defaults to false. Return true only for durable captures,
before download and without consuming the batch budget. `failures` maps
transport IDs to the time of their last failure and is kept for 24 hours in the shared
cache. A failed download or handoff ends the poll. The next poll tries failed files
last, oldest failure first, so other files continue. Replacing bytes
under identical metadata can evade detection and violates this contract.

Across all channels, limit gzip input to 50,000,000 bytes and plain or expanded
XML to 500,000,000 bytes. FTPES hub pickup also limits plain files to 50,000,000
bytes. Check listed size and actual byte count, including gzip identified by
suffix or magic on pickup. Receipt inspection enforces the expansion limit.

Stream into one private temporary file per running poll. Provision a private,
quota-limited temporary volume with space for one maximum-size XML file per
worker slot in addition to receipt storage. Call `receive` synchronously
with the rewound binary file and keyword arguments `transport_id` and `received_at`.
Receipt time is UTC pickup completion or trusted
gateway receipt. Transmission time remains unknown. The temporary file closes on return or exception.

On a failed operation raise `TransportError` with one fixed reason or the exception
class name, never a server reply, file name or credential. Store it as the route's
`poll_error` and in the `sdat.poll` audit event when pickup starts to fail. Earlier committed
receipts survive.

| Reason | Check |
| --- | --- |
| `settings`, `proxy` | Endpoint options, password file, direct route |
| `host_key`, `login`, `directory_access` | SSH pin, account, gateway directory owner and mode |
| `passive_port`, `reply_limit`, `listing_limit` | Server behaviour against this contract |
| `size_changed`, `file_changed` | File replaced during pickup |
| `file_refused` | A file outside the size limits, without listing facts or dated in the future |
| `capacity`, `transport_conflict`, `file_too_large` | Receipt storage refused the file |
| A class name such as `TimeoutError` or `SSLCertVerificationError` | Network, TLS or FTP reply |

Skip eligible files with out-of-range listed lengths or
future gateway receipt times. Continue with valid files and report the failure
after the batch. Ignore unpublished names regardless of timestamp.
[Email the operator](2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
when two polls in a row fail. Monitor stalled queues separately.
Resolve the cause at source and poll again. Disabling polling leaves remote
objects and existing receipts intact.

## Verification

Offline tests cover the FTP command sequence and TLS settings, passive peer
pinning, mixed public and private DNS answers, SFTP key mismatch and permission
changes, future-dated gateway files, incomplete listing facts, failing files, stable retry identity, byte count discrepancies, disguised
gzip and safe errors. Before activation exercise real certificate and key rotation,
server metadata compatibility, worker loss, idle disconnects, capacity, cleanup
and replay on a separately authorised test route.

## Operator provisioning

Set the `SDAT_TRANSPORTS` environment variable to a JSON object keyed by
endpoint name. Each value is an object with a `kind` and the options above.
For example, `{"central":{"kind":"ftpes","host":"hub.example","username":"pickup","password_file":"secret-mount/hub-password"}}`
shows the shape with fictional settings. Leave a web-only endpoint out of
this object. A configured endpoint is eligible for collection even when
web uploads are enabled.

Restrict management command access to the integration operator. Supply one
JSON object on standard input, up to 8,000,000 characters. Keep input and
output private. Unknown fields, duplicate keys and inline credential fields
fail. On failure the command rolls back all changes and names the input to correct,
such as `mandates[3].source`, but never its value.
Verify real identities, mandates and any evidence out of band before entry.

Run `python manage.py sdat_route provision` with a document like this synthetic
web-only example. Replace identifiers, references and validity periods with
the approved values.

```json
{
  "endpoint": "web-01",
  "web_enabled": true,
  "sender": "12X-PARTY-A-000K",
  "receiver": "12X-PARTY-B-000E",
  "sender_role": "MDR",
  "receiver_role": "CEM",
  "document_type": "E66",
  "process": "E88",
  "profile": "1p6",
  "valid_from": "2026-03-24T00:00:00Z",
  "valid_to": "2027-04-12T22:00:00Z",
  "mandates": [
    {
      "zev_id": "00000000-0000-4000-a000-000000000001",
      "reference": "approval-01",
      "source": "CH9876543210987000000000044440859",
      "direction": "consumption",
      "supply_from": "2026-04-01",
      "supply_to": "2026-12-31",
      "valid_from": "2026-03-24T00:00:00Z",
      "valid_to": "2027-04-12T22:00:00Z",
      "allow_partition": false
    }
  ]
}
```

Provision creates a route and 1–10,000 mandates atomically. Several routes can
share one endpoint. Across non-revoked routes on it, the pair of parties, their
roles, document type, process and profile must uniquely identify one route.
Use the same endpoint for every route served by one account. Reserve and poll
that account once. For shared pickup, read a bounded header from the temporary
file to select a live candidate. Malformed or unmatched input uses the first
live route in UUID order for private custody. Full inspection repeats the
header match and rejects any mismatch before release. Check for previously
sealed transport IDs across all routes at the endpoint.

It returns `route_id` and `mandate_ids` in input order. Endpoint names and
references use ASCII letters, digits, periods, underscores and hyphens.
Limits are 80 characters for endpoints, 100 for mandate references and
128 for proof references. Both optional flags default to false.
Without web access, the endpoint must exist in transport settings.

- Both parties use 16-character EIC-X codes. Use E66 with profile 1p6 or
  2p0, process E88 or C38, sender MDR, ASP or DEC and receiver CEM, DDQ,
  DEA, DEC or PQ. Refuse C40 and with it E31 until a settlement consumer exists.
- Each active ZEV must already exist. Use a 33-character source of uppercase
  letters, digits or hyphens. Use `consumption` or `production`. Existing meter identities must agree with tenant and direction.
  Unknown identities remain subject to mapping checks during reception.
- A mandate is needed for every delivered ID and direction, also for points that nobody bills.
  A vZEV can have a virtual metering point, with one ID for consumption and possibly
  another for feed-in. Without its mandates the whole document is withheld. The community
  [records these IDs as not imported](2026-03-metering-point-management.md#312-non-imported-ids).
- Offset-aware ISO validity windows include the start and exclude the end.
  Each mandate must fit its route. Civil supply dates include both endpoints.
  Reject overlapping validity and supply for the same source and direction
  among unrevoked mandates. Multiple tenants require explicit `allow_partition`
  on every unrevoked mandate. A web submission always remains single-tenant.

Run `python manage.py sdat_route proof` for independently verified delayed
web receipts. Supply `route_id`, `zev_id`, lowercase hexadecimal `sha256` of the
original bytes, a unique per-route `reference`, `transmitted_at` and `received_at`.
Transmission must match the [Swiss profile window](2026-12-sdat-reception.md#records-and-clocks)
and precede or equal receipt.
Receipt must be no later than now. Require a live web route throughout and
a mandate covering receipt through now. Give the resulting `receipt_ref` only
to the authorised uploader of that original.

Run `python manage.py sdat_route revoke-route` or
`python manage.py sdat_route revoke-mandate` with `{"id":"<uuid>"}`.
Repeating a revocation preserves the original time. To change a grant, revoke
it and register a new one. Revocation retains prior records. On a live route
pending readings retry within an hour once a new grant covers them.

If the route itself expired or was revoked, provision a new route and grants.
Request a fresh central delivery with its own transport identity. Polling skips
previously sealed objects on the same endpoint. The new receipt must pass all
checks independently. For identical bytes and the same blocks per community
it can replace a pending receipt with no committed result. If some communities
already finished, reconcile their results and request only the outstanding
blocks under a new document ID. Never resend completed readings as new work.
Route operations produce global audit events. Mandates and proofs produce
tenant-scoped events. The command records the action and generated target
UUID without exchange data, credentials or source references.

To register missing authority, run `python manage.py sdat_route add-mandate`
with `route_id` and one `mandate` object in the provision format. This returns
`mandate_id`. The same route limits and consent checks apply, including the
10,000 unrevoked mandates. Verify evidence
covering the actual exchange before registering a historical mandate.

Worker logs and [operator email](2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
report failed or quarantined receipts. `SDAT receipt requires operator review`
carries the receipt UUID as `job_id`. The audit event has the error code. Resolve the
cause before expiry.
After correcting a worker failure or missing grant, find the central receipt
UUID in the platform audit log. Run `python manage.py sdat_route retry-receipt`
with `{"id":"<uuid>"}`. Requeue only sealed, retained `failed` or `quarantined`
receipts on a live route with a mandate for an enabled community
covering exchange through now. Inspection rechecks the whole document and
every mandate. Web sessions use local status actions.
