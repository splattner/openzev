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

The web worker waits for each check. Concurrent checks consume additional
memory even with the account throttle. The child limits parser work but
shares the web process's OS identity. Strict pypdf parsing can
still recover some references. A viewer may interpret the same file
differently. Screening cannot rule out reader bugs or deceptive links.

The policy only covers new operator uploads. Administrative ZEV transfers
can restore historical deliveries using the existing signature and checksum
checks, without these extension, structure or scanner checks. Accept archives
only from trusted sources. Changing archive compatibility needs a separate
decision about preserving evidence and signed documents.

## Alternatives considered

Parsing in the web worker shares its memory and CPU budget. Rewriting or
rasterising uploads changes their contents and can lose accessibility.
Signature fields are form fields. Operators must export an unsigned copy
instead of relying on the application to strip a signature. Queuing a scan requires private staging and an additional
delivery state. A mandatory scanner would add a deployment dependency.

The operator upload policy draws on [ASVS 5.0.0 V5.2.2](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x14-V5-File-Handling.md)
and the [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).
See [pypdf security limits](https://pypdf.readthedocs.io/en/stable/user/security.html)
and [ClamD INSTREAM](https://docs.clamav.net/manual/Usage/ClamdProtocol.html#instream).
