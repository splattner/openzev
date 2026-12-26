# SDAT reception evidence and route decisions

Decision note, 23 December 2026. Applies to ZEV, vZEV and LEG. The sources describe market exchange and Datahub behaviour. See the [operator contract](2026-12-sdat-transport.md) for transport controls and [reception](2026-12-sdat-reception.md) for authorisation and replay rules. No live route, signed agreement or test credentials were verified.

## Which rules apply

The [VSE catalogue](https://www.strom.ch/sdat) publishes editions ahead of implementation. The [2026 main document, §1.5](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-grundlagen-und-definitionen.pdf#page=11) takes effect **13 April 2027**. Record each approved bundle's edition and digest, including imports, as in the [2025 importer references](2026-03-metering-import-and-quality.md#42-sdat-ch-ebix-xml-importer).

| Exchange dates inclusive | ValidatedMeteredData | AggregatedMeteredData |
| --- | --- | --- |
| 21 February 2023 through 23 March 2026 | 1p5 | 1p2 |
| 24 March 2026 through 12 April 2027 | 1p6 | 1p3 |
| From 13 April 2027 | 2p0 | 2p0 |

[VSE Annex 4, §4](https://www.strom.ch/system/files/media/documents/20261207-be-standardisierter-datenaustausch-ch-anhang4-xml-schemas.pdf#page=10) specifies receiver readiness and validity dates. It does not settle historical replay evidence. Preserve the authenticated original exchange time separately from the measurement period, XML creation, later upload and processing. Confirm the cutover clock and delayed delivery policy with the sender. Hold unproven or unsupported versions for review.

The [2026 VSE example archive](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-beispieldaten%20(1).zip)
reviewed on 23 December had SHA-256 `e85527f6fbb22767ec424d4c3ea330d9a5bcbf2f789a18c16c25668c9f3c29b0`.
Manual inspection of E31 and E66 confirmed the unversioned 2p0 root names and the community and source structures.
The E66 1p6 and 2p0 schemas both fix the optional `BusinessReasonType` attribute `codeListID` to `VSE`, including for `ebIXCode` E88.

## Transport and recovery

- [VSE 2026 §§4.11–4.13](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-grundlagen-und-definitionen.pdf#page=20) specify explicit FTP over TLS (FTPES), normally port 21 with data ports 40000–40249, and the same channel for acknowledgements. Confirm bilateral terms for direct SFTP. The [Swisseldex routing offer](https://www.swisseldex.ch/datahub/routing/) and [Quickstart, p. 2](https://manuals.datahub.swisseldex.ch/quick_start_guide-de.pdf#page=2) describe FTPS push to a recipient server or collection from the hub.
- [Swisseldex §§3.4.2–3.4.2.2](https://manuals.datahub.swisseldex.ch/production/user-manual-de.pdf#page=18) describe one shared inbox for incoming SDAT messages. A single pickup can include several senders, document types and processes. Select the route from the message header within that endpoint.
- The [Swisseldex manual, 28 September 2026, §§3.4–3.5](https://manuals.datahub.swisseldex.ch/production/user-manual-de.pdf#page=21) describes a configured push directory. **A failure notification counts as delivery to the hub's satisfaction even if the recipient server was unreachable.** No further delivery attempts follow that notification. Monitor the portal and recover the attachment before its 30-day deletion. Record the notification and proof of retrieval separately. Agree which evidence counts for deadlines.
- Agree who may delete collected hub files after confirmed custody. Uncollected messages expire after 30 days. [Manual §§4.2–4.4](https://manuals.datahub.swisseldex.ch/production/user-manual-de.pdf#page=57) excludes rename and restart commands. Account for a 10-second idle timeout and rejection of repeated logins within 60 seconds.
- VSE requires unique names up to 256 characters with uppercase ASCII letters, digits, hyphen and underscore in the stem. Timestamp, sender X-code, document type, recipient X-code and free text are recommended components. Accept SDAT XML as `.xml` or gzip as `.xml.gz`. VSE caps metering files at 50 MB compressed and 500 MB expanded and splits oversized deliveries by metering point. Swisseldex describes both “smaller than 50 MB” and rejection above 50 MB, and mentions both 512 and 500 MB expanded in different contexts ([manual](https://manuals.datahub.swisseldex.ch/production/user-manual-de.pdf), connection instructions and §4). Verify byte units and equality at each hop. A hub upload rejection may appear only in the FTP client log.

## Authority and message identity

[Swissgrid](https://www.swissgrid.ch/de/home/customers/topics/eic.html) recognises both community and service-provider X-codes. [Swisseldex §6.1](https://manuals.datahub.swisseldex.ch/production/user-manual-de.pdf#page=73) groups CEM, DEC, GD and UD under EV. Require evidence of delegation for the platform or dedicated recipient, including covered points, communities, periods, purposes and revocation. [VSE 2026 §2.5](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-grundlagen-und-definitionen.pdf#page=14) assumes authority and allows counterparties to request evidence. Account access alone cannot establish that authority.

[VSE 2026 metering processes §§1.11–1.13](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-messdatenaustauschprozesse.pdf#page=50) also use C40 for a transmission operator flow. Only the authorised LEG representative flows go to settlement, individual E66 and aggregate E31. Provisional deliveries repeat five days of data. A repeated period can contain revisions. The cited sources give no cross-channel uniqueness guarantee for filenames or transport IDs.

## Decisions before enabling a route

1. Record the contracting party, delegated processing and redistribution rights, key rotation and revocation owners, and permitted retention for originals, rejected files, subsets and evidence. Obtain the actual usage agreement referenced by [Swisseldex](https://www.swisseldex.ch/datahub/routing/). The public [terms](https://www.swisseldex.ch/wp-content/uploads/2020/04/Swisseldex-Datahub-AGBs-Datahub-Nutzung.pdf) do not establish a tenant mandate.
2. Assign one owner for SDAT responses, including any hub automation. FTP completion and HTTP 202 only describe transport or custody. [2026 Annex 1 §§2.1–2.3 and p. 12](https://www.strom.ch/system/files/media/documents/20261204-be-standardisierter-datenaustausch-ch-anhang1-acknowledgement-error-handling.pdf#page=5) distinguishes unreadable envelopes, model errors, requested positive structural acknowledgements and process-specific business responses. Confirm current-edition obligations, escalation deadlines and deletion of invalid input before enabling responses. Keep recoverable mapping holds separate from malformed input. Never send a response to an unverified address taken from a file.
