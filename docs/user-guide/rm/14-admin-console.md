# Administrar la plattafurma

Admins pon avrir en la trav laterala **Plattafurma**. Questas paginas pertutgan tut las cuminanzas.
Per lavurar vinavant en ina cuminanza tscherni **Survista → ZEV → Administrar**. openZEV tegna
endament Vossa selecziun precedenta.

![Dashboard d'admin](../screenshots/10-admin-dashboard.png)

- **Survista** (`/admin`) — Survista · ZEV · Quints · Pretschs dinamics · Protocols d'audit · Integritad dal sistem
- **Contos** (`/admin/accounts`) — Utilisaders · Tokens e clavs
- **Models** (`/admin/templates`) — Models PDF · Models dad e-mail
- **Configuraziun** (`/admin/system-settings`) — Configuraziuns regiunalas · Funcziuns · OAuth ·
  Segirezza · Protecziun da datas · TPV · Copias da segirezza

Las adressas existentas `/admin/zevs` e `/admin/invoices` avran ils tabs adattads sut survista.
Rutas pli veglias (`/admin/audit-logs`, `/admin/api-keys`, `/admin/pdf-templates`,
`/admin/email-templates`) mainan vinavant al tab dal Hub respectiv.

Infurmaziuns generalas davart la rolla chattais Vus sut [Rollas e dretgs d'access](11-roles-and-permissions.md).

**Survista** mussa summas sur tut las cuminanzas. Mintga status da quint mussa dumber e cumpart da
tut ils quints, inclusiv quels stornads. La statistica dad e-mail dumbra mintga emprova
separadamain. **Consegna betg clera** cumpara, sche almain in'emprova pudess esser arrivada senza
conferma. Avri **Quints** per singulas unitads da datas u **Integritad dal sistem** per controllar
problems da distribuziun dad e-mails.

En las glistas per ZEV, contos, purschiders dad OAuth e tariffas da TPV stat il rispli per
**Modifitgar** ed il chanaster da palpiri per **Stizzar**, nua ch'i vegn purschì da stizzar.
Nizzegiai **⋯** per ulteriuras acziuns.

## Administraziun dals ZEV

1. Avri **Plattafurma → Survista → ZEV**
2. La glista mussa tut ils ZEV cun num, tip, persuna responsabla e status. In badge **IBAN manca u
   è nunvalaivel** marchescha ils ZEV senza IBAN valaivel. Per quels na pudais Vus anc betg
   crear quints QR pajabels. Il badge inditgescha mo il status da l'IBAN. El na di nagut davart
   la configuraziun generala u la prontezza da la perioda per la facturaziun.
3. Cliccai sin **Administrar** en ina lingia per midar en il champ da lavur da quest ZEV.
   openZEV tscherna il ZEV ed avra sia survista.

### Crear in ZEV (cun assistent per la persuna responsabla)

Creai in ZEV ed attribui in conto nov u existent a sia administraziun.

![Admin Administraziun ZEV](../screenshots/15-admin-zevs.png)

1. Cliccai sin **Nov ZEV**
2. **Pass 1** — Endatai las indicaziuns dal ZEV (num, data da partenza, tip, interval da facturaziun e.u.v.).
3. **Pass 2** — Endatai las indicaziuns da la persuna responsabla (num, adressa, e-mail) u
   tscherni **Conto existent** per designar sco persuna responsabla insatgi che ha gia in conto. Tscherni in conto senza dretgs d'admin cun ina metoda d'annunzia independenta u cun in invit avert. La part dal pajament
   tutga tar questa persuna, perquai che sia inscripziun da participant furnescha il num e l'adressa
   dal retschavider dal pajament sin quints QR. Sche Vus vulais, endatai **Num da banca** e **IBAN
   da banca** dal conto da destinaziun. Senza IBAN restan il badge **IBAN manca u è nunvalaivel** e
   l'avertiment QR sin la survista fin che Vus cumplettais ils champs sut **Endrizzar →
   Configuraziun → Facturaziun e pajament**.
4. **Pass 3** — Endrizzai almain in punct da mesiraziun per la persuna responsabla
5. **Pass 4** — Controllai e cliccai sin **Crear in ZEV**

openZEV creescha la cuminanza, in'inscripziun da participant per l'emettent dal quint ed ils puncts da
mesiraziun inditgads. Il conto da l'emettent dal quint po administrar la cuminanza.

Tar in **nov conto** copiais Vus il pled-clav temporar che vegn mussà a la fin ina giada ed al
surdais a la persuna responsabla; ella tscherna ses agen tar l'emprima annunzia. In **conto
existent** mantegna il num e l'adressa dad e-mail e na survegn nagin pled-clav temporar. In invit avert
sto vinavant vegnir acceptà. Sche openZEV protegia in conto per l'emprima giada per l'access
administrativ, mantegna openZEV las metodas d'annunzia independentas dal conto, allontanescha datas d'access endrizzadas sur
links da participants, terminescha sesidas e revochescha clavs API, [tokens per ils pretschs
da l'electricitad](23-price-feed.md) e links d'annunzia da participants.

Admins pon er crear in ZEV vid sur l'API (senza assistent). Nagin n'al administrescha fin
ch'in admin dat access sut **Endrizzar → Configuraziun → Persunas ed access**.

En la glista dals ZEV vesais Vus sut **Emettent dal quint** tgi che emetta ils quints e contracts da mintga cuminanza.

## Funtaunas da pretschs dinamicas

**Plattafurma → Survista → Pretschs dinamics** (`/admin/dynamic-sources`) è la consola da manaschi
per funtaunas da tariffas dinamicas. Questas funtaunas furneschan las retschas da pretschs per
intervals da 15 minutas descrittas en il chapitel
[Configurar las tariffas](07-tariff-configuration.md#tariffas-dinamicas). Ina funtauna è
**globala**. Ella na tutga betg ad in singul ZEV. Tut las cuminanzas che dovran il medem product
dal gestiunari da la rait partan ina suletta consultaziun.

![Admin funtaunas da pretschs dinamicas](../screenshots/17b-admin-dynamic-sources.png)

Duvrai **Nova funtauna** en la glista vida per l'emprima funtauna. Uschespert ch'ina exista, cumpara
la medema acziun sur la tabella. Sche la consultaziun è ida a mal, cumpara in dumbrader sur la
glista pertutgada. La tabella mussa mintga funtauna cun versiun da protocol, cumponenta u product facturà, status da consultaziun, ultima consultaziun, dumber da puncts memorisads ed utilisaziun.
**Utilisaziun sur l'entira plattafurma** dumbra mintga versiun da tariffa che dovra la funtauna,
inclusiv pretschs da referenza da quartal. Mintga cuminanza quinta ina giada, era tar pliras
versiuns. Cliccai sin il titel da la colonna per ordinar las lingias en successiun descendenta tenor il dumber total.

Or dals detagls d'ina tariffa avra **Avrir funtauna en l'administraziun da la plattafurma** quest
tab filtrà sin questa funtauna. **Mussar tut las funtaunas** turna tar la glista cumpletta. Il
filter resta activ er suenter avair chargià da nov la pagina. En cas che la funtauna manca cumpara in'explicaziun ed il medem
buttun. Ils dumbraders d'utilisaziun valan per l'entira plattafurma.

Il dialog **Mussar il protocol da las consultaziuns** collia cun **Mussar activitads da la funtauna**, quai
che avra il tab d'audit da la plattafurma cun il tip da destinaziun e l'ID da destinaziun emplenids
ordavant. Quests filters restan activs er suenter avair chargià da nov la pagina. **Reinizialisar ils filters** als allontanescha
senza stizzar auter context da segnapaginas. Sche l'activitad na po betg vegnir chargiada, utilisai
**Empruvar anc ina giada**. In'actualisaziun betg gartegiada tegna visibel ils ultims eveniments
chargiads cun in avertiment.

Il menu da mintga lingia porscha:

- **Mussar pretschs** — la cronologia dals pretschs consultads per mintga interval: diagram da temp, tabella d'intervals,
  statistica da min/max/media, dumber da pretschs negativs ed eventualas largias.
- **Mussar il protocol da las consultaziuns** — eveniments d'audit mo per questa funtauna (resultats da
  consultaziuns, elavuraziuns ed acziuns destructivas).
- **Consultar ussa** / **Consultar ils pretschs istorics disponibels** — metta en la colonna da
  spetga in'actualisaziun immediata u la consultaziun da tut ils pretschs anteriurs anc disponibels.
  **Consultar ils pretschs istorics disponibels** cumpara mo sch'il punct final sustegna dumondas
  per pretschs istorics d'ina perioda determinada.
- **Reexaminar las funcziuns** controlla danovamain il punct final, en spezial sch'el sustegna
  dumondas per pretschs istorics d'ina perioda determinada, senza midar l'URL, la versiun dal
  protocol u il product. Quai è nizzaivel sch'il punct final
  era temporarmain vid tar la creaziun.
- **Modifitgar** modifitgescha il num da visualisaziun da la funtauna. Il punct final, la versiun da
  protocol ed il product na sa laschan betg midar directamain; creai empè da quai ina nova funtauna,
  per che duas retschas da pretschs sut in num na vegnian mai maschadadas.
- **Stizzar pretschs consultads** stizza ils pretschs memorisads, ma mantegna la funtauna.
  Tar la proxima consultaziun planisada vegnan ils pretschs puspè chargiads.
- **Stizzar funtauna** allontanescha la funtauna cun tut ses pretschs. Uschè ditg ch'ina
  tariffa dovra la funtauna, è l'acziun deactivada e marcada cun **anc en diever**.

Per confermar mintgina da las duas acziuns da stizzar stuais Vus endatar danovamain il num da
visualisaziun da la funtauna. Omaduas vegnan refusadas durant ina consultaziun da la funtauna.
Vus na pudais er betg stizzar ils pretschs sch'in quint betg stornà è vegnì calculà cun ina
tariffa colliada. Ils pretschs consultads servan sco cumprova per il quint.

<span id="system-settings"></span>

## Configuraziun

Configuraziuns regiunalas da visualisaziun, interrutturs da funcziuns, purschiders dad OAuth e tariffas da
TPV èn resumads sut **Plattafurma → Configuraziun**.

Configurai las copias da segirezza sut **Plattafurma → Configuraziun → Copias da segirezza**.
Vesair [Copias da segirezza](18-backups.md).

### Regiunal

Configurai ils formats regiunals per la data e l'ura sut **Plattafurma → Configuraziun → Configuraziuns regiunalas**:

![Configuraziuns regiunalas](../screenshots/12-admin-regional-settings.png)

- **Format da data curt** — Indicaziun cumpacta da la data (p.ex. `DD.MM.YYYY`)
- **Format da data lung** — Indicaziun detagliada da la data (p.ex. `D MMMM YYYY`)
- **Format da data/ura** — Indicaziun cumbinada da la data e da l'ura

> **Avis:** La ruta pli veglia `/admin/settings/regional` maina vinavant qua.

### Funcziuns

Ils interrutturs da funcziuns vegnan administrads sut **Plattafurma → Configuraziun → Funcziuns**. Vesair
[Interrutturs da funcziuns](#interrutturs-da-funcziuns) sutvart.

### OAuth

Configurai ils purschiders d'annunzia externs dad OAuth sut **Plattafurma → Configuraziun → OAuth**:

- **Slug dal purschider** — identificatur en minusclas (p.ex. `github`)
- **Num da visualisaziun** — num inditgà sin la pagina d'annunzia
- **ID dal client / Secret dal client** — datas d'access dal purschider. Suenter il memorisar na
  vegn il secret mai pli mussà. Endatai el cura che Vus creais il purschider. Laschai vid
  il champ cura che Vus modifitgais il purschider per mantegnair il secret.
- **URLs d'autorisaziun / token / userinfo** — URLs dals puncts finals dal purschider
- **URL da renviament** — URL da callback registrada tar il purschider (p.ex.
  `https://app.example.com/api/v1/auth/oauth/callback/github/`). La via d'access sto utilisar
  `/api/v1/auth/oauth/callback/<slug>/`: Il cookie da colliaziun dal navigatur vala per
  `/api/v1/auth/oauth/callback/`, uschia ch'in reverse proxy che mida quest prefix impedescha la
  spediziun e l'annunzia cun `invalid_state` fa naufragi.
- **Scope** — Scopes OIDC separads da spazis vids (standard: `openid email profile`)
- **Activ** — interruttur per activar/deactivar il purschider

Per crear contos e per identifitgar contos existents tras l'adressa dad e-mail sto il purschider
per standard returnar `email_verified: true`. **Admetter contos novs senza l'indicaziun email_verified** lubescha novs contos, sch'in purschider fidà verifitgescha che l'adressa dad e-mail tutga
a la persuna, ma lascha davent questa indicaziun. Laschai deactivada l'opziun, sche quai n'è betg
segirà. In `false` explicit vegn adina refusà e l'opziun n'activescha mai l'attribuziun dad e-mail
a contos existents. Ils utilisaders pon enstagl l'emprim s'annunziar per e-mail
e colliar il purschider sin la pagina dal conto.

Utilisai las URLs HTTPS definitivas per tokens ed infurmaziuns d'utilisaders. openZEV refusa
renviaments, examinescha mintga adressa da mintga punct final e sa collia directamain cun in'adressa
examinada. El controllescha il certificat TLS cun il num da host dal purschider. Il manaschi
productiv pretenda sco standard adressas publicas.

**En cas d'upgrades:** Questas reglas pon impedir la creaziun da novs contos tar purschiders che
na furneschan betg l'indicaziun da verificaziun. Ellas pon er impedir l'annunzia sur puncts finals
privats, puncts finals HTTP u puncts finals cun renviament. Identitads gia colliadas na dovran
betg l'examinaziun da provisiunament, dovran dentant vinavant puncts finals
cuntanschibels e permess. Avant che far l'upgrade controllai las URLs HTTPS definitivas e l'opziun
da confidenza e verifitgai ch'in admin possedia in login alternativ che funcziuna. Per in purschider
privat fidà mettan Compose-Deployments `OAUTH_ALLOW_PRIVATE_HOSTS=True` en la datoteca `.env` da la versiun publitgada
(`backend/.env` tar builds dal code da funtauna). Helm dovra
`backend.extraEnv.OAUTH_ALLOW_PRIVATE_HOSTS: "True"`. L'opziun vala per tut ils purschiders e na
permetta nagin HTTP en il manaschi productiv.

Controllai las [configuraziuns per proxys per las colliaziuns vers l'exteriur](01-getting-started.md#proxys-da-partenza)
per ils hosts dals servetschs token e userinfo, er tar purschiders privats.

> **Avis:** Las rutas pli veglias `/admin/features`, `/admin/oauth` e `/admin/settings/vat` mainan
> vinavant al tab adattà da la pagina da configuraziun.

### Segirezza

Fixai sut **Plattafurma → Configuraziun → Segirezza**, sche mintga conto sto utilisar
l'autentificaziun a dus facturs e tge termin transitoric che vala. Vesair [Rollas e dretgs
d'access → Prescriver per tuts](11-roles-and-permissions.md#prescriver-per-tuts-administraturs).

Sche la directiva na po betg vegnir chargiada l'emprim, restan ils cumonds deactivads. Tscherni
**Empruvar anc ina giada** en il messadi d'errur per chargiar danovamain la directiva senza chargiar da nov
la pagina.

### Protecziun da datas

L'agiunta B dal [Contract da participaziun](03-participant-management.md#contract-da-participaziun) da
standard cuvra la commembranza, la mesiraziun e la facturaziun. Duvrai **Plattafurma →
Configuraziun → Protecziun da datas** per declerar co ch'il portal elavura datas per l'annunzia,
logs da segirezza ed eventuals servetschs externs. Tegnai omadus avis consistents. L'elavuraziun da
l'avis public lascha il contract senza midadas.

Numnai las persunas responsablas, il contact, l'intent ed il destinatur. Mintga persuna po leger
l'avis. Laschai davent datas dal conto e datas d'access.

Sche Vossa installaziun gira en Svizra, pudais Vus scriver: «Questa plattafurma vegn manada en
Svizra.» Controllai separadamain servetschs externs. Sche Vus transmettais datas persunalas a l'exteriur, numnai ils pajais da destinaziun e las garanzias u excepziuns applitgablas.

Registrai fin 4'000 segns da text simpel per lingua e cliccai sin **Memorisar**. Invitaziuns dovran la
lingua dal lectur, quints la lingua da quint. Sch'ina translaziun manca, tschertga openZEV en questa
successiun: englais, tudestg, franzos, talian e rumantsch grischun. Èn tut ils champs vids, vesan lecturs
che l'operatur n'ha anc betg publitgà in avis. Controllai mintga translaziun via **Avis davart la
protecziun da datas** en il pe da pagina d'annunzia u en il menu dal conto.

Sut **Quadrels da la charta dals edifizis** endatais Vus in model da HTTPS sco
`https://tiles.example.org/{z}/{x}/{y}.png` e l'indicaziun da la funtauna dal purschider. Subdomain
`{s}.` e suffix `{r}` èn opziunals. Las persunas cun dretg d'invista vesan l'URL; laschai davent clavs secretas. Il
purschider vesa l'adressa IP da la persuna che consulta la charta e la part da la charta ch'ella
guarda. Tscherni in purschider che permetta sper
OpenStreetMap in'indicaziun da la funtauna en text cler. Agens links e logos na vegnan betg
sustegnids.

Per restabilir la configuraziun da standard tscherni **Utilisar OpenStreetMap** per svidar omadus champs, lura **Memorisar**.
Chartas avertas surpiglian midadas tar la proxima actualisaziun da las preferenzas, chargiai da nov
la pagina dals participants per effect immediat.

Activai [Charta dals participants](03-participant-management.md#charta) sut **Funcziuns**. Sch'ella è
activa, trametta la tschertga automatica via, numer postal e lieu da l'edifizi independentamain dal
purschider da la charta ad OpenStreetMap Nominatim. **Localisar tenor l'adressa** trametta las medemas
datas era sche la charta è deactivada. Endatai coordinatas manualmain per evitar questa dumonda.
Na transmettai naginas datas persunalas u confidenzialas en
[dumondas al servetsch public Nominatim](https://operations.osmfoundation.org/policies/nominatim/).

### TPV

Configurai las tariffas da la TPV sut **Plattafurma → Configuraziun → TPV**. Vesair [Configuraziuns
da la TPV](#configuraziuns-da-la-tpv) per las periodas da validitad ed il proceder.

## Protocols d'audit

Il log d'audit registrescha las acziuns privilegiadas, relevantas per la facturaziun u destructivas.
Ins po mo agiuntar eveniments, betg midar u stizzar ils existents.

- **Plattafurma → Survista → Protocols d'audit** (`/admin/audit`) — ils admins vesan **tut ils**
  eveniments da l'entira plattafurma.
- **Endrizzar → Configuraziun → Log d'audit** (`/zev-settings/audit`) — ils admins da la plattafurma,
  l'administraziun dal ZEV e las persunas cun dretg d'invista vesan ils eveniments da la cuminanza
  tschernida. Las persunas cun dretgs d'administraziun u d'invista en in ZEV vesan mo las cuminanzas
  a las qualas ellas han access. Ellas na vesan ni eveniments globals ni quels d'autras cuminanzas. Qua na
  datti nagina selecziun da la cuminanza (ella suonda la selecziun sur il titel). La trav d'utensils
  porscha tschertga, categoria, actur, status e spazi da temp. (La ruta pli veglia `/audit-logs`
  maina qua vinavant.)

**Plattafurma → Survista → Protocols d'audit** porscha er ina selecziun da la cuminanza (ZEV) ed in
champ **Filters tecnics** per il tip d'acziun, il tip e l'ID da l'object. La tschertga
resguarda resumaziun, object e tip d'acziun senza resguardar il scriver grond/pitschen (fin 50 segns).
Tut ils filters da text valan cun **Enter** u cun bandunar il champ. Ina midada da cuminanza
sut **Endrizzar → Configuraziun → Log d'audit** svida la tschertga; il filter da cuminanza da la
plattafurma la mantegna. **Reinizialisar ils filters** sbitta il text betg finì. Vus pudais mo leger
ils eveniments. Sche Vus cuntanschais la limita per il dumber da dumondas, spetgai il temp inditgà.
Vesair [Limitas per il dumber da dumondas](16-api-keys.md#limitas-per-il-dumber-da-dumondas).
Avri in eveniment cun cliccar sin sia resumaziun u cun metter il focus sin ella e smatgar **Enter**
u la **tasta da spazi**. Ses detagls (temp, stadi, categoria, acziun, actur, destinaziun, IDs da las
dumondas e dals eveniments, motiv, midadas da champs e metadatas) cumparan en in spazi sper il log.
Sin fanestras ladas resta il log visibel sper ils detagls. Sin fanestras stretgas remplazzan ils
detagls il log fin che Vus als serrais cun **×** u **Esc**.

Il pli svelt arrivais Vus directamain dal conto qua: **Mussar activitad** en ina lingia sut
**Plattafurma → Contos → Utilisaders** avra il log d'audit prefiltrà sin quest conto.

Filtrai tenor conto e tip d'acziun `auth.login` per chattar annunzias reussidas. Metadatas mussan
metoda e segund factur. Conferma per e-mail, callbacks dad OAuth ed utilisaziun da links
protocolleschan eveniments separads. Per annunzias pli veglias po esser registrà mo in da quests eveniments.

Per chattar e-mails betg tramess per midar l'adressa dad e-mail, filtrai tenor tip d'acziun
`auth.email_change.failed` e status **Betg reussì**; las metadatas numnan `mail_failed`. Ils operaturs
duessan survegliar quests eveniments sco er ils logs d'errur per crear e trametter confermas da
registraziun ed eliminar las datas da registraziun betg pli necessarias. Las respostas publicas da
conferma na mussan aposta betg sch'ina spediziun è fallada. Endrizzai er in alarm per respostas
`503` pervia dal cache da registraziun betg disponibel.

### Telechargiar il log d'audit filtrà

Tscherni sut **Da** e **Fin** dis entirs dal chalender svizzer. Omaduas datas èn inclusas.
Sche necessari, laschai vid in dals dus champs da data. Applitgai Voss filters e tscherni
**Telechargiar JSON**. La datoteca cuntegna tut ils eveniments che correspundan als filters,
ils pli novs l'emprim. La vista da la cuminanza exportescha mo la cuminanza tschernida.
En la vista da la plattafurma tscherni er in ZEV.

Sche passa **5'000 eveniments** correspundan als criteris, scursani la perioda u duvrai
ulteriurs filters. openZEV na creescha nagina datoteca incumpletta. Uschè ditg ch'ils filters
n'èn betg anc applitgads u sch'i na dat nagins resultats, è la telechargiada deactivada.

La datoteca cuntegna IDs d'eveniments, da contos e da cuminanzas, marcas da temp, rollas e codes.
Ella lascha davent nums, IDs d'objects, text liber, detagls da la rait, midadas e metadatas. Tractai
las identificaziuns en moda confidenziala. openZEV protocollescha mintga export betg vid tar la
creaziun.

L'API porscha `GET /api/v1/audit/events/` (glista), `GET /api/v1/audit/events/export/`
(JSON-Download) e `GET /api/v1/audit/events/{id}/` (detagl). Guardar la specificaziun d'access
[2026-05-audit-log-and-operational-traceability.md](../../specs/2026-05-audit-log-and-operational-traceability.md)
per il model da datas e per las reglas da stgirentada.

### Quant ditg che adressas IP vegnan conservadas

Mintga eveniment memorisescha l'adressa IP ed il navigatur (user agent) da la dumonda che
l'activescha. Questas datas persunalas na vegnan betg pli duvradas uschespert ch'in incident na po betg
pli vegnir examinà, in job quotidian las svida perquai suenter 365 dis. L'eveniment sez vegn
mantegnì. Il medem job svida suenter 730 dis l'adressa dal destinatur da las emprovas da facturaziun
per e-mail (il status da consegna resta) sco er il num ed il messadi dal pajader tar
[pajaments da la banca importads](09-invoice-management.md#importar-pajaments-da-la-banca) (la data, l'import e la
referenza restan). El stizza er links d'annunzia, da conferma e d'invit utilisads,
revocads u scadids 30 dis suenter ch'ils links èn daventads nunvalaivels.

Ils gestiunaris fixeschan ils termins cun variablas d'ambient. La valur `0` deactivescha il pass respectiv.

| Disposiziun | Intent |
|---|---|
| `PRIVACY_AUDIT_NETWORK_RETENTION_DAYS` | Dis fin che l'adressa IP e l'agent d'utilisader d'in eveniment d'audit vegnan svidads. Standard 365. |
| `PRIVACY_EMAIL_LOG_RETENTION_DAYS` | Dis fin ch'il destinatur ed il text da sbagl d'ina emprova da trametter in quint per e-mail vegnan svidads. Standard 730. |
| `PRIVACY_BANK_PAYER_RETENTION_DAYS` | Dis fin ch'il num ed il messadi dal pajader tar in pajament da la banca importà vegnan svidads. Standard 730. |
| `PRIVACY_TOKEN_GRACE_DAYS` | Dis suenter la nunvalaivladad d'in link unic fin a sia stizzada. Standard 30. |
| `PRIVACY_NOTIFICATION_READ_RETENTION_DAYS` | Dis suenter avair legì in avis fin a sia stizzada. Standard 30. |
| `PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS` | Dis suenter l'entrada d'ina communicaziun betg legida fin a sia stizzada. Standard 180. |

Per vesair ordavant tge datas che vegnissan allontanadas, duvrai
`manage.py openzev_privacy_sweep --dry-run`. Per exequir la lavur senza planisader, duvrai
`manage.py openzev_privacy_sweep`. La svidada è definitiva. Sche la spediziun d'in quint per e-mail
è fallada e l'adressa dal destinatur è vegnida stizzada, na pudais Vus betg repeter la spediziun.
Tramettai enstagl danovamain il quint.

## Integritad dal sistem

**Plattafurma → Survista → Integritad dal sistem** (`/admin/health`) mussa il stadi actual da l'infrastructura da la plattafurma en ina vista mo per leger:

![Integritad dal sistem](../screenshots/10b-admin-health.png)

- **Banca da datas** — Engine (PostgreSQL/SQLite) e grondezza; `degraded` en cas che l'examen na reussescha betg
- **Celery** — dumber da workers che respundan ad in ping e dumber da messadis che spetgan en la
  colonna da standard. Nulla signifitga che la colonna è vida. Sch'il dumber manca, n'ha la
  lunghezza da la colonna betg pudì vegnir legida. En cas d'in ping fallà è il status `unknown`.
- **Autentificaziun a dus facturs** — sche `MFA_ENCRYPTION_KEYS` è configurà; `unknown` senza clav,
  `degraded` sch'ina clav è nunvalaivla
- **E-Mail** — modus da backend configurà (SMTP, consola, en memoria, Configuraziun persunalisada)
- **Datas d'energia** — sche las [atgnas datas d'energia](20-energy-data.md) dals participants
  èn activadas u betg, quantas funtaunas ch'èn configuradas (inclusas las funtaunas separadas),
  sche la clav da criptaziun è endrizzada e tge funtaunas ch'èn dapi pli ditg senza sincronisaziun.
  `unknown` signifitga che la funcziun è deactivada u che l'examinaziun n'è betg reussida.
  Il champ d'infurmaziun inditgescha il motiv.

La pagina mussa il stadi dal mument che Vus avais avert il tab. Ella na s'actualisescha betg
automaticamain. Sch'in singul examen na reussescha betg, resta la pagina accessibla.

### Avis d'avertiment tar jobs critics

[Activai l'e-mail dal gestiunari](10-email-configuration.md#avis-da-loperatur) per sbagls
definitivs tar copias da segirezza, restabiliments, facturaziun, spediziun dad e-mails, exports,
eliminaziun da datas per motivs da protecziun da datas, actualisaziun da las funtaunas da datas
e recepziun da furniziuns SDAT. Las [lavurs survegliadas](https://github.com/splattner/openzev/blob/main/docs/specs/2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
cumpiglian er emprovas falladas da stizzar datotecas da segirezza e d'export sco er feeds da
pretschs cun in format incorrect. Las omissiuns e las refusas da surscriver pretschs gia
facturads na chaschunan nagin avertiment.

Mintga e-mail menziunescha temp UTC, tip da job, ID da la lavur per ils logs da lavur ed in examen
recumandà. L'e-mail na cuntegna betg arguments, texts da sbagls, datas da clients e datotecas. Avant che
repeter la facturaziun controllai [Log d'audit](#protocols-daudit), ils sbozs memorisads, ils PDFs e
la cronologia da las consegnas. In destinatur pudess gia avair survegnì il quint.

Workers cun in cache cuminaivel tramettan maximalmain in avertiment per tip da job mintga 15
minutas (24 uras per las tariffas, las funtaunas d'energia e la retratga automatica da
furniziuns SDAT). Ina publicaziun malgartegiada
occupa il slot ina minuta. Per Task-ID e per tip da job vegn empruvada ina giada ina spediziun
entaifer 24 uras. Svidar il cache po reinizialisar questas limitas. E-mails pon arrivar cun retard. I
na dat nagina repetiziun.

**Arriva nagin e-mail**, controllai il destinatur, il cache cuminaivel, il broker ed il SMTP.
Tschertgai en logs da lavur `Could not queue job failure alert` u `Could not deliver job failure
alert`. Sch'i croda giu mo in sutprocess, po il process da worker surordinà anc annunziar quai. Sche
l'entir worker sa ferma, po in avertiment vegnir tramess pir cura che openZEV
identifitgescha pli tard las lavurs bloccadas. Survegliai independentamain quests servetschs.

## Clavs API

Integraziuns automatisadas (imports, scripts da monitoring) s'autentifitgeschan sur clavs API che sa
refereschan a l'utilisader.

- **Conto → Tokens e clavs** — in utilisader administrescha sias atgnas clavs (crear e revocar cun
  num e data da scadenza). Vesair [Clavs API](16-api-keys.md).
- **Plattafurma → Contos → Tokens e clavs** (`/admin/accounts/tokens`) — ils admins pon filtrar
  las datas d'access tenor utilisader, tip u stadi e **revocar** mintga clav u token. In inventari
  vid na mussa nagins
  dumbraders u filters. Sch'in filter excluda tut las endataziuns, restabilescha
  **Reinizialisar ils filters** la glista. Mo ils possessurs creeschan lur atgnas datas d'access.
  Rutas pli veglias da clavs API mainan qua vinavant.

> **Segirezza:** Clavs API dattan il medem access sco il conto appartegnent. Tractai ellas sco
> pleds-clav e revocai immediatamain clavs betg duvradas u exponidas.

## Configuraziuns da la TPV

Admins configureschan tariffas da la TPV sut **Plattafurma → Configuraziun → TPV**.

![Configuraziuns da la TPV](../screenshots/13-admin-vat-settings.png)

Tscherni **Agiuntar tariffa da la TPV** u il rispli d'ina lingia existenta per avrir il dialog.
Endatai la tariffa, **Vala a partir da** e, sche necessari, **Vala fin (opziunal)**. Tscherni in
champ da data per avrir il chalender. Laschai vid il champ per la data da fin sche la tariffa
vala senza limita da temp.

La tabella marchescha la tariffa actuala cun **Valaivla oz**. Sche Vus avais configurà
tariffas, ma nagina da quellas na vala oz, cumpara in avis sur la tabella. Per ils quints
è decisiva la tariffa valaivla a la fin da la perioda.

### Uschia funcziuna la TPV

1. L'administraziun tscherna il **Tractament da la TPV** en la [configuraziun dal
   ZEV](02-zev-setup.md#configuraziun-da-la-tpv). Per *Suttamess a la TPV* dovri er il
   **Numer da la TPV**.
2. In admin configurescha las tariffas da la TPV sut **Plattafurma → Configuraziun → TPV**.
3. Per la facturaziun tschertga openZEV la tariffa valaivla l'ultim di da la perioda.

Per in ZEV *betg suttamess a la TPV* vegnan ils quints emess senza TPV. Sche nagina
tariffa n'è activa, vala per standard **0 %** en mintga modus.

## Models PDF per quints

Admins administreschan models da HTML/CSS per PDFs da quints sut **Plattafurma → Models → Models
PDF** (`/admin/templates/pdf`).

![Models PDF](../screenshots/14-admin-pdf-templates.png)

- Modifitgai il model per la creaziun da PDF (tabs per quint, contract da participaziun, quint
  annual e nota da credit)
- Il panel **Champs disponibels** enumerescha ils champs sustegnids cun exempels da prevista. En la
  vista dal code da funtauna pudais Vus tschertgar tenor token u descripziun. Cliccai sin in token
  per al inserir a la posiziun dal cursur. Cun tegnair smatgada la tasta Shift durant il clic, resta
  il cursur en sia posiziun oriunda. Tags da ciclus insereschan in bloc cumplet.
- **Prevista** mussa in veritabel PDF d'exempel creà cun il medem process sco ils documents emess.
  Cun l'interruttur pudais Vus mussar il code da funtauna dal model.
- **Standard integrà** munta che la plattafurma n'ha memorisà nagina adattaziun.
  **Adattà** inditgescha ch'i dat ina tala. **Midadas betg memorisadas** marchescha
  separadamain las midadas localas.
- **Metter enavos sin standard integrà** cumpara sch'ina adattaziun è memorisada. Sche Vus
  confermais, vegn quella allontanada immediat e l'editur chargia il model integrà.
  Sche Vus interrumpais, resta l'editur nunmidà.
- Midadas dals models han in effect mo sin PDFs futurs. PDFs gia memorisads restan tals e
  quals fin ch'els vegnan **regenerads** singulmain u dad admins per in'entira perioda da facturaziun.

Sin visurs stretgs stattan editurs da PDF e dad e-mail sur la referenza dals champs. Las previstas da PDF
èn pli curtas per che la referenza restia pli facilmain cuntanschibla.

Avri la prevista cun in zoom da 100 % per controllar il layout A4. La prevista lascha davent la
part da pajament QR. Per avertir en cas da sbozs cun datas da pajament incumplettas, integrai `{% if
draft_payment_warning %}{{ tr.draft_payment_warning }}{% endif %}` en agens models da quints.

Il PDF dal quint da standard cuntegna la segunda lingia d'adressa opziunala dal destinatur. Tar
agens models agiuntai quai suenter l'emprima lingia d'adressa u mettai enavos il model:

```html
{% if participant.address_line2 %}{{ participant.address_line2 }}<br>{% endif %}
```

Utilisai `producer_credit_chf` cun ses segn positiv u negativ per venditas localas e per l'alimentaziun en la rait ordaifer la basa da la TPV
memorisada e `pass_through_chf` per la restituziun d'expensas. Mussai il total intermediar da las
prestaziuns, sch'ina da las duas summas n'è betg eguala a nulla. Mettai enavos il model u duvrai las
suandantas lingias:

```html
<tr>
  {% if producer_credit_chf or pass_through_chf %}
  <td>{{ tr.supplies_subtotal }}</td><td>CHF {{ invoice.vat_base_chf|floatformat:2 }}</td>
  {% else %}
  <td>{{ tr.subtotal }}</td><td>CHF {{ invoice.subtotal_chf|floatformat:2 }}</td>
  {% endif %}
</tr>
{% if invoice.vat_rate > 0 %}
<tr><td>{{ tr.vat }} ({{ vat_rate_percent|floatformat:1 }}%)</td><td>CHF {{ invoice.vat_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if pass_through_chf %}
<tr><td>{{ tr.pass_through }}</td><td>CHF {{ pass_through_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if producer_credit_chf %}
<tr><td>{{ tr.producer_credit }}</td><td>CHF {{ producer_credit_chf|floatformat:2 }}</td></tr>
{% endif %}
```

## Models dad e-mail

Admins administreschan models d'e-mail da standard da tut il sistem sut **Plattafurma → Models →
Models dad e-mail** (`/admin/templates/email`).

> **Avis:** L'administraziun dal ZEV po adattar ils models dad e-mail per ses agen ZEV sut **Configuraziun
> dal ZEV → Documents ed e-mails**. Vesair [Endrizzar il ZEV](02-zev-setup.md#models-dad-e-mail) per
> adattaziuns specificas per la cuminanza e [Configurar ils e-mails](10-email-configuration.md) per
> l'installaziun da SMTP e la controlla da la consegna.

### Survista

openZEV utilisescha otg models dad e-mail.

| Model | Intent |
| --- | --- |
| **E-mail da facturaziun** | Vegn tramess als participants cun ils quints |
| **E-mail d'invitaziun** | Vegn tramess, sch'ina administraziun tscherna **Trametter il link d'invit** tar in participant (link reutilisabel) |
| **E-mail da verificaziun** | Per confermar l'adressa dad e-mail |
| **E-mail cun il link d'annunzia** | Vegn tramess, sch'in participant dumonda in link d'annunzia via il code QR da ses quint (vesair [Access per ils participants sur il quint](02-zev-setup.md#access-per-ils-participants-sur-il-quint)) |
| **Invitaziun a la squadra** | Envida in nov commember d'endrizzar in conto. Faschai diever da `{team_name}`, `{link_url}` e `{valid_days}`. |
| **E-mail d'invitaziun per l'access al ZEV** | Vegn tramess, cura ch'insatgi senza conto survegn access sco administraziun u invista; il link valaivel 7 dis activescha il conto e dumonda in pled-clav |
| **E-mail da conferma da l'access al ZEV** | Vegn tramess, sch'in conto existent survegn access ad ina cuminanza |
| **E-mail davart la consegna d'in document** | Vegn tramess, sch'ina administraziun activescha **Avisar ils participants supplementarmain per e-mail** tar la consegna da documents (vesair [Documents tramess](09-invoice-management.md#documents-tramess)); in link tar **Mes documents** senza datoteca |

Ils e-mails cun links d'annunzia, cun infurmaziuns davart l'access e cun avis da documents vegnan
tramess en la lingua dals quints da la cuminanza respectiva. Sche Vus memorisais in agen text,
remplazza el tut las versiuns linguisticas. Invitaziuns da la squadra dovran la lingua
ch'il speditur ha tschernì en openZEV. Invitaziuns a participants ed e-mails da conferma per la
registraziun èn per talian, sch'il speditur dovra openZEV per talian, uschiglio per englais. In model
adattà remplazza tut las translaziuns da quest messadi. L'editur mussa il standard englais. Er tar la
reinizialisaziun dal pled-clav, tar midadas da l'adressa dad e-mail e tar avis da segirezza vala la lingua
da la persuna che fa la dumonda (talian, uschiglio englais). Quests texts èn fixs.

L'**E-mail cun il link d'annunzia** è il sulet model, dal qual l'adressat na survegn uschiglio nagina copia
— quest e-mail serva mo a transmetter `{link_url}`. Sche Vossa elavuraziun cuntegna in tegnaplazza
betg existent, trametta openZEV il standard furnì, per ch'il link funcziunia garantì.

Ils admins da la plattafurma pon modifitgar l'object ed il text da standard da mintga model.
L'administraziun dal ZEV po adattar separadamain l'object ed il text da l'e-mail da facturaziun
per sia cuminanza.

### Consultar ils models d'e-mail

1. Avri **Plattafurma → Models → Models dad e-mail**
2. La pagina mussa otg tabs — in per tip da model

![Models dad e-mail en l'administraziun da la plattafurma](../screenshots/14b-admin-email-templates.png)

### Modifitgar il model

1. Tscherni il tab dal model giavischà (p.ex. **E-mail da facturaziun**)
2. Modifitgai **Object** e **Text dal messadi**
3. Cliccai sin **Memorisar**

L'editur da texts dovra ina scrittira da monospace per che tegnaplazzas sajan levs da leger.

### Variablas da model

Mintga model sustegna tegnaplazzas en il format `{variable_name}` en l'object u en il text.
Tar la spediziun las remplazza openZEV cun las valurs effectivas.

Il panel **Champs disponibels** enumerescha las variablas sustegnidas dal model tschernì cun
descripziuns translatadas, valurs d'exempel e dumbraders d'utilisaziun. El è focusabel e scrolabel
via tastatura. Tschertgai tenor token u descripziun. Cliccai sin in token per al inserir a la
posiziun dal cursur. Cun tegnair smatgada la tasta Shift durant il clic, resta il cursur en sia
posiziun oriunda.

#### Variablas da l'e-mail da quint

Vesair [Configurar ils e-mails → Models dad e-mail](10-email-configuration.md#models-dad-e-mail) per
ils tegnaplazzas da l'e-mail da quint.

#### Variablas da l'e-mail d'invit

| Variabla | Descripziun |
| --- | --- |
| `{participant_name}` | Num cumplet dal participant |
| `{inviter_name}` | Num da la persuna che ha agiuntà il participant |
| `{zev_name}` | Num dal ZEV |
| `{link_url}` | Link d'invit reutilisabel |
| `{expiry_date}` | Data da scadenza formatada dal link d'invit |

#### Variablas da l'e-mail da consegna da documents

| Variabla | Descripziun |
| --- | --- |
| `{participant_name}` | Num cumplet dal participant |
| `{zev_name}` | Num dal ZEV |
| `{title}` | Titel dal document consegnà |
| `{inbox_url}` | Link tar **Mes documents** dal participant |

#### Variablas da l'e-mail da verificaziun

| Variabla | Descripziun |
| --- | --- |
| `{verify_url}` | URL dal link da conferma |

#### Variablas dal link d'annunzia e-mail

| Variabla | Descripziun |
| --- | --- |
| `{participant_name}` | Num cumplet dal participant |
| `{zev_name}` | Num dal ZEV |
| `{link_url}` | Link d'annunzia che po vegnir duvrà ina suletta giada |
| `{valid_minutes}` | Validitad dal link d'annunzia en minutas |

Sche l'arcunaziun na gartegia betg, mantegna l'editur Vossas midadas e mussa il messadi da validaziun
dal server, sche disponibel.

### Avis d'adattaziun

Mintga editur mussa **Standard integrà**, sch'i n'è betg memorisada in'adattaziun da plattafurma,
u **Adattà**, sch'ina exista. **Midadas betg memorisadas** marchescha modificaziuns localas; tippar
sulet na mida betg la funtauna memorisada.

### Restabilir il standard

Sche Vus avais memorisà in'adattaziun, cumpara **Metter enavos sin standard integrà** sper
**Memorisar**. Il dialog da conferma numna il model tschernì. Cun confermar allontanais Vus
immediat l'adattaziun da la plattafurma, sbittais las midadas actualas e chargiais il text
integrà. Las adattaziuns dal ZEV per ils e-mails da quint ed ils messadis gia tramess restan intacts.

Models betg adattads na mussan nagin buttun per restabilir il standard.

## Administrar ils quints

Admins pon consultar ed administrar tut ils quints sur tut ils ZEV sut **Plattafurma → Survista →
Quints** (`/admin/invoices`).

![Admin Administraziun da quints](../screenshots/17-admin-invoices.png)

### Survista

La pagina da quints d'admin porscha ina tabella cun **mintga quint en il sistem** per tschertgar e
zavrar, independentamain dal ZEV appartegnent.

| Colonna | Descripziun |
|---|---|
| **Numer** | Numer dal quint collià (p.ex. `INV-00001`); detagls mainan enavos en il tab da quints da la plattafurma |
| **ZEV** | ZEV affilià |
| **Participant** | Num dal participant |
| **Perioda** | Perioda da facturaziun |
| **Total (CHF)** | Total dal quint; il titel da la colonna numna la valuta, perquai mussan las cellas be l'import |
| **Stadi** | Badge cun **Sboz**, **Approvà**, **Tramess**, **Pajà** u **Stornà** |
| **Acziuns** | Simbol da chanaster da palpiri, nua ch'il quint po vegnir stizzà |

### Tschertgar e filtrar

- Duvrai **Champ da tschertga** sur la tabella per numer, ZEV, participant u perioda.
- Duvrai il dropdown **Stadi** daspera per in singul status.
- Cliccai sin il titel d'ina colonna per **ordinar** las lingias tenor quella colonna.

### Stizzar quints

Admins pon stizzar in quint directamain sin questa pagina. Sch'igl èn gia registrads
pajaments u sche notas da credit èn vegnidas emessas per il quint, manca il buttun
**Stizzar**. Curregi in tal quint cun ina nota da credit.

1. Cliccai sin l'icona da chanaster da palpiri en la colonna **Acziuns**.
2. Controllai il numer dal quint, la cuminanza ed il participant avant la conferma.

> **Avertiment:** La stizzada d'in quint è definitiva. openZEV allontanescha il quint ed il
> PDF appartegnent.

## Interrutturs da funcziuns

Cun ils interrutturs da funcziuns pudais Vus activar u deactivar tschertas funcziuns senza
midar il code. Il stadi d'in interruttur dependa da las suandantas configuraziuns.

1. Valurs da standard (definidas en il code dal backend)
2. Adattaziuns cun variablas d'ambient
3. Interruttur da la plattafurma (Configuraziun → Funcziuns)

Il backend ed il frontend legian il medem stadi da l'interruttur.

### Interrutturs da funcziuns actuals

| Num da l'interruttur | Standard | Intent |
| --- | --- | --- |
| `zev_self_registration_enabled` | `true` | Permetta l'autoregistraziun (fundar in agen ZEV) sin la pagina d'annunzia |
| `analytics_tokens_enabled` | `false` | Permetta a l'administraziun ed als participants da crear [tokens d'analisa](21-analytics-and-grafana.md) mo cun dretg da leger. Las datas da mesiraziun van al sistem nua che l'applicaziun externa funcziuna. |
| `live_energy_data_enabled` | `false` | Mussa la [prestaziun actuala](20-energy-data.md) per l'orientaziun. Er `supplementary_energy_data_enabled` sto esser activà. Las valurs live na vegnan mai duvradas per la facturaziun. |
| `feasibility_calculator_enabled` | `false` | Mussa als admins da la plattafurma ed a l'administraziun dal ZEV il [Calculatur da rentabilitad](13-feasibility-calculator.md) |
| `participant_geocoding_enabled` | `false` | Tschertga conturas d'edifizis sin OpenStreetMap per [Charta dals participants](03-participant-management.md#charta); trametta adressas d'edifizis al servetsch public Nominatim |
| `supplementary_energy_data_enabled` | `true` uschespert che `INTEGRATION_ENCRYPTION_KEYS` è tschentà, uschiglio `false` | Permetta a participants cun indriz fotovoltaic davos il quintader da colliar lur [atgnas datas d'energia](20-energy-data.md) (Solar Manager, push u datoteca) — mo per statisticas, mai per la facturaziun; funtaunas da Solar Manager cloman si il cloud dal producent e dovran `INTEGRATION_ENCRYPTION_KEYS`. Sche Vus deactivais qua la funcziun, resta ella deactivada independentamain da la clav |
| `price_feed_enabled` | `false` | Permetta als commembers da mintga cuminanza activa d'emetter [Tokens da feed dal pretsch d'electricitad](23-price-feed.md) per ina cuminanza cun il dretg da leger las datas, senza las pudair midar. Deactivar la funcziun blochescha la creaziun e l'utilisaziun. Tokens existents restan visibels e revocabels. |
| `mcp_server_enabled` | `false` | Permetta ad assistents dad IA da leger datas dad openZEV sur [Punct final dal MCP](19-ai-assistants.md) cun la clav API d'in utilisader; respostas vegnan tramessas al purschider da LLM da l'assistent |

### Co vegn determinà il stadi?

Per mintga interruttur determinescha openZEV il status final en questa successiun:

1. Variabla da l'ambient `FEATURE_<FLAG_NAME_IN_UPPERCASE>`
2. Valur memorisada en la banca da datas (sur la plattafurma → Configuraziun → Funcziuns)
3. Standard da code (tar `supplementary_energy_data_enabled`: activ, sche
   `INTEGRATION_ENCRYPTION_KEYS` è definì, fin che Vus al midais sut funcziuns)
4. Fallback `false`

Per `zev_self_registration_enabled` è la clav da la variabla da l'ambient:

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=true
```

### Administrar ils interrutturs en l'interfatscha

Administrai ils interrutturs sut **Plattafurma → Configuraziun → Funcziuns**.

Per mintga funcziun vesais Vus las suandantas indicaziuns.

- Num
- Descripziun
- Interruttur (**Activ** u **Deactivà**)

Suenter la midada applitgescha openZEV immediat la nova valur.

### Surscriver la configuraziun cun ina variabla d'ambient

Duvrai variablas d'ambient per surscriver las configuraziuns da l'interfatscha. Sut **Funcziuns**
vesais Vus il num da la variabla. L'interruttur è deactivà, perquai ch'ina midada là n'avess
nagin effect.

Exempel:

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false
```

Suenter avair midà variablas da l'ambient, lantschais Vus da nov il servetsch da backend (e sche
necessari il frontend):

```bash
docker compose restart backend frontend
```

### Exempel: deactivar l'autoregistraziun

È `zev_self_registration_enabled` deactivà:

- La pagina d'annunzia zuppenta la part «Anc nagin conto?».
- Il buttun ed il dialog da registraziun na cumparan betg.
- Il backend blochescha `POST /api/v1/auth/register/` (HTTP 403).

Uschia è la funcziun en UI ed API deactivada.

### Access API

#### Consultar ils interrutturs da funcziuns

- `GET /api/v1/auth/feature-flags/`
- Mo per admins (furnescha la glista cumpletta dals interrutturs; utilisà da las configuraziuns da la plattafurma)

#### Leger il status d'autoregistraziun (public)

- `GET /api/v1/auth/registration-enabled/`
- Public, furnescha mo `{"enabled": bool}` (duvrà da la pagina d'annunzia; na tradescha betg la tabella dals interrutturs)

#### Actualisar in interruttur da funcziun

- `PATCH /api/v1/auth/feature-flags/<id>/`
- Mo per admins

Exempel da payload:

```json
{
  "enabled": false
}
```

### Remartgas per sviluppaders

Ils interrutturs da funcziuns vegnan registrads en il code da backend e sincronisads en la banca da datas.

Agiuntai in nov interruttur en `backend/accounts/models.py`:

```python
FeatureFlag.register(
    "my_new_feature",
    default=False,
    description="Explain what this feature controls.",
)
```

Controllai l'interruttur en il code da backend:

```python
if FeatureFlag.is_enabled("my_new_feature"):
    # feature-on path
    ...
```

Las paginas d'administraziun dal frontend legian la glista cumpletta via `GET /api/v1/auth/feature-flags/`
(mo per admins). Il code public senza autentificaziun (p.ex. la pagina d'annunzia) sto enstagl duvrar il punct final
minimal `GET /api/v1/auth/registration-enabled/`.
