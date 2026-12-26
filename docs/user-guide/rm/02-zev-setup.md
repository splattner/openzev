# Endrizzar e configurar il ZEV

![Configuraziun dal ZEV](../screenshots/06-zev-settings.png)

## Tge è in ZEV?

In ZEV u vZEV è ina cuminanza d'agen consum tenor il dretg d'energia svizzer.

- Ils commembers (participants) partan l'electricitad solara producida al lieu.
- Il model reparta l'energia gistamain per mintga marca da temp.
- La facturaziun è transparenta e chapaivla per la cuminanza.

Cun openZEV pudais Vus administrar in u plirs ZEV. Mintgin ha ses agens participants,
puncts da mesiraziun, tariffas ed intervals da facturaziun.

I dat dus tips da cuminanzas.

- **ZEV** — ils commembers han ina colliaziun cuminaivla cun la rait.
- **vZEV** — en ina cuminanza virtuala mantegnan ils commembers lur atgnas colliaziuns cun la
  rait. Ils quintaders dal gestiunari da la rait permettan da regruppar las valurs mesiradas.

## Crear in ZEV

I dat duas pussaivladads da far in ZEV:

### Opziun A: Sa registrar sez

Persunas novas pon sa registrar sezzas e crear lur ZEV senza la participaziun d'in admin.

**Pass 1: Sa registrar sin la pagina d'annunzia**

1. Tscherni sin la pagina d'annunzia **Crear in conto**.
2. Endatai Vossa **adressa dad e-mail**. Ella serva sco num d'annunzia.
3. Tscherni **Dumandar in link da conferma**.

Il dialog mussa tar ina dumonda reussida la medema conferma. Ina registraziun averta po survegnir in
nov link da conferma. openZEV trametta normalmain sin il pli in link per adressa mintga 15 minutas.
Contos existents na survegnan nagin e-mail da registraziun.

**Crear in conto** cumpara mo uschè ditg che l'autoregistraziun è activada (in admin la po deactivar
sut **Plattafurma → Configuraziun → Funcziuns**).

**Pass 2: Confermar l'e-mail**

1. Avri l'e-mail da conferma («Verify your openZEV account»)
2. Cliccai sin il link da conferma (valaivel 24 uras)
3. openZEV As maina tar **Definir il pled-clav**. Sch'el annunzia in link incumplet, avri il link
   oriund directamain or da l'e-mail.

**Pass 3: definir il pled-clav (pass 1 da 2)**

1. Endatai in nov pled-clav (almain 8 segns)
2. Confermai il pled-clav
3. Cliccai sin **Definir il pled-clav e cuntinuar**

**Pass 4: Crear il ZEV (pass 2 da 2)**

1. Empleni las indicaziuns davart il ZEV:
   - **Num dal ZEV** Denominaziun da la cuminanza (champ obligatoric)
   - **Data da cumenzament** — Cura ch'il ZEV cumenza cun il manaschi (standard: oz)
   - **Tip dal ZEV** `ZEV` u `vZEV`
   - **Interval da facturaziun** Per mais, per quartal, per mez onn u per onn
   - **Numer postal (opziunal)** — numer postal da la colliaziun cun la rait; propona il
     gestiunari da la rait sutvart or dal register uffizial da l'ElCom
   - **Gestiunari da la rait (opziunal)** — num da Voss gestiunari da la rait da distribuziun
   - **Adressa dal retschavider dal pajament** — Vossa adressa, che cumpara sin il quint QR sco adressa dal retschavider dal pajament
   - **Num da banca** banca dal conto da pajament (opziunal)
   - **IBAN da banca** — conto, sin il qual il participant paja (opziunal; necessari per datas da pajament QR)
2. Cliccai sin **Crear il ZEV e terminar**
3. Vus vegnis sco emettent dal quint ed administratur da Voss nov ZEV tramess vinavant sin il dashboard

> **Avis:** in conto registrà sez dastga endrizzar in agen ZEV e daventa l'administraziun da quel.
> Sin questa via pudais Vus crear in sulet ZEV. In admin po crear ulteriurs ZEV per Vus
> u l'administraziun d'in auter ZEV As po dar access.
>
> L'IBAN tutga tar il conto nua ch'ils pajaments dals participants entran. Sche Vus endatais in IBAN,
> deponi er l'adressa dal retschavider dal pajament, per ch'i possian vegnir creads quints QR.
> Sche Vus laschais vid il champ IBAN, na cuntegnan ils quints naginas indicaziuns da pajament
> fin che Vus endatais l'IBAN sut **Facturaziun e pajament** en las configuraziuns dal ZEV.

### Opziun B: ZEV creà da l'administratur (cun assistent per la persuna responsabla)

Admins pon crear in ZEV ensemen cun in nov conto per la persuna responsabla en in assistent. Detagls
chattais Vus sut [Plattafurma → Survista → ZEV](14-admin-console.md#administraziun-dals-zev).

## Configuraziun dal ZEV

**Administraturs dal ZEV** configureschan lur cuminanza en la **Configuraziun dal ZEV** (trav
laterala **Endrizzar → Configuraziun**, `/zev-settings`). Las preferenzas èn structuradas en
tabs:

- **En general** — num, data da partenza, tip da ZEV, colliaziun a la rait
- **Persunas ed access** — tgi che emetta ils quints, tgi che represchenta il ZEV envers il
  gestiunari da la rait, ils proprietaris da terren, las persunas cun dretg d'administraziun u
  d'invista ed ulteriuras persunas da contact
  (vesair [Register «Persunas ed access»](#register-persunas-ed-access))
- **Facturaziun e pajament** — interval da facturaziun, lingua da quint, termin da pajament,
  preschentaziun dal quint, code QR dal participant, prefix dal quint, datas da banca, TPV
- **Documents ed e-mails** — Model da quint per e-mail, notizias, renviaments al contract
- **Log d'audit** — ils eveniments d'audit da quest ZEV (guardar [Protocols
  d'audit](14-admin-console.md#protocols-daudit))
- **Export / transfer** — Archiv d'export da l'entir ZEV (guardar [Exportar ed importar in
  ZEV](17-zev-transfer.md))

Ina trav da memorisar communabla vala per ils tabs **En general**, **Facturaziun e pajament** e **Documents ed
e-mails**. In punct sin in tab marchescha midadas betg memorisadas e la trav numna ils tabs
pertutgads. Cun midar tabs restan Vossas midadas; **Memorisar** controllescha tut las configuraziuns
ed avra l'emprim champ nunvalaivel. Cun midar la cuminanza u bandunar las configuraziuns vegni
dumandà per conferma en cas da midadas betg memorisadas. Ils tabs Persunas ed access e datas
d'energia arcuneschan mintga acziun immediat. Cun dretgs da leger vegnan ils champs mussads sco
valurs visiblas mo per leger.

### Register «En general»

Num, data da partenza e tip da ZEV stattan l'emprim en ina lingia, senza agen titel (il tab sa numna
gia **En general**). La data da partenza è in champ obligatoric e na posseda perquai nagin buttun da
stizzar.

| Parameter | Intent | Necessari |
| --- | --- | --- |
| **Num** | Designaziun da la cuminanza | Gea |
| **Data da cumenzament** | Cura ch'il ZEV cumenza cun il manaschi | Gea |
| **Tip dal ZEV** | `ZEV` u `vZEV` | Gea |

#### Colliaziun cun la rait

Sut **Colliaziun cun la rait** stat l'explicaziun tar mintga champ gist sutvart.

| Parameter | Intent | Necessari |
| --- | --- | --- |
| **Numer postal** | Il numer postal da la colliaziun cun la rait permetta ad openZEV da proponer il gestiunari da la rait e l'URL da la datoteca da tariffas. El serva er a [cumparegliar las tariffas importadas cun quellas da l'ElCom](07-tariff-configuration.md#cumparegliar-vossa-selecziun-cun-elcom). | Na |
| **Gestiunari da la rait** | Num dal gestiunari da la rait da distribuziun (VNB) | Na |
| **URL da la datoteca da tariffas** | Adressa nua ch'il gestiunari da la rait publitgescha las tariffas en ina furma legibla da maschinas (art. 7b OPrEl). Il text d'agid finescha cun il link [Ir a l'import da tariffas](07-tariff-configuration.md#importar-tariffas-dal-gestiunari-da-la-rait). Il link avra la pagina **Tariffas**, nua che Vus pudais tscherner **Importar dal gestiunari da la rait**. Sche Vus avais mo il dretg da leger, na vesais Vus betg il link. | Na |
| **Punct da colliaziun cun la rait** | Punct da colliaziun / identificaziun EAN | Na |

> **Cussegl:** Endatai il **Numer postal**. openZEV propona il gestiunari da la rait
> cumpetent tenor il register uffizial da l'ElCom. Cliccai sin la proposta per emplenir il champ
> **Gestiunari da la rait**. Sche l'URL da la datoteca da tariffas è registrada, po openZEV
> proponer d'emplenir er il champ **URL da la datoteca da tariffas**. Per survegnir questa
> proposta sto **Testar questa URL** l'emprim confermar che l'adressa maina propi ad ina
> datoteca da tariffas. Ils gestiunaris spostan mintgatant la datoteca senza actualisar
> l'inscripziun tar l'ElCom. Perquai na memorisescha openZEV mai automaticamain ina proposta
> betg controllada e na surscriva mai in'adressa che Vus avais gia endatà.

### Register «Persunas ed access»

**Persunas ed access** mussa sin ina pagina cun tgi che la cuminanza ha da far e tge che mintga
persuna dastga far en openZEV en la medema lingia: sch'ella administrescha la cuminanza, dastga mo
leger u n'ha nagin access, cun ils buttuns per midar. Guardai sut **Rollas**, **Squadras** e
**Ulteriuras persunas**. Persunas cun dretg d'invista pon leger il tab. Mo administraturs ed admins
da la plattafurma pon guardar qua glistas da commembers da la squadra u midar ils access.

![Register «Persunas ed access»](../screenshots/06d-zev-people.png)

#### Rollas

Mintga rolla posseda ina data da partenza (e suenter sia fin ina data da fin), per che documents
numnian adina exactamain quella partida ch'era responsabla a la data decisiva:

| Rolla | Incumbensa | Data decisiva |
|---|---|---|
| **Emettent dal quint** | Quints, contracts e quints annuals derivan da questa partida: ses num e sia adressa stattan en il chau dal document, ed ella è retschavidra dal pajament sin il quint QR. Ses conto administrescha la cuminanza | Quint: ultim di da la perioda. Contract: data d'emissiun. Quint annual: 31 da december |
| **Represchentanza envers il gestiunari da la rait** | Agis per la cuminanza envers il gestiunari da la rait (VNB). Ses conto administrescha la cuminanza | — |
| **Proprietari da terren** | Proprietaris dals bains immobigliars u dals edifizis en la cuminanza — plirs, sch'ella s'extenda sur plirs bains immobigliars, sco usità tar in vZEV. Mintga proprietari da terren po vegnir collià cun [Edifizis](04-metering-points.md#edifizis) che tutgan ad el | — |

- **Midar l'emettent dal quint** e **Midar represchentanza** (**Fixar l'emettent dal quint** /
  **Fixar ina represchentanza**, uschè ditg che nagin n'ha la rolla) avran in formular per tscherner
  ina partida ed ina data. La rolla da la partida precedenta finescha il di avant. Quints da periodas
  precedentas numnan vinavant l'anteriur emettent dal quint ed in quint gia approvà na sa mida mai.
- **L'emettent dal quint ed il represchentant administreschan la cuminanza.** Uschè ditg ch'ina
  partida ha ina da questas rollas, posseda ses login — l'agen u quel da sia inscripziun da
  participant — access administrativ, inditgà en sia lingia (vesair [Access per
  lingia](#access-per-lingia)), e perda quel cun la fin da la rolla. Avant che vegnir valaivel numna
  ina conferma il login che survegn access u renda attent che nagin na survegn access, perquai che
  la partida n'ha nagin login. Ina midada che laschass enavos la cuminanza senza administraziun vegn
  refusada: dai l'emprim ad insatgi auter access administrativ. In participant senza pled-clav dovra
  in invit d'access avant l'attribuziun da la rolla; vesair [Conto da
  participaziun](11-roles-and-permissions.md#dar-in-conto-ad-in-participant).
- **Proprietaris da terren na survegnan nagin access** tras lur rolla. In proprietari da terren na vesa
  naginas datas d'auters participants.
- Senza emettent dal quint portan documents mo il num da la cuminanza. La pagina fa attent fin ch'in è fixà.
- **Agiuntar proprietari da terren** agiunta ina partida a partir d'ina data, opziunalmain cun il
  edifizi correspundent, **Fixar edifizis** / **Midar edifizi** en la lingia d'in proprietari da
  terren collia u mida la colliaziun (tscherner l'edifizi en il dialog, alura **Memorisar**) e
  **Terminar** dumonda suenter l'ultim di ed ina conferma. **Terminar** cumpara sco buttun u sut
  **⋯**, sche la lingia ha era acziuns d'access. Ina partida cun dus edifizis ha duas lingias da
  proprietaris da terren. Terminar ina rolla avant sia data da partenza l'allontanescha.
- La persuna per la quala vegn creà il ZEV, via l'autoregistraziun u l'assistent d'admin, è a
  partir da la data da cumenzament emettent dal quint e proprietari da terren. Ella administrescha
  il ZEV en sia rolla d'emettent dal quint. Tar in ZEV cun data da cumenzament posteriura survegn
  la persuna access administrativ fin a questa data per pudair endrizzar tut ordavant.

#### Access per lingia

Mintga persuna en il tab mussa ses access ad openZEV en l'atgna lingia:

- **Emettent dal quint e represchentanza** — il login che administrescha uschè ditg che la rolla
  exista, quest access sa mida cun la rolla. Tar in possessur senza login vegn quai remartgà e
  **Envidar** trametta in invit per endrizzar in conto cun dretgs d'administraziun.
- **Proprietaris da terren ed ulteriuras persunas** **Administrà en openZEV** (sur ina rolla),
  **Administraziun** u **Mo leger** cun login, u **Nagin access ad openZEV**. Senza access cliccai
  sin **Dar access** (u **Envidar**, sch'i n'exista anc nagin login — l'invit va a l'adressa dad
  e-mail memorisada): in dialog s'avra cun la persuna preselecziunada e dumonda suenter il stgalim
  (**Administraziun** u **Mo leger**) ed opziunalmain ina data finala. En cas d'in access existent
  porscha il menu **⋯** en la lingia **Midar sin «Administraziun»** / **Midar sin «Mo leger»** (la reducziun dals dretgs
  pretenda ina conferma), **Trametter danovamain l'invit** per invitaziuns anc betg acceptadas sco er **Privar da
  l'access** suenter conferma.

Ina midada dal stgalim mantegna las datas da partenza e da finiziun planisadas. Per anticipar in
start futur tscherni **Cumenzar oz** en il menu **⋯** e confermai.

**Invitaziun averta** marchescha in login anc betg endrizzà. En in ZEV ha adina almain ina persuna
dretgs d'administraziun tras in dretg d'access u ina rolla, nun ch'in admin deactiveschia quest
conto. openZEV refusa d'allontanar questa ultima persuna u da limitar ses dretgs a l'invista.
El refusa er mintga autra acziun che privass la cuminanza da l'ultima persuna cun dretgs
d'administraziun, per exempel terminar u surdar la rolla d'emettent dal quint, separar il conto
dal participant ch'emetta il quint, stizzar quest participant u stizzar il conto. Dai l'emprim
ad insatgi auter l'access administrativ. Avant che allontanar Voss agen access administrativ, verifitgai ch'ina
autra administraziun possia s'annunziar. En cas che Vus avais envidà quella, spetgai fin ch'ella
accepta. Mintga midada vegn registrada en il protocol d'audit dal ZEV.

#### Access da la squadra

1. Avri [il link da la squadra](11-roles-and-permissions.md#squadras) ed examinai la cuminanza tschernida. Ubain
   tscherni sut **Ulteriuras persunas** l'acziun **Dar access → Squadra** e tscherni la squadra u
   inseri il link.
2. Tscherni **Mo leger** u **Administraziun** ed ina durada. Per in'administraziun d'immobiglias
   tschernis Vus **Tenor rolla d'organisaziun** e tschernis l'organisaziun. Commembers
   administreschan la cuminanza alura adina, sche questa organisaziun è emettent dal quint u
   represchentant, inclusiv ils temps d'uffizi futurs.
3. Tscherni **Trametter l'offerta**. Dumandai l'admin da la squadra d'acceptar la purschida sut **Conto →
   Squadras** fin la data inditgada. I na vegn betg tramess in e-mail. Uschè ditg che l'offerta n'è betg anc acceptada
   pudais Vus **Retrer l'offerta**.

Cun l'acceptaziun vala l'offerta per **tut ils commembers actuals e futurs**. Cliccai sin il dumber da
commembers per vesair tgi che ha access. As fidai ch'ils admins da la squadra decidan tgi che dastga
vesair las datas persunalas dals cussadents.

Ina midada dal stgalim d'ina approvaziun mantegna las datas planisadas. Ina classificaziun pli auta
u ina partenza pli tempriva da la squadra pretenda ina nova acceptaziun. **Midar sin «Mo leger»** e
**Privar da l'access** fan immediat effect. **Separar la squadra** terminescha mo la colliaziun da
l'organisaziun e mantegna las rollas da l'organisaziun. Sche pliras funtaunas sa cruschan,
allontanescha **Terminar l'access da la squadra** ellas communablamain. Las autorisaziuns ed ils access
persunals sur autras squadras restan.

#### Ulteriuras persunas

**Ulteriuras persunas** enumerescha contacts che n'èn betg participants per exempel
in'administraziun d'immobiglias che represchenta la cuminanza sco era tut ils auters cun access: in
participant cun access mo per leger u in login agiuntà per e-mail (p.ex. Contabilitad). **Agiuntar
contact** fa in contact (ina persuna u in'organisaziun cun persuna da contact); il rispli en la
lingia al elavura ed in contact senza rolla e senza access po vegnir allontanà via il simbol dal
chanaster da palpiri **Stizzar** en la lingia. Cur che Vus tschernis la partida per ina rolla,
pudais Vus crear immediatamain in nov contact cun **Nov contact…**.

**Dar access** en il chau avra il medem dialog. Per agiuntar insatgi tscherni ina **Partida da la
cuminanza** u endatai in'**adressa dad e-mail**, tscherni **Administraziun** u **Mo leger** ed
opziunalmain in ultim di. Tgi che posseda gia in login openZEV, survegn immediat access ed ina
communicaziun per e-mail. Tut ils auters survegnan in e-mail d'invit per crear in conto. Per ina
partida vegn l'invit tramess a sia atgna adressa dad e-mail. Il nov login tutga lura a questa partida.

### Register «Facturaziun e pajament»

![Configuraziuns da facturaziun e da pajament](../screenshots/06b-zev-billing-settings.png)

Il tab posseda trais secziuns.

#### Quints

| Parameter | Intent | Necessari |
| --- | --- | --- |
| **Interval da facturaziun** | Frequenza da la facturaziun (guardar sutvart) | Gea |
| **Lingua dals quints** | Lingua dals PDFs (de/fr/it/rm/en). Tar ils quints en rumantsch grischun resta la part da pajament QR en tudestg. | Gea |
| **Termin da pajament (dis)** | Dumber da dis da la data dal quint fin a la scadenza (standard 30, 1–365). La data dal quint è il di che Vus l'approvais. | Gea |
| **Prefix dal numer dal quint** | Prefix per numers da quints (standard: `INV`); 1–10 bustabs gronds, cifras u stritgs | Na |
| **Prefix dals numers da nota da credit** | Prefix per numers da nota da credit | Na |
| **Inditgar periodas da tariffa separadamain sin il quint** | Mussar mintga stgalim da pretsch d'ina tariffa da plirs stgalims sco atgna lingia (guardar [sutvart](#periodas-da-tariffa-sin-il-quint)) | Na |
| **Code QR per participants sin il quint** | Stampar in code QR che avra il quint online (vesair [sutvart](#access-per-ils-participants-sur-il-quint)) | Na |

#### Destinatur dal pajament

| Parameter | Intent | Necessari |
| --- | --- | --- |
| **Num da banca** | Referenza interna per il conto da pajament (na vegn mai stampà) | Na |
| **IBAN da banca** | Conto sin il qual il participant paja. Senza l'IBAN na cuntegnan ils quints naginas datas da pajament e nagina part da pajament QR. In IBAN nunvalaivel vegn marcà sper il champ ed impedescha da memorisar | Na |

Tar in IBAN ordinari da la Svizra u dal Liechtenstein stampa **Far ina referenza da pajament per quints
novs** ina referenza RF sin la part da pajament QR per pudair attribuir pli facilmain ils pajaments
als quints. Questa opziun è activada sco standard tar novs ZEV. ZEV existents mantegnan lur configuraziun.

In QR-IBAN dovra adina ina referenza QR (QRR). Sche Vossa banca As dat in prefix da sis cifras, al
endatai cun las nullas a l'entschatta.

Suenter ina midada da l'emettent dal quint u dal conto da banca controllais Vus sut **Survista**,
sche sbozs ston vegnir generads da nov avant l'approvaziun.

Ina referenza structurada pretenda omaduas adressas avant che approvar. Elavurai l'adressa da
l'emettent dal quint sut **Persunas ed access** e quella dal retschavider en l'unitad da datas dal
participant.

#### TPV ed arrundaziun

| Parameter | Intent | Necessari |
| --- | --- | --- |
| **Tractament da la TPV** | Co che la TPV vegn applitgada per la facturaziun dals participants (guardar [sutvart](#configuraziun-da-la-tpv)) | Na |
| **Numer da la TPV** | IDI svizra — vegn mo mussà, sch'il tractament da la TPV è *Suttamess a la TPV* | En cas d'obligaziun |
| **Arrundaziun dals imports** | Arrundar ils imports per participants sin 5 raps (vesair [sutvart](#arrundaziun-sin-5-raps)) | Na |

#### Numeraziun dals documents

Ils numers dal quint e dal contract da participaziun vegnan attribuids automaticamain. Ils dumbraders da quests numers na pon vegnir reinizialisads ni sur las configuraziuns ni sur l'API da standard.

### Register «Documents ed e-mails»

Trais parts:

- **E-mail da facturaziun** — Object e text da l'e-mail ch'accumpogna mintga quint (guardar [Models
  dad e-mail](#models-dad-e-mail) sutvart). Fin che Vus n'als adattais betg, vegn il text furnì duvrà
  en la lingua da facturaziun da la cuminanza.
- **PDF dal contract** — Champs da text liber che cumparan en il contract da participaziun dals participants:

  | Parameter | Intent |
  | --- | --- |
  | **Infurmaziuns davart la tariffa locala** | Cundiziuns da text liber per la tariffa locala |
  | **Remartgas supplementaras al contract** | Text supplementar per il contract da participaziun |

- **Notizias** — Vossas atgnas notizias davart la cuminanza. Ellas na cumparan sin nagin document.

### Interval da facturaziun

Tscherni quant savens che quints vegnan fatgs:

- **Mensil** — In quint per mais
- **Trimestrial** In quint per 3 mais
- **Semestrial** — In quint mintga 6 mais
- **Annual** — In quint per onn

> **Cussegl:** mensil è il pli usità per cuminanzas; annual è adattà per cuminanzas pli pitschnas u
> cooperativas cun quint annual.

### Configuraziun da la TPV

Sut **Tractament da la TPV** pudais Vus tscherner tranter trais opziuns.

- **Betg suttamess a la TPV** (standard) — openZEV applitgescha exactamain ils pretschs che
  Vus avais endatà. Il quint na cuntegna nagina lingia da TPV. Tscherni questa opziun sch'ils
  pretschs èn gia ils imports finals per ils participants.

- **Suttamess a la TPV** — endatai Voss **Numer da la TPV** (format UID) e dumandai in admin
  da configurar las tariffas da la TPV sut [Plattafurma → Configuraziun →
  TPV](14-admin-console.md#configuraziuns-da-la-tpv). openZEV applitgescha la tariffa valaivla
  sin las prestaziuns dal ZEV per il participant. Vesair ils [exempels da
  facturaziun](08-billing-allocation-explained.md#arrundaziun-e-tpv).

- **Betg suttamess a la TPV – includer la TPV en ils pretschs** — questa opziun è adattada
  per in ZEV pitschen che n'è *betg* suttamess a la TPV, ma che **paja al gestiunari da la rait
  ina TPV ch'el na po betg deducir sco taglia precedenta**. Endatai ils pretschs nets,
  exactamain sco ch'il gestiunari da la rait als publitgescha. Er [l'import da las
  tariffas](07-tariff-configuration.md#importar-tariffas-dal-gestiunari-da-la-rait) surpiglia
  ils pretschs nets. Tar la facturaziun agiunta openZEV la TPV valaivla als pretschs da
  l'energia da la rait, da l'utilisaziun da la rait, da las contribuziuns e da la mesiraziun.
  Ils pretschs per l'electricitad locala (solara) e per l'alimentaziun restan nunmidads.
  En mintga categoria da tariffa vegn in pretsch d'alimentaziun negativ mess a quint al
  producent tenor la tariffa netta. In emettent betg suttamess a la TPV na dastga betg
  inditgar quella separadamain. Ils imports facturads èn dentant bruts, uschia che Vus
  pudais adossar als participants ils custs dal gestiunari da la rait. Per Vossa contabilitad
  vegn registrada per mintga quint la TPV cumpigliada en ils pretschs.

  Per che quai fetschia effect, sto in admin tuttina configurar la tariffa da la TPV, senza tariffa
  valaivla vegnan ils pretschs quintads senza midadas.

Sch'i n'è activa nagina tariffa da la TPV per ina perioda da quint, vala en mintga modus standard **0 %**.

### Arrundaziun sin 5 raps

En Svizra na datti nagina munaida sut 5 raps. Sche Vus tschernis *Arrundar sin 5 raps* sut
**Arrundaziun dals imports**, vegnan ils imports ch'èn da pajar arrundads sin ils proxims CHF 0.05:

- **Total dal quint**,
- **import avert** suenter ch'ina nota da credit è vegnida scuntrada cun il quint, e
- mintga **Nota da credit**.

In pajament net ad in producent (in total negativ) vegn arrundà tuttina.

Posiziuns e TPV restan exact sco calculà. La differenza (maximalmain CHF 0.02) cumpara sco atgna
lingia **Arrundaziun** sin quint e nota da credit, uschia che la TPV na vegn mai calculada sin questa differenza. La
part da pajament QR ed ils pajaments dovran l'import arrundà. L'arrundaziun è deactivada sco standard.
Ina midada pertutga mo quints e notas da credit fatgas en l'avegnir.

### Periodas da tariffa sin il quint

Ina tariffa po cuntegnair plirs stgalims da pretsch — tariffa auta e bassa, ina tariffa da fin
d'emna u in auter pretsch d'enviern. Tenor standard cumpara ina tala tariffa sin il quint sco **ina
lingia** cun la media dals pretschs ponderada tenor il consum dal participant en mintga stgalim.

Questa media na correspunda betg ad ina tariffa publitgada. Ella sa differenziescha era da persuna tar
persuna: tgi che lava la notg survegn ina valur pli bassa ch'il vischin per la medema tariffa. Nagin
na po controllar il quint directamain cun il fegl da tariffas ch'el ha survegnì.

Activai **Inditgar periodas da tariffa separadamain sin il quint** e mintga nivel utilisà survegn
in'atgna lingia cun sia atgna tariffa:

```
Utilisaziun da la rait – HT (tariffa auta)  412.0000 kWh × 0.28400   117.01
Utilisaziun da la rait – NT (tariffa bassa) 638.0000 kWh × 0.19100   121.86
```

Ils stgalims sa numnan tuttina sco en Voss contracts da participaziun, uschia che tuts dus documents
correspundan.

Il quint custa en omadus cas exact tuttina bler. La summa d'ina tariffa vegn l'emprim calculada e
lura repartida sin sias lingias da stgalim, mai viceversa. Ina tariffa cun mo in stgalim na vegn mai
repartida.

Taxas fixas mensilas ed annualas n'èn betg pertutgadas: ellas n'han nagins stgalims. Medemamain betg
tariffas d'energia procentualas, da las qualas il pretsch deriva da la tariffa da la rait empè d'in
agen stgalim.

La midada vala mo per quints che Vus **generais a partir dad ussa**. Ils quints existents
restan senza midadas. Per surpigliar la nova preschentaziun, generai els da nov. Quai è
pussaivel mo uschè ditg ch'els èn anc sbozs.

### Access per ils participants sur il quint

Activai **Code QR per participants sin il quint** sut **Configuraziun → Facturaziun e pajament** per
agiuntar in segund code QR a quints creads da nov. Questa opziun è deactivada sco standard. PDFs
existents restan tals e quels.

**Avant che Vus dais ora links reals**, supplitgai l'operatur d'empruvar in link da quint da test.
Pagina, detagls dal quint, diagrams e PDF portan il secret en la URL. La dumonda per in link
d'annunzia trametta el en il request-body. Controllai che proxys, logs d'applicaziun e tools da
monitoring laschian davent u mascrian il secret er en cas da dumondas betg reussidas. Tgi che chatta
in link valaivel en in log, po utilisar quel.

Il code d'access cumpara sin la pagina da detagl, separà dal code da pajament QR. Quints da taxas
puramain senza consum e quints da participants anonimisads n'han nagin code d'access.

**Mintga persuna cun ina copia dal code po avrir quest quint senza s'annunziar.** Ella vesa l'import,
stadi da pajament, posiziuns, consum e diagrams e po telechargiar il PDF, sche avant maun. Ella na
po betg midar il quint e betg avrir auters quints. Il link n'ha nagina data da scadenza.
Sche Vus deactivais la cuminanza u l'access dals participants als quints, resta il link bloccà uschè
ditg che la funcziun respectiva è deactivada. Per bloccar permanentamain in code gia partì,
[revocai il link](09-invoice-management.md#links-daccess-per-ils-participants) avant che reactivar l'access.

**Quint sco PDF** avra la copia consegnada, sch'ella è disponibla, uschiglio il PDF memorisà tar il
quint. Sche nagina da las duas copias n'è disponibla, zuppa la pagina il link per telechargiar.

Cun **Trametter il link d'annunzia** dumandais Vus per il participant in link d'annunzia che po
vegnir duvrà ina suletta giada. openZEV trametta el mo a
l'adressa memorisada e mo sch'il conto po utilisar links da participants. La pagina dat en omadus cas
la medema resposta. Sche l'autentificaziun a dus facturs è activada, sto quella vegnir terminada
avant che avrir il portal.

### Models dad e-mail

**Administraturs dal ZEV** pon adattar models da quints dad e-mail sut **Endrizzar → Configuraziun →
Documents ed e-mails**:

![Configuraziuns davart documents ed e-mails](../screenshots/06c-zev-documents-settings.png)

- **Lingia da tema** — Object da l'e-mail tramess cun quints
- **Text da l'e-mail** — Text dal messadi cun il PDF dal quint en agiunta

Omadus champs sustegnan tegnaplazzas sco `{invoice_number}`, `{zev_name}`, `{participant_name}`,
`{period_start}`, `{period_end}`, `{total_chf}` e `{amount_due_chf}`. La survista cumpletta chattais
Vus sut [Configurar ils e-mails → Models dad e-mail](10-email-configuration.md#models-dad-e-mail).

Tema e text pon ertar independentamain in da l'auter il model da la plattafurma u utilisar Voss agen
text. Voss badges mussan la tscherna memorisada; **Midadas betg memorisadas** marchescha ina midada
prenotada. **Duvrar il standard da la plattafurma** fa effect pir suenter **Memorisar**. Detagls
chattais Vus sut [Configurar ils e-mails](10-email-configuration.md#models-dad-e-mail).

Sch'in model cuntegna in tegnaplazza nunvalaivel, croda il sistem automaticamain enavos sin il standard.

Ulteriurs detagls davart la spediziun d'e-mails chattais Vus sut [Configurar ils
e-mails](10-email-configuration.md). Models da standard per admins en tut il sistem èn descrits sut
[Plattafurma → Models → Models dad e-mail](14-admin-console.md#models-dad-e-mail).

## Controlla da l'access

L'access ad in ZEV vegn attribuì per cuminanza:

| Relaziun | Access |
| --- | --- |
| **Admin** | Access global a tut ils ZEV, contos e configuraziuns |
| **Administraziun** | Administraziun operativa cumpletta da quest ZEV (tgi che l'ha fatg, l'administrescha sco emettent dal quint) |
| **Invista (mo leger)** | Legia datas da cuminanza e po chargiar giu rapports ed archivs da transfer. ZIPs da datas da participants pretendan access administrativ. |
| **Participants** | Access da lectura sin atgnas datas da mesiraziun e quints |

Tgi che dastga administrar u consultar in ZEV, fixais Vus en [Register «Persunas ed
access»](#register-persunas-ed-access).

Admins administreschan contos d'utilisaders sut **Plattafurma → Contos**.

Participants vesan automaticamain mo lur atgnas datas da mesiraziun e quints (access che sa referescha al ZEV).

## Suveranitad e protecziun da las datas

- Tut las datas da mesiraziun èn limitadas al ZEV. Ils participants na vesan naginas valurs mesiradas
  d'auters participants
- Quints èn visibels mo per il retschavider sco er per l'administraziun e per l'invista da la cuminanza
- Admins han access da lectura global per surveglianza e compliance

## Administrar plirs ZEV

Sche Vus avais plirs ZEV:

1. **Eleger il ZEV:** la cuminanza tschernida stat sin mintga pagina sur il titel da la pagina, cliccai
   sin il num (tar pli ch'ina cuminanza cun frizza pitschna) e tscherni in'autra da la glista.
   Paginas da plattafurma (`/admin/*`) mussan là enstagl **Administraziun da la plattafurma**.
   Midai sur **Plattafurma → Survista → ZEV → Administraziun** ad in ZEV.
2. **Mintga ZEV è independent:** tariffas, participants e quints èn separads in da l'auter
3. **In conto, pliras cuminanzas:** in conto po administrar u consultar plirs ZEV e sa participar
   ad auters; la glista davos il num communabel mussa mintgin cun Vossa relaziun cun quel

## Proxims pass

- **Agiuntar participants:** [Administrar ils participants](03-participant-management.md)
- **Configurar ils puncts da mesiraziun:** [Puncts da mesiraziun](04-metering-points.md)
- **Importar valurs mesiradas:** [Importar datas da mesiraziun](05-metering-import.md)
- **Installar tariffas:** [Configurar las tariffas](07-tariff-configuration.md)
- **Endrizzar la spediziun dad e-mails:** [Configurar ils e-mails](10-email-configuration.md)
