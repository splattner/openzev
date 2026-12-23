# Vendored SDAT-CH XML schemas (read-only)

Keep the two E66 bundles separate and offline. Preserve every file's
original bytes, including author, copyright and permission notices.

| VSE edition | E66 entry point | XSD files including dependencies |
| --- | --- | ---: |
| 2025 | `ValidatedMeteredData_1p6.xsd` | 54 |
| 2026 | `2p0/ValidatedMeteredData_2p0.xsd` | 51 |

Only 1p6 needs a libxml2 workaround. Remove the inline type on a prohibited
attribute in `ValidatedMeteredData_CoreComponents_1p6.xsd` in memory only.

## Sources and notices

The [VSE download](https://www.strom.ch/de/media/13704/download) served
the 2025 archive previously and the 2026 archive on 23 December 2026.
Identify each download by SHA-256.

- SDAT-CH 2025, all 54 XSDs from the archive, including local eCH variants
  with relative namespaces. SHA-256 `7d715163f1ab7cb2f0e0e5d9d3b8ddb9dc6a4a7786edda459b70eb4492019a3f`.
- SDAT-CH 2026, 48 XSDs from the archive including `VSE_CommonType_20.xsd`
  and the edition's UNECE and code-list dependencies. SHA-256
  `e85527f6fbb22767ec424d4c3ea330d9a5bcbf2f789a18c16c25668c9f3c29b0`.
  The archive references eCH by absolute HTTP URI. The three files below
  were obtained directly over HTTPS on 23 December 2026.

| eCH standard | 2p0 dependency | SHA-256 |
| --- | --- | --- |
| [Postal addresses 7.0](https://www.ech.ch/de/ech/ech-0010/7.0) | [eCH-0010-7-0.xsd](https://www.ech.ch/xmlns/eCH-0010/7/eCH-0010-7-0.xsd) | `c8d3c5b36b8af9ff8a3d491af0d3e84e87549a61e62cd29dda7956e563d20872` |
| [Person identification 4.1](https://www.ech.ch/de/ech/ech-0044/4.1) | [eCH-0044-4-1.xsd](https://www.ech.ch/xmlns/eCH-0044/4/eCH-0044-4-1.xsd) | `5ea60e34d2c6f519e493cb0285beccdda7a5b6324b7297354b3ebb27559009a0` |
| [Contact data 5.0](https://www.ech.ch/de/ech/ech-0046/5.0) | [eCH-0046-5-0.xsd](https://www.ech.ch/xmlns/eCH-0046/5/eCH-0046-5-0.xsd) | `c46de4fcf2bdeaed3b3c600e3e472e652603c9986c5ecc04a9a59562d9b83bb1` |

Verein eCH, Fachgruppe Meldewesen. The three eCH standards credit Thomas
Steimer (Bundesamt für Justiz) and Martin Stingelin (Stingelin Informatik).
Their intellectual property provisions permit redistribution with author
attribution. Keep the editor credits in the XSDs as supplied.

The other XSDs carry individual copying and distribution terms. Retain the
VSE/AES, ebIX, ETSO, UN/CEFACT and underlying code-list notices, including
ISO and IANA credits and the VSE measurement-unit extension by Sacha Perret.
All dependencies retain their own terms. The XSD permissions do not establish
permission to redistribute example XML or the accompanying PDFs.
