# ADR 0072: Check operator PDFs locally before delivery

- Status: Accepted
- Date: 2026-12-27

## Context

One upload can reach every participant. A file signature alone says little
about the structure or interactive features of a PDF. Participants expect the
exact delivered bytes to remain available under [ADR 0045](0045-delivered-documents-are-immutable-and-addressed-to-the-participant.md).

## Decision

Check new operator documents synchronously before storage. Use the existing
pypdf dependency in a separate, resource-limited Python process. Reject
unsupported documents and store accepted bytes unchanged. Keep the policy at
the [upload boundary](../specs/2026-11-participant-document-inbox.md#52-write-operator-documents)
so it cannot alter issued PDFs or prevent retrieval of historical documents.

Operators with a trusted local ClamAV daemon can require a clean scan over
a Unix socket. Send only the bytes. Never submit documents or their hashes
to public scanning services. A configured scanner failure prevents delivery.

## Consequences

The web worker waits for one check per upload. Allow memory for concurrent
children and permit subprocesses and Unix resource limits. The child bounds
parser work but shares the web process's OS identity. This is structural
screening, with no guarantee against reader bugs or deceptive links. The
optional scanner depends on the operator's configuration and signature updates.

## Alternatives considered

Parsing in the web worker shares its memory and CPU budget. Rewriting or
rasterising uploads changes their contents and can lose accessibility or
signatures. Queuing a scan requires private staging and an additional
delivery state. A mandatory scanner would add a deployment dependency.

The policy follows [ASVS 5.0.0 V5.2.2](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x14-V5-File-Handling.md)
and the [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).
See [pypdf security limits](https://pypdf.readthedocs.io/en/stable/user/security.html)
and [ClamD INSTREAM](https://docs.clamav.net/manual/Usage/ClamdProtocol.html#instream).
