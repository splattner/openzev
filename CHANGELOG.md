# Changelog

## [1.34.0](https://github.com/splattner/openzev/compare/v1.33.0...v1.34.0) (2027-01-01)


### Features

* **admin:** preview installation statistics locally ([#1634](https://github.com/splattner/openzev/issues/1634)) ([9dd1357](https://github.com/splattner/openzev/commit/9dd1357db5e867dffba1929bc20bd13216c88316))
* **analysis:** compare completed periods and chart hourly load duration ([#1636](https://github.com/splattner/openzev/issues/1636)) ([9b0069b](https://github.com/splattner/openzev/commit/9b0069be6fd2a2673731bfb4dcec50ddff16a278))
* **auth:** require MFA for privileged access and credential issuance ([#1620](https://github.com/splattner/openzev/issues/1620)) ([c0b841a](https://github.com/splattner/openzev/commit/c0b841ad0c808bfe57843499f6aac6200705c758))
* **auth:** verify identity before sign-in changes and API key creation ([#1605](https://github.com/splattner/openzev/issues/1605)) ([1ffd707](https://github.com/splattner/openzev/commit/1ffd707897fd97e0cbf008e8f017dd25d1d81003))
* **billing:** reconcile monthly grid demand with the operator bill ([#1644](https://github.com/splattner/openzev/issues/1644)) ([dc75c7a](https://github.com/splattner/openzev/commit/dc75c7aaffd4821e0aae592a33408e7bbb6058c0)), refs [#529](https://github.com/splattner/openzev/issues/529)
* **leg:** check C40 allocations offline and propose pilot storage ([#1608](https://github.com/splattner/openzev/issues/1608)) ([ce2639e](https://github.com/splattner/openzev/commit/ce2639ecc389487eb4792e2906f7a3ef3e6575dc)), refs [#515](https://github.com/splattner/openzev/issues/515)
* **metering:** compare grid and internal readings for physical ZEVs ([#1595](https://github.com/splattner/openzev/issues/1595)) ([c71c0d5](https://github.com/splattner/openzev/commit/c71c0d5b7f8a9100188ab7ac907ffbb0fd4efe9a))
* **tariffs:** add a note to a tariff overview ([#1631](https://github.com/splattner/openzev/issues/1631)) ([59d008e](https://github.com/splattner/openzev/commit/59d008ecbba30968c8b93437a142c3bdf4a7e2e9)), refs [#1628](https://github.com/splattner/openzev/issues/1628)
* **tariffs:** compare local prices with ElCom before document issue ([#1637](https://github.com/splattner/openzev/issues/1637)) ([4b93cc1](https://github.com/splattner/openzev/commit/4b93cc1ff874b0eb3db68b721ae91c610de8aa4e))
* **tariffs:** create a tariff overview for a chosen date ([#1629](https://github.com/splattner/openzev/issues/1629)) ([93114e5](https://github.com/splattner/openzev/commit/93114e53c4eeddfc6f807766dd3fb50e26da3265)), refs [#1627](https://github.com/splattner/openzev/issues/1627)


### Bug Fixes

* **accounts:** guide users through sign-in and community setup ([#1603](https://github.com/splattner/openzev/issues/1603)) ([2412227](https://github.com/splattner/openzev/commit/241222791e243f898c367920362faa0f093955e2))
* **accounts:** queue signup and password reset emails uniformly ([#1619](https://github.com/splattner/openzev/issues/1619)) ([275ad1f](https://github.com/splattner/openzev/commit/275ad1f2cf5764e56bfca2803b6c18887f0078a8))
* **admin:** protect regional settings and clarify diagnostics ([#1656](https://github.com/splattner/openzev/issues/1656)) ([95310c7](https://github.com/splattner/openzev/commit/95310c79cc980eb1df384a8314e3bb72504f3dce))
* **auth:** bind OAuth sign-in and account linking to S256 PKCE ([#1599](https://github.com/splattner/openzev/issues/1599)) ([55593bc](https://github.com/splattner/openzev/commit/55593bc32153c68f9adf451f9879301b188a2c2b))
* **auth:** limit password checks across sign-in aliases and networks ([#1607](https://github.com/splattner/openzev/issues/1607)) ([64e5219](https://github.com/splattner/openzev/commit/64e5219c332b34e514e3b59c903be6c1a31fe239))
* **auth:** protect browser sign-in against CSRF ([#1604](https://github.com/splattner/openzev/issues/1604)) ([d312ec0](https://github.com/splattner/openzev/commit/d312ec00139f07365f0139e6a175f189e966c332))
* **auth:** protect MFA recovery codes and shorten sign-in windows ([#1606](https://github.com/splattner/openzev/issues/1606)) ([1936112](https://github.com/splattner/openzev/commit/19361126f901e3e9463bb0b2a7df7acb2cbd027c))
* **auth:** require first password setup before account access ([#1591](https://github.com/splattner/openzev/issues/1591)) ([be18dde](https://github.com/splattner/openzev/commit/be18ddea67ac55b95d946220e6950d4bcec925a2))
* **auth:** require independent production JWT and Django signing keys ([#1594](https://github.com/splattner/openzev/issues/1594)) ([8fbbb66](https://github.com/splattner/openzev/commit/8fbbb66443bab6cdbc273005c4ca2281f2c7ed8b))
* **auth:** validate new passwords offline and preserve exact input ([#1612](https://github.com/splattner/openzev/issues/1612)) ([c68f2b1](https://github.com/splattner/openzev/commit/c68f2b137af9399494697c2a771b66f2a9de6cfc))
* **backups:** bind restores to previews and protect stored archives ([#1660](https://github.com/splattner/openzev/issues/1660)) ([cb012bd](https://github.com/splattner/openzev/commit/cb012bd2eea7e33c6bd57e154e275d5601b6c107))
* **billing:** clarify viewer actions and handle invoice load errors ([#1616](https://github.com/splattner/openzev/issues/1616)) ([e927c46](https://github.com/splattner/openzev/commit/e927c464c6ed57078499343bcfa2c14a5a3844e9))
* **billing:** flag stale charges, missing grid prices and cross-year bills ([#1664](https://github.com/splattner/openzev/issues/1664)) ([6acf80c](https://github.com/splattner/openzev/commit/6acf80cdfc9f42b458c70277d90c4d9cd300465f))
* **delivery:** reconcile invoice PDFs, email and document withdrawals ([#1662](https://github.com/splattner/openzev/issues/1662)) ([1d0b90f](https://github.com/splattner/openzev/commit/1d0b90f0dc8671ba67bb77c8a6a620055512731e))
* **demo:** defer privileged MFA in the localhost demo ([#1670](https://github.com/splattner/openzev/issues/1670)) ([388555b](https://github.com/splattner/openzev/commit/388555b27c6684cfe683a45bc5c70efc22d71243))
* **deploy:** separate PostgreSQL migration and runtime roles ([#1589](https://github.com/splattner/openzev/issues/1589)) ([d47e07e](https://github.com/splattner/openzev/commit/d47e07e8268652b50d17dc5753fc0cbf9ceffa72))
* **docs:** keep guide headings visible after navigation ([#1645](https://github.com/splattner/openzev/issues/1645)) ([dfb717c](https://github.com/splattner/openzev/commit/dfb717c6fc6b6765c9c13590ace0c585530b1fbd))
* **documents:** open older statements and recheck recipients ([#1617](https://github.com/splattner/openzev/issues/1617)) ([cb91490](https://github.com/splattner/openzev/commit/cb91490f175519d3296f4db44b77f2b4e9c149be))
* **energy:** protect source edits and scope readings and setup links ([#1610](https://github.com/splattner/openzev/issues/1610)) ([acf5834](https://github.com/splattner/openzev/commit/acf58340c4f5d00a401812967086fb959c82f3c6))
* **frontend:** distinguish missing CHF amounts from zero ([#1652](https://github.com/splattner/openzev/issues/1652)) ([5c35031](https://github.com/splattner/openzev/commit/5c350318842247cf7bfea9e1ca38127cd38abbfa))
* **frontend:** keep sorting available in card layouts ([#1650](https://github.com/splattner/openzev/issues/1650)) ([aace213](https://github.com/splattner/openzev/commit/aace21335619e11c6399d107149d7c90891fe45b))
* **helm:** prevent Beat overlap and correct production install order ([#1653](https://github.com/splattner/openzev/issues/1653)) ([2a72f8f](https://github.com/splattner/openzev/commit/2a72f8fa63193eef5136f14813c8347c92052ac8))
* **inbox:** validate operator PDFs before delivery ([#1618](https://github.com/splattner/openzev/issues/1618)) ([97fbba0](https://github.com/splattner/openzev/commit/97fbba0b7cb300386a51dc62ef5ac7a23577bc54))
* **metering:** guard CSV imports and delete only reviewed batches ([#1663](https://github.com/splattner/openzev/issues/1663)) ([0de5c20](https://github.com/splattner/openzev/commit/0de5c208ccfe6dd3ba99b3083edb66153a7504bb))
* **navigation:** preserve community links, dialog focus and profile edits ([#1657](https://github.com/splattner/openzev/issues/1657)) ([6b3e692](https://github.com/splattner/openzev/commit/6b3e692af083fbfd8090c80ff1a3becbcc67865c))
* **participants:** keep edits and links tied to the right participation ([#1659](https://github.com/splattner/openzev/issues/1659)) ([211206b](https://github.com/splattner/openzev/commit/211206b6fc6659d113ddd8e4fdfc807aca2fc5b0))
* **payments:** distinguish assignment from closing a bank payment ([#1647](https://github.com/splattner/openzev/issues/1647)) ([722007c](https://github.com/splattner/openzev/commit/722007cfa2c48e189adbf6234410516071153130))
* **pdf:** set a 7.5 pt minimum for contract and tariff captions ([#1651](https://github.com/splattner/openzev/issues/1651)) ([429388f](https://github.com/splattner/openzev/commit/429388f826018f4cb6dd2e8ee9e05f406919b8c2))
* **security:** enforce browser headers and host-only production cookies ([#1601](https://github.com/splattner/openzev/issues/1601)) ([5b5e5c2](https://github.com/splattner/openzev/commit/5b5e5c2f0902dd2d1af804aa2b75025c6ec5c8c2))
* **security:** keep public link credentials out of HTTP request URLs ([#1600](https://github.com/splattner/openzev/issues/1600)) ([f5efd39](https://github.com/splattner/openzev/commit/f5efd39155d606c33027798149df7999c1d183b7))
* **security:** preserve client IPs through trusted proxies ([#1611](https://github.com/splattner/openzev/issues/1611)) ([6903a39](https://github.com/splattner/openzev/commit/6903a39a138cbf33ee5ecba3f0f25d8784281597))
* **security:** protect stored OAuth and participant link credentials ([#1615](https://github.com/splattner/openzev/issues/1615)) ([0608667](https://github.com/splattner/openzev/commit/0608667faa11ac687e6c0dbee1cf532d59eb5746))
* **tariffs:** correct flat bands, draft edits and VSE year filters ([#1658](https://github.com/splattner/openzev/issues/1658)) ([e7d51f1](https://github.com/splattner/openzev/commit/e7d51f1ae1859da56985518d14c6ca97d6ecb3b2))
* **templates:** protect drafts and preserve localized defaults ([#1654](https://github.com/splattner/openzev/issues/1654)) ([8b48774](https://github.com/splattner/openzev/commit/8b48774297aee4fb69028542b62618fcaf326005))
* **ui:** align VAT labels, percentages and missing values on screen and in PDFs ([#1649](https://github.com/splattner/openzev/issues/1649)) ([326912d](https://github.com/splattner/openzev/commit/326912ddc3908617b015c7cea1299194db20753d))
* **ui:** clarify tariff selection and translate feature switches ([#1669](https://github.com/splattner/openzev/issues/1669)) ([0e26016](https://github.com/splattner/openzev/commit/0e26016a0fbdede39e4303ba4df80805cc09a56a))
* **ui:** improve keyboard access to tariffs and import previews ([#1635](https://github.com/splattner/openzev/issues/1635)) ([c50a201](https://github.com/splattner/openzev/commit/c50a20170118dce084f7de3c0097cb0f5ce83e25))

## [1.33.0](https://github.com/splattner/openzev/compare/v1.32.0...v1.33.0) (2026-12-29)


### Features

* **access:** grant teams access across communities ([#1512](https://github.com/splattner/openzev/issues/1512)) ([92f54bb](https://github.com/splattner/openzev/commit/92f54bbe3557e006fe7b44dfe2d376533155fd0a)), refs [#961](https://github.com/splattner/openzev/issues/961)
* **admin:** show invoice status shares alongside email statistics ([#1468](https://github.com/splattner/openzev/issues/1468)) ([773ab7e](https://github.com/splattner/openzev/commit/773ab7e068f62a6b655f53de3ccafb209c6d8332))
* **analytics:** add an Analysis tab for grid use and ZEV supply ([#1472](https://github.com/splattner/openzev/issues/1472)) ([c2f723f](https://github.com/splattner/openzev/commit/c2f723f0244f769f235185d9c49bb253ba325cdf))
* **api:** generate frontend types from a checked OpenAPI contract ([#1492](https://github.com/splattner/openzev/issues/1492)) ([9f91ed1](https://github.com/splattner/openzev/commit/9f91ed193445f56e346126417aa00e37b1aa5dde))
* **api:** localize request failures and retry delays ([#1491](https://github.com/splattner/openzev/issues/1491)) ([dbe76da](https://github.com/splattner/openzev/commit/dbe76da089ad9ee7dbd64927c0d1f7a1c32b78e6))
* **audit:** export filtered audit events as JSON ([#1527](https://github.com/splattner/openzev/issues/1527)) ([8d192b4](https://github.com/splattner/openzev/commit/8d192b4da294ca3cd2d3ac53e692fa3c945e9b09))
* **auth:** redesign sign-in, verification and onboarding ([#1470](https://github.com/splattner/openzev/issues/1470)) ([345a4b5](https://github.com/splattner/openzev/commit/345a4b540fef6abc85045fdd25a4337c04c129f2))
* **billing:** open invoice email history from period rows ([#1511](https://github.com/splattner/openzev/issues/1511)) ([37ee7ee](https://github.com/splattner/openzev/commit/37ee7eed8bddbbd5f118f0a05b210f9d3c99a87e))
* **brand:** refresh the logo and write openZEV everywhere ([#1540](https://github.com/splattner/openzev/issues/1540)) ([59b5b96](https://github.com/splattner/openzev/commit/59b5b9611fdc516b5833f1fb32be7d717e02a1d9)), refs [#1455](https://github.com/splattner/openzev/issues/1455)
* **energy:** show consumption sources as bars and fit chart labels ([#1467](https://github.com/splattner/openzev/issues/1467)) ([8112558](https://github.com/splattner/openzev/commit/81125581f597f870f72039a182b8d9639875b1fa))
* **exports:** prepare a private ZIP for one ZEV membership ([#1449](https://github.com/splattner/openzev/issues/1449)) ([eb840ad](https://github.com/splattner/openzev/commit/eb840ad5b04df69aed341f75041ab57eb907c8d5)), refs [#794](https://github.com/splattner/openzev/issues/794)
* **frontend:** forest phone app bar, like the sidebar ([#1388](https://github.com/splattner/openzev/issues/1388)) ([52d2901](https://github.com/splattner/openzev/commit/52d29013391c20177c07bb46c4c1b0817ce29ed8))
* **i18n:** add the Swiss Italian guide and align app terminology ([#1582](https://github.com/splattner/openzev/issues/1582)) ([53b0209](https://github.com/splattner/openzev/commit/53b0209ab3e76ea630cfec98e53768a90e981053))
* **imports:** read CSV timestamps that mark the interval end ([#1587](https://github.com/splattner/openzev/issues/1587)) ([62e3be8](https://github.com/splattner/openzev/commit/62e3be820d1b6687296514ba2cec80edbfc15fb6))
* **invoices:** add structured references to Swiss QR payment slips ([#1454](https://github.com/splattner/openzev/issues/1454)) ([10b679c](https://github.com/splattner/openzev/commit/10b679c8b081c26339fd5d5d1d87344c57eac50b)), refs [#536](https://github.com/splattner/openzev/issues/536)
* **invoices:** book bank payments from camt.054 files ([#1579](https://github.com/splattner/openzev/issues/1579)) ([4935d41](https://github.com/splattner/openzev/commit/4935d41d3ddbb3320ada4f681ac764ebb7026819))
* **invoices:** export billed electricity costs for property managers ([#1572](https://github.com/splattner/openzev/issues/1572)) ([5ceff60](https://github.com/splattner/openzev/commit/5ceff608ba9f182f44ab6b0f8976eaa3d5529350))
* **invoices:** export invoice lines as CSV for a billing period ([#1529](https://github.com/splattner/openzev/issues/1529)) ([e4361a3](https://github.com/splattner/openzev/commit/e4361a316e9fa05057f79627cdba372f4fb72d0c))
* **invoices:** search billing rows without narrowing batch actions ([#1479](https://github.com/splattner/openzev/issues/1479)) ([2c1734a](https://github.com/splattner/openzev/commit/2c1734a4a8b416b10e729bcf6aab5a17f83a9c3a))
* **invoices:** serve allowed invoice actions from the workflow ([#1336](https://github.com/splattner/openzev/issues/1336)) ([55bd74c](https://github.com/splattner/openzev/commit/55bd74c1b1f05b84f61de711e6fa2bde3ce3acb2))
* **lists:** reveal hidden matches and simplify empty states ([#1474](https://github.com/splattner/openzev/issues/1474)) ([176fb2e](https://github.com/splattner/openzev/commit/176fb2e5818b073170de4175f171c93c64359897))
* **metering:** confirm source units before importing readings ([#1588](https://github.com/splattner/openzev/issues/1588)) ([c305b78](https://github.com/splattner/openzev/commit/c305b78ba3a60ee9f46488c3cadb36c4b0db5feb))
* **metering:** estimate participant savings from recorded purchases ([#1507](https://github.com/splattner/openzev/issues/1507)) ([fdac551](https://github.com/splattner/openzev/commit/fdac5514aa2452225ec265171af9308106a32e10))
* **metering:** export daily metering totals as CSV ([#1357](https://github.com/splattner/openzev/issues/1357)) ([c5c734f](https://github.com/splattner/openzev/commit/c5c734fe07d687d95dd2c62997ffb92db64ab672)), refs [#649](https://github.com/splattner/openzev/issues/649)
* **metering:** export individual meter readings as CSV ([#1484](https://github.com/splattner/openzev/issues/1484)) ([c268731](https://github.com/splattner/openzev/commit/c268731a34ceb6802f5b9529a047d00d236ad3d0)), refs [#649](https://github.com/splattner/openzev/issues/649)
* **metering:** flag unusual daily totals in the raw data table ([#1528](https://github.com/splattner/openzev/issues/1528)) ([9c6bb71](https://github.com/splattner/openzev/commit/9c6bb710572af9f082da16d836a1782ce5577f48))
* **metering:** import SDAT-CH 2026 E66 2p0 deliveries ([#1533](https://github.com/splattner/openzev/issues/1533)) ([274b95c](https://github.com/splattner/openzev/commit/274b95c9c3dcfef7cc509d8d91584bae454bb495))
* **metering:** receive and route SDAT deliveries asynchronously ([#1548](https://github.com/splattner/openzev/issues/1548)) ([1c02d1b](https://github.com/splattner/openzev/commit/1c02d1bad36c4223aad5e6541ce0d27587cd7130))
* **metering:** show readings inline and keep past assignments in a pane ([#1547](https://github.com/splattner/openzev/issues/1547)) ([5f33015](https://github.com/splattner/openzev/commit/5f3301583f7ef6054414945bdb737db58994c649))
* **metering:** support zoom and hourly data for long periods ([#1473](https://github.com/splattner/openzev/issues/1473)) ([27c5aa5](https://github.com/splattner/openzev/commit/27c5aa5f1a9e664a4dc915e2bb22926c4ca9806d))
* **metering:** update meter status in bulk and export the inventory ([#1447](https://github.com/splattner/openzev/issues/1447)) ([83954be](https://github.com/splattner/openzev/commit/83954be2b6d15a1413a6c12766dc29d629bb033d)), refs [#626](https://github.com/splattner/openzev/issues/626)
* **notifications:** alert ZEV managers about missing metering days ([#1552](https://github.com/splattner/openzev/issues/1552)) ([62afea5](https://github.com/splattner/openzev/commit/62afea5197f3fa2aa59f4abc09b11db16d15204e))
* **ops:** add Prometheus metrics for HTTP requests and Celery ([#1488](https://github.com/splattner/openzev/issues/1488)) ([d014ab4](https://github.com/splattner/openzev/commit/d014ab4eafe0731edc2c9a0f74b46a0b90492c60))
* **ops:** correlate application and access logs in ECS JSON Lines ([#1453](https://github.com/splattner/openzev/issues/1453)) ([2e1533a](https://github.com/splattner/openzev/commit/2e1533a4b57c590afa248a6aad1e4e5f2ac6aa0d)), refs [#724](https://github.com/splattner/openzev/issues/724)
* **ops:** email operators about critical background job failures ([#1538](https://github.com/splattner/openzev/issues/1538)) ([52857a1](https://github.com/splattner/openzev/commit/52857a187a681faf2abd2f42e5044819fd547dc1))
* **ops:** expose aggregate Prometheus metrics on a private listener ([#1478](https://github.com/splattner/openzev/issues/1478)) ([db895e3](https://github.com/splattner/openzev/commit/db895e365956ecbd3b77b47efc31713713e855ac)), refs [#724](https://github.com/splattner/openzev/issues/724)
* **overview:** align billing period cards and clarify next actions ([#1469](https://github.com/splattner/openzev/issues/1469)) ([140ae2e](https://github.com/splattner/openzev/commit/140ae2e58c5d02810e4fbd81b1e8f5fec292eeed))
* **overview:** show billing readiness details by period ([#1535](https://github.com/splattner/openzev/issues/1535)) ([db85386](https://github.com/splattner/openzev/commit/db85386adb09214fdff9bbc424831de6abe37efb))
* **participants:** preview and import new participants from CSV ([#1551](https://github.com/splattner/openzev/issues/1551)) ([00c5a3c](https://github.com/splattner/openzev/commit/00c5a3c2036790e8dd6a2b52ed1229483c4c72f4))
* **participants:** show meter assignments and issued contract versions ([#1505](https://github.com/splattner/openzev/issues/1505)) ([9e6b68e](https://github.com/splattner/openzev/commit/9e6b68eb0e7c57b05a82e770175af72958af780b))
* **privacy:** configure map tiles and localize public notices ([#1452](https://github.com/splattner/openzev/issues/1452)) ([7e3f287](https://github.com/splattner/openzev/commit/7e3f287e33c1fc405cca771c775804d03042984d)), refs [#796](https://github.com/splattner/openzev/issues/796)
* **reports:** export annual report sections as CSV ([#1506](https://github.com/splattner/openzev/issues/1506)) ([481dce9](https://github.com/splattner/openzev/commit/481dce97913c801ed8e34ff7516bbe69eda6569b))
* **security:** alert on audited authentication and access events ([#1609](https://github.com/splattner/openzev/issues/1609)) ([55abafa](https://github.com/splattner/openzev/commit/55abafacf3d1ff5b3847fa31daf49153fe5c8fe4))
* **site:** guide Swiss ZEV and vZEV operators through their first bill ([#1623](https://github.com/splattner/openzev/issues/1623)) ([de076db](https://github.com/splattner/openzev/commit/de076db49addf53c8927f6b99f66342bc2a7c977))
* **tables:** support direct page jumps in long results ([#1471](https://github.com/splattner/openzev/issues/1471)) ([6ae078f](https://github.com/splattner/openzev/commit/6ae078f29582cd53ebcad8688c5e6f7809f540be))
* **tariffs:** add a read-only electricity price feed for evcc and Home Assistant ([#1502](https://github.com/splattner/openzev/issues/1502)) ([0b9ead3](https://github.com/splattner/openzev/commit/0b9ead3fba1775ec0a8a74022978cae0946ccddb))
* **tariffs:** add inactive statutory feed-in premium billing ([#804](https://github.com/splattner/openzev/issues/804)) ([#1402](https://github.com/splattner/openzev/issues/1402)) ([36407e9](https://github.com/splattner/openzev/commit/36407e99c315f1244a8fe1bb91a1a97829e98086))
* **tariffs:** cap the fixed-share price at a percentage of the grid price ([#1556](https://github.com/splattner/openzev/issues/1556)) ([7f34564](https://github.com/splattner/openzev/commit/7f345647d703a7fa81ab9b306a7a48ea61da7730)), refs [#1317](https://github.com/splattner/openzev/issues/1317)
* **tariffs:** compare version dates across a billing period ([#1503](https://github.com/splattner/openzev/issues/1503)) ([b2b1ac0](https://github.com/splattner/openzev/commit/b2b1ac06c2237f7a2561fca96df0fe72d1485717))
* **tariffs:** configure statutory premium feed-in tariffs ([#804](https://github.com/splattner/openzev/issues/804)) ([#1442](https://github.com/splattner/openzev/issues/1442)) ([e6d6923](https://github.com/splattner/openzev/commit/e6d692305aa79d1cffe8fb532e143daca1353287))
* **tariffs:** flag a possible missing grid surcharge in VSE previews ([#1498](https://github.com/splattner/openzev/issues/1498)) ([f0f3565](https://github.com/splattner/openzev/commit/f0f35654b1770f028a15b12ce9f22590aae6b088)), refs [#692](https://github.com/splattner/openzev/issues/692)
* **tariffs:** guard statutory premium feed-in tariffs before activation ([#804](https://github.com/splattner/openzev/issues/804)) ([#1406](https://github.com/splattner/openzev/issues/1406)) ([5f87ce4](https://github.com/splattner/openzev/commit/5f87ce494e7ca4188c665cf47269bc063c5dedc8))
* **tariffs:** import complete BFE market-price quarters offline ([#1590](https://github.com/splattner/openzev/issues/1590)) ([ad50225](https://github.com/splattner/openzev/commit/ad502253306e6cc7cb3a45399a127d2cf57a7443)), refs [#804](https://github.com/splattner/openzev/issues/804)
* **tariffs:** price local energy with a fixed producer share ([#1544](https://github.com/splattner/openzev/issues/1544)) ([90fa7b0](https://github.com/splattner/openzev/commit/90fa7b01431137ef78e6870b0fd80141d02b6fd2)), refs [#1317](https://github.com/splattner/openzev/issues/1317)
* **tariffs:** require confirmation for shared feed-in premiums ([#1445](https://github.com/splattner/openzev/issues/1445)) ([195858f](https://github.com/splattner/openzev/commit/195858f429c911801040f4cbd2bdc5434706b347))
* **tariffs:** show statutory premium feed-in tariffs ([#804](https://github.com/splattner/openzev/issues/804)) ([#1408](https://github.com/splattner/openzev/issues/1408)) ([03fc0f6](https://github.com/splattner/openzev/commit/03fc0f6f75e28b42fa09f8b4304a7415d13c8794))
* **ui:** refresh the app shell and keep active tabs in view ([#1475](https://github.com/splattner/openzev/issues/1475)) ([6151036](https://github.com/splattner/openzev/commit/6151036a3c6c18d007f126de8bc113f5511cd1ae))
* **zev:** preserve billing history and anonymise ended memberships ([#1450](https://github.com/splattner/openzev/issues/1450)) ([4daf6ee](https://github.com/splattner/openzev/commit/4daf6ee43b87a3c53068f82961fd1d51d9648bf6))


### Bug Fixes

* **access:** preserve team audit paths and prevent lost cache invalidations ([#1592](https://github.com/splattner/openzev/issues/1592)) ([304b242](https://github.com/splattner/openzev/commit/304b2422d8dd50a44d2448a204db931316407187))
* **allocation:** exclude reversed date windows from billing ([#1432](https://github.com/splattner/openzev/issues/1432)) ([9963bc0](https://github.com/splattner/openzev/commit/9963bc04974c06dfe7b4a7b88630b36d13643d1d))
* **api:** reject malformed UUID query filters ([#1434](https://github.com/splattner/openzev/issues/1434)) ([2195ed0](https://github.com/splattner/openzev/commit/2195ed0cd07c0f68f0236c0bb11c7ee820f3c758))
* **api:** turn Swagger UI and ReDoc off in production by default ([#1522](https://github.com/splattner/openzev/issues/1522)) ([2424e4f](https://github.com/splattner/openzev/commit/2424e4f7a8b2467d26e622f7e80d5c357b0bb783))
* **audit:** keep team attribution when access changes during lookup ([#1559](https://github.com/splattner/openzev/issues/1559)) ([85fba4d](https://github.com/splattner/openzev/commit/85fba4de2e1430c98e014b0c8e05965fd86fc9b2))
* **auth:** explain when an authenticator secret cannot be read ([#1549](https://github.com/splattner/openzev/issues/1549)) ([e9612ca](https://github.com/splattner/openzev/commit/e9612ca3a5f61bf6400d534ae330ca2dba9c401d))
* **auth:** notice a malformed MFA key before users do ([#1557](https://github.com/splattner/openzev/issues/1557)) ([372875a](https://github.com/splattner/openzev/commit/372875af6dea6dbdf67eb6d5a08360473b9bcfa9))
* **auth:** prevent server errors on malformed public links ([#1569](https://github.com/splattner/openzev/issues/1569)) ([024fb1a](https://github.com/splattner/openzev/commit/024fb1a2d3c3178f676a4603294ab2cec19c2af5))
* **auth:** prevent server errors on malformed sign-in requests ([#1586](https://github.com/splattner/openzev/issues/1586)) ([df5017d](https://github.com/splattner/openzev/commit/df5017def997468f32b44652af4d075f028379dd))
* **auth:** share the MFA account limit across request formats ([#1593](https://github.com/splattner/openzev/issues/1593)) ([0987a8c](https://github.com/splattner/openzev/commit/0987a8ca35410cee07e2cb19793f844784bf9623))
* **auth:** unify browser sign-in and session auditing ([#1429](https://github.com/splattner/openzev/issues/1429)) ([e6cdea4](https://github.com/splattner/openzev/commit/e6cdea491299808a94a0f094dddef3ebd402a1a2))
* **auth:** use the shared dialog for public registration ([#1384](https://github.com/splattner/openzev/issues/1384)) ([587f998](https://github.com/splattner/openzev/commit/587f998dfcfb662ee3627801147dd57949ab1255))
* **backups:** warn when a restore cannot read authenticator secrets ([#1545](https://github.com/splattner/openzev/issues/1545)) ([74ed92d](https://github.com/splattner/openzev/commit/74ed92d85f5a93dbc61626a35491742eaa62a3e1))
* **billing:** preserve import resolutions and reject mixed intervals ([#1419](https://github.com/splattner/openzev/issues/1419)) ([d2a8973](https://github.com/splattner/openzev/commit/d2a8973787bf9b934e5a68afe411672eb26bc15e))
* **billing:** require PostgreSQL and prevent invoice numbering deadlocks ([#1435](https://github.com/splattner/openzev/issues/1435)) ([ae19ff3](https://github.com/splattner/openzev/commit/ae19ff33523255c20250a49adf6232d7ae6aac5e))
* **ci:** restrict container and release permissions by job ([#1573](https://github.com/splattner/openzev/issues/1573)) ([73767a3](https://github.com/splattner/openzev/commit/73767a3ba1f1e5d023b80e14098b5ed4fcf3775a))
* clarify access, billing and restore guidance and wrap setup buttons ([#1437](https://github.com/splattner/openzev/issues/1437)) ([6da9a99](https://github.com/splattner/openzev/commit/6da9a992ac7683ea855ab812f42247736c6b00c7))
* **deploy:** let the production Compose stacks recover on their own ([#1520](https://github.com/splattner/openzev/issues/1520)) ([0bc05bc](https://github.com/splattner/openzev/commit/0bc05bc024913e28e002dbae3b403ee90c821ad4))
* **deps:** update dependency @noble/hashes to v2.5.1 ([#1558](https://github.com/splattner/openzev/issues/1558)) ([ec39d2e](https://github.com/splattner/openzev/commit/ec39d2e7592702325e18076d921fbc755729d64b))
* **dev:** bind data ports to loopback and smoke-test PostgreSQL 19 ([#1571](https://github.com/splattner/openzev/issues/1571)) ([3f43687](https://github.com/splattner/openzev/commit/3f4368755510457d48784e14bed5149eb1393737))
* **feasibility:** calculate operating break-even without chart samples ([#1417](https://github.com/splattner/openzev/issues/1417)) ([ba95717](https://github.com/splattner/openzev/commit/ba957174c3d1c85b3eebc0ab5c919ebbe12388e1))
* **feasibility:** include dynamic tariffs in price estimates ([#1562](https://github.com/splattner/openzev/issues/1562)) ([7f7c034](https://github.com/splattner/openzev/commit/7f7c034393ec675c0791f6e4cd05a4ef701e1dfe))
* **feasibility:** keep estimates tied to the current scenario ([#1613](https://github.com/splattner/openzev/issues/1613)) ([b65d4d0](https://github.com/splattner/openzev/commit/b65d4d01f7c55dbc2be05587dc726169f09e6c9d))
* **feasibility:** share participant rows against community totals ([#1416](https://github.com/splattner/openzev/issues/1416)) ([acbce13](https://github.com/splattner/openzev/commit/acbce13073bf153c7f4aed970a87cf326c8b1abb))
* **frontend:** align responsive admin form fields ([#1386](https://github.com/splattner/openzev/issues/1386)) ([c2954f1](https://github.com/splattner/openzev/commit/c2954f1d91b66f3a60b194ec97586dba45e5496e))
* **frontend:** confirm destructive actions and explain unavailable ones ([#1401](https://github.com/splattner/openzev/issues/1401)) ([01fbb8f](https://github.com/splattner/openzev/commit/01fbb8f7b4af2ccc2e98f72f8725a8f613b83b99))
* **frontend:** correct German wording and notification dates ([#1553](https://github.com/splattner/openzev/issues/1553)) ([bcddb02](https://github.com/splattner/openzev/commit/bcddb0271acfb4ec06604c9b5a58fcbdc43fc53c))
* **frontend:** expand browser CI and fix mobile focus and meter layout ([#1537](https://github.com/splattner/openzev/issues/1537)) ([a03a441](https://github.com/splattner/openzev/commit/a03a441720dc5516c2404dc20bccfb98d230e0fb))
* **frontend:** format fixed tariff fees through formatChf ([#1348](https://github.com/splattner/openzev/issues/1348)) ([f1ea5ff](https://github.com/splattner/openzev/commit/f1ea5ff6b76bcf20b602fe5985415b0724157580))
* **frontend:** give data views honest loading, empty and error states ([#1403](https://github.com/splattner/openzev/issues/1403)) ([408eebb](https://github.com/splattner/openzev/commit/408eebb2b6dbd141f3c7ba52ce486cf77387b485))
* **frontend:** keep detail panes clear of sticky shell bars ([#1385](https://github.com/splattner/openzev/issues/1385)) ([390aed9](https://github.com/splattner/openzev/commit/390aed92c0a553823bbe85f92dbc2b2d6b2c33a3))
* **frontend:** keep participant and tariff drafts on refresh failure ([#1560](https://github.com/splattner/openzev/issues/1560)) ([c666efc](https://github.com/splattner/openzev/commit/c666efc243d1cdd01e00ce1a1b72d0f262a7fd3c))
* **frontend:** keep the desktop sidebar logo and navigation stable ([#1513](https://github.com/splattner/openzev/issues/1513)) ([470d2bf](https://github.com/splattner/openzev/commit/470d2bf16eb3ab03650f26cf10dad268e9126afc))
* **frontend:** label forecast peak days by Zurich date across DST ([#1411](https://github.com/splattner/openzev/issues/1411)) ([f5e2574](https://github.com/splattner/openzev/commit/f5e25743da5190f74b16ecdb2b78daecf93c1820))
* **frontend:** preserve community and period for queued actions ([#1539](https://github.com/splattner/openzev/issues/1539)) ([b9d03f7](https://github.com/splattner/openzev/commit/b9d03f7352faa393eca8c9b39351a9eb05daf497))
* **frontend:** refresh period presets at Swiss midnight ([#1574](https://github.com/splattner/openzev/issues/1574)) ([16f1edc](https://github.com/splattner/openzev/commit/16f1edc98bbb95b58613878ff00e220dc3e73c62))
* **frontend:** refresh views after participant writes ([#1433](https://github.com/splattner/openzev/issues/1433)) ([4f309e7](https://github.com/splattner/openzev/commit/4f309e796edf74e11161a8f27ff1e81ef32a3d61))
* **frontend:** refresh views left stale by invoice delete, community save and feature toggles ([#1353](https://github.com/splattner/openzev/issues/1353)) ([b119ead](https://github.com/splattner/openzev/commit/b119eadcdfc730332c6b61f3becd9a9cc1c90761))
* **frontend:** standardize CHF amount formatting ([#1397](https://github.com/splattner/openzev/issues/1397)) ([96fcf7c](https://github.com/splattner/openzev/commit/96fcf7cc7db4ed3a28037829236607293ccd9a92))
* **frontend:** standardize list filters and preserve recovery ([#1404](https://github.com/splattner/openzev/issues/1404)) ([fbc5fb8](https://github.com/splattner/openzev/commit/fbc5fb828f4b6ecd5fc67d57fb8f1c04e2f2f1bf))
* **frontend:** standardize short create and edit forms ([#1399](https://github.com/splattner/openzev/issues/1399)) ([758955f](https://github.com/splattner/openzev/commit/758955fb854d35bc0ae84a3669a6cff19757b364))
* **grafana:** default hourly consumption to the last seven days ([#1461](https://github.com/splattner/openzev/issues/1461)) ([f0c3fd9](https://github.com/splattner/openzev/commit/f0c3fd9dedf6bb2063e3c69d5e584988ba5f7d42)), refs [#1058](https://github.com/splattner/openzev/issues/1058)
* **i18n:** translate the account creation fallback ([#1430](https://github.com/splattner/openzev/issues/1430)) ([d601c3d](https://github.com/splattner/openzev/commit/d601c3d7dd87452641bad51930c507bb71be1536))
* **import:** validate fall-back interval columns ([#1418](https://github.com/splattner/openzev/issues/1418)) ([52bf30a](https://github.com/splattner/openzev/commit/52bf30a602863b63d5aca85aff1144601a10c616))
* **inbox:** correct backfill advice and keep going on a storage error ([#1389](https://github.com/splattner/openzev/issues/1389)) ([a010a63](https://github.com/splattner/openzev/commit/a010a63123623e2beeb17538d762edbb0fea682e))
* **inbox:** prevent resends when the document email audit fails ([#1331](https://github.com/splattner/openzev/issues/1331)) ([598d5df](https://github.com/splattner/openzev/commit/598d5df8fdaf9b61bde3f0cad80ddd8e5e2c70cc))
* **invoices:** align period participation with bulk generation ([#1420](https://github.com/splattner/openzev/issues/1420)) ([dbbb4f6](https://github.com/splattner/openzev/commit/dbbb4f64cb7097dfe47355697f3f2acdff882f36))
* **invoices:** allocate partial credit VAT from the invoice's stored VAT ([#1413](https://github.com/splattner/openzev/issues/1413)) ([1f91e08](https://github.com/splattner/openzev/commit/1f91e085ab3fcf4ac3e13fcc773a575bfe5f45db))
* **invoices:** charge monthly and yearly fees only during membership ([#1531](https://github.com/splattner/openzev/issues/1531)) ([4b9747c](https://github.com/splattner/openzev/commit/4b9747c9a36c886f59a30a918bf05e0a9e4713bd))
* **invoices:** check invoice status before queueing invoice emails ([#1356](https://github.com/splattner/openzev/issues/1356)) ([3bb6040](https://github.com/splattner/openzev/commit/3bb604063b9fc9da9b207f2188938de7c9796840)), refs [#1342](https://github.com/splattner/openzev/issues/1342)
* **invoices:** correct blended percentage display ([#1333](https://github.com/splattner/openzev/issues/1333)) ([41a938b](https://github.com/splattner/openzev/commit/41a938bd9572c5e26bc76e06dcab478940a9c2c1))
* **invoices:** count exports once and net charges in the tax overview ([#1580](https://github.com/splattner/openzev/issues/1580)) ([3222f09](https://github.com/splattner/openzev/commit/3222f093252558841ec5a7b5e0e22369c88d90f4))
* **invoices:** credit percentage-of-grid feed-in tariffs ([#1443](https://github.com/splattner/openzev/issues/1443)) ([15222b9](https://github.com/splattner/openzev/commit/15222b9639f6c87f7410772074531fcd08713110))
* **invoices:** date invoices and start payment terms at approval ([#1555](https://github.com/splattner/openzev/issues/1555)) ([5a87c93](https://github.com/splattner/openzev/commit/5a87c9390cd91756c6f4cf192a4cd1beea2f64de))
* **invoices:** draft rows respect regeneration blockers ([#1338](https://github.com/splattner/openzev/issues/1338)) ([aaeb7bf](https://github.com/splattner/openzev/commit/aaeb7bf7a9054bc03afc91fabfaf10b38943be2f))
* **invoices:** drop the cached detail on billing-period delete ([#1376](https://github.com/splattner/openzev/issues/1376)) ([de1ccfa](https://github.com/splattner/openzev/commit/de1ccfa48c13ac9b051a99d0c8bb9668d9441eb6))
* **invoices:** exclude feed-in from registered participant VAT ([#1446](https://github.com/splattner/openzev/issues/1446)) ([07a65f5](https://github.com/splattner/openzev/commit/07a65f5b676b34b062d1f9f86d0aab39b95b5ab8)), refs [#969](https://github.com/splattner/openzev/issues/969)
* **invoices:** keep payment updates consistent across billing views ([#1421](https://github.com/splattner/openzev/issues/1421)) ([118358e](https://github.com/splattner/openzev/commit/118358ee08b939b7d73c1da87e3108a3a5419458))
* **invoices:** log PDFs skipped from the period ZIP ([#1410](https://github.com/splattner/openzev/issues/1410)) ([b5bb2d8](https://github.com/splattner/openzev/commit/b5bb2d81084f4f244249d27c0205e196b07655c0))
* **invoices:** match public PDF availability to stored downloads ([#1566](https://github.com/splattner/openzev/issues/1566)) ([475768f](https://github.com/splattner/openzev/commit/475768f9590d4d8c41b0cd8bb178bd7eb47333dd))
* **invoices:** readiness reports drafts that block regeneration ([#1335](https://github.com/splattner/openzev/issues/1335)) ([88e147d](https://github.com/splattner/openzev/commit/88e147dff0d9f10cbb742f2a687f58d5d85fd8b9))
* **invoices:** recover jobs interrupted by a killed worker ([#1523](https://github.com/splattner/openzev/issues/1523)) ([02a7373](https://github.com/splattner/openzev/commit/02a7373f8af8c424d341995baf02bc15b25a39fb))
* **invoices:** refresh approved invoices after navigation ([#1490](https://github.com/splattner/openzev/issues/1490)) ([cd567eb](https://github.com/splattner/openzev/commit/cd567eb61fdfe3718f31f47f28c1e3ddf2d78d10))
* **invoices:** require dynamic prices to cover the whole reading ([#1414](https://github.com/splattner/openzev/issues/1414)) ([82954f2](https://github.com/splattner/openzev/commit/82954f22bd5246d435c285c831a6f99244b42e9c))
* **invoices:** revoke access across all printed invoice copies ([#1602](https://github.com/splattner/openzev/issues/1602)) ([c1e6d92](https://github.com/splattner/openzev/commit/c1e6d92faf4daf3071e6f6e8ca030927d3ce421d))
* **metering:** compile the SDAT schemas before any thread starts ([#1541](https://github.com/splattner/openzev/issues/1541)) ([4bcfd0e](https://github.com/splattner/openzev/commit/4bcfd0eaa3561b1fd8096eaeb2fe4fd64ee6f766))
* **metering:** flag partial days before billing ([#1530](https://github.com/splattner/openzev/issues/1530)) ([0237eee](https://github.com/splattner/openzev/commit/0237eeee216c425a92b37728e0c9c5c83c84cc03))
* **metering:** match reading directions to meter types ([#1543](https://github.com/splattner/openzev/issues/1543)) ([1718570](https://github.com/splattner/openzev/commit/17185702d49e56a75dec241b75cccb7c718b52e0))
* **metering:** protect handovers and guide data corrections ([#1614](https://github.com/splattner/openzev/issues/1614)) ([771c2b4](https://github.com/splattner/openzev/commit/771c2b4c6b430149ac94baa005a64e8c82f40ed8))
* **metering:** reject invalid CSV configuration safely ([#1379](https://github.com/splattner/openzev/issues/1379)) ([ae7d45e](https://github.com/splattner/openzev/commit/ae7d45efe9bc7385279216adf228d944ea734ef8))
* **metering:** share daily CSV row interpretation ([#1339](https://github.com/splattner/openzev/issues/1339)) ([19db943](https://github.com/splattner/openzev/commit/19db943938a23bc9cd4eb1ee07d0ae3371d41d1a))
* **metering:** validate standard CSV and Excel reading intervals ([#1532](https://github.com/splattner/openzev/issues/1532)) ([ee87473](https://github.com/splattner/openzev/commit/ee87473d33b8c231a8e05ea0cfcc94e0638ffaa4))
* **pdf:** improve printed captions and compact invoice savings labels ([#1441](https://github.com/splattner/openzev/issues/1441)) ([b23e4f6](https://github.com/splattner/openzev/commit/b23e4f6ead5537c2364c3eb16813313684062345))
* **security:** harden outbound requests, backups and geocoding logs ([#1489](https://github.com/splattner/openzev/issues/1489)) ([0b95a58](https://github.com/splattner/openzev/commit/0b95a58f0ccb042f7133c0b66b035878066474ff))
* **security:** prevent caching of private responses and token pages ([#1575](https://github.com/splattner/openzev/issues/1575)) ([696a27d](https://github.com/splattner/openzev/commit/696a27da3cc213f33da77529b3aa8f22aa8bdee2))
* **tariffs:** count quarterly references and keep feed-in charges net ([#1483](https://github.com/splattner/openzev/issues/1483)) ([66a2d54](https://github.com/splattner/openzev/commit/66a2d54e70d5a555d668c0ff4edb96a3936a6705))
* **tariffs:** let a new version close an unconfirmed premium tariff ([#1482](https://github.com/splattner/openzev/issues/1482)) ([27a5650](https://github.com/splattner/openzev/commit/27a565000f9829db6f511d4454fe2ef078e07dd8)), refs [#804](https://github.com/splattner/openzev/issues/804)
* **tariffs:** list seasonal price bands season by season ([#1546](https://github.com/splattner/openzev/issues/1546)) ([2b8053b](https://github.com/splattner/openzev/commit/2b8053bcac4f4d1a831f2b520bc5f4e4b0c61d45))
* **tariffs:** reject overlapping flat and timed bands ([#1412](https://github.com/splattner/openzev/issues/1412)) ([5e1d758](https://github.com/splattner/openzev/commit/5e1d7580b20482a4a13b5d5d3d3dfb99b06ea63a))
* **tariffs:** show stored per-kWh prices at three to five decimals everywhere ([#1369](https://github.com/splattner/openzev/issues/1369)) ([0e132e2](https://github.com/splattner/openzev/commit/0e132e2153e0d64c848ec1d1cd8e0763dd2da026))
* **ui:** align form controls and keep wizard actions visible on phones ([#1517](https://github.com/splattner/openzev/issues/1517)) ([806a5fa](https://github.com/splattner/openzev/commit/806a5fae69982dd14f817a32610ad69cfe6c8536))
* **ui:** announce action names once and restore keyboard focus ([#1501](https://github.com/splattner/openzev/issues/1501)) ([1bc0c7a](https://github.com/splattner/openzev/commit/1bc0c7aef49360937e5a6c28b3d7fb7641dffc28))
* **ui:** improve warning legends, keyboard focus and empty states across OpenZEV ([#1448](https://github.com/splattner/openzev/issues/1448)) ([4cfb9a6](https://github.com/splattner/openzev/commit/4cfb9a63b1f1f006608c04bf7ac4827e259e236c)), refs [#1200](https://github.com/splattner/openzev/issues/1200)
* **ui:** keep the period picker on screen and wrap charge headings ([#1525](https://github.com/splattner/openzev/issues/1525)) ([9850f51](https://github.com/splattner/openzev/commit/9850f5188595c2bf168bbaffcee4e277e09f7b55))
* **ui:** make shared actions accessible by keyboard and touch ([#1578](https://github.com/splattner/openzev/issues/1578)) ([5c6d0a5](https://github.com/splattner/openzev/commit/5c6d0a54dddb39ad74f150cc6fa618745030d4d0))
* **ui:** unify native checkbox size and alignment ([#1500](https://github.com/splattner/openzev/issues/1500)) ([96d0925](https://github.com/splattner/openzev/commit/96d092547a90a977129f5d9c920788baa17ecf43))
* **zev:** count only active accounts as a ZEV's managers ([#1371](https://github.com/splattner/openzev/issues/1371)) ([8645752](https://github.com/splattner/openzev/commit/8645752d10bb2ca68c197fb36000b5b797442950))


### Performance Improvements

* **metering:** reuse standard CSV preview interpretations ([#1382](https://github.com/splattner/openzev/issues/1382)) ([1976a55](https://github.com/splattner/openzev/commit/1976a55b8be26993a5c7ab072ee7cc6e7b97a177))
* speed up page loads and clicks across the app ([#1396](https://github.com/splattner/openzev/issues/1396)) ([14436a0](https://github.com/splattner/openzev/commit/14436a0d6cd8bdb6a0468cbf33c849bf0200ca0e))
* **web:** reduce landing page and app loading times ([#1504](https://github.com/splattner/openzev/issues/1504)) ([7b1629d](https://github.com/splattner/openzev/commit/7b1629de2a2b5a4468a1da146eaf84df999e9b99))

## [1.32.0](https://github.com/splattner/openzev/compare/v1.31.0...v1.32.0) (2026-11-24)


### Features

* **charts:** apply the green and gold energy palette ([#1306](https://github.com/splattner/openzev/issues/1306)) ([1383ce9](https://github.com/splattner/openzev/commit/1383ce98aa68eacbea5f38164f54edbca9596344))
* **invoices:** inspect corrections and resolve invoices ([#1211](https://github.com/splattner/openzev/issues/1211)) ([c92f438](https://github.com/splattner/openzev/commit/c92f438c5b12dde47dfa6960705eb50f019c6c23))
* **tariffs:** apply usability rules 2, 3 and 7 to the tariff screens ([#1314](https://github.com/splattner/openzev/issues/1314)) ([7d78b7e](https://github.com/splattner/openzev/commit/7d78b7e1be8d528114d9575ef7992094ceafac46))
* **tariffs:** offer a band for uncovered hours ([#1313](https://github.com/splattner/openzev/issues/1313)) ([e6785d7](https://github.com/splattner/openzev/commit/e6785d7c1516175a61e1dc721a6cdfcbfbdabf79))
* **ui:** make record tables sortable ([#1258](https://github.com/splattner/openzev/issues/1258)) ([b1a7448](https://github.com/splattner/openzev/commit/b1a7448955b5f3e93314f96ee9a3b21323a17384))
* **ui:** standardize one-time credential reveals ([#1327](https://github.com/splattner/openzev/issues/1327)) ([8a798d2](https://github.com/splattner/openzev/commit/8a798d2abf65e6e1cced2bcfbf5d294fbad35da7))


### Bug Fixes

* **deps:** update frontend-npm (major) ([#478](https://github.com/splattner/openzev/issues/478)) ([9a417b5](https://github.com/splattner/openzev/commit/9a417b5d79abe350399a688036a4ca6a03a1791a))
* **frontend:** disable the current community switch target ([#1286](https://github.com/splattner/openzev/issues/1286)) ([1da7b17](https://github.com/splattner/openzev/commit/1da7b17e132ec3cda6062c635dea2ef1a1e568f5))
* **frontend:** distinguish invoice warning severity on overview cards ([#1277](https://github.com/splattner/openzev/issues/1277)) ([4386b5e](https://github.com/splattner/openzev/commit/4386b5ed8103b38ba3ad58d6fd8d6ac9f0786289))
* **frontend:** fix table gaps and responsive card layouts ([#1282](https://github.com/splattner/openzev/issues/1282)) ([5b7174e](https://github.com/splattner/openzev/commit/5b7174e1ba0e0f80b0449a475cf565b6abc942c5))
* **frontend:** format date labels in the app locale ([#1300](https://github.com/splattner/openzev/issues/1300)) ([128eda6](https://github.com/splattner/openzev/commit/128eda6879d64f384731bfb263fe237221d3cc1f))
* **frontend:** give inline links an indicator before hover ([#1285](https://github.com/splattner/openzev/issues/1285)) ([1c33250](https://github.com/splattner/openzev/commit/1c33250407b5abc3b14c1d013eb9a98de28feae0))
* **frontend:** remove bullets from single-item response lists ([#1292](https://github.com/splattner/openzev/issues/1292)) ([1dda334](https://github.com/splattner/openzev/commit/1dda334f963be4bc72741421fc1220a747baac44))
* **frontend:** remove pointer cursors from energy flow charts ([#1262](https://github.com/splattner/openzev/issues/1262)) ([9880703](https://github.com/splattner/openzev/commit/9880703fb0c35b76a8cec2e1e061ce603b2da451))
* **frontend:** separate completed billing checks from open work ([#1278](https://github.com/splattner/openzev/issues/1278)) ([cd3c2be](https://github.com/splattner/openzev/commit/cd3c2be7291bafa1fbf0a998137dd25325a5d86f))
* **frontend:** show impersonation above the whole app shell ([#1274](https://github.com/splattner/openzev/issues/1274)) ([cbd2593](https://github.com/splattner/openzev/commit/cbd2593512936662048b583463bb6ffb86637bc0))
* **frontend:** show single overflow actions as buttons ([#1288](https://github.com/splattner/openzev/issues/1288)) ([9b73b77](https://github.com/splattner/openzev/commit/9b73b779c6a969f5d0ef0ba187403b0e0a731296))
* **frontend:** unify status pills and inactive-row styling ([#1273](https://github.com/splattner/openzev/issues/1273)) ([5210f6c](https://github.com/splattner/openzev/commit/5210f6cad36000d33b4d9fb8632041d134d282bf))
* **frontend:** use EmptyState for empty lists ([#1307](https://github.com/splattner/openzev/issues/1307)) ([61b1abc](https://github.com/splattner/openzev/commit/61b1abc7600d60f5194d89a027d0697d2b2200ed))
* **frontend:** use icon-only buttons for familiar actions ([#1283](https://github.com/splattner/openzev/issues/1283)) ([bbbe57c](https://github.com/splattner/openzev/commit/bbbe57c5a15b5c3fa7982903db30780659c26c66))
* **frontend:** work through the UI review of the My energy page ([#1263](https://github.com/splattner/openzev/issues/1263)) ([a1d7125](https://github.com/splattner/openzev/commit/a1d7125e1197ced53e64c71969919c964c8fce2e))
* **i18n:** name price bands consistently in each language ([#1315](https://github.com/splattner/openzev/issues/1315)) ([4bfd5af](https://github.com/splattner/openzev/commit/4bfd5afd51e29101b2eba1514b3d64f57d96de86))
* **i18n:** use consistent German UI terminology ([#1299](https://github.com/splattner/openzev/issues/1299)) ([b3e960a](https://github.com/splattner/openzev/commit/b3e960a9cb728cddd1ad672d91143569ea1338ee))
* **i18n:** use singular forms where a count can be 1 ([#1320](https://github.com/splattner/openzev/issues/1320)) ([3c1686a](https://github.com/splattner/openzev/commit/3c1686a7eaa1f060a892fbf3275557facf46e31c))
* **imports:** clarify the overwrite confirmation and share its safety text ([#1324](https://github.com/splattner/openzev/issues/1324)) ([78d599b](https://github.com/splattner/openzev/commit/78d599b0af640c37365f4daf887e5d5069647782))
* **invoices:** align detail status colours and co-locate styles ([#1253](https://github.com/splattner/openzev/issues/1253)) ([256c030](https://github.com/splattner/openzev/commit/256c0304d5b4814a58936fb772386f731f655206))
* **invoices:** name CHF in the admin total header, not each cell ([#1301](https://github.com/splattner/openzev/issues/1301)) ([892945c](https://github.com/splattner/openzev/commit/892945c29544966c49d3c2fb17654aac00489635))
* **metering:** hide empty held observations disclosure ([#1268](https://github.com/splattner/openzev/issues/1268)) ([42f25fb](https://github.com/splattner/openzev/commit/42f25fb9d47de6e74ba149e310c52ac50ca8a0a7))
* **metering:** keep the raw-data day table inside its card ([#1305](https://github.com/splattner/openzev/issues/1305)) ([6d80d1b](https://github.com/splattner/openzev/commit/6d80d1b38bd2dd73fedc9fbae7dc9437da7d26c1))
* **notifications:** align bell with the community switcher ([#1328](https://github.com/splattner/openzev/issues/1328)) ([d92a74d](https://github.com/splattner/openzev/commit/d92a74d9f0e85e18daa2ec94ae8148d03b2cf943))
* **tariffs:** confirm community switches with unsaved tariff edits ([#1312](https://github.com/splattner/openzev/issues/1312)) ([f199516](https://github.com/splattner/openzev/commit/f1995165d3cf63d9656b628cb8d14b4ef154483b))
* **tariffs:** keep category headers aligned in card layouts ([#1269](https://github.com/splattner/openzev/issues/1269)) ([bc38014](https://github.com/splattner/openzev/commit/bc3801492fa02c62e681f3432b892e32ef196c9f))
* **tariffs:** localize price-fetch failures and import notices ([#1304](https://github.com/splattner/openzev/issues/1304)) ([58f5b4e](https://github.com/splattner/openzev/commit/58f5b4e528e180dd46316cc79f609966a838279e))
* **tariffs:** name a dynamic source once in the open card ([#1321](https://github.com/splattner/openzev/issues/1321)) ([48242e4](https://github.com/splattner/openzev/commit/48242e4841c0d3891341acaa16b43c2fa7e3b9ef))
* **tariffs:** reduce dynamic price chart rendering lag ([#1291](https://github.com/splattner/openzev/issues/1291)) ([e5fe071](https://github.com/splattner/openzev/commit/e5fe0713a4b69764735b61e5ad167a50bd8c1cd1))
* **tariffs:** use tabs for components and price progression ([#1281](https://github.com/splattner/openzev/issues/1281)) ([2519858](https://github.com/splattner/openzev/commit/25198583b10b5898113c574b9bf03df0ee1fb948))
* **templates:** stabilize responsive editors and PDF previews ([#1265](https://github.com/splattner/openzev/issues/1265)) ([d705e5c](https://github.com/splattner/openzev/commit/d705e5c1f71342ebb0ea2f2361f5457267332906))
* **zev-settings:** audit log tab — localised events, card rows, one filter row ([#1228](https://github.com/splattner/openzev/issues/1228)) ([#1235](https://github.com/splattner/openzev/issues/1235)) ([4a937d3](https://github.com/splattner/openzev/commit/4a937d3615ca9744afb8156a33086d8eacb5352c))
* **zev-settings:** billing tab — three sections, no nested box, issuer link, shorter helpers ([#1225](https://github.com/splattner/openzev/issues/1225)) ([#1236](https://github.com/splattner/openzev/issues/1236)) ([4121513](https://github.com/splattner/openzev/commit/41215131ee30053347d97d987dbe6533a550e124))
* **zev-settings:** documents tab — invoice e-mail default in the invoice language, grouped sections ([#1226](https://github.com/splattner/openzev/issues/1226)) ([#1237](https://github.com/splattner/openzev/issues/1237)) ([9cb6d79](https://github.com/splattner/openzev/commit/9cb6d79d2081a53e26c50da46c69699c85c68d06))
* **zev-settings:** energy data tab — link to My metering points, plainer connect dialog, names settled ([#1227](https://github.com/splattner/openzev/issues/1227)) ([#1238](https://github.com/splattner/openzev/issues/1238)) ([52f5970](https://github.com/splattner/openzev/commit/52f5970e8cf00c0a951226b36f090880300f4c92))
* **zev-settings:** export tab — one truthful reactivation text, quiet deactivate, clearer card ([#1229](https://github.com/splattner/openzev/issues/1229)) ([#1234](https://github.com/splattner/openzev/issues/1234)) ([e576e0a](https://github.com/splattner/openzev/commit/e576e0a7173d20cf694abf2c6646111721da3313))
* **zev-settings:** general tab — one row for the identity fields, no clear on the start date, link to the tariff import ([#1223](https://github.com/splattner/openzev/issues/1223)) ([#1239](https://github.com/splattner/openzev/issues/1239)) ([04fdbd0](https://github.com/splattner/openzev/commit/04fdbd0fde3767f924ef44b3d2b4cba28e97a73b))
* **zev-settings:** hub shell — tab titles, save bar, scrolling tabs, forced colours, read-only fields ([#1222](https://github.com/splattner/openzev/issues/1222)) ([#1233](https://github.com/splattner/openzev/issues/1233)) ([835cebc](https://github.com/splattner/openzev/commit/835cebc2a43c2ed6018b1295bfce17572cf12391))
* **zev-settings:** people tab — field errors, stale text, list design aligned with the app ([#1224](https://github.com/splattner/openzev/issues/1224)) ([#1230](https://github.com/splattner/openzev/issues/1230)) ([f3ce908](https://github.com/splattner/openzev/commit/f3ce908681d2b37b37b3c6a1b65ea8174436700e))

## [1.31.0](https://github.com/splattner/openzev/compare/v1.30.0...v1.31.0) (2026-11-06)


### Features

* **inbox:** carry the participant inbox in the transfer archive ([#862](https://github.com/splattner/openzev/issues/862)) ([#1207](https://github.com/splattner/openzev/issues/1207)) ([26bad4d](https://github.com/splattner/openzev/commit/26bad4d2687d18ecc612c7d7014a5ad57b022be3))
* **inbox:** deliver credit notes to the participant inbox ([#862](https://github.com/splattner/openzev/issues/862)) ([#1215](https://github.com/splattner/openzev/issues/1215)) ([542c319](https://github.com/splattner/openzev/commit/542c3192d47531bbe5998fbc9b830d1ad7b5873d))
* **inbox:** deliver sent invoices and contracts to the inbox ([#862](https://github.com/splattner/openzev/issues/862)) ([#1208](https://github.com/splattner/openzev/issues/1208)) ([2e5f29c](https://github.com/splattner/openzev/commit/2e5f29cbac5ae5c904e99887d80c1978c76c53dc))
* **inbox:** links and notifications for delivered documents ([#862](https://github.com/splattner/openzev/issues/862)) ([#1213](https://github.com/splattner/openzev/issues/1213)) ([361c287](https://github.com/splattner/openzev/commit/361c2872bde9e273927c33e499b4bc74785ab8dd))
* **inbox:** operator documents and issued reports ([#862](https://github.com/splattner/openzev/issues/862)) ([#1209](https://github.com/splattner/openzev/issues/1209)) ([e85c53d](https://github.com/splattner/openzev/commit/e85c53d52c33ef1250da6fc310b7d4edee551d33))
* **inbox:** optional email for delivered documents ([#862](https://github.com/splattner/openzev/issues/862)) ([#1214](https://github.com/splattner/openzev/issues/1214)) ([23addc9](https://github.com/splattner/openzev/commit/23addc9c7e90e2216d00db7ebb389b7df6c8cc1a))
* **inbox:** participant document inbox core ([#862](https://github.com/splattner/openzev/issues/862)) ([#1206](https://github.com/splattner/openzev/issues/1206)) ([f7890fd](https://github.com/splattner/openzev/commit/f7890fde02e6478e158fe83bd2c1cd988e6443fd))
* **inbox:** participant documents page, delivered documents tab and issue dialogs ([#862](https://github.com/splattner/openzev/issues/862)) ([#1210](https://github.com/splattner/openzev/issues/1210)) ([4b6f85a](https://github.com/splattner/openzev/commit/4b6f85a6d1f6b1517a0772dc47dd87e659f68d84))
* **inbox:** participants read invoices, credit notes and reports from the inbox ([#862](https://github.com/splattner/openzev/issues/862)) ([#1216](https://github.com/splattner/openzev/issues/1216)) ([a2cbff5](https://github.com/splattner/openzev/commit/a2cbff578b5480d2efefdd9eae6abbd360e9b0cf))
* **tariffs:** localize API errors ([#1203](https://github.com/splattner/openzev/issues/1203)) ([6168d06](https://github.com/splattner/openzev/commit/6168d067e622ffda22c23ef650be118e0bd771bc))


### Bug Fixes

* **inbox:** one copy per person and the UI review findings for the documents pages ([#862](https://github.com/splattner/openzev/issues/862)) ([#1219](https://github.com/splattner/openzev/issues/1219)) ([744392e](https://github.com/splattner/openzev/commit/744392ef46cdd66490fe4880fcbe3068d8943950))

## [1.30.0](https://github.com/splattner/openzev/compare/v1.29.0...v1.30.0) (2026-11-04)


### Features

* **live:** MCP live_energy tool, push and automation recipes, spec completed ([#1190](https://github.com/splattner/openzev/issues/1190)) ([232391c](https://github.com/splattner/openzev/commit/232391c72014e5a2adbaaf1b32ed18ec503e5303))
* **notifications:** in-app notification center ([#989](https://github.com/splattner/openzev/issues/989)) ([#1197](https://github.com/splattner/openzev/issues/1197)) ([4ce4f6a](https://github.com/splattner/openzev/commit/4ce4f6ac47a1594236c0f37b407c35c0f09a75c6))
* **tariffs:** combined tariff progression ([#1117](https://github.com/splattner/openzev/issues/1117)) ([#1193](https://github.com/splattner/openzev/issues/1193)) ([224c0ad](https://github.com/splattner/openzev/commit/224c0ad106843c9694a3d28f2249ea92dcc1b198))


### Bug Fixes

* **import:** read the 100-value row of the autumn DST day in a 96-value daily CSV ([#1196](https://github.com/splattner/openzev/issues/1196)) ([31039fd](https://github.com/splattner/openzev/commit/31039fd402bf9d0dea59e72836266c89fb1868df))


### Performance Improvements

* **live:** start the My energy live requests with the page ([#1189](https://github.com/splattner/openzev/issues/1189)) ([5be1b55](https://github.com/splattner/openzev/commit/5be1b550441a63f8c66a6e0c042ac0ea763d6a48))

## [1.29.0](https://github.com/splattner/openzev/compare/v1.28.1...v1.29.0) (2026-11-02)


### Features

* **invoices:** audience-specific invoice status labels (UI patterns phase 8) ([#1187](https://github.com/splattner/openzev/issues/1187)) ([0fbd064](https://github.com/splattner/openzev/commit/0fbd064950d2c2ffebceaf119355975c5d720bb5)), closes [#1069](https://github.com/splattner/openzev/issues/1069)


### Bug Fixes

* **auth:** let accounts without a password reset it by email ([#1183](https://github.com/splattner/openzev/issues/1183)) ([60c24c0](https://github.com/splattner/openzev/commit/60c24c06e5b4319e70099d902fc041366431cb87))
* **live:** keep the forecast API test hours on one civil day ([#1185](https://github.com/splattner/openzev/issues/1185)) ([87d40b7](https://github.com/splattner/openzev/commit/87d40b772b58eb8742f27c235720fe388ce13859))
* **nav:** hide the Live energy link while the live feature is disabled ([#1182](https://github.com/splattner/openzev/issues/1182)) ([526b318](https://github.com/splattner/openzev/commit/526b318c7cd1cfccd0e3892509aafb8a57290e6a))

## [1.28.1](https://github.com/splattner/openzev/compare/v1.28.0...v1.28.1) (2026-11-02)


### Bug Fixes

* **invoices:** round payable amounts to 5 Rappen, per-ZEV setting ([#1181](https://github.com/splattner/openzev/issues/1181)) ([10b3e59](https://github.com/splattner/openzev/commit/10b3e59b339243351b0f3280bf4e767e259277a2))
* **mcp:** explain_invoice by_type kWh from invoice totals, lines carry their unit ([#1179](https://github.com/splattner/openzev/issues/1179)) ([cbb30d8](https://github.com/splattner/openzev/commit/cbb30d82f92cc8f32fdf2d6f1b2d80300c6a5c06)), closes [#1178](https://github.com/splattner/openzev/issues/1178)

## [1.28.0](https://github.com/splattner/openzev/compare/v1.27.0...v1.28.0) (2026-11-02)


### Features

* **live:** live energy page with snapshot card, today's curve and per-point table ([#1154](https://github.com/splattner/openzev/issues/1154)) ([24d3004](https://github.com/splattner/openzev/commit/24d3004fdc102667abde2fdee15af75ec075a04d))
* **live:** live source setup and the My energy system page ([#1155](https://github.com/splattner/openzev/issues/1155)) ([78dfd45](https://github.com/splattner/openzev/commit/78dfd452b119a64c2bb9d76892b29803ac336def))
* **live:** production forecast ([#1158](https://github.com/splattner/openzev/issues/1158)) ([af86971](https://github.com/splattner/openzev/commit/af869715dff702407235c360ab33de6678356753))
* **live:** Solar Manager live pull ([#1156](https://github.com/splattner/openzev/issues/1156)) ([250fc9e](https://github.com/splattner/openzev/commit/250fc9e779cdf63ab52cdb14a58db0d22e8fccd4))
* **metering:** generalise energy data sources with capabilities ([#1151](https://github.com/splattner/openzev/issues/1151)) ([7f3f5d5](https://github.com/splattner/openzev/commit/7f3f5d557382c782b360255e24e0bcd5b5a437a4))
* **metering:** live push endpoint and ZEV snapshot ([#1153](https://github.com/splattner/openzev/issues/1153)) ([5fbd65c](https://github.com/splattner/openzev/commit/5fbd65c3c9c8932332579c960140b3c04d3899d0))


### Bug Fixes

* **billing:** take percentage tariffs of the grid price with VAT in inclusive mode ([#1175](https://github.com/splattner/openzev/issues/1175)) ([357756a](https://github.com/splattner/openzev/commit/357756af06aa02f8cd7465e20c50268d5a374dbc)), closes [#1173](https://github.com/splattner/openzev/issues/1173)
* **energy:** clarify source setup guidance and remove the duplicate action ([#1166](https://github.com/splattner/openzev/issues/1166)) ([399b0c3](https://github.com/splattner/openzev/commit/399b0c39819c96b7cc883b6b813e7d0d35e0a184)), closes [#1164](https://github.com/splattner/openzev/issues/1164)
* **live:** give the forecast test that stores a credential an encryption key ([#1167](https://github.com/splattner/openzev/issues/1167)) ([a7199f8](https://github.com/splattner/openzev/commit/a7199f8adcbcd3a1258a40fee6356e952aa401d6))
* **live:** show own figures at any tier, treat declared-idle meters as non-producing, put the tiles on the page ([#1171](https://github.com/splattner/openzev/issues/1171)) ([03c8eb5](https://github.com/splattner/openzev/commit/03c8eb5a492c381d68a3843b0060570b61df04cb))
* **live:** UI review findings for the My energy page ([#1165](https://github.com/splattner/openzev/issues/1165)) ([fe2a7b0](https://github.com/splattner/openzev/commit/fe2a7b0b05c7688a19c0081d88453f4aeaf31703))
* **mcp:** pass the outer Host and forwarded headers to tool sub-requests ([#1174](https://github.com/splattner/openzev/issues/1174)) ([1340bdf](https://github.com/splattner/openzev/commit/1340bdfdf23323368dc3b93680d25d1f53c850c0)), closes [#1172](https://github.com/splattner/openzev/issues/1172)

## [1.27.0](https://github.com/splattner/openzev/compare/v1.26.0...v1.27.0) (2026-10-30)


### ⚠ BREAKING CHANGES

* **metering:** Metering points with billable, held or supplementary history can no longer be deleted or change community/type. Remove or reconcile the protected history before changing their configuration.

### Features

* **audit:** enable scoped search and repair audit redaction ([#1079](https://github.com/splattner/openzev/issues/1079)) ([1e5ea9a](https://github.com/splattner/openzev/commit/1e5ea9abb1fbfc9e2b4b6ab7f88c3181473c0836))
* **invoices:** record payments from the period row menu ([#1084](https://github.com/splattner/openzev/issues/1084)) ([f9000e9](https://github.com/splattner/openzev/commit/f9000e9e130dba71382916f44bdba89927b6ce94))
* **metering:** add SDAT-CH import and invoice correction review ([#1083](https://github.com/splattner/openzev/issues/1083)) ([1ee04a8](https://github.com/splattner/openzev/commit/1ee04a81c1fedc9d01845a816bac3f63e43e9f06))
* **metering:** surface reading quality and held observations ([#1104](https://github.com/splattner/openzev/issues/1104)) ([446be58](https://github.com/splattner/openzev/commit/446be5858b0438db3190e2eb6c16e8ab986565cc))
* **tariffs:** a band without a time window prices all other hours ([#1118](https://github.com/splattner/openzev/issues/1118)) ([25e2b73](https://github.com/splattner/openzev/commit/25e2b73e1d6fadfa7b3d92c3f20adc5cac2c09e5)), closes [#1109](https://github.com/splattner/openzev/issues/1109)
* **tariffs:** create a tariff together with its initial bands ([#1119](https://github.com/splattner/openzev/issues/1119)) ([712ca8d](https://github.com/splattner/openzev/commit/712ca8d8c30f9f0f5c96e2d931de7ea2d8e99cef))
* **tariffs:** page the fetched-price table in the tariff pane ([#1144](https://github.com/splattner/openzev/issues/1144)) ([863c6cd](https://github.com/splattner/openzev/commit/863c6cd0f4f5aff37af6cb78d5668606366a8442))
* **tariffs:** quieter badges in the tariff pane ([#1139](https://github.com/splattner/openzev/issues/1139)) ([d0990f2](https://github.com/splattner/openzev/commit/d0990f27b011a9e7a367c442d18b36d599920236)), closes [#1133](https://github.com/splattner/openzev/issues/1133)
* **tariffs:** rework the pane's edit forms and show band hours as text ([#1137](https://github.com/splattner/openzev/issues/1137)) ([fcd3703](https://github.com/splattner/openzev/commit/fcd3703412280a46fef8fdb6fce3365d2ce0f842))
* **tariffs:** say that corrections do not recalculate invoices and shorten the VAT note ([#1142](https://github.com/splattner/openzev/issues/1142)) ([71aedf2](https://github.com/splattner/openzev/commit/71aedf2349891c3ed94a4bad7743d5fc53a09fb4)), closes [#1116](https://github.com/splattner/openzev/issues/1116)
* **tariffs:** say when a dynamic tariff is missing prices and show its chart ([#1129](https://github.com/splattner/openzev/issues/1129)) ([5f900a7](https://github.com/splattner/openzev/commit/5f900a7e1dc4c4f14230accb1f334e2b1ac62f3f)), closes [#1114](https://github.com/splattner/openzev/issues/1114)
* **tariffs:** tariff split view, the detail-pane pilot (UI patterns phase 1) ([#1081](https://github.com/splattner/openzev/issues/1081)) ([1dfdf4a](https://github.com/splattner/openzev/commit/1dfdf4a3af198a9c1f78bc22029c6784e220cfe5))


### Bug Fixes

* **auth:** bind OAuth login state to the initiating browser ([#1095](https://github.com/splattner/openzev/issues/1095)) ([a7b25af](https://github.com/splattner/openzev/commit/a7b25afd3a1f5b1d286c14166a64c7d0b3b699bb))
* **auth:** stop impersonation from minting durable credentials ([#1094](https://github.com/splattner/openzev/issues/1094)) ([14ceb67](https://github.com/splattner/openzev/commit/14ceb67872c200bbd00499fe8882e67f4501d656))
* **backups:** use a 24-hour time field for the schedule time ([#1145](https://github.com/splattner/openzev/issues/1145)) ([58e6e4b](https://github.com/splattner/openzev/commit/58e6e4bd43e60f4f3362c99811d33a5d17dc4edc)), closes [#1138](https://github.com/splattner/openzev/issues/1138)
* **billing:** space scope notices inside tab panels ([#1087](https://github.com/splattner/openzev/issues/1087)) ([aaa83d4](https://github.com/splattner/openzev/commit/aaa83d4f773a0e7cca0534250680aa3fa1e5834d))
* **frontend:** menu focus, scrolling row menus and a modal phone drawer ([#1143](https://github.com/splattner/openzev/issues/1143)) ([c2723be](https://github.com/splattner/openzev/commit/c2723be7f0fee19c3144cc11b25fda7422da0b48))
* **sdat:** bound reading persistence batches ([#1093](https://github.com/splattner/openzev/issues/1093)) ([b75e527](https://github.com/splattner/openzev/commit/b75e527ccfab695470b8a601048e2cf0a79a0895))
* **tariffs:** duplicating an ended version drops the obsolete end date ([#1141](https://github.com/splattner/openzev/issues/1141)) ([0f09661](https://github.com/splattner/openzev/commit/0f096616962cdb5c4284bf097238e360f26a2901))
* **ui:** give dynamic source tables the shared white surface ([#1085](https://github.com/splattner/openzev/issues/1085)) ([42c29c0](https://github.com/splattner/openzev/commit/42c29c024326305d30be16b874eef8a7795b484f))


### Performance Improvements

* reduce metering and invoice page-load times ([#1097](https://github.com/splattner/openzev/issues/1097)) ([68c9494](https://github.com/splattner/openzev/commit/68c94942a56e8367ee88ffb90e3e7f64291a2430))
* reduce report, dashboard and feasibility loading work ([#1130](https://github.com/splattner/openzev/issues/1130)) ([ee6d5cb](https://github.com/splattner/openzev/commit/ee6d5cb2eb677b1113d239d974a97fa78dd1acf4))

## [1.26.0](https://github.com/splattner/openzev/compare/v1.25.0...v1.26.0) (2026-10-17)


### Features

* **account:** Tokens & keys, one place for API keys, analytics tokens and energy data tokens ([#1074](https://github.com/splattner/openzev/issues/1074)) ([05ffb12](https://github.com/splattner/openzev/commit/05ffb120a4401efe7fbae9663718fd0f4d3e8c7c))
* **analytics:** let an admin set the minimum community size for ZEV-wide totals ([#1076](https://github.com/splattner/openzev/issues/1076)) ([092fa8b](https://github.com/splattner/openzev/commit/092fa8b759f28a7ab95ff6a3904888a1d6e78f0b))
* **analytics:** scoped analytics dataset API and analytics tokens ([#1058](https://github.com/splattner/openzev/issues/1058)) ([#1072](https://github.com/splattner/openzev/issues/1072)) ([0a89e9d](https://github.com/splattner/openzev/commit/0a89e9daee2f78061f0606cc72cbc9b900cee0ea))
* **invoices:** bill one-off and variable charges to participants (backend) ([#1053](https://github.com/splattner/openzev/issues/1053)) ([aaaafd2](https://github.com/splattner/openzev/commit/aaaafd2259c52be425692521e0d4a749a860fe1f))
* **invoices:** charges page and invoice grouping for one-off charges ([#1055](https://github.com/splattner/openzev/issues/1055)) ([d93fe50](https://github.com/splattner/openzev/commit/d93fe50cfa240b9da08cbda88d273709493f5166))


### Bug Fixes

* **invoices:** review fixes for one-off charges ([#924](https://github.com/splattner/openzev/issues/924)) ([#1056](https://github.com/splattner/openzev/issues/1056)) ([d35ed8a](https://github.com/splattner/openzev/commit/d35ed8a321644be36a938b18d910ca0050ea204b))

## [1.25.0](https://github.com/splattner/openzev/compare/v1.24.0...v1.25.0) (2026-10-16)


### Features

* **accounts:** forgot-password flow for accounts with a password ([#1011](https://github.com/splattner/openzev/issues/1011)) ([0495b1f](https://github.com/splattner/openzev/commit/0495b1f3c4d9b715857be061af5c4b5c1e2ed9fe)), closes [#1006](https://github.com/splattner/openzev/issues/1006)
* **infra:** switch broker/cache from Redis to Valkey ([#998](https://github.com/splattner/openzev/issues/998)) ([76d95dc](https://github.com/splattner/openzev/commit/76d95dcfaa1e5f23ad6b78c8ee577ee62242601c)), closes [#975](https://github.com/splattner/openzev/issues/975)
* **invoices:** apply credit notes to the next invoice and refund them ([#1047](https://github.com/splattner/openzev/issues/1047)) ([7bd90a5](https://github.com/splattner/openzev/commit/7bd90a5db29d57e6739dd984d31191fceff0c5f8))
* **invoices:** correct paid invoices with credit notes ([#1044](https://github.com/splattner/openzev/issues/1044)) ([cbc7511](https://github.com/splattner/openzev/commit/cbc7511dea1387ec6d6d5c010d6774bd65bf37f4))
* **invoices:** record payments and keep issued invoices ([#1036](https://github.com/splattner/openzev/issues/1036)) ([68b4579](https://github.com/splattner/openzev/commit/68b45791bc467e691050d1d49ae84de70f9b8b35))
* **metering:** clarify terminology and improve point management ([#999](https://github.com/splattner/openzev/issues/999)) ([6a61936](https://github.com/splattner/openzev/commit/6a619364955213e0dfb920f1b556cbbee7cca30e))
* **reports:** show producers' uplift of local sales over the feed-in tariff ([#991](https://github.com/splattner/openzev/issues/991)) ([952054c](https://github.com/splattner/openzev/commit/952054cba0d5c0c896e30d55e0e1a191ba10323b))
* **zev:** let the create-with-owner wizard use an existing account as the owner ([#1010](https://github.com/splattner/openzev/issues/1010)) ([0a9f45c](https://github.com/splattner/openzev/commit/0a9f45ce8e05d2e33475464245ba40ab77c241cc))


### Bug Fixes

* **accounts:** make the account email unique ([#1008](https://github.com/splattner/openzev/issues/1008)) ([4b17e05](https://github.com/splattner/openzev/commit/4b17e050313be46603d4a37560122ddcf2fa64c8))
* **auth:** lock participant links during party changes ([#1000](https://github.com/splattner/openzev/issues/1000)) ([fac18d8](https://github.com/splattner/openzev/commit/fac18d8939f7dcf790dca63af05e677be1949859))
* **auth:** preserve participant passwords and secure link recovery ([#1003](https://github.com/splattner/openzev/issues/1003)) ([5c2af67](https://github.com/splattner/openzev/commit/5c2af67075dafa0c9bf6c9ed5c255807f0b7426c))
* **auth:** require independent credentials on promotion ([#1039](https://github.com/splattner/openzev/issues/1039)) ([5999347](https://github.com/splattner/openzev/commit/5999347b423de80bb2d1190dc3a3eb5674568b55))
* **dev:** stop the dev stack leaking Postgres connections ([#1031](https://github.com/splattner/openzev/issues/1031)) ([3168b21](https://github.com/splattner/openzev/commit/3168b217b77af554d31de06bbe43ea4087bf3677)), closes [#1014](https://github.com/splattner/openzev/issues/1014)
* **invoices:** allocate numbers under a ZEV row lock ([#1021](https://github.com/splattner/openzev/issues/1021)) ([542fb29](https://github.com/splattner/openzev/commit/542fb2914fff067c90a7e47fa9ac1bf1d0b6316a))
* **invoices:** bucket the annual statement's months in Swiss civil time ([#996](https://github.com/splattner/openzev/issues/996)) ([58fc96e](https://github.com/splattner/openzev/commit/58fc96e290b71ea9448894f9088e1885861799e9))
* **invoices:** give the credit note row actions proper icon buttons ([#1050](https://github.com/splattner/openzev/issues/1050)) ([7b84bec](https://github.com/splattner/openzev/commit/7b84bec1b12b8084759443f92a41e1c8ab7ec3a3))
* **invoices:** keep PDFs consistent with approval ([#1022](https://github.com/splattner/openzev/issues/1022)) ([5c4b9ce](https://github.com/splattner/openzev/commit/5c4b9ce80cfb2678787d6ec1f800c3de5771c5fd))
* **invoices:** serialize generation and protect invoice replacement ([#1043](https://github.com/splattner/openzev/issues/1043)) ([2a10ce8](https://github.com/splattner/openzev/commit/2a10ce83e665e3aebaee685f6c93c8c861a1d6fb))
* **metering-points:** hide the empty-location line under the meter ID ([#993](https://github.com/splattner/openzev/issues/993)) ([a25fae4](https://github.com/splattner/openzev/commit/a25fae412c0d754af27fc91d6a531da78584a302))
* **participants:** even out the spacing above the first and below the last row ([#994](https://github.com/splattner/openzev/issues/994)) ([3962b5b](https://github.com/splattner/openzev/commit/3962b5b6432ef15061a24fb3ba781f79399ab78b))
* **security:** harden production deployments and proxy boundaries ([#1041](https://github.com/splattner/openzev/issues/1041)) ([ecb0c96](https://github.com/splattner/openzev/commit/ecb0c962cc85190ccaa1711269b370c7ec87ee26))
* **tariffs:** show the averaging window of dynamic prices in the Applies column ([#990](https://github.com/splattner/openzev/issues/990)) ([fd6e072](https://github.com/splattner/openzev/commit/fd6e07287a392c9ddca63eda48b8884b4b61703e))
* **templates:** keep text readable under highlighted fields in the PDF template editor ([#995](https://github.com/splattner/openzev/issues/995)) ([b432c77](https://github.com/splattner/openzev/commit/b432c774e8ac6e5787cd19a28dc04097a3218bba))
* **zev:** enforce disabled access on custom actions ([#1038](https://github.com/splattner/openzev/issues/1038)) ([60f6d45](https://github.com/splattner/openzev/commit/60f6d45c934994777aa9b0a4c1a37ebca1ddb86d))
* **zev:** prevent settings writes from rewinding document counters ([#1042](https://github.com/splattner/openzev/issues/1042)) ([7c4b361](https://github.com/splattner/openzev/commit/7c4b3619f7b3a4524381fd74bb472d5a8d0adcca))
* **zev:** serialize manager removals and refresh authorization ([#1040](https://github.com/splattner/openzev/issues/1040)) ([00532e1](https://github.com/splattner/openzev/commit/00532e1516053ff10dac0ff6249f98e75e3c63cd))


### Performance Improvements

* **metering:** read data-quality readings in one query for all meters ([#997](https://github.com/splattner/openzev/issues/997)) ([4a5e47c](https://github.com/splattner/openzev/commit/4a5e47ce495d0086d40e778857b19d4f7e91d2f6)), closes [#676](https://github.com/splattner/openzev/issues/676)

## [1.24.0](https://github.com/splattner/openzev/compare/v1.23.0...v1.24.0) (2026-10-13)


### Features

* **metering-points:** building sheets, status-first rows and details in place ([#978](https://github.com/splattner/openzev/issues/978)) ([f0fb344](https://github.com/splattner/openzev/commit/f0fb344c2f2b091187b9ac8bfd881846d26893dc))
* **metering:** show data gaps in a drawer ([#981](https://github.com/splattner/openzev/issues/981)) ([c426d24](https://github.com/splattner/openzev/commit/c426d24d1b96b52c040a92cd5f32222268914f4a))
* **participants:** restyle the participant list as table rows ([#982](https://github.com/splattner/openzev/issues/982)) ([35cbbdf](https://github.com/splattner/openzev/commit/35cbbdfe9f1d88d67bfd82e00f5accbc2be2d0d5))
* **ui:** present tariffs as responsive rate cards ([#977](https://github.com/splattner/openzev/issues/977)) ([4d41d74](https://github.com/splattner/openzev/commit/4d41d742a316681ce302b13c287279a47ed159f1))


### Bug Fixes

* **auth:** block participant links for accounts with their own login ([#983](https://github.com/splattner/openzev/issues/983)) ([d77300f](https://github.com/splattner/openzev/commit/d77300f839e8c3b1f942c7184439fe905ac11d2b))
* **invoices:** move the progress legend below the table sheet ([#980](https://github.com/splattner/openzev/issues/980)) ([f1ff7cb](https://github.com/splattner/openzev/commit/f1ff7cb359270894cb968f1026650ecb4cdf32d2))

## [1.23.0](https://github.com/splattner/openzev/compare/v1.22.1...v1.23.0) (2026-10-12)


### Features

* **deploy:** ship a release compose file that runs the published images ([#970](https://github.com/splattner/openzev/issues/970)) ([b18d018](https://github.com/splattner/openzev/commit/b18d018fc40fe75566a1740b8af7f399e17855ae))
* **energy-data:** set up energy data on "My metering points" and default the flag to the key ([#964](https://github.com/splattner/openzev/issues/964)) ([166d759](https://github.com/splattner/openzev/commit/166d7599b290ffb2fbfc228bd5d7a7476a4842b8))
* **privacy:** sweep audit IPs, email recipients and spent tokens ([#795](https://github.com/splattner/openzev/issues/795)) ([#952](https://github.com/splattner/openzev/issues/952)) ([30dc8b4](https://github.com/splattner/openzev/commit/30dc8b49e95e064ea75552e2852a0e9bf74a23d8))
* **ui:** redesign the app layout ([#951](https://github.com/splattner/openzev/issues/951)) ([e19bd5a](https://github.com/splattner/openzev/commit/e19bd5a64fd658d1d9aac2d7e34625bbfcb73bcc))


### Bug Fixes

* **accounts:** prevent getting stuck in impersonation ([#966](https://github.com/splattner/openzev/issues/966)) ([2aa471b](https://github.com/splattner/openzev/commit/2aa471bd22a4ffdde916aa0dc59b3c422d259560))
* **invoices:** keep producer credits out of the registered ZEV's VAT base ([#962](https://github.com/splattner/openzev/issues/962)) ([5dbac66](https://github.com/splattner/openzev/commit/5dbac667cceb9d70b4ab8589dc9b7d5d2310445f))
* **metering:** check meter health up to yesterday, not today ([#947](https://github.com/splattner/openzev/issues/947)) ([e5909b0](https://github.com/splattner/openzev/commit/e5909b0a4e2724b5002b0beb80aa97ee428921cf))
* **settings:** use the app's switch for feature flags ([#946](https://github.com/splattner/openzev/issues/946)) ([65c4867](https://github.com/splattner/openzev/commit/65c4867b77e7a222dc119b01e6ea20ebaae45cd0))


### Performance Improvements

* **billing:** speed up invoice generation and the demo seed ([#950](https://github.com/splattner/openzev/issues/950)) ([fe46a37](https://github.com/splattner/openzev/commit/fe46a37e5961e3e1e8570db2021e0b50be494c5f))

## [1.22.1](https://github.com/splattner/openzev/compare/v1.22.0...v1.22.1) (2026-10-09)


### Bug Fixes

* **dashboard:** show external energy data next to meter values ([#942](https://github.com/splattner/openzev/issues/942)) ([171cf45](https://github.com/splattner/openzev/commit/171cf45802a925fd48e321b31db217d43e8f069b))

## [1.22.0](https://github.com/splattner/openzev/compare/v1.21.0...v1.22.0) (2026-10-09)


### Features

* **frontend:** a manager's own energy data on the energy balance ([#925](https://github.com/splattner/openzev/issues/925)) ([#937](https://github.com/splattner/openzev/issues/937)) ([9fbe677](https://github.com/splattner/openzev/commit/9fbe677eecf6af3e3bfd1318eda7df4fc996eb78))
* **frontend:** energy data UI, dashboards and user guide ([#925](https://github.com/splattner/openzev/issues/925)) ([#935](https://github.com/splattner/openzev/issues/935)) ([6402877](https://github.com/splattner/openzev/commit/6402877ed0c79d5346da657d07691b94cf5ffd09))
* **metering:** gross energy on the statistics surfaces ([#925](https://github.com/splattner/openzev/issues/925)) ([#934](https://github.com/splattner/openzev/issues/934)) ([5421403](https://github.com/splattner/openzev/commit/5421403dffbb0ed117edcdc275bc57c11560648b))
* **metering:** Solar Manager sync, reconciliation and health probe ([#925](https://github.com/splattner/openzev/issues/925)) ([#933](https://github.com/splattner/openzev/issues/933)) ([135ead2](https://github.com/splattner/openzev/commit/135ead2ea9b8dfb380548c0745021ec92a90675b))
* **metering:** supplementary energy data foundation ([#925](https://github.com/splattner/openzev/issues/925)) ([#927](https://github.com/splattner/openzev/issues/927)) ([21be202](https://github.com/splattner/openzev/commit/21be202a9a10405f17150ba9efdc1e7c573391e5))
* **metering:** supplementary energy data sources, push and CSV ([#925](https://github.com/splattner/openzev/issues/925)) ([#929](https://github.com/splattner/openzev/issues/929)) ([583475f](https://github.com/splattner/openzev/commit/583475fec6fad7679918d8209929eea096595394))
* **zev:** energy data in the transfer archive, disabled-ZEV hardening ([#925](https://github.com/splattner/openzev/issues/925)) ([#936](https://github.com/splattner/openzev/issues/936)) ([566ce43](https://github.com/splattner/openzev/commit/566ce437f473fd51a58d4ebee6e9dfea59afdb11))


### Bug Fixes

* **dashboard:** keep hourly profiles independent of summary ([#930](https://github.com/splattner/openzev/issues/930)) ([4f17c76](https://github.com/splattner/openzev/commit/4f17c766ee3744a2c7751bbe07e9242dea2202ea))
* **security:** harden account flows, templates and downloads ([#932](https://github.com/splattner/openzev/issues/932)) ([b092e9c](https://github.com/splattner/openzev/commit/b092e9c9f46cb1b6a2fdb5a6a59fc9adc256d7f0))
* **ui:** preserve dialog ownership and isolate modal interactions ([#931](https://github.com/splattner/openzev/issues/931)) ([6c79871](https://github.com/splattner/openzev/commit/6c79871ef0904774467a15f037d5e220997b52f5))

## [1.21.0](https://github.com/splattner/openzev/compare/v1.20.0...v1.21.0) (2026-10-08)


### Features

* **access:** collapse the platform role to admin or user ([#873](https://github.com/splattner/openzev/issues/873)) ([d81041f](https://github.com/splattner/openzev/commit/d81041fedfde625f30d8db64408c7398b89c9268))
* **access:** community switcher, viewer read-only UI and ZEV access management ([#872](https://github.com/splattner/openzev/issues/872)) ([eb864b9](https://github.com/splattner/openzev/commit/eb864b951604bd6b64f45ce90cafef7a8782045c))
* **access:** decide reads and writes per ZEV from grants and participant links ([#868](https://github.com/splattner/openzev/issues/868)) ([45e5354](https://github.com/splattner/openzev/commit/45e53543bdb204dc3f748528c58ec1bce1e90bef)), closes [#761](https://github.com/splattner/openzev/issues/761)
* **access:** grant API, email invitations and account-level rules for per-ZEV access ([#869](https://github.com/splattner/openzev/issues/869)) ([2615dec](https://github.com/splattner/openzev/commit/2615dec4a895d0682e1653e46add54045875db18)), closes [#761](https://github.com/splattner/openzev/issues/761)
* **billing:** answer calendar questions in Swiss civil time ([#852](https://github.com/splattner/openzev/issues/852)) ([53466f4](https://github.com/splattner/openzev/commit/53466f47415b26c9c57708c28655311419c015f1))
* **demo:** seed the per-ZEV access and party scenarios of [#761](https://github.com/splattner/openzev/issues/761) ([#901](https://github.com/splattner/openzev/issues/901)) ([42357f1](https://github.com/splattner/openzev/commit/42357f12b5b25b817f526f14cccc63c40a3a7713))
* **invoices:** keep a copy of who an invoice is from and to ([#875](https://github.com/splattner/openzev/issues/875)) ([4387566](https://github.com/splattner/openzev/commit/4387566fdf5f496ff3fc72e51763ec21a07f1d16))
* **invoices:** redesign the billing period page around workflow progress ([#903](https://github.com/splattner/openzev/issues/903)) ([b9590bb](https://github.com/splattner/openzev/commit/b9590bb6e9cb3df5ef16f1154a4fed690b7f9e59))
* **metering:** mark metering points with generation behind the meter ([#855](https://github.com/splattner/openzev/issues/855)) ([0bc7d87](https://github.com/splattner/openzev/commit/0bc7d87b257d5e2683e1c3006a920211213ae9c0))
* **reports:** add annual ZEV report and move annual statements to Reports ([#854](https://github.com/splattner/openzev/issues/854)) ([ae3312a](https://github.com/splattner/openzev/commit/ae3312add0cb245c4c963a6c2dd8b86526cbf177))
* **tariffs:** filter the tariff import preview by year ([#921](https://github.com/splattner/openzev/issues/921)) ([af8c566](https://github.com/splattner/openzev/commit/af8c566af13b1cf75d79467f4eb44d6875200b96))
* **transfer:** carry parties and their roles in the ZEV archive ([#880](https://github.com/splattner/openzev/issues/880)) ([4fec2f9](https://github.com/splattner/openzev/commit/4fec2f9737deebc457bee3c45c7fb7dd7729d65d))
* **ui:** accessible navigation, page scope and metering chart defaults ([#905](https://github.com/splattner/openzev/issues/905)) ([8e5da74](https://github.com/splattner/openzev/commit/8e5da74d7c6fa31c5ec9d945106196b6cd7115ce))
* **ui:** clarify guest access and simplify sidebar navigation ([#870](https://github.com/splattner/openzev/issues/870)) ([c0f91c2](https://github.com/splattner/openzev/commit/c0f91c2b557de217b651b9c3facee3f68498ea22))
* **ui:** connect workflows within existing hubs ([#896](https://github.com/splattner/openzev/issues/896)) ([54cb792](https://github.com/splattner/openzev/commit/54cb7921c498dfcdb3efd78de1787fe42452750e))
* **zev:** a ZEV's creator manages it as issuer, without a grant ([#887](https://github.com/splattner/openzev/issues/887)) ([239902e](https://github.com/splattner/openzev/commit/239902edc0f2c8c67f8d9116f7fbc0132369378e)), closes [#761](https://github.com/splattner/openzev/issues/761)
* **zev:** add per-ZEV access grants, read by nothing yet ([#866](https://github.com/splattner/openzev/issues/866)) ([2d537c1](https://github.com/splattner/openzev/commit/2d537c18043c4388d134567600b9cab8dc9d79aa)), closes [#761](https://github.com/splattner/openzev/issues/761)
* **zev:** buildings and sites between a ZEV and its metering points ([#894](https://github.com/splattner/openzev/issues/894)) ([9b319ce](https://github.com/splattner/openzev/commit/9b319ce692ea7b596b170046893f9fb4fa59471d))
* **zev:** dated issuer, representative and landowner roles ([#878](https://github.com/splattner/openzev/issues/878)) ([7f82106](https://github.com/splattner/openzev/commit/7f82106792c3326ba860374d70ba9471ca6a375c))
* **zev:** drop Zev.owner ([#879](https://github.com/splattner/openzev/issues/879)) ([cd55e3c](https://github.com/splattner/openzev/commit/cd55e3c9e76f4fe04bff79d06bfada7e3aa3af37))
* **zev:** every person or organisation of a ZEV is a party ([#877](https://github.com/splattner/openzev/issues/877)) ([d70b5ef](https://github.com/splattner/openzev/commit/d70b5eff526c452986f1d22424d743fc07dd4fbf))
* **zev:** manage a ZEV's parties and their roles ([#881](https://github.com/splattner/openzev/issues/881)) ([686d445](https://github.com/splattner/openzev/commit/686d445f988fca46d35720389d011ab865464554))
* **zev:** one People & access tab in ZEV settings ([#884](https://github.com/splattner/openzev/issues/884)) ([1d5cf9c](https://github.com/splattner/openzev/commit/1d5cf9c93de8707962623163af2ceeb31dadc033))
* **zev:** the issuer and representative manage their ZEV ([#882](https://github.com/splattner/openzev/issues/882)) ([9b65365](https://github.com/splattner/openzev/commit/9b65365a765f1bad8cef15369da586cade8b432a))


### Bug Fixes

* **accounts:** show the MFA policy in app-settings to admins only ([#907](https://github.com/splattner/openzev/issues/907)) ([d3ceb87](https://github.com/splattner/openzev/commit/d3ceb870cb3a76102de997bd314b03c90b997729))
* **backend:** make the test suite pass on PostgreSQL ([#915](https://github.com/splattner/openzev/issues/915)) ([164cd70](https://github.com/splattner/openzev/commit/164cd704916a5583b0914432d2a50675f1df9b2e))
* **dashboard:** show participants their billing interval and invoices ([#912](https://github.com/splattner/openzev/issues/912)) ([76c6ecf](https://github.com/splattner/openzev/commit/76c6ecf37228412b320377d86f15339d2ceb51d7))
* **demo:** seed dynamic tariff screenshot fixtures ([#918](https://github.com/splattner/openzev/issues/918)) ([4de285f](https://github.com/splattner/openzev/commit/4de285f278c8e56d0efe6a3aa9ed23791e2cbde7))
* **invoices:** include recipient address line 2 in PDFs ([#898](https://github.com/splattner/openzev/issues/898)) ([254f60a](https://github.com/splattner/openzev/commit/254f60a01f2a2ed9c2cb74def47f9b5cb26406e4))
* **invoices:** show participants only invoices that have been sent to them ([#863](https://github.com/splattner/openzev/issues/863)) ([c47f9be](https://github.com/splattner/openzev/commit/c47f9be20a872a775a6c24721e38036502b90d25)), closes [#861](https://github.com/splattner/openzev/issues/861)
* **metering:** derive dashboard bounds from civil dates ([#906](https://github.com/splattner/openzev/issues/906)) ([ccc2b7c](https://github.com/splattner/openzev/commit/ccc2b7cb8785caca4125650f57f94606af4a9799))
* **metering:** reconcile participant dashboard energy totals ([#922](https://github.com/splattner/openzev/issues/922)) ([f193977](https://github.com/splattner/openzev/commit/f193977c3a192dda50f1cb7106739db90fe6892b))
* **participants:** calculate weight shares from current membership ([#916](https://github.com/splattner/openzev/issues/916)) ([bafdc08](https://github.com/splattner/openzev/commit/bafdc0821b71f8251fbd69f8fdd89c797ce00a29))
* **screenshots:** pin participant captures to Anna and drop settle sleeps ([#910](https://github.com/splattner/openzev/issues/910)) ([8133391](https://github.com/splattner/openzev/commit/8133391b9c79fbc08850e8225616a8a58be29859))
* **screenshots:** verify PDF loading and sidebar state ([#917](https://github.com/splattner/openzev/issues/917)) ([ab04aeb](https://github.com/splattner/openzev/commit/ab04aeb5ff10cf93ff25719d575111148c0622d0))
* **settings:** show MFA policy load errors ([#914](https://github.com/splattner/openzev/issues/914)) ([8acf851](https://github.com/splattner/openzev/commit/8acf85151bc083cff06918e0647a42ce9d5cfb3b))
* **ui:** edit wizard metering points in place ([#897](https://github.com/splattner/openzev/issues/897)) ([1234598](https://github.com/splattner/openzev/commit/12345989b01c12c16bdec0c9190b28ad322978ae))
* **ui:** keep a landowner's building and end actions apart ([#895](https://github.com/splattner/openzev/issues/895)) ([6fe8540](https://github.com/splattner/openzev/commit/6fe8540caa835f74c2fd6e506519069d5ce6114a))
* **ui:** preserve scoped state across navigation and async writes ([#892](https://github.com/splattner/openzev/issues/892)) ([54f8c97](https://github.com/splattner/openzev/commit/54f8c9794f2424c533c6c4b8c1bc5a2fd072eca9))
* **ui:** standardize page layouts and preserve scoped state ([#891](https://github.com/splattner/openzev/issues/891)) ([80e1bc0](https://github.com/splattner/openzev/commit/80e1bc07dc43f3cde5410eacfd40d08dba9f6378))
* **zev:** warn when invoices lose their QR bill, and keep a ZEV's last manager ([#885](https://github.com/splattner/openzev/issues/885)) ([0f7c1bb](https://github.com/splattner/openzev/commit/0f7c1bb762a9eac55e4447b2b03417895e4c1c1c)), closes [#761](https://github.com/splattner/openzev/issues/761)


### Performance Improvements

* **tests:** run browser specs in parallel ([#908](https://github.com/splattner/openzev/issues/908)) ([ebda272](https://github.com/splattner/openzev/commit/ebda272ff27994804ce0002f934e33f5c6a70fb3))

## [1.20.0](https://github.com/splattner/openzev/compare/v1.19.0...v1.20.0) (2026-09-29)


### Features

* **mcp:** add a read-only MCP server for AI assistants ([#850](https://github.com/splattner/openzev/issues/850)) ([b502180](https://github.com/splattner/openzev/commit/b502180e10e0eb208086638c3d48dafd9209addf))
* **templates:** clarify saved defaults and inheritance ([#846](https://github.com/splattner/openzev/issues/846)) ([6fabef3](https://github.com/splattner/openzev/commit/6fabef35a0e2107137bc96a048080e5b38caa91d))
* **zev:** clarify settings saves and email defaults ([#844](https://github.com/splattner/openzev/issues/844)) ([fea3e7b](https://github.com/splattner/openzev/commit/fea3e7b8ff6df34d5042d7f73860d259fdd8b2d2))


### Bug Fixes

* **backups:** require encryption by default in production ([#848](https://github.com/splattner/openzev/issues/848)) ([ab4f113](https://github.com/splattner/openzev/commit/ab4f113108e1f5b4aa07902a9d92d46b0f383e22))
* **dashboard:** keep long participant names readable in the energy flow chart ([#847](https://github.com/splattner/openzev/issues/847)) ([4348650](https://github.com/splattner/openzev/commit/4348650df3b0ef7080e3804dce629747d1f85c05))
* **dev:** allow per-worktree CORS origins in dev compose ([#842](https://github.com/splattner/openzev/issues/842)) ([da4ced8](https://github.com/splattner/openzev/commit/da4ced8db7c61c940057237e484b1adbf92e2aab))

## [1.19.0](https://github.com/splattner/openzev/compare/v1.18.3...v1.19.0) (2026-09-26)


### Features

* **invoices:** add catalog-backed template editors ([#822](https://github.com/splattner/openzev/issues/822)) ([fda792e](https://github.com/splattner/openzev/commit/fda792efb7669c1bbf1109fc4866a71f4b4dd2fd))
* **reports:** embed participant annual documents ([#831](https://github.com/splattner/openzev/issues/831)) ([5ba50a9](https://github.com/splattner/openzev/commit/5ba50a9f60100724fdd547187da8e8bca2af21fc))
* **site:** publish the user guide at www.openzev.ch/docs ([#833](https://github.com/splattner/openzev/issues/833)) ([d73433f](https://github.com/splattner/openzev/commit/d73433fb3ef64d54650e2e79e32894fc6e646185))
* **tariffs:** time-of-use bands for percentage-of-energy tariffs ([#838](https://github.com/splattner/openzev/issues/838)) ([109c0ac](https://github.com/splattner/openzev/commit/109c0ac5633ff4e28844e3fe49894ce069a10041))


### Bug Fixes

* **frontend:** keyboard-operable shell dropdowns, shared tooltip style ([#823](https://github.com/splattner/openzev/issues/823)) ([acda8e5](https://github.com/splattner/openzev/commit/acda8e5084b5366a690b6a46707cd52f0586d178))
* **metering:** drop the redundant scope card from the chart page ([#828](https://github.com/splattner/openzev/issues/828)) ([bc735ad](https://github.com/splattner/openzev/commit/bc735adff25e0f70d9604a096bde859c49c9100d))
* **metering:** scope import deletion audit events to their ZEV ([#827](https://github.com/splattner/openzev/issues/827)) ([3cfa1c4](https://github.com/splattner/openzev/commit/3cfa1c45364ea9a46737432f3431c043e05152d8))
* **screenshots:** fit admin invoices capture to table height ([#824](https://github.com/splattner/openzev/issues/824)) ([c0ee4a7](https://github.com/splattner/openzev/commit/c0ee4a77fa13a802dff57aa471fb7f3b3d770b46))
* **tariffs:** match tariff bands whose window crosses midnight ([#839](https://github.com/splattner/openzev/issues/839)) ([616f56b](https://github.com/splattner/openzev/commit/616f56bd5197484681a34d6b4d74cd646e5d6928)), closes [#837](https://github.com/splattner/openzev/issues/837)

## [1.18.3](https://github.com/splattner/openzev/compare/v1.18.2...v1.18.3) (2026-09-24)


### Bug Fixes

* **admin:** clarify the ZEV IBAN warning ([#817](https://github.com/splattner/openzev/issues/817)) ([cb86408](https://github.com/splattner/openzev/commit/cb864083e515b06f8e408520e44ea6510bb74eae))

## [1.18.2](https://github.com/splattner/openzev/compare/v1.18.1...v1.18.2) (2026-09-23)


### Bug Fixes

* **accounts:** treat a dead access cookie as anonymous ([#815](https://github.com/splattner/openzev/issues/815)) ([ff5e2f6](https://github.com/splattner/openzev/commit/ff5e2f63cbb7c0135b317ae94d17d2228ef2b7d3))

## [1.18.1](https://github.com/splattner/openzev/compare/v1.18.0...v1.18.1) (2026-09-23)


### Bug Fixes

* **metering:** bucket the dashboard summary in UTC ([#813](https://github.com/splattner/openzev/issues/813)) ([5c2cacc](https://github.com/splattner/openzev/commit/5c2cacce4776fa73a243dd14adfd551eb4cfd0dd))

## [1.18.0](https://github.com/splattner/openzev/compare/v1.17.0...v1.18.0) (2026-09-23)


### Features

* **dashboard:** show each participant's ZEV-consumption share ([#808](https://github.com/splattner/openzev/issues/808)) ([e0e9f3d](https://github.com/splattner/openzev/commit/e0e9f3d4c326db665a96eaa0b3cf1049e87ac82f))
* **metering:** detect CSV import settings from the file ([#810](https://github.com/splattner/openzev/issues/810)) ([0b22bba](https://github.com/splattner/openzev/commit/0b22bbab3a9b9eefd57082676a2a3d5b1a06f636))
* **metering:** import several files at once in the import wizard ([#809](https://github.com/splattner/openzev/issues/809)) ([8893459](https://github.com/splattner/openzev/commit/8893459945abe9446d14f44df842a2ec59a0d06d))
* **metering:** map OBIS codes to reading direction on CSV import ([#805](https://github.com/splattner/openzev/issues/805)) ([e56c073](https://github.com/splattner/openzev/commit/e56c07389d8f2287ffc107ad04996733a862dac6))


### Bug Fixes

* **frontend:** responsive dashboard tables and container-aware feasibility layout ([#807](https://github.com/splattner/openzev/issues/807)) ([ced6d9c](https://github.com/splattner/openzev/commit/ced6d9c33208cdf3f7299093d935396cd062bd47))

## [1.17.0](https://github.com/splattner/openzev/compare/v1.16.0...v1.17.0) (2026-09-23)


### Features

* **backups:** back up to local and S3 storage, encrypted and verifiable (phase 1) ([#769](https://github.com/splattner/openzev/issues/769)) ([9e88071](https://github.com/splattner/openzev/commit/9e8807110100c4852a479d6465ca427fc243a7b2))
* **backups:** restore a whole instance from a backup (phase 2) ([#771](https://github.com/splattner/openzev/issues/771)) ([af0bb22](https://github.com/splattner/openzev/commit/af0bb2271ceeb88463d7ed1954f1340365c88a74))
* **backups:** restore one community from a backup (phase 3) ([#774](https://github.com/splattner/openzev/issues/774)) ([bf1a755](https://github.com/splattner/openzev/commit/bf1a755ec22a52fe2384a9ef37809efdac87ca81))
* **backups:** schedule, retention, verification and staleness (phase 4) ([#776](https://github.com/splattner/openzev/issues/776)) ([a590877](https://github.com/splattner/openzev/commit/a590877ed48721a6a2059216c80488155b019f0c))
* **invoices:** block generating new invoices for a disabled ZEV ([#786](https://github.com/splattner/openzev/issues/786)) ([8c1ee26](https://github.com/splattner/openzev/commit/8c1ee266180823752fe7ca238979122145ad5b31))
* **metering:** add preview-first imports and protect overwrite batches ([#773](https://github.com/splattner/openzev/issues/773)) ([ae10ca0](https://github.com/splattner/openzev/commit/ae10ca0d8dc6ee7febad1263b998ccad2e321ea4))
* **zev:** admin purge — permanently delete a disabled ZEV (lifecycle phase 4) ([#789](https://github.com/splattner/openzev/issues/789)) ([9de77ca](https://github.com/splattner/openzev/commit/9de77cac2908e64304e3af5929f8ec4f6041ab30))
* **zev:** close the existing-row write gap for a disabled ZEV ([#787](https://github.com/splattner/openzev/issues/787)) ([7df9056](https://github.com/splattner/openzev/commit/7df9056f1597a551887a19ecb933c2e2d0d4dafd))
* **zev:** cut off access to a disabled ZEV's data (lifecycle phase 2) ([#785](https://github.com/splattner/openzev/issues/785)) ([aa135a8](https://github.com/splattner/openzev/commit/aa135a843348bd284276345fa2c3869058037af1))
* **zev:** disable and enable a ZEV (lifecycle phase 1) ([#784](https://github.com/splattner/openzev/issues/784)) ([27ec33e](https://github.com/splattner/openzev/commit/27ec33ee7716134698c2cd4e3265519a9a2e37de))
* **zev:** frontend for disable/enable (ZEV lifecycle) ([#788](https://github.com/splattner/openzev/issues/788)) ([30ee3f2](https://github.com/splattner/openzev/commit/30ee3f2daba5972f1f2469ac2ec2c79299236a19))
* **zev:** gate participant geocoding behind a feature flag, off by default ([#797](https://github.com/splattner/openzev/issues/797)) ([ae8700f](https://github.com/splattner/openzev/commit/ae8700f5f7063d0cf98a906e15438a9b797146e3))
* **zev:** transfer archive format v3 — carry invoice PDFs ([#790](https://github.com/splattner/openzev/issues/790)) ([3fa2df4](https://github.com/splattner/openzev/commit/3fa2df47e6e1216a7602a008255caad8a89de304))


### Bug Fixes

* **security:** enforce trusted proxy hops for client IPs ([#777](https://github.com/splattner/openzev/issues/777)) ([bc53295](https://github.com/splattner/openzev/commit/bc53295d25fd5c109d0643548ee13ffab5f2c943))
* **security:** expire onboarding links and revoke sessions on logout ([#780](https://github.com/splattner/openzev/issues/780)) ([d3ee04c](https://github.com/splattner/openzev/commit/d3ee04ce88e41fab724f0a8ec48b424717eb2669))
* **security:** harden production compose defaults ([#779](https://github.com/splattner/openzev/issues/779)) ([7160eb2](https://github.com/splattner/openzev/commit/7160eb2fe85a30cb7aa8ed347d942d6a59b1b74e))
* **security:** validate audit request context, harden audit write, bind mixin events transactionally ([#778](https://github.com/splattner/openzev/issues/778)) ([3296ee8](https://github.com/splattner/openzev/commit/3296ee8a95cbbfc6098b31b1858e48c98bf1fc55))
* **zev:** remove the broken plain hard-delete, keep disable→purge only ([#792](https://github.com/splattner/openzev/issues/792)) ([f878c7b](https://github.com/splattner/openzev/commit/f878c7b3407c8b15dbf944c28b517646b5426594))
* **zev:** restrict ZEV deletion to admins ([#783](https://github.com/splattner/openzev/issues/783)) ([d28eff6](https://github.com/splattner/openzev/commit/d28eff6e5a5bff8a8548de4ded0bc3e6a4ef400b))

## [1.16.0](https://github.com/splattner/openzev/compare/v1.15.0...v1.16.0) (2026-09-20)


### Features

* **account:** organise the account page into Profile, Security and API keys tabs ([#754](https://github.com/splattner/openzev/issues/754)) ([ee40e47](https://github.com/splattner/openzev/commit/ee40e47a70fdaa50c5cc631480eb967923a26790))
* **accounts:** email security notifications for account-security changes ([#757](https://github.com/splattner/openzev/issues/757)) ([489ebc7](https://github.com/splattner/openzev/commit/489ebc7c0ae2f80f4a27032eef1ba2c4b5d108c0))
* **accounts:** enforce the MFA policy at the API, not just the UI gate ([#759](https://github.com/splattner/openzev/issues/759)) ([762ccb0](https://github.com/splattner/openzev/commit/762ccb046a3edaecdc034118ba3b5dde001bf80c))
* **accounts:** fix last_login tracking and add a per-account activity view ([#760](https://github.com/splattner/openzev/issues/760)) ([900deeb](https://github.com/splattner/openzev/commit/900deebec00fbf2192e0d5dae9434cda6f7bead1))
* **accounts:** list accounts per person with their communities, move linking to Participants ([#755](https://github.com/splattner/openzev/issues/755)) ([e881d8b](https://github.com/splattner/openzev/commit/e881d8bdee6fab958a4e31f7476349d2aa227c59))
* **accounts:** MFA crypto and audit substrate (2FA part 1 of 3) ([#749](https://github.com/splattner/openzev/issues/749)) ([2c470b3](https://github.com/splattner/openzev/commit/2c470b3f1d69041d708b086f3c5f7ab83f445229))
* **accounts:** passkeys, MFA policy, enrolment gate and admin reset (2FA part 3 of 3) ([#752](https://github.com/splattner/openzev/issues/752)) ([7b9632f](https://github.com/splattner/openzev/commit/7b9632f90a3838f00a642a1dab6df94220bfed7f))
* **accounts:** show MFA-policy compliance and add create/deactivate to the admin console ([#758](https://github.com/splattner/openzev/issues/758)) ([848cb44](https://github.com/splattner/openzev/commit/848cb4448f06b9aebc6919dddfd5e1ef7893233a))
* **accounts:** TOTP enrolment and two-step login (2FA part 2 of 3) ([#751](https://github.com/splattner/openzev/issues/751)) ([6bc8cb3](https://github.com/splattner/openzev/commit/6bc8cb3b1d98ec51b5d1afa077b0b834f42a6b57))
* **site:** add a landing page served from gh-pages ([#743](https://github.com/splattner/openzev/issues/743)) ([b1a7bcf](https://github.com/splattner/openzev/commit/b1a7bcf0f5d48250fd23e9e9c518215323b8d4d0))


### Bug Fixes

* **accounts:** challenge password logins for accounts that have a passkey ([#753](https://github.com/splattner/openzev/issues/753)) ([92cb8f8](https://github.com/splattner/openzev/commit/92cb8f8785fe59fc106f4b8a467f1b23adc7d3da))
* **accounts:** lock down self-service profile edits and make sessions revocable ([#756](https://github.com/splattner/openzev/issues/756)) ([cd0383a](https://github.com/splattner/openzev/commit/cd0383a3129b2d33ecdcedc928d90b7240aede66))

## [1.15.0](https://github.com/splattner/openzev/compare/v1.14.0...v1.15.0) (2026-09-18)


### Features

* **accounts:** audit password login attempts ([#741](https://github.com/splattner/openzev/issues/741)) ([e7aa0e4](https://github.com/splattner/openzev/commit/e7aa0e4d4c664fcb651b8b65bd51b65f80c18e78))
* **accounts:** seed Swiss VAT history via data migration ([#736](https://github.com/splattner/openzev/issues/736)) ([948095e](https://github.com/splattner/openzev/commit/948095eddd7f72a4bc8f96806848d5fecc5c8827))
* **frontend:** adopt Swiss number formatting at display boundaries ([#737](https://github.com/splattner/openzev/issues/737)) ([24b77c1](https://github.com/splattner/openzev/commit/24b77c11a5fde9be59c025ec0a0271fd20858cc6))
* **tariffs:** replace in-card expand with a detail drawer ([#729](https://github.com/splattner/openzev/issues/729)) ([d79a149](https://github.com/splattner/openzev/commit/d79a149a4b2a05dcfff55632373b4252795fc835))


### Bug Fixes

* **invoices:** close the workflow status-transition race ([#572](https://github.com/splattner/openzev/issues/572)) ([#738](https://github.com/splattner/openzev/issues/738)) ([d356d57](https://github.com/splattner/openzev/commit/d356d571982399b4628bdb9a502279b2ca8f1e27))
* **invoices:** don't retry a successfully sent invoice email ([#576](https://github.com/splattner/openzev/issues/576)) ([#739](https://github.com/splattner/openzev/issues/739)) ([5cb32a0](https://github.com/splattner/openzev/commit/5cb32a018bf96e7adcf0ab47b995062410bf146d))
* **tariffs:** disable dynamic-source picker on a version with bands ([#732](https://github.com/splattner/openzev/issues/732)) ([e344246](https://github.com/splattner/openzev/commit/e34424668138c4afe0ea94624567b92359bcc25f))

## [1.14.0](https://github.com/splattner/openzev/compare/v1.13.0...v1.14.0) (2026-09-15)


### Features

* **dynamic tariffs:** floor a feed-in tariff at the BFE reference market price ([#721](https://github.com/splattner/openzev/issues/721)) ([09c6547](https://github.com/splattner/openzev/commit/09c6547fc4cbebcbe53200d46001feb1683abf6c))

## [1.13.0](https://github.com/splattner/openzev/compare/v1.12.0...v1.13.0) (2026-09-14)


### Features

* **accounts:** remember the preferred community per user ([#689](https://github.com/splattner/openzev/issues/689)) ([d881ffb](https://github.com/splattner/openzev/commit/d881ffb68c1fa9ad4e72e73c41a497197744db2a))
* **dynamic tariffs:** add source management and price history ([#705](https://github.com/splattner/openzev/issues/705)) ([d54c8ac](https://github.com/splattner/openzev/commit/d54c8ac10e08d04273a1d2bc868a262a72b47487))
* **dynamic tariffs:** freeze invoice price provenance ([#709](https://github.com/splattner/openzev/issues/709)) ([82240cf](https://github.com/splattner/openzev/commit/82240cf789372de93ec3764d25133c2db0fe0113))
* **feasibility:** add a feature toggle for the calculator, off by default ([#697](https://github.com/splattner/openzev/issues/697)) ([c14f439](https://github.com/splattner/openzev/commit/c14f439b20c85297a16bb2706c7808c0e296b14c))
* **invoices:** price dynamic tariffs, refuse gaps, flag coverage in readiness ([#700](https://github.com/splattner/openzev/issues/700)) ([0d9d760](https://github.com/splattner/openzev/commit/0d9d760d44d3363bf313f99de8de6c45e43c868b))
* **participants:** operator-sent onboarding link, no password minted anywhere ([#713](https://github.com/splattner/openzev/issues/713)) ([0d3bb34](https://github.com/splattner/openzev/commit/0d3bb34ba6b7a7f2476d3f6377cf58977ec0559d))
* **tariffs:** fetch and store dynamic tariff price series ([#699](https://github.com/splattner/openzev/issues/699)) ([90f6ef6](https://github.com/splattner/openzev/commit/90f6ef6c42324cfbd3fda43a95219b8eb668bf12))
* **tariffs:** import dynamic tariffs and add a source picker ([#701](https://github.com/splattner/openzev/issues/701)) ([09c25d4](https://github.com/splattner/openzev/commit/09c25d46daece06ac4df71ca59d13032918a281b))
* **zev:** add IBAN payment-recipient details ([#715](https://github.com/splattner/openzev/issues/715)) ([a844107](https://github.com/splattner/openzev/commit/a8441077b8621571f1d54a0edd533d352d771713))
* **zev:** suggest grid operator and tariff URL from postal code ([#691](https://github.com/splattner/openzev/issues/691)) ([#695](https://github.com/splattner/openzev/issues/695)) ([1785334](https://github.com/splattner/openzev/commit/17853348b056c23d74f73b48501e91d408438ff3))


### Bug Fixes

* **auth:** clear the query cache at every session boundary ([#698](https://github.com/splattner/openzev/issues/698)) ([d3360fb](https://github.com/splattner/openzev/commit/d3360fbc7d368c2064d93906ff7d8454252d1aed))
* **tariffs:** resolve dynamic price history windows in local time ([#710](https://github.com/splattner/openzev/issues/710)) ([d361292](https://github.com/splattner/openzev/commit/d36129219926ab259ec778d5adfd246cf4bf6560))
* **tariffs:** schedule dynamic price refreshes ([#704](https://github.com/splattner/openzev/issues/704)) ([c6b3cf7](https://github.com/splattner/openzev/commit/c6b3cf7cb4fc8d8084cc287c17bff3e5c65229ea))

## [1.12.0](https://github.com/splattner/openzev/compare/v1.11.0...v1.12.0) (2026-09-10)


### Features

* **invoices:** phase-2 readiness/attention API, cockpit, /me/invoices ([#679](https://github.com/splattner/openzev/issues/679)) ([14a9977](https://github.com/splattner/openzev/commit/14a9977bfaf7b1733d119783ef4e5f05ffaf8280))
* **metering-data:** add a whole-ZEV total option to the metering-point selector ([#669](https://github.com/splattner/openzev/issues/669)) ([6e3cb4c](https://github.com/splattner/openzev/commit/6e3cb4c7576fd0bbf68f993a4e7e7782c5f99201)), closes [#650](https://github.com/splattner/openzev/issues/650)
* **metering-data:** add average and peak consumption stat badges ([#665](https://github.com/splattner/openzev/issues/665)) ([1056bf8](https://github.com/splattner/openzev/commit/1056bf8ae8262b14548e06fc3d6dcb4d3e4ccd1e)), closes [#651](https://github.com/splattner/openzev/issues/651)
* **metering-data:** clickable severity filters, sortable table, expandable gaps, row-to-chart links ([#667](https://github.com/splattner/openzev/issues/667)) ([b907c7f](https://github.com/splattner/openzev/commit/b907c7f80e43382f1586f6f88f779d4f4334c7ff)), closes [#648](https://github.com/splattner/openzev/issues/648)
* **metering-data:** flag zero-consumption days, negative readings, and duplicate timestamps ([#668](https://github.com/splattner/openzev/issues/668)) ([2d75c3d](https://github.com/splattner/openzev/commit/2d75c3d6e9efe4fa190a6bd252cdf86bb4165de3)), closes [#652](https://github.com/splattner/openzev/issues/652)
* **metering-data:** paginate the raw-data table and add data-bars to spot outlier days ([#670](https://github.com/splattner/openzev/issues/670)) ([006a8f1](https://github.com/splattner/openzev/commit/006a8f11c36571a76d654041ff591294adc72a77)), closes [#641](https://github.com/splattner/openzev/issues/641)
* **metering-data:** persist the selected period in the URL ([#661](https://github.com/splattner/openzev/issues/661)) ([1d3e84f](https://github.com/splattner/openzev/commit/1d3e84f7099a23c942ec3535a055f5d80ffe443f)), closes [#647](https://github.com/splattner/openzev/issues/647)
* **metering-data:** show meter type, active state, and ZEV in the meter dropdown ([#664](https://github.com/splattner/openzev/issues/664)) ([b2f218d](https://github.com/splattner/openzev/commit/b2f218d532b4f8eb0b79c9b26217e8584a717a75)), closes [#643](https://github.com/splattner/openzev/issues/643)
* **metering-data:** turn the "no readings" empty state into a jump to the meter's actual data range ([#663](https://github.com/splattner/openzev/issues/663)) ([f6bc3bd](https://github.com/splattner/openzev/commit/f6bc3bdf434aa18364f80a45bd6735d663538bf1)), closes [#642](https://github.com/splattner/openzev/issues/642)
* **metering-points:** persist filters in the URL, align loading/error with the rest of the app ([#625](https://github.com/splattner/openzev/issues/625)) ([#631](https://github.com/splattner/openzev/issues/631)) ([71cde1a](https://github.com/splattner/openzev/commit/71cde1a900cbc4be5309a667906eaf279e19837e))
* **metering-points:** redesign the list — identity-first cards, clickable filters, denser layout ([#624](https://github.com/splattner/openzev/issues/624)) ([#630](https://github.com/splattner/openzev/issues/630)) ([8242625](https://github.com/splattner/openzev/commit/82426250926539b702158efe9a292a3475b76787))
* **metering-points:** surface data health, last reading, and holder-less meters ([#623](https://github.com/splattner/openzev/issues/623)) ([#629](https://github.com/splattner/openzev/issues/629)) ([15bf7d9](https://github.com/splattner/openzev/commit/15bf7d98298bebda593bff1925efd027e5008b16))
* **metering:** scope the metering-point fetch to the selected ZEV server-side ([#659](https://github.com/splattner/openzev/issues/659)) ([b26d6d4](https://github.com/splattner/openzev/commit/b26d6d4c2c21c8f7ac439f5dbd751c20a246c3f6)), closes [#640](https://github.com/splattner/openzev/issues/640)
* **nav:** consolidate billing, settings, and admin workflows ([#680](https://github.com/splattner/openzev/issues/680)) ([b234ec0](https://github.com/splattner/openzev/commit/b234ec016ea8ff62f34fd036d9b2aef6fec4ab43))
* **nav:** reorganize navigation around everyday tasks ([#678](https://github.com/splattner/openzev/issues/678)) ([612d67b](https://github.com/splattner/openzev/commit/612d67b83dc25bfa280372e4be76c5cfe1caa59a))


### Bug Fixes

* **invoices:** display the correct VAT percentage in invoice PDFs ([#615](https://github.com/splattner/openzev/issues/615)) ([991fb3c](https://github.com/splattner/openzev/commit/991fb3c730b793b59d9d2f28a81f0e516cfcc685))
* **metering-data:** cap hourly resolution to short periods and stop the quality query firing on the chart tab ([#656](https://github.com/splattner/openzev/issues/656)) ([e8e128a](https://github.com/splattner/openzev/commit/e8e128a17340e962bc09c63d604bb0070a3ed12b))
* **metering-data:** correct UTC bucket-label drift and producer/consumer color swap ([#655](https://github.com/splattner/openzev/issues/655)) ([aa38cea](https://github.com/splattner/openzev/commit/aa38cead2c3c95d4cfad54a873fa46626259f353))
* **metering-data:** label a production meter's OUT readings as production, not feed-in ([#658](https://github.com/splattner/openzev/issues/658)) ([5b82be6](https://github.com/splattner/openzev/commit/5b82be68b770603a287415f5bc1835622ad0f626)), closes [#644](https://github.com/splattner/openzev/issues/644)
* **metering-data:** label the bucket-count stat by what it counts ([#660](https://github.com/splattner/openzev/issues/660)) ([d9e92ff](https://github.com/splattner/openzev/commit/d9e92ff95bdc7eba99f7b4c4a2a95192e8f91490)), closes [#645](https://github.com/splattner/openzev/issues/645)
* **metering-data:** stop the whole-ZEV-total sentinel and mp-list race from breaking the chart/quality tabs ([#681](https://github.com/splattner/openzev/issues/681)) ([9dec9c4](https://github.com/splattner/openzev/commit/9dec9c491aa7e6192e0630a3066158a3c75ecbb2))
* **metering-points:** assign-button dead end, stale caches, wrong counts, silent cascade delete ([#628](https://github.com/splattner/openzev/issues/628)) ([8040713](https://github.com/splattner/openzev/commit/804071371a7ef12f1f3e105fc141c37fea99669f))
* **metering:** apply metering_point filter and stop hiding zero-reading meters on data-quality endpoint ([#654](https://github.com/splattner/openzev/issues/654)) ([f155df3](https://github.com/splattner/openzev/commit/f155df375526a208bc2128bf9aca7668cc0b8dc4))
* **metering:** Data Quality shows the period's holder, not today's ([#657](https://github.com/splattner/openzev/issues/657)) ([c2390a8](https://github.com/splattner/openzev/commit/c2390a82eb04c62a2e5ee966f3b503efd44afe72)), closes [#639](https://github.com/splattner/openzev/issues/639)
* **metering:** validate metering_point/date params on the metering-data endpoints, return 400 not 500 ([#677](https://github.com/splattner/openzev/issues/677)) ([a12cb57](https://github.com/splattner/openzev/commit/a12cb576299294f0838f3b6ced2dc19209c53f51))

## [1.11.0](https://github.com/splattner/openzev/compare/v1.10.3...v1.11.0) (2026-09-07)


### Features

* **admin:** edit the sign-in link email in the admin console ([#604](https://github.com/splattner/openzev/issues/604)) ([2e0c5ef](https://github.com/splattner/openzev/commit/2e0c5ef42b22a66b4096fcfd195f451e3202cde5))
* **demo:** seed a full second community and populate the demo pages ([#600](https://github.com/splattner/openzev/issues/600)) ([878e8ba](https://github.com/splattner/openzev/commit/878e8ba053a0671cffc18820cb90a790d28b3052))
* **invoices:** export annual statement ZIPs as async jobs ([#578](https://github.com/splattner/openzev/issues/578)) ([9c88fa0](https://github.com/splattner/openzev/commit/9c88fa08250bf59b6f2ac82ff1a30a92c4227230))
* **invoices:** let owners revoke an invoice's printed access link ([#602](https://github.com/splattner/openzev/issues/602)) ([0e60ea3](https://github.com/splattner/openzev/commit/0e60ea3e167a0719d0a5a6d00a200f81d3593332))
* **invoices:** opt-in setting and the passwordless sign-in link ([#595](https://github.com/splattner/openzev/issues/595)) ([82d83bb](https://github.com/splattner/openzev/commit/82d83bb5894c990cf4297920f6668dfa67068823))
* **invoices:** print the access QR on the insights page ([#593](https://github.com/splattner/openzev/issues/593)) ([bd353a0](https://github.com/splattner/openzev/commit/bd353a06123ca51272f21de73cb9177ec6318d9c))
* **invoices:** record whether an invoice's PDF is pending, ready or failed ([#611](https://github.com/splattner/openzev/issues/611)) ([87df19a](https://github.com/splattner/openzev/commit/87df19a5d911e915674e290173e8cbff6f4c6d91))
* **invoices:** send the sign-in link email in the ZEV's invoice language ([#607](https://github.com/splattner/openzev/issues/607)) ([8144ac6](https://github.com/splattner/openzev/commit/8144ac6ddb0414f277d5a82d870210be8df08ebf))
* **invoices:** serve one invoice from the link printed on it ([#591](https://github.com/splattner/openzev/issues/591)) ([1d705ef](https://github.com/splattner/openzev/commit/1d705efdc15d8eb40ac564b6f59d920515a87fdb))
* **invoices:** show the invoice's charts on the public page ([#596](https://github.com/splattner/openzev/issues/596)) ([60d628d](https://github.com/splattner/openzev/commit/60d628d6f056647ac062369617a29d504736eaa3))
* **invoices:** the page the invoice QR opens ([#594](https://github.com/splattner/openzev/issues/594)) ([59b9111](https://github.com/splattner/openzev/commit/59b911191fd43cdbfddcdaa1c290326cf27d486e))
* **ui:** show invoice PDFs being generated instead of appearing silently ([#610](https://github.com/splattner/openzev/issues/610)) ([e3e183c](https://github.com/splattner/openzev/commit/e3e183c078eb654b3fe5c37e815e29fdf65d415a))


### Bug Fixes

* **invoices:** send the default magic-link mail when a custom one cannot render ([#603](https://github.com/splattner/openzev/issues/603)) ([2fd25bb](https://github.com/splattner/openzev/commit/2fd25bb3f602ef59d9cf2bf364fa7016efdfe967))
* **ui:** render the public invoice page in the invoice's language ([#605](https://github.com/splattner/openzev/issues/605)) ([563d1a6](https://github.com/splattner/openzev/commit/563d1a6eceba7e9d6024004e64316c5ebc731461))

## [1.10.3](https://github.com/splattner/openzev/compare/v1.10.2...v1.10.3) (2026-09-06)


### Bug Fixes

* **ui:** put the VAT note beside the VAT mode ([#587](https://github.com/splattner/openzev/issues/587)) ([50fea95](https://github.com/splattner/openzev/commit/50fea95f7b37fac2ec32ed6d5c591f3d8eef9601))

## [1.10.2](https://github.com/splattner/openzev/compare/v1.10.1...v1.10.2) (2026-09-06)


### Bug Fixes

* **ui:** fit the tariff overview on one page ([#585](https://github.com/splattner/openzev/issues/585)) ([b2dc163](https://github.com/splattner/openzev/commit/b2dc163a504ac8f17fd2c69977bc11fefdb0f309))

## [1.10.1](https://github.com/splattner/openzev/compare/v1.10.0...v1.10.1) (2026-09-06)


### Bug Fixes

* **tariffs:** base percentage tariffs on the whole grid price ([#583](https://github.com/splattner/openzev/issues/583)) ([5d2f727](https://github.com/splattner/openzev/commit/5d2f727870121d80b5379485523c0c3daac923ee))

## [1.10.0](https://github.com/splattner/openzev/compare/v1.9.3...v1.10.0) (2026-09-06)


### Features

* **tariffs:** print a tariff overview PDF ([#568](https://github.com/splattner/openzev/issues/568)) ([6d93137](https://github.com/splattner/openzev/commit/6d9313781675c833be338cd61a4cb104ef09353c))


### Bug Fixes

* **metering-points:** capture form values before async state updaters ([#563](https://github.com/splattner/openzev/issues/563)) ([fa1c5d1](https://github.com/splattner/openzev/commit/fa1c5d115e11efcc2ea3b9562ec53a62a00d3b57))
* **metering:** aggregate chart buckets in UTC ([#581](https://github.com/splattner/openzev/issues/581)) ([0a703ac](https://github.com/splattner/openzev/commit/0a703ac21cdf447b3d266ee1305469cc1f71fd14))
* **metering:** scope participant readings by assignment date ([#579](https://github.com/splattner/openzev/issues/579)) ([2ac749f](https://github.com/splattner/openzev/commit/2ac749f1bdd72bc9468839dbfb5d939415c3542c))
* **zev:** preserve privileged roles during participant sync ([#577](https://github.com/splattner/openzev/issues/577)) ([5dfe234](https://github.com/splattner/openzev/commit/5dfe234dc9360a1f2288cff0a9e7b606925d8de7))
* **zev:** validate meter-reading deletion requests ([#580](https://github.com/splattner/openzev/issues/580)) ([7e2814f](https://github.com/splattner/openzev/commit/7e2814f3b57805fd313a987c23761e801b377e76))


### Performance Improvements

* **invoices:** reuse allocation work across batch documents ([#555](https://github.com/splattner/openzev/issues/555)) ([e6b66c0](https://github.com/splattner/openzev/commit/e6b66c0f264edb13c850c271d7741cabe998bc5a))

## [1.9.3](https://github.com/splattner/openzev/compare/v1.9.2...v1.9.3) (2026-09-04)


### Bug Fixes

* **tariffs:** stop offering a billing mode that a re-import cannot accept ([#561](https://github.com/splattner/openzev/issues/561)) ([4f528fd](https://github.com/splattner/openzev/commit/4f528fd0528b7a83e031b0a56d03c4b4bc8d66b7))

## [1.9.2](https://github.com/splattner/openzev/compare/v1.9.1...v1.9.2) (2026-09-04)


### Bug Fixes

* **tariffs:** re-importing a fee no longer deadlocks on its billing mode ([#556](https://github.com/splattner/openzev/issues/556)) ([a045e16](https://github.com/splattner/openzev/commit/a045e1660b9231585a48f82e2881b51464c51143))

## [1.9.1](https://github.com/splattner/openzev/compare/v1.9.0...v1.9.1) (2026-09-04)


### Bug Fixes

* **ui:** open dropdowns above the modal that contains them ([#552](https://github.com/splattner/openzev/issues/552)) ([a6a0caa](https://github.com/splattner/openzev/commit/a6a0caae922894212fd65ffcd6ac3bde014e9e5d))

## [1.9.0](https://github.com/splattner/openzev/compare/v1.8.1...v1.9.0) (2026-09-04)


### Features

* **docs:** crop a generated PDF down to a release-note figure ([#550](https://github.com/splattner/openzev/issues/550)) ([00ffb58](https://github.com/splattner/openzev/commit/00ffb585d20dfb919098ad14f535326c04a6988f))
* **docs:** screenshots in release notes ([#549](https://github.com/splattner/openzev/issues/549)) ([cced026](https://github.com/splattner/openzev/commit/cced026c046435e036f1749ef39f4c1de02ecbc5))
* **invoices:** itemise a multi-band tariff's bands on the invoice ([#547](https://github.com/splattner/openzev/issues/547)) ([6dc9edf](https://github.com/splattner/openzev/commit/6dc9edfd63ba16d2cecec695caa13e20db1fbebe)), closes [#546](https://github.com/splattner/openzev/issues/546)
* **invoices:** VAT mode with an "inclusive" treatment for non-registered ZEVs ([#543](https://github.com/splattner/openzev/issues/543)) ([6f55aa3](https://github.com/splattner/openzev/commit/6f55aa3296663777e74edb2c2cd8a927afeb2984))

## [1.8.1](https://github.com/splattner/openzev/compare/v1.8.0...v1.8.1) (2026-09-04)


### Bug Fixes

* **chart:** expose CSRF_TRUSTED_ORIGINS for domain deployments ([#540](https://github.com/splattner/openzev/issues/540)) ([d54226d](https://github.com/splattner/openzev/commit/d54226dbc44e0254bb9ca18c3f1bc506eafcb365))

## [1.8.0](https://github.com/splattner/openzev/compare/v1.7.0...v1.8.0) (2026-09-04)


### Features

* **accounts:** rate-limit public auth endpoints ([#433](https://github.com/splattner/openzev/issues/433)) ([b9b8a13](https://github.com/splattner/openzev/commit/b9b8a130ce036a980672dfb9a8f1723a92520380))
* **allocation,invoices,metering:** read-model + consumer migration for shared metering points ([#461](https://github.com/splattner/openzev/issues/461)) ([9fc340e](https://github.com/splattner/openzev/commit/9fc340eaf05bcaed4ca56940e1decd9a32fe7385))
* **frontend,docs:** shared metering points UI and baseline spec updates ([#464](https://github.com/splattner/openzev/issues/464)) ([2394524](https://github.com/splattner/openzev/commit/2394524da1f480917430f60d962ec102381b4eed)), closes [#387](https://github.com/splattner/openzev/issues/387)
* **i18n:** migrate hardcoded strings and add locale parity enforcement ([#452](https://github.com/splattner/openzev/issues/452)) ([86fae7c](https://github.com/splattner/openzev/commit/86fae7ce161feb43b5b5573f1914257d570ab4ec))
* **invoices,frontend:** split_key for SHARED_* fees ([#462](https://github.com/splattner/openzev/issues/462)) ([3dac9f0](https://github.com/splattner/openzev/commit/3dac9f00f9adeb2a29e2474ed1725db74253571b)), closes [#387](https://github.com/splattner/openzev/issues/387)
* **invoices:** allocation-weight primitive for shared metering points ([#460](https://github.com/splattner/openzev/issues/460)) ([63c804a](https://github.com/splattner/openzev/commit/63c804abb61c3890db89ed86bbef223c3786c5ea))
* **invoices:** community billing for shared metering points ([#463](https://github.com/splattner/openzev/issues/463)) ([d1e3d7d](https://github.com/splattner/openzev/commit/d1e3d7def488c654e88b178aa743e08dd5a3abf2)), closes [#387](https://github.com/splattner/openzev/issues/387)
* **invoices:** issue versioned contract snapshots on download ([#443](https://github.com/splattner/openzev/issues/443)) ([348df53](https://github.com/splattner/openzev/commit/348df53f2a5b7ea75ce5b68111feedb9a472af2a))
* **invoices:** redesign the participation contract PDF and harden template overrides ([#442](https://github.com/splattner/openzev/issues/442)) ([bce8bb1](https://github.com/splattner/openzev/commit/bce8bb13e933c8ae190e612a573f5d7feaec29db))
* **reports:** move document downloads to /reports and slim dashboard ([#503](https://github.com/splattner/openzev/issues/503)) ([402958c](https://github.com/splattner/openzev/commit/402958cc12d8f2064daab4485d7b0f1e89969d40))
* **tariffs:** import tariffs from a grid operator's Art. 7b publication ([#533](https://github.com/splattner/openzev/issues/533)) ([f440c8c](https://github.com/splattner/openzev/commit/f440c8c1da5840223df3d44a429a51fca34c2a05)), closes [#507](https://github.com/splattner/openzev/issues/507)
* **tariffs:** price bands can apply in only some months ([#531](https://github.com/splattner/openzev/issues/531)) ([b731a88](https://github.com/splattner/openzev/commit/b731a88bf767ad81911353457a70d9560ad3cf84))
* **tariffs:** tariffs can carry more than a high and a low price band ([#534](https://github.com/splattner/openzev/issues/534)) ([f364ae3](https://github.com/splattner/openzev/commit/f364ae358fb46fb05f434d0191af516da5b5f5ab)), closes [#528](https://github.com/splattner/openzev/issues/528)
* **tokens:** enforce brand-ramp luminance monotonicity ([#522](https://github.com/splattner/openzev/issues/522)) ([c542b2d](https://github.com/splattner/openzev/commit/c542b2d5cd58200060028164ef9efb2b6b8012f3))
* **ui:** print-parity redesign — single-source tokens, MUI retirement, real PDF previews ([#470](https://github.com/splattner/openzev/issues/470)) ([a26a27a](https://github.com/splattner/openzev/commit/a26a27ac82be3d6fe5afa607c1b94b9547b50e6c))
* **ui:** shared PageSkeleton variants and EmptyState factory ([#502](https://github.com/splattner/openzev/issues/502)) ([50016d5](https://github.com/splattner/openzev/commit/50016d58732e5863e7458943abe88dd553426383))
* **zev:** pick the grid operator from the official ElCom list ([#519](https://github.com/splattner/openzev/issues/519)) ([10f8815](https://github.com/splattner/openzev/commit/10f88153a29191c748aac483f8c9fe2f9b380536)), closes [#518](https://github.com/splattner/openzev/issues/518)


### Bug Fixes

* **accounts:** make OAuth client secret write-only ([#432](https://github.com/splattner/openzev/issues/432)) ([40caa3f](https://github.com/splattner/openzev/commit/40caa3f23d2ea5d962f4fd88373d1e108b9778fa))
* **accounts:** restrict /auth/users/ to admins ([#430](https://github.com/splattner/openzev/issues/430)) ([305d262](https://github.com/splattner/openzev/commit/305d262ea33ae7308f96f3ebabde35e112af6da2))
* **compose:** mount postgres_data at one path and pin PGDATA inside it ([#513](https://github.com/splattner/openzev/issues/513)) ([50b0e77](https://github.com/splattner/openzev/commit/50b0e7706c5cb1bc345a897150e9844f20a678b4)), closes [#492](https://github.com/splattner/openzev/issues/492)
* **compose:** proxy API same-origin to restore cookie CSRF ([#453](https://github.com/splattner/openzev/issues/453)) ([61a4aa8](https://github.com/splattner/openzev/commit/61a4aa8db37897d94a503fe27c4ac34b494bde70))
* **contracts:** move contract-PDF issuance from GET to POST ([#508](https://github.com/splattner/openzev/issues/508)) ([dec93e8](https://github.com/splattner/openzev/commit/dec93e8b4b28aad4460f8f9dc533471f987dc7ba)), closes [#448](https://github.com/splattner/openzev/issues/448)
* **css:** stop the global input width:100% from stretching checkboxes ([#510](https://github.com/splattner/openzev/issues/510)) ([0afc527](https://github.com/splattner/openzev/commit/0afc527e2a4a21ce352fc7164f0ff36d76583a39)), closes [#490](https://github.com/splattner/openzev/issues/490)
* **engine:** round total_feed_in_kwh with ROUND_HALF_UP like the sibling kWh totals ([#521](https://github.com/splattner/openzev/issues/521)) ([a75fb2d](https://github.com/splattner/openzev/commit/a75fb2d06c91bd190d9d8c3fc31781935c956755))
* **engine:** shared metering gap logging and CHF 0.00 line gates ([#479](https://github.com/splattner/openzev/issues/479)) ([b890cec](https://github.com/splattner/openzev/commit/b890cec3a29962dfb5505e2552f8a6d9908a11eb))
* **engine:** stop reading MeteringPoint.is_active when pricing a period ([#514](https://github.com/splattner/openzev/issues/514)) ([b1dcdd9](https://github.com/splattner/openzev/commit/b1dcdd9b8529d28d0bc6e29476c5efade3a79ad6)), closes [#408](https://github.com/splattner/openzev/issues/408)
* **frontend:** fetch every page of DRF-paginated list endpoints ([#484](https://github.com/splattner/openzev/issues/484)) ([6a26aa3](https://github.com/splattner/openzev/commit/6a26aa3e74ed1f789e9866d14cb5f938150b8a3b))
* **frontend:** let owners of multiple ZEVs switch between them ([#481](https://github.com/splattner/openzev/issues/481)) ([1c7467d](https://github.com/splattner/openzev/commit/1c7467df2451760b3c9e4da17b4134d942ef5bd3))
* **i18n:** translate confirm-dialog defaults, participant validation, and chart tooltip ([#525](https://github.com/splattner/openzev/issues/525)) ([0e58f51](https://github.com/splattner/openzev/commit/0e58f51cba1b9c692fa9ccbfc02d7da9c9dc94e8))
* **invoices:** clamp weight-split denominators to the tariff's own validity ([#466](https://github.com/splattner/openzev/issues/466)) ([d8e0c25](https://github.com/splattner/openzev/commit/d8e0c250e034334e18ed1d3998adc9a962c34770)), closes [#465](https://github.com/splattner/openzev/issues/465) [#387](https://github.com/splattner/openzev/issues/387)
* **invoices:** server-side status filter for the dashboard open-invoice list ([#485](https://github.com/splattner/openzev/issues/485)) ([bb4b755](https://github.com/splattner/openzev/commit/bb4b75520ba138792e8b4d407171542139af3e4b))
* **media:** close unauthenticated /media/ PDF path, use authenticated API endpoint URL ([#474](https://github.com/splattner/openzev/issues/474)) ([a81fdd3](https://github.com/splattner/openzev/commit/a81fdd39be3de2516935d9a92e7684baa44bdbc8))
* **media:** stop proxying unauthenticated /media/ PDFs in compose nginx ([#516](https://github.com/splattner/openzev/issues/516)) ([39c7ed8](https://github.com/splattner/openzev/commit/39c7ed80a526fe8d909d85e6e24c0d76038daefc))
* **models:** give every paginated list ordering a unique tiebreaker ([#512](https://github.com/splattner/openzev/issues/512)) ([388274c](https://github.com/splattner/openzev/commit/388274c1a1333970470cc531db3166d82fd616c4)), closes [#489](https://github.com/splattner/openzev/issues/489)
* **security:** enforce CSRF for cookie JWT sessions ([#446](https://github.com/splattner/openzev/issues/446)) ([ea8f91f](https://github.com/splattner/openzev/commit/ea8f91f8d2c3f70101742fdebd0af42a6dd94dd1))
* **security:** harden upload parsing against zip bombs and parse loops ([#449](https://github.com/splattner/openzev/issues/449)) ([b7a1b75](https://github.com/splattner/openzev/commit/b7a1b75935d18d820ba4952886989cfd7496c714))
* **security:** restrict render fetches and harden template preview ([#469](https://github.com/splattner/openzev/issues/469)) ([e51057b](https://github.com/splattner/openzev/commit/e51057bcd8ceb507286032bf071ba4420c02a257))
* **tariffs:** preserve split_key on new-version and duplicate ([#473](https://github.com/splattner/openzev/issues/473)) ([f3e33ee](https://github.com/splattner/openzev/commit/f3e33ee60927e6f8af2c224325aa23018259cd85))
* **ui:** migrate account page and admin overview to the page contract ([#486](https://github.com/splattner/openzev/issues/486)) ([6ea75b3](https://github.com/splattner/openzev/commit/6ea75b37f384ef41e6f52be1c6b78ba0cd1147bc))


### Performance Improvements

* **docker:** add a .dockerignore, shrinking the build context 930 MB -&gt; 8 MB ([#475](https://github.com/splattner/openzev/issues/475)) ([2b49dd7](https://github.com/splattner/openzev/commit/2b49dd75b5975bee6bb109976e43fb829fc6e61d))
* **invoices:** drop nested items and email logs from the invoice list ([#509](https://github.com/splattner/openzev/issues/509)) ([6258b5a](https://github.com/splattner/openzev/commit/6258b5a1d8a972613b5d275c980810dc939cff27)), closes [#488](https://github.com/splattner/openzev/issues/488)
* **tests:** parallelize suite with pytest-xdist, tag slow PDF tests ([#523](https://github.com/splattner/openzev/issues/523)) ([71892d8](https://github.com/splattner/openzev/commit/71892d887af74d92a6ad31c1b5fbcc03ccd80094))

## [1.7.0](https://github.com/splattner/openzev/compare/v1.6.0...v1.7.0) (2026-08-10)


### Features

* **accounts:** admin console for API key management ([#409](https://github.com/splattner/openzev/issues/409)) ([d665a68](https://github.com/splattner/openzev/commit/d665a680494e9d5142cd89461633a7e62b3a02e6))
* **accounts:** API keys for direct API access ([#395](https://github.com/splattner/openzev/issues/395)) ([5ce8145](https://github.com/splattner/openzev/commit/5ce814543fed7c105e9d7e0dab42f9ff366a5958))
* **allocation:** shared local-pool allocation service (ADR 0013) ([#383](https://github.com/splattner/openzev/issues/383)) ([9538663](https://github.com/splattner/openzev/commit/95386638245bd50bc2eada4988860f32f2c05975))
* **audit:** add scoped ZEV and actor filters ([#421](https://github.com/splattner/openzev/issues/421)) ([dde9f6f](https://github.com/splattner/openzev/commit/dde9f6fc0b82e6799af3254e264063a2b6d84113))
* **invoices:** redesign invoice PDF and split generation modules ([#379](https://github.com/splattner/openzev/issues/379)) ([1c3353e](https://github.com/splattner/openzev/commit/1c3353e5a91ad024f92f527fc1feea3059a9cd4f))
* **invoices:** remove three steps from the billing run ([#382](https://github.com/splattner/openzev/issues/382)) ([f687104](https://github.com/splattner/openzev/commit/f687104c19d92f80edd6c053a959720de9dc8ed1))
* **metering:** flag holder-less readings in data-quality status ([#396](https://github.com/splattner/openzev/issues/396)) ([7afe033](https://github.com/splattner/openzev/commit/7afe0336ae0aaf4fa84d3079b95152136cbdb15f))
* **zev:** whole-ZEV export and import, replacing the tariff-only transfer ([#410](https://github.com/splattner/openzev/issues/410)) ([b58c657](https://github.com/splattner/openzev/commit/b58c657a55bd59b7f4e069f8a643559ebf779129))


### Bug Fixes

* **allocation:** give allocation failures their own exception taxonomy ([#392](https://github.com/splattner/openzev/issues/392)) ([6a1c984](https://github.com/splattner/openzev/commit/6a1c98475c81f767d5f6cb2eff5fec89391ca392))
* **docker:** wait for migrations before seeding demo data ([#376](https://github.com/splattner/openzev/issues/376)) ([028d1e7](https://github.com/splattner/openzev/commit/028d1e7ee9e8a13b7ea27f4ba86c9329c6db159b))
* **i18n:** use RCP term in French and Italian UI ([#422](https://github.com/splattner/openzev/issues/422)) ([0726c99](https://github.com/splattner/openzev/commit/0726c99fe5aa480bddca4ef1a0e02b34e43c7a0e))
* **invoices:** isolate bulk generation failures per participant ([#394](https://github.com/splattner/openzev/issues/394)) ([549ce97](https://github.com/splattner/openzev/commit/549ce97cfda6a8017c140cf9f274f00f00aa71e0))
* **invoices:** make the annual-statement local pool physical ([#406](https://github.com/splattner/openzev/issues/406)) ([5bee49c](https://github.com/splattner/openzev/commit/5bee49cf78a1b03495824923e7b61bde6b939f20))
* **invoices:** scope invoice-number uniqueness to the ZEV ([#405](https://github.com/splattner/openzev/issues/405)) ([6ce3f79](https://github.com/splattner/openzev/commit/6ce3f79ee19eca4b8f3e4183f895bd255a7d6960)), closes [#401](https://github.com/splattner/openzev/issues/401)
* **zev:** enforce assignment non-overlap rule on save() ([#390](https://github.com/splattner/openzev/issues/390)) ([a16c5bc](https://github.com/splattner/openzev/commit/a16c5bc903e5bf9619e8a2c7ca026d8f765c47b7))
* **zev:** harden whole-ZEV transfer archives against malformed and inconsistent input ([#415](https://github.com/splattner/openzev/issues/415)) ([f29515f](https://github.com/splattner/openzev/commit/f29515f242aa9f9a75ff595cc8ba6dcc46bd0e6d))
* **zev:** honour ?zev_id= on the ZEV-scoped list endpoints ([#426](https://github.com/splattner/openzev/issues/426)) ([7101cf5](https://github.com/splattner/openzev/commit/7101cf554a093483a4887d4811cfa1bd5363cf62))
* **zev:** scope writes to the caller's own ZEV, not just reads ([#425](https://github.com/splattner/openzev/issues/425)) ([1521955](https://github.com/splattner/openzev/commit/1521955704a4d0843fe88bd41a3365ba86650264))

## [1.6.0](https://github.com/splattner/openzev/compare/v1.5.1...v1.6.0) (2026-07-30)


### Features

* **accounts:** audit the OAuth flows and provider configuration ([#342](https://github.com/splattner/openzev/issues/342)) ([03adef4](https://github.com/splattner/openzev/commit/03adef412e95508f6fc89ce1307b3507c9913a51))
* **audit:** show event details in a side drawer with a real diff ([#362](https://github.com/splattner/openzev/issues/362)) ([2f2626a](https://github.com/splattner/openzev/commit/2f2626aa8515c93d8fc78a0c46d4f9a491126c60))
* **tariffs:** add shared fee billing modes split across participants ([#356](https://github.com/splattner/openzev/issues/356)) ([cdfd200](https://github.com/splattner/openzev/commit/cdfd2009d374162713e8d411ff6e7be45b49351c))
* **tariffs:** chart the price history of a versioned tariff ([#371](https://github.com/splattner/openzev/issues/371)) ([d3a0034](https://github.com/splattner/openzev/commit/d3a0034cd3d157ffc63b878c32ce4e279ea3d306))
* **tariffs:** collapse tariff versions into one card per tariff ([#370](https://github.com/splattner/openzev/issues/370)) ([ca98544](https://github.com/splattner/openzev/commit/ca98544466c5dfbce8d434b605028a2aab7b6719))
* **tariffs:** show tariff validity as a badge on the card header ([#367](https://github.com/splattner/openzev/issues/367)) ([1839223](https://github.com/splattner/openzev/commit/1839223655fffb58c350b0a23450c58062ad00e3))
* **tariffs:** version tariffs by name with gap detection ([#369](https://github.com/splattner/openzev/issues/369)) ([d01afd2](https://github.com/splattner/openzev/commit/d01afd2ecce6b6b8da8da53a216b37954eca642d))
* **zev:** configurable invoice payment term and due date ([#365](https://github.com/splattner/openzev/issues/365)) ([6a284e4](https://github.com/splattner/openzev/commit/6a284e430ecc0f73f00ee49728d62ccd75a0e87e))


### Bug Fixes

* **accounts:** make IsZevOwnerOrAdmin check admin role explicitly ([#351](https://github.com/splattner/openzev/issues/351)) ([5d95337](https://github.com/splattner/openzev/commit/5d95337775e1049d6edc4bfc79631ef413eb298d))
* **accounts:** prevent deletion of the last admin ([#364](https://github.com/splattner/openzev/issues/364)) ([b5e8f49](https://github.com/splattner/openzev/commit/b5e8f49e5ad5022bd83248748cca67de830c6714))
* **accounts:** stop exposing feature flags to anonymous callers ([#353](https://github.com/splattner/openzev/issues/353)) ([b3b9257](https://github.com/splattner/openzev/commit/b3b9257b76b5f6a8c0033d9f241b4ae4c249b3c1))
* **frontend:** localize date pickers via app-level LocalizationProvider ([#363](https://github.com/splattner/openzev/issues/363)) ([413024e](https://github.com/splattner/openzev/commit/413024e593f055aa7578961a7f115029e9579502))
* **invoices:** close unauthorized invoice creation via generic POST endpoint ([#352](https://github.com/splattner/openzev/issues/352)) ([ab4e9d3](https://github.com/splattner/openzev/commit/ab4e9d3622b6110a85988e7745522469eb9d8116))
* **invoices:** make the PDF payment-terms line follow Zev.payment_term_days ([#373](https://github.com/splattner/openzev/issues/373)) ([ca81913](https://github.com/splattner/openzev/commit/ca81913a5625b9d068d208d41056311ce3447e4a))
* **settings:** reject insecure SECRET_KEY placeholders in production ([#349](https://github.com/splattner/openzev/issues/349)) ([a8c1148](https://github.com/splattner/openzev/commit/a8c11483759daf5b2542d1c2cef256067f36fb17))
* **tariffs:** key the overlap guard on tariff name, not category tuple ([#368](https://github.com/splattner/openzev/issues/368)) ([5be37ae](https://github.com/splattner/openzev/commit/5be37aeb983a40723d5d19289e5258d5fcd1083f))

## [1.5.1](https://github.com/splattner/openzev/compare/v1.5.0...v1.5.1) (2026-07-26)


### Bug Fixes

* **audit:** close audit-diff gaps left by incomplete tracked-field lists ([#327](https://github.com/splattner/openzev/issues/327)) ([9b22fc7](https://github.com/splattner/openzev/commit/9b22fc74e7a9f30b71464a9ed5916c9d4b5991d7))
* duplicate plus icon, cache outage crash, and Swiss number formatting ([#325](https://github.com/splattner/openzev/issues/325)) ([6a5cf07](https://github.com/splattner/openzev/commit/6a5cf07bacfd927fcb3bcc2f77227a4415b6b412))
* **frontend:** keep the sidebar nav from overflowing and needing dual scroll ([#324](https://github.com/splattner/openzev/issues/324)) ([fb7e0de](https://github.com/splattner/openzev/commit/fb7e0de089437558da6562f0778920f2a00fe591))
* **tariffs:** show the resolved CHF/kWh price for percentage-of-energy tariffs ([#326](https://github.com/splattner/openzev/issues/326)) ([27f287a](https://github.com/splattner/openzev/commit/27f287a4dd86dc65108ebb9105c2913052097f3f))
* **zev:** include all editable fields in participant.update audit diff ([#322](https://github.com/splattner/openzev/issues/322)) ([3c02a33](https://github.com/splattner/openzev/commit/3c02a335d990cd3b7ef325ddbb575b9f7aafa9a7))

## [1.5.0](https://github.com/splattner/openzev/compare/v1.4.0...v1.5.0) (2026-07-25)


### Features

* **zev:** show participant building footprints on an OpenStreetMap map ([#319](https://github.com/splattner/openzev/issues/319)) ([fa834f6](https://github.com/splattner/openzev/commit/fa834f6b0ab54e2ac6aba490ac72aca3269741be))


### Bug Fixes

* **frontend:** stop clipping participant rows in the feasibility calculator ([#317](https://github.com/splattner/openzev/issues/317)) ([4658af7](https://github.com/splattner/openzev/commit/4658af7aa0a9ee52a0986aa347cba562cdd8cf42))
* **zev:** let admins edit a ZEV owner's own participant record ([#320](https://github.com/splattner/openzev/issues/320)) ([f1449e7](https://github.com/splattner/openzev/commit/f1449e702dcf5233b680d6daaedab7e277d037db))

## [1.4.0](https://github.com/splattner/openzev/compare/v1.3.0...v1.4.0) (2026-07-24)


### Features

* **feasibility:** vZEV profitability & feasibility calculator ([#315](https://github.com/splattner/openzev/issues/315)) ([b13ab9a](https://github.com/splattner/openzev/commit/b13ab9ad5f4a2ab0056b811655178a2c0393da39))
* **invoices:** emit document PDFs as PDF/A-3b ([#313](https://github.com/splattner/openzev/issues/313)) ([64cc017](https://github.com/splattner/openzev/commit/64cc017b428d238885001941a2c2fcb3e99f825a))

## [1.3.0](https://github.com/splattner/openzev/compare/v1.2.0...v1.3.0) (2026-07-11)


### Features

* **frontend:** unify the period selector and move custom ranges into a popover ([#297](https://github.com/splattner/openzev/issues/297)) ([d33529c](https://github.com/splattner/openzev/commit/d33529c79d2e9aa83af3a19f8427551653c441ae))
* **metering:** redesign raw-data view as a drill-down with intraday grid ([#301](https://github.com/splattner/openzev/issues/301)) ([0d22dea](https://github.com/splattner/openzev/commit/0d22dea4f086c3c2157638b78531dab055fb632d))


### Bug Fixes

* **deps:** pin pandas to 3.0.3, away from the yanked 3.0.4 ([#295](https://github.com/splattner/openzev/issues/295)) ([f843d18](https://github.com/splattner/openzev/commit/f843d18a0cac0119ce8b7957321d2e7d3e479336))
* **deps:** update frontend-npm (major) ([#292](https://github.com/splattner/openzev/issues/292)) ([cc933e5](https://github.com/splattner/openzev/commit/cc933e5b1e00f51fd74fac0bf0396837dd12c3a4))
* **frontend:** migrate the Metering Data page to i18n ([#296](https://github.com/splattner/openzev/issues/296)) ([7b45e74](https://github.com/splattner/openzev/commit/7b45e74a3c0b133dff0e86f3de3703b863cb369b))
* **frontend:** migrate ZEV settings page to i18n and fix nav translation gaps ([#288](https://github.com/splattner/openzev/issues/288)) ([8c4608f](https://github.com/splattner/openzev/commit/8c4608f688b77af17eaa6acbaedc9957fe4c7ba6))
* **frontend:** ship the Inter font (and recapture screenshots) ([#300](https://github.com/splattner/openzev/issues/300)) ([e969362](https://github.com/splattner/openzev/commit/e9693624076aeb1ae527e5a9a32ebaa7094091ce))
* **screenshots:** repair PII blur, chart-data 500, empty demo data, and refresh all captures ([#294](https://github.com/splattner/openzev/issues/294)) ([ae6ff89](https://github.com/splattner/openzev/commit/ae6ff89112afbc310684a814a4e5d943f019185e))


### Performance Improvements

* **backend:** use a fast password hasher for tests ([#302](https://github.com/splattner/openzev/issues/302)) ([567f60f](https://github.com/splattner/openzev/commit/567f60f07e0552367bcaf6fd47e2306162e53575))

## [1.2.0](https://github.com/splattner/openzev/compare/v1.1.0...v1.2.0) (2026-07-05)


### Features

* **frontend:** improve tariffs page UX and add validity filter ([#280](https://github.com/splattner/openzev/issues/280)) ([a1de7bf](https://github.com/splattner/openzev/commit/a1de7bf37a1c72d770f0433dce135394611bc179))


### Bug Fixes

* **frontend:** translate invoice status labels and DataGrid chrome ([#276](https://github.com/splattner/openzev/issues/276)) ([7e14f4a](https://github.com/splattner/openzev/commit/7e14f4a2676846036becf0c05222769544974bd0))

## [1.1.0](https://github.com/splattner/openzev/compare/v1.0.3...v1.1.0) (2026-05-27)


### Features

* **audit:** add centralized audit log and operational traceability ([#184](https://github.com/splattner/openzev/issues/184)) ([0b04e31](https://github.com/splattner/openzev/commit/0b04e310224ffc60a41de12b5492a9a0d0a7a29b))

## [1.0.3](https://github.com/splattner/openzev/compare/v1.0.2...v1.0.3) (2026-04-18)


### Bug Fixes

* use correct tag in helm chart ([#152](https://github.com/splattner/openzev/issues/152)) ([7e16049](https://github.com/splattner/openzev/commit/7e16049c0683d2ab038eb1e219477e39190d6305))

## [1.0.2](https://github.com/splattner/openzev/compare/v1.0.1...v1.0.2) (2026-04-18)


### Bug Fixes

* sbom attachement to release failed ([#150](https://github.com/splattner/openzev/issues/150)) ([c2afea0](https://github.com/splattner/openzev/commit/c2afea0f6a2931db1c1610649adb7585fa8f490f))

## [1.0.1](https://github.com/splattner/openzev/compare/v1.0.0...v1.0.1) (2026-04-18)


### Bug Fixes

* first release failed, so I force a new version with this commit ([#148](https://github.com/splattner/openzev/issues/148)) ([55e9a0b](https://github.com/splattner/openzev/commit/55e9a0b0124c2c801f900237d6fdd5e32a690dff))

## 1.0.0 (2026-04-18)


### Features

* add a sample data generator ([#89](https://github.com/splattner/openzev/issues/89)) ([9c2d830](https://github.com/splattner/openzev/commit/9c2d8304612dd6f1866bd50df263dd66195d3b1a))
* add a sankey chart for the Energy Flow ([#88](https://github.com/splattner/openzev/issues/88)) ([7ceb666](https://github.com/splattner/openzev/commit/7ceb6664b3b8b2ba8c1f0050d839211ae0b48948))
* add a status check for participants ([#41](https://github.com/splattner/openzev/issues/41)) ([5b7b207](https://github.com/splattner/openzev/commit/5b7b2075289bc7c1e6a9e547489cd6ca60b492b6))
* add batch operations for invoices ([#100](https://github.com/splattner/openzev/issues/100)) ([28b974c](https://github.com/splattner/openzev/commit/28b974c5744fbff74f9b09908eef66a93ac4acf9))
* add details to contract pdf ([#90](https://github.com/splattner/openzev/issues/90)) ([d39045c](https://github.com/splattner/openzev/commit/d39045c784f4e5453ef38953abd69436c9ef3d51))
* add new tarif category for metering ([#54](https://github.com/splattner/openzev/issues/54)) ([febf34a](https://github.com/splattner/openzev/commit/febf34acc7efdcdf06bdd2e0c8c1a0efbca982fb))
* add new tarif type, percentage of all grid tarifs billed by energy ([#49](https://github.com/splattner/openzev/issues/49)) ([9968294](https://github.com/splattner/openzev/commit/996829402a4b7db8bef88338777c65f9a11096dd))
* add participant contract, savings in invoice + more visualizazions ([#50](https://github.com/splattner/openzev/issues/50)) ([ed20786](https://github.com/splattner/openzev/commit/ed20786de8eada69ab0715c57e6595c306c1881f))
* add the average consumption chart to the participant dashboard ([#97](https://github.com/splattner/openzev/issues/97)) ([a42e890](https://github.com/splattner/openzev/commit/a42e890596b9944d52b77eb684fc97706d560683))
* allow disabling zev self registration ([#91](https://github.com/splattner/openzev/issues/91)) ([bace01e](https://github.com/splattner/openzev/commit/bace01e6bdaf3948a07c111e04ffb3bf5f735c70))
* allow editing contract pdf and persist changes in db instead of disk ([#82](https://github.com/splattner/openzev/issues/82)) ([b1a09ca](https://github.com/splattner/openzev/commit/b1a09ca26bf11144afbea7e20f6af256167422a3))
* allow self registration and zev creation ([#38](https://github.com/splattner/openzev/issues/38)) ([83606c9](https://github.com/splattner/openzev/commit/83606c9aa6c2113acee4db234c8e75a001bec17e))
* create an annual financial report for taxes ([#102](https://github.com/splattner/openzev/issues/102)) ([4a5c731](https://github.com/splattner/openzev/commit/4a5c731d30dcdd0d42f504ee21e9d2efccc5c58c))
* implement annual report ([#101](https://github.com/splattner/openzev/issues/101)) ([9b1bbe2](https://github.com/splattner/openzev/commit/9b1bbe20a53fcf58c385ccb6d7c3504a63e38f12))
* implement oauth authentication ([#107](https://github.com/splattner/openzev/issues/107)) ([6171c83](https://github.com/splattner/openzev/commit/6171c834be1dddae10b47ddd5b02ae87c2a1e6a9))
* Implement VAT Management ([#28](https://github.com/splattner/openzev/issues/28)) ([8c18db9](https://github.com/splattner/openzev/commit/8c18db9bc2520138f1d437026c5006a4d709424e))
* intial code commit ([#1](https://github.com/splattner/openzev/issues/1)) ([efc9b51](https://github.com/splattner/openzev/commit/efc9b518f3df49da1ca39f2e601e19bb5d3fb622))
* only participant have an address ([#40](https://github.com/splattner/openzev/issues/40)) ([7f86cb1](https://github.com/splattner/openzev/commit/7f86cb17ac48f6462fc0c588ca653c5d3e5f1202))
* produced should get payed for the local energy ([#55](https://github.com/splattner/openzev/issues/55)) ([b261113](https://github.com/splattner/openzev/commit/b261113162b3af06644f890506742fe41b3a53ca))
* redesign invoicing page ([#30](https://github.com/splattner/openzev/issues/30)) ([c676749](https://github.com/splattner/openzev/commit/c676749c6ba136ed90948a2d08fe561eb647066e))
* remove valid_from/valid_to from metering point ([#57](https://github.com/splattner/openzev/issues/57)) ([8b29850](https://github.com/splattner/openzev/commit/8b298504884432037da48d598d81891cafc36f5e))
* show metering data quality for a period ([#60](https://github.com/splattner/openzev/issues/60)) ([033ba42](https://github.com/splattner/openzev/commit/033ba42851830d78ab19e319da178375ffb86df7))
* translations for invoices, visualization in invoice ([#44](https://github.com/splattner/openzev/issues/44)) ([7b713e4](https://github.com/splattner/openzev/commit/7b713e418a56bf92362ccb18b015bb41c806bd1e))
* use the email address as identifier for authentication instead of username ([#81](https://github.com/splattner/openzev/issues/81)) ([86dfd28](https://github.com/splattner/openzev/commit/86dfd28b678f231721e3c53566a6951ab2e82fda))


### Bug Fixes

* allow to overwrite redirect url for a oauth provider ([#112](https://github.com/splattner/openzev/issues/112)) ([3731430](https://github.com/splattner/openzev/commit/37314306dbd4f04d33ab1875b6e63740bdfa9dca))
* backend how backend url is used ([#76](https://github.com/splattner/openzev/issues/76)) ([ef02024](https://github.com/splattner/openzev/commit/ef020244285fe91d108f5385795e53f2b28ecb08))
* backend url in helm chart ([#75](https://github.com/splattner/openzev/issues/75)) ([7f2d986](https://github.com/splattner/openzev/commit/7f2d9869c8956fc8cb2d25561073628b3128d59a))
* dashboard not showing approved/sent invoices ([#123](https://github.com/splattner/openzev/issues/123)) ([772a237](https://github.com/splattner/openzev/commit/772a2379c1cb057d7b29db9ebd7e346aa47ba37d))
* frontend table aligenent of action column ([#124](https://github.com/splattner/openzev/issues/124)) ([5b2ae1c](https://github.com/splattner/openzev/commit/5b2ae1c9e9ca34aea39cb8d60ceb44755f769af9))
* handle timestamps from data correctly in dashboards ([#27](https://github.com/splattner/openzev/issues/27)) ([7562e0f](https://github.com/splattner/openzev/commit/7562e0ffaaaca25f06f9a65121f5466df64ca939))
* metering data completeness check not using correct participant assignement ([#32](https://github.com/splattner/openzev/issues/32)) ([cd3eba2](https://github.com/splattner/openzev/commit/cd3eba20c4a6c7b8b5e7ddc52f4e17757e135a99))
* missing percentage for type percentage of energy in json export ([#80](https://github.com/splattner/openzev/issues/80)) ([1a128d7](https://github.com/splattner/openzev/commit/1a128d77b916bc108a4cbc645baaa512d87e96f0))
* superadmin should have role admin ([#78](https://github.com/splattner/openzev/issues/78)) ([773bd4a](https://github.com/splattner/openzev/commit/773bd4abdf751c4be39035da2827096ace68eb66))
* ui fixes ([#79](https://github.com/splattner/openzev/issues/79)) ([ff6512f](https://github.com/splattner/openzev/commit/ff6512f811f3e489192a625f5c8fa4863a78d704))
* use correct oauth redirect url ([#111](https://github.com/splattner/openzev/issues/111)) ([6ba8b2f](https://github.com/splattner/openzev/commit/6ba8b2f623e79bc81b8021803fe35905f46267c3))
* zev wizard does not show final review step ([#36](https://github.com/splattner/openzev/issues/36)) ([5b129d9](https://github.com/splattner/openzev/commit/5b129d923350d41f8d444b61d5c8279f3c60aa05))
