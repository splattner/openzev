# Exportar ed importar in ZEV

Transferi ina cuminanza cun in unic archiv d'ina instanza openZEV sin in'autra. Per transmetter mo
tariffas tscherni **Tariffas**.

![Dialog d'export cun ils secturs elegibels](../screenshots/06e-zev-export.png)

## Cura ch'i cunvegn da far in export

- **Spustar ina cuminanza sin in'autra instanza** da l'installaziun da test a la productiva u d'in
  purschider da hosting a l'auter.
- **Tegnair en salv ina copia ordaifer l'instanza** — in archiv è ina registraziun legibla d'ina
  cuminanza. L'export da standard cumpiglia la structura (configuraziuns, participants, puncts da
  mesiraziun, tariffas e custs supplementars). Tscherni per ina copia cumpletta cun istorgia da la
  facturaziun er valurs mesiradas e quints, e supplementarmain ils PDFs dals quints, sche Vus
  duvrais ils originals emess empè d'ina restampa.
- **Construir ina nova cuminanza or d'ina existenta** — exportai las tariffas e la structura dals puncts da mesiraziun, importai quellas e registrai lura ils participants a maun.

In import creescha in **nov ZEV** cun novas identificaziuns internas. Ils segnapaginas dal
navigatur, las endataziuns dal log d'audit ed ils renviaments en auters sistems renvieschan
vinavant a l'original. Per restabilir datas al lieu
duvrai [Copias da segirezza](18-backups.md).

## Exportar

1. Avri **Endrizzar → Configuraziun → Export / transfer** da la cuminanza.
2. Cliccai en la charta **Archiv da transfer** sin **Exportar il ZEV**.
3. Tscherni ils secturs giavischads. Ils **Secturs da structura èn preselecziunads** —
   Configuraziuns dal ZEV, participants, puncts da mesiraziun ed attribuziuns, tariffas e custs
   supplementars. Valurs mesiradas, quints, PDFs da quints e documents dals participants n'èn
   l'emprim betg selecziunads. Els furman la pli gronda part da la datoteca e perquai
   po quai durar pli ditg da la telechargiar.
4. Cliccai sin **Telechargiar l'archiv**.

Controllai il num da la cuminanza en il sectur d'export. Ina midada da tabs mantegna preferenzas
betg memorisadas e **Memorisar** resta disponibel. Ils administraturs da la plattafurma e las persunas
cun dretgs d'administraziun u d'invista en il ZEV pon exportar er sche la cuminanza è deactivada.
Mo ils administraturs da la plattafurma pon importar in archiv, e quai sur la glista dals
ZEV da la plattafurma.

**Deactivar** sin il medem tab mantegna las datas da la cuminanza. Las persunas cun dretgs d'administraziun u d'invista en il ZEV
mantegnan l'access da lectura. Participants pon vinavant avrir documents tramess sut **Mes
documents**, ma perdan l'access a las ulteriuras datas da la cuminanza. Be in admin po puspè activar
la cuminanza.

Vus survegnis ina datoteca cun il num `openzev-export-<community>-<date>.zip`.

> **In export cuntegna datas persunalas.** En ina suletta datoteca stattan nums, adressas, adressas
> dad e-mail ed ils profils da consum cumplets dals participants. Tractai ella sco la glista da
> participants sezza: transmettai ella en furma criptada e stizzai ella, uschespert ch'il transfer è
> terminà. Mintga export vegn registrà en il log d'audit, inclusiv ils secturs che han bandunà
> l'instanza.

### Secturs

| Sectur | Tge vegn transmess |
|---|---|
| **Configuraziun dal ZEV** | Num, tip, gestiunari da la rait, interval da facturaziun, prefix e lingua dal quint, termin da pajament, colliaziun bancara, numer da la TPV, notizias, il model da l'e-mail da quint e las indicaziuns per il PDF dal contract |
| **Participants** | Nums, adressas, indicaziuns da contact e periodas da validitad |
| **Puncts da mesiraziun ed attribuziuns** | Ils edifizis da la cuminanza, ils quintaders cun l'edifizi respectiv ed ils participants als quals mintga quintader era attribuì durant la perioda respectiva |
| **Tariffas** | Mintga tariffa cun tut las versiuns e periodas da tariffa |
| **Custs supplementars** | Ils [custs supplementars unics](07-tariff-configuration.md#custs-supplementars) da la cuminanza e l'indicaziun a tge participant che mintga post vegn mess a quint. Pretenda **Participants** |
| **Valurs mesiradas** | Valurs mesiradas SDAT-CH facturablas e retegnidas cun indicaziuns davart l'origin da la furniziun e la qualitad, en ina datoteca CSV per quintader |
| **Atgnas datas d'energia (statistica)** | Funtaunas persunalas e manadas da la cuminanza sco er la cronologia da las valurs mesiradas en intervals da 15 minutas — mo sin selecziun explicita, vesair sutvart |
| **Quints** | Quints, posiziuns dal quint, pajaments (er or da [datotecas da la banca](09-invoice-management.md#importar-pajaments-da-la-banca)) e marcaziuns da controlla pervia da correcturas da las valurs mesiradas inclusiv la cumprova da la funtauna |
| **PDFs da quints** | Il PDF original da mintga quint per il qual in tal è vegnì generà. Pretenda **Quints** |
| **Documents dals participants** | Tut las datotecas consegnadas als participants en lur furma originala, inclusiv quints, contracts, rendaquints e documents da l'administraziun. Pretenda **Participants** |

### Pajaments da la banca sin in conto cuminaivel

Exportai tut las cuminanzas cun il medem conto avant che importar puspè pajaments. L'archiv
mantegna quant ch'era gia registrà il mument da l'export. Ina segunda cuminanza cun il medem stadi
da datas porta sias atgnas registraziuns, senza che quellas vegnian deducidas duas giadas.
Installaziuns separadas n'enconuschan betg las registraziuns posteriuras da l'autra. Sch'in import
duvrass duas giadas ils medems daners, refusa openZEV il transferiment. Controllai l'extract dal
conto e scleri las midadas tranter ils exports.

Per chattar registraziuns anteriuras suenter in transferiment, tscherni **Registrà** sut **Facturaziun →
Pajaments retschavids**. La cronologia da las datotecas resta sin l'installaziun veglia.

### Atgnas datas d'energia

Tscherni explicitamain [Atgnas datas d'energia](20-energy-data.md) per transferir funtaunas e lur cronologia. Per quai dovri **Participants** e **Puncts da mesiraziun ed attribuziuns**. Ina dumonda
senza glista da secturs na cumpiglia betg quest sectur.

L'archiv cuntegna indicaziuns davart la funtauna sco l'ID da Solar Manager u il num. El na
cuntegna naginas clavs, nagins tokens da push e naginas colliaziuns activas. Las funtaunas importadas n'èn a l'entschatta betg colliadas.

- Participants collian da nov lur atgnas funtaunas sut **Mes puncts da mesiraziun**.
- Las persunas cun dretgs d'administraziun en il ZEV collian da nov sut **Configuraziun → Datas d'energia** las funtaunas che vegnan
  gestiunadas da la cuminanza, inclusiv il punct da colliaziun a la rait.

Il dialog blochescha secturs, dals quals mancan las premissas e declera tge ch'è da tscherner.
Per **PDFs da quints** stuais Vus per exempel tscherner era **Quints**.

Suenter l'import èn ils **codes QR sin ils quints dals participants** l'emprim deactivads.
Activai els en cas da basegn sin la nova instanza.

Tariffas e quints èn conscientamain **independents** in da l'auter: in quint documentescha tge ch'è vegnì mess a quint, enstagl da renviar ad ina tariffa activa. L'istorgia da la facturaziun sa lascha
perquai transferir senza structura da pretschs e viceversa.

### Tge che na vegn sapientivamain betg transferì

- **Squadras e dretgs d'access.** Commembranzas e colliaziuns tranter organisaziuns e squadras restan sin
  l'instanza oriunda. Controllai l'access suenter l'import.
- **Contos d'utilisaders.** Participants vegnan exportads senza colliaziun ad in login. L'archiv na po pia conceder a nagin dretgs d'access.
- **PDFs da quints generads — nun che Vus tschernias «PDFs da quints» explicitamain.** Senza questa
  selecziun vala il PDF d'in quint importà sco «betg generà» fin ch'el vegn creà la proxima giada.
  Per quai dovra openZEV il model *actual*. Il resultat n'è eventualmain betg identic byte per byte
  cun il document ch'il participant ha survegnì. Sche Vus stuais conservar ils originals u schliar
  la cuminanza e vulais conservar ils documents emess, tscherni quest sectur. Alura vegnan las datotecas
  originalas transferidas cun l'archiv.
- **Models dad e-mail e da PDF** ord l'administraziun da la plattafurma. Quai èn adattaziuns da
  l'entira instanza, naginas datas dal ZEV. Il model da quint per e-mail e las indicaziuns davart il
  contract dal singul ZEV vegnan percunter *transferids* en il sectur **Configuraziun dal ZEV**.
- **Eveniments d'audit, protocols d'import e configuraziuns dal sistem.** Els tutgan tar l'instanza.

## Importar

**Mo admins** pon importar in ZEV. L'import creescha in nov ZEV e mo admins pon crear
in ZEV en questa moda sin in'instanza dad openZEV.

1. Avri **Plattafurma → Survista → ZEV**.
2. Cliccai sin **Importar in ZEV**.
3. Tscherni l'archiv `.zip`. openZEV legia il manifest e mussa il cuntegn cun il dumber da las
   endataziuns per sectur.
4. En cas da basegn midai il num da la nova cuminanza.
5. Deselecziunai ils secturs che Vus na vulais betg surpigliar.
6. Cliccai sin **Importar**.

L'admin che importescha l'archiv survegn ils dretgs d'administraziun dal nov ZEV. Il sectur participants porta era las
persunas ed organisaziuns da la cuminanza (era quellas che na sa participeschan betg) e l'indicaziun
tgi ch'è stà dapi cura emettent dal quint, represchentant e proprietari da terren. In archiv d'ina
versiun pli veglia dad openZEV na cuntegna nagin emettent dal quint; ils documents portan lura il
num da la cuminanza fin ch'in è definì.

> **Mintga import reussì creescha ina nova cuminanza.** N'essas Vus betg segira u segir, sch'in
> import è passà tras, controllai la glista ZEV avant che Vus empruvais danovamain.

### Participants arrivan senza conto collià

Er sch'igl exista gia in conto cun la medema adressa dad e-mail sin l'instanza, vegnan participants
**betg** importads colliads cun quel. Sch'openZEV colliass ils participants cun ils contos sin basa d'in'adressa dad e-mail or d'ina
datoteca chargiada si, pudess mintga persuna che po modifitgar questa datoteca dar ad in conto
existent access a las datas d'ina cuminanza. Colliai silsuenter ils contos a maun — vesair
[Administrar ils participants](03-participant-management.md).

### Numers da quints

La numeraziun cuntinuescha sur il pli aut numer da quint importà. Senza quints importads cumenza ella tar 1.

Ils quints importads mantegnan lur referenzas da pajament ed ils contos dals retschaviders dals pajaments. Sch'i dat
gia la medema referenza per quest conto sin l'instanza da destinaziun, numna openZEV il quint
pertutgà ed annullescha l'entir import. Per ina copia da test sin la medema instanza
deselecziunai **Quints**. Uschia vegnan er **PDFs da quints** deselecziunads. Controllai er sche
[IDs dals puncts da mesiraziun vegnan avant duas giadas](#mintga-id-din-punct-da-mesiraziun-è-unica-en-lentira-instanza).
Per mantegnair l'entira cronologia importai l'archiv en in'instanza separada.

## Sch'in import vegn refusà

In sbagl da validaziun annullescha l'entir import. Il dialog gruppescha ils problems chattads tenor
sectur ed inscripziun e declera mintga sbagl.

### Periodas da tariffa che sa cruschan

Sch'ina tariffa per il medem mais ha ina tariffa unitara ed in pretsch dependent dal temp, numna
l'import la tariffa ed ils mais per ils quals valan omadus pretschs. Curregi las periodas da tariffa en la cuminanza
oriunda, uschia ch'ils dus pretschs cuvran differents mais, u duvrai per quests mais periodas che
dependan dal temp. Exportai suenter danovamain la cuminanza ed importai il nov archiv.

### Mintga ID d'in punct da mesiraziun è unica en l'entira instanza

Quai è il motiv da refusa il pli frequent. Ina ID dal punct da mesiraziun designescha in quintader
fisic e dastga cumparair mo ina giada per instanza. Ina cuminanza na sa lascha pia betg importar
sper in'autra che cuntegna gia ils medems quintaders:

```
Metering point 'CH-DEMO-CONS-0001' already exists on this instance.
Meter ids are unique instance-wide, so this ZEV cannot be imported
alongside the one that already holds this meter.
```

Il dialog numna mintga quintader pertutgà. Per ina copia da test deselecziunai **Puncts da
mesiraziun ed attribuziuns**. Per mantegnair ils quintaders e las valurs mesiradas importai
l'archiv en in'autra instanza.

### Versiuns da format

Mintga archiv inditgescha la versiun dal format duvrada per al crear. Sche l'archiv ha ina
versiun da format pli nova che quella sustegnida da l'instanza da destinaziun, vegn el
**refusà dal tuttafatg**. openZEV na legia betg mo ina part da l'archiv:

```
Unsupported archive format version 2. This instance reads version(s): 1.
```

Actualisai l'instanza da destinaziun ed empruvai danovamain.

**Archivs senza edifizis.** Archivs dal temp avant ils edifizis (format 5 e pli vegls) sa laschan
importar senza problems. Lur puncts da mesiraziun vegnan attribuids tenor il medem princip che openZEV ha applitgà per las cuminanzas existentas tar l'introducziun dals edifizis: in ZEV survegn in edifizi, in
vZEV in edifizi per mintga adressa differenta dals participants. Quai è ina **supposiziun** a basa
da las adressas da facturaziun. Controllai ils [edifizis](04-metering-points.md#edifizis) suenter
l'import. Sche Vus importais senza il sectur dals puncts da mesiraziun, survegn la nova cuminanza
in unic edifizi.

### Archivs donnegiads u cuntradictorics

In archiv che na sa lascha betg leger — nagina vaira datoteca ZIP, in manifest donnegià, ina
datoteca da mesiraziun illegibla — vegn refusà cun in cler messadi, enstagl da far naufragi entamez.
I na vegn creà nagut fin che tut las datas èn validadas. L'import examinescha plinavant,
sche mintga sectur cuntegna effectivamain tantas endataziuns sco quai ch'il manifest inditgescha.
Sche l'indicaziun ed il cuntegn divergeschan in da l'auter, vegn l'archiv refusà sco cuntradictoric.

### Nums da datoteca da las valurs mesiradas

En l'archiv èn las valurs mesiradas da mintga quintader en ina datoteca ch'è numnada tenor l'ID dal
punct da mesiraziun. Grazia ad in curt suffix cun ina summa da controlla survegnan duas IDs
che sa sumeglian suenter la rectificaziun (p.ex. `A/B` e `A_B`) tuttina datotecas separadas.

## Cuntegn da l'archiv

L'archiv è ina datoteca ZIP ordinaria. Vus la pudais avrir per controllar tge che Vus transmettais.

```
openzev-export-demo-community-2026-08-04.zip
  manifest.json          versiun dal format, mument da l'export, secturs, dumber d'endataziuns
  zev.json               configuraziun da la cuminanza
  participants.json
  buildings.json         edifizis da la cuminanza
  metering_points.json   cun las attribuziuns e l'edifizi da mintga quintader
  tariffs.json           versiuns e periodas da tariffa
  invoices.json          quints, posiziuns dals quints e pajaments
  bank_transactions.json pajaments da la banca, saldos cuminaivels ed identificaturs da registraziuns collectivas detagliadas
  readings/<meter>.csv   ina datoteca per quintader (num cun curta summa da controlla)
  supplementary_sources.json            funtaunas da datas d'energia, sche selecziunadas
  supplementary_readings/<meter>.csv    valurs da 15 minutas, ina datoteca per quintader cun cronologia
  invoices/pdf/<invoice>.pdf   ina datoteca per quint cun PDF, sche selecziunà
  delivered_documents.json     documents dals participants, sche selecziunads
  delivered_documents/<id>.pdf las datotecas tramessas, ina per document
```

Las valurs mesiradas dovran las medemas colonnas che [Import da datas da
mesiraziun](05-metering-import.md) legia — `meter_id`, `timestamp`, `energy_kwh`, `direction`,
cumplettadas cun `resolution` e `import_source`, per ch'i na giaja a perder nagut cun exportar e
reimportar. Ina singula datoteca CSV sa lascha perquai er leger cun l'import normal da las datas da
mesiraziun, sche Vus duvrais mo las datas d'in quintader.

## Dimensiun e durada

Archivs sa laschan cumprimir bain, perquai che las valurs mesiradas sa repetan fermamain. Sco
indizi: ina cuminanza cun trais quintaders e datas da quatter mais en intervals da 15 minutas (34'848 valurs
mesiradas) dat en circa ina secunda in archiv da 180 KB. L'import dura radund set secundas.

Per ina gronda cuminanza cun datas da plirs onns dura l'export pli ditg. Voss navigatur spetga
fin a la fin da l'export. Sche la dumonda surpassa la limita da temp, reparti l'export sin plirs
archivs. Ils secturs da structura èn preselecziunads. Las valurs mesiradas pudais Vus exportar
ed importar silsuenter en pass separads.

## Temas parentads

- [Endrizzar il ZEV](02-zev-setup.md) — crear ina cuminanza da fund ensi
- [Administrar ils participants](03-participant-management.md) — colliar contos suenter in import
- [Importar datas da mesiraziun](05-metering-import.md) — importar mo valurs mesiradas
- [Administraziun da la plattafurma](14-admin-console.md) — là sa chatta l'import (gruppa
  **Plattafurma** en la trav laterala)

## Indicaziuns d'import

Indicaziuns d'import ordinarias cumparan en la lingua tschernida da la surfatscha. Detagls tecnics
pli rars chattais Vus sut **Detagls tecnics**. Els pon cumparair en englais.
