# Administrar ils quints

## Incumbensas da facturaziun tenor perioda (survista)

La **Survista** per l'administraziun dal ZEV enumerescha periodas da facturaziun avertas, las pli veglias
l'emprim. Mintga charta mussa la proxima acziun ed eventuals avertiments.

![Survista da l'administraziun](../screenshots/02-dashboard.png)

- **Aur** marchescha valurs mesiradas curregidas, largias da datas, sbozs antiquads, custs
  supplementars senza retschaviders, quints scadids anc betg pajads e problems cun la validitad da
  participants.
- **Cotschen** marchescha consegnas betg reussidas, problems da tariffa u da pretsch, valurs
  mesiradas betg attribuidas e conflicts da creaziun da quints.

Avri **Detagls da la perioda** per guardar tge che manca.

- **Valurs mesiradas** — Fin a trais IDs dals puncts da mesiraziun cun cifras separadas per dis
  mancants e per dis cun datas incumplettas. Mintga inscripziun mussa l'emprima e l'ultima data cun largias. Dis tranteren
  pon esser cumplets. Tscherni **Eliminar largias da mesiraziun** per guardar ils dis exacts.
- **Tariffas** — Fin a quatter periodas senza cuvrida da tariffas u cun pretschs incumplets.
- **Quints** — Fin a trais participants che dovran anc in quint.

Glistas pli lungas inditgeschan quantas ulteriuras inscripziuns ch'èn avant maun. Faschai diever da
l'acziun u dal link d'avertiment da la charta. Ulteriuras acziuns disponiblas èn colliadas en
**Detagls da la perioda**. Splajai ora **Examinà e liquidà** per vesair examens reussids.

Avertiments da las valurs mesiradas mussan cifras separadas per **dis mancants** (naginas valurs
mesiradas) e **dis parzials** (memia paucas valurs mesiradas u intervals maschadads). Avri [Qualitad
da las datas](06-metering-analysis.md#co-identifitgar-largias) per controllar las datas. Mo valurs
mesiradas mancantas n'impedeschan betg la creaziun da quints. **Intervals maschadads blocheschan la
facturaziun**, fin che tut las valurs mesiradas dal consum e da la producziun da la perioda han il
medem interval.

**Perioda da facturaziun actuala** cumpara sut las chartas, nun ch'in avertiment da quints spostia
questa perioda tar las incumbensas avertas. Detagls davart quintaders, tariffas e quints che mancan
cumparan pir suenter la fin da la perioda. **Periodas terminadas** enumerescha periodas passadas,
las pli novas l'emprim. Tscherni **Avrir quints** sper las datas respectivas.

La creaziun chala, sch'in pretsch dinamic necessari manca. Controllai avant che far il quint la
cuvrida da las tariffas staticas. Ina tariffa d'energia statica senza periodas da tariffa quinta cun
nulla.

Sche quints bloccads sa cruschan cun la perioda, collia la charta cun els. Quints mensils pajads pon
bloccar in nov quint da quartal. Sch'in sboz tanscha sur la perioda ora, generai da nov l'entira
perioda da quel u stizzai el.

Per [Indemnisaziun minimala legala per l'alimentaziun
d'electricitad](07-tariff-configuration.md#indemnisaziun-minimala-legala-per-lalimentaziun-delectricitad)
enumerescha la charta ils problems chattads. Sche tant valurs mesiradas sco er pretschs dovran
attenziun, avra il buttun l'emprim l'import da valurs mesiradas.

- Ils pretschs da l'UFE vegnan spetgads suenter la fin dal quartal. In mais da facturaziun terminà po
  appartegnair ad in quartal anc avert.
- Sch'i mancan pretschs, controllai, sche l'UFE als ha publitgà. Sche gea, actualisai la funtauna pertutgada.
- Sche las valurs mesiradas èn memia groppas, avri **Importar las valurs mesiradas** e procurai per
  las valurs originalas da 15 minutas per il consum e per la producziun en l'entir ZEV inclusiv
  quintaders senza attribuziun. La repartiziun da valurs per ura na po betg restabilir alimentaziuns
  effectivas d'in quart d'ura.
- Sche la facturaziun n'è betg confermada, controllai la cunvegna da pajament e la repartiziun cun ils
  producents avant che [confermar la tariffa](07-tariff-configuration.md).

Ina perioda resta averta uschè ditg ch'ella cuntegna quints da sboz u quints approvads u ch'in
participant ch'è stà commember er mo in di dovra anc in quint. Sch'il quint per il participant al qual il quintader
è attribuì è gia tramess, pudais Vus per exempel anc generar il quint per in auter commember
al qual vegn attribuida ina part da las valurs mesiradas da quest quintader. Er in quint stornà po far necessari in remplazzament. L'approvaziun, la
spediziun ed il pajament persequiteschan ils quints existents da la perioda, ina perioda spedida
cumplettamain po pia anc inditgar in pajament avert u ina consegna betg reussida.

Ina cuminanza fundada amez ina perioda n'ha betg in'emprima perioda scursanida: periodas da
facturaziun sa drizzan tenor il chalender, uschia che l'emprima fasa da facturaziun cumenza al
proxim cunfin adattà suenter la data da partenza.

En trais situaziuns sumegliantas n'avais Vus actualmain da far nagut. La survista mussa però infurmaziuns differentas:

- **Emprima partenza** — ina cuminanza senza participant u quintader vesa ina glista da controlla
  per endrizzar la cuminanza u, sch'i dat quints da tractar, in link per endrizzar la cuminanza sper la perioda. La survista renda visibels
  ils links da pajament ed ils custs supplementars betg quintads er suenter ina midada da l'interval
  da facturaziun.
- **Spetgar sin l'emprima perioda** — participants e quintaders èn avant maun, ma l'emprima perioda da
  facturaziun n'è anc betg terminada. Attribuziuns dal quintader che mancan, in IBAN vid ed in
  emettent dal quint che manca (u in senza adressa cumpletta) restan visibels sur l'annunzia da
  spetga sco avertiments.
- **Sin il stan actual** — nagina perioda terminada pretenda actualmain lavur (nagut en il stadi
  sboz/approvà, tut ils participants autorisads quintads giu); la survista mussa ruassaivlamain
  **Naginas incumbensas da facturaziun avertas** e mussa sutvart las periodas terminadas en furma serrada.

Ha la cuminanza quintaders, ma nagin participant activ tegna in'attribuziun actuala, collia la
survista sin l'attribuziun dal quintader d'electricitat. Senza quintader collia ella sin agiuntar in
quintader d'electricitad. Vus pudais tuttina generar quints. In IBAN mancant sco er in emettent dal
quint mancant u in senza adressa cumpletta restan visibels sper la lavur da perioda normala, senza
bloccar la creaziun. L'avertiment d'endrizzament è collià cun [Configuraziun dal ZEV → Persunas ed
access](02-zev-setup.md#register-persunas-ed-access).

Il pass da approvar annunzia ils facturaturs mancants e las adressas che dovran ina correctura. El
mussa fin a trais nums da retschaviders e dumbra ulteriurs. Plinavant dumbra el ils sbozs che cuntegnan anc
las indicaziuns dal conto da banca precedent. Generai da nov ils sbozs per duvrar las novas indicaziuns.

La charta da la perioda inditgescha il dumber da participants facturabels che dovran anc in quint. Avertiments da
quints cumparan en la charta da periodas adattada: e-mails da quints betg schliads che n'èn betg
reussids (ina emprova reussida pli tard annullescha l'inscripziun) e quints tramess ch'èn scadids
ed anc betg pajads. Avertiments senza perioda da facturaziun, per exempel commembranzas che fineschan cun
attribuziuns dals quintaders anc activas, cumparan sut **Indicaziuns davart la cuminanza**. La
cuvrida da las tariffas, las largias da mesiraziun, las valurs mesiradas betg attribuidas ed il
stadi da l'indriz èn gia cuvrids tras pass da prontezza u tras indicaziuns davart l'indriz.

### Secziun e pass «Custs supplementars»

Sut la tabella da quints enumerescha la secziun **Custs supplementars** ils custs supplementars
unics da la perioda e porscha **Agiuntar custs supplementars** fin l'emprima approvaziun. Spustai la
tabella lateralmain per ulteriuras colonnas. A partir da duas endataziuns sortescha in clic sin in
chau da colonna. **Tgi paja** gruppescha l'emprim tut ils participants, alura persunas tschernidas
alfabeticamain en la lingua actuala. Nums che mancan dovran lur IDs.

Sch'ina perioda cuntegna [custs supplementars unics](07-tariff-configuration.md#custs-supplementars),
survegn la charta da periodas in pass **Custs supplementars** tranter crear e approvar. El
marchescha sbozs cun custs supplementars antiquads e numna custs supplementars che na pon vegnir
adossads a nagin. Tscherni **Controllar ils quints** per examinar sbozs antiquads. Generai da nov
ils sbozs, sche las datas da commembranza valan vinavant.

## Vista per participants: Mes documents

Sut **Mes documents** (`/me/documents`) chattan participants tut quai che la cuminanza als ha
tramess — quints inclusiv —, il pli nov l'emprim, en la medema tabella sco autras glistas: quints
tramess, notas da credit, quints annuals, survistas da finanzas, survistas tariffaras, il contract
da participaziun e communicaziuns da l'administraziun. Mintga lingia mussa il tip, l'onn, la data da
consegna ed il buttun **Telechargiar**. Utilisai ils tabs da tip, il filter da l'onn tar plirs onns
ed il filter da cuminanza tar pliras commembranzas. Ina midada da cuminanza allontanescha in onn betg
disponibel. Sch'il tip tschernì na dat nagins resultats, utilisai **Tuts** u **Reinizialisar ils
filters**. Sin il telefonin sa repartan ils registers sin pliras lingias sur las chartas da documents.

![Mes documents dals participants](../screenshots/08l-my-documents.png)

Ina **lingia da quint** mussa ses total ed, sch'ina nota da credit è vegnida deducida, l'import
avert sut quel sco er sch'il pajament è **da pajar**, **scadì** u **pajà**. Ina **Lingia da
nota da credit** mussa ses import, l'import restant e cun tge ch'ella è vegnida scuntrada. Questas
valurs derivan dal quint u da la nota da credit e vegnan actualisadas cuntinuadamain. Il PDF è la copia nunmidada ch'è vegnida
tramessa. In quint cumpara uschespert ch'el è vegnì tramess (sbozs e quints approvads anc betg
tramess restan tar l'administraziun), ina nota da credit uschespert che ses PDF exista. I na dat
nagina pagina singula separada per quint: il PDF cuntegna ils detagls ed in vegl link sin in quint u
l'anteriura pagina **Mes quints** maina qua.

- In document è ina **copia da quai ch'è vegnì consegnà**. L'avertura d'in quint mussa exactamain il document
  tramess, er sch'il PDF è vegnì generà da nov pli tard.
- Ils documents na scadan betg e na vegnan betg allontanads cura che Vus sortis da la cuminanza.
  Anteriurs participants pon avrir vinavant ils documents ch'èn vegnids consegnads ad els.
- In **document consegnà avant la colliaziun dal conto** cumpara, uschespert ch'il conto è collià.
- In document remplazzà tras in document pli nov (p.ex. quint annual emess da nov) resta enumerà sco
  **Remplazzà**. In quint tramess stornà resta enumerà sco **Stornà**. Ina communicaziun da
  l'administraziun **retratga** svanescha da la glista.

## Fasas d'in quint

Quints fan in andament controllà:

```
Sboz → Approvà → Tramess → Pajà
```

- **Sboz** — gist creà. El po vegnir examinà, approvà, generà da nov u stizzà.
- **Approvà** — bloccà; po vegnir tramess per e-mail u vegnir marcà sco tramess. Las summas na sa midan betg pli.
- **Tramess** — tramess per e-mail (u marcà sco tramess); po vegnir tramess danovamain, survegnir
  pajaments e vegnir marcà sco pajà. In quint tramess ch'è per part pajà mussa **Pajà per part**.
- **Pajà** — ils pajaments cuvran il total; mo il PDF po anc vegnir generà da nov.
- **Stornà** — allontanà dal decurs activ. In quint stornà na quinta betg sco generà per sia
  perioda: la charta da periodas pretenda vinavant in remplazzament. Stornar è disponibel mo sur
  l'API. En l'interfatscha na datti nagin buttun da stornar e quints cun pajaments na pon betg vegnir
  stornads.

La glista da quints da la plattafurma inditgescha **Controlla da las datas** separà dal stadi da
quint: ella renda attent al basegn da controlla.

Uschespert ch'in quint è vegnì approvà, salva el ses numer permanentamain: sch'el vegn annullà pli
tard, creescha ina nova generaziun da la perioda in nov quint dasperas empè da remplazzar quel,
uschia che nagin numer dal quint va a perder. Mo in sboz u in quint stornà mai approvà vegn
remplazzà u po vegnir stizzà da l'administraziun dal ZEV. Ils administraturs da la plattafurma pon er stizzar auters quints, auter che quels
cun pajaments u notas da credit.

L'approvaziun fixescha las datas da l'emettent dal quint e dal retschavider e sbitta il PDF dal sboz. Duvrai
**Generar PDF** per guardar il document approvà. Tar la spediziun per e-mail vegn creà
automaticamain in PDF che manca. **Marcar sco spedì** protocollescha ina consegna manuala senza
crear in PDF; Vus al pudais generar suenter. Midadas posteriuras d'adressas u da datas da banca na
midan betg il document approvà.

## Survista da la facturaziun (quints, pajaments ed e-mails)

L'inscripziun **Facturaziun** en la trav laterala (`/billing/invoices`) avra il center da
facturaziun. Ses tabs èn atgnas rutas e directamain colliabels:

- **Quints** (`/billing/invoices`) la vista dal quint sin basa da las periodas (sutvart).
- **Pajaments retschavids** (`/billing/payments`) — importar datotecas da la banca ed
  [attribuir ils pajaments](#importar-pajaments-da-la-banca) che n'han betg pudì vegnir registrads
  automaticamain.
- **E-mails** (`/billing/emails`) — filtrar quints approvads, tramess e pajads tenor il stadi da
  consegna, [Guardar emprovas](#cronologia-dals-e-mails) e repeter consegnas betg reussidas.

![Spediziun dad e-mails e repetiziuns](../screenshots/08e-billing-emails.png)

Quai che la cuminanza ha tramess a ses participants ha in'atgna inscripziun **Documents** (vesair
[Documents tramess](#documents-tramess)).

Il ZIP annual cun tut ils quints annuals dal ZEV chattais Vus sut **Rapports** (vesair [Rapport
annual, quints annuals e survistas
fiscalas](#rapport-annual-quints-annuals-e-survistas-fiscalas)). L'anteriura adressa
`/billing/statements` maina vinavant là.

Las chartas da pensums che sa refereschan a periodas stattan sin **Survista**. La perioda actuala è
separada sco **Perioda da facturaziun actuala** cun l'indicaziun ch'ella è anc averta e na mussa
mai acziuns da prontezza. Periodas terminadas cun lavur averta restan visiblas sco chartas; periodas
terminadas cumplettamain èn plegadas en. L'acziun principala suonda il proxim pass tschernì dal
backend. **Avrir quints** maina directamain a la facturaziun cun la perioda gia tschernida
(`/billing/invoices?period_start=…&period_end=…`). Periodas d'in interval da facturaziun anteriur
mantegnan lur endataziuns exactas suenter ina midada, uschia ch'in quint mensil dal schaner resta
cuntanschibel sper lur quartal dal schaner – mars.

L'anteriur segnapagina `/billing/periods` maina vinavant a la survista (vesair [Screenshot
sura](#incumbensas-da-facturaziun-tenor-perioda-survista)).

L'acziun da chartas avra mintgamai il sectur relevant, per exempel la qualitad da las datas u las
tariffas. **Avrir quints** avra ils quints da questa perioda.

Sch'in quint approvà mussa **Spediziun dad e-mail betg clera**, tscherni **Controllar la consegna**
e [controllai sche l'e-mail è arrivà](10-email-configuration.md#consegna-betg-clera) avant che
trametter danovamain l'e-mail.

## Documents tramess

La pagina **Documents** (`/documents`, en la trav laterala directamain suenter **Facturaziun**)
respunda la dumonda «Ha Anna survegnì ses quint?». Ella enumerescha mintga document consegnà als
participants da la cuminanza tschernida cun il participant, il tip, la data da consegna, la persuna
che consegna ed il badge **Anc nagin conto** en cas che la colliaziun dal conto manca (il document
daventa visibel, uschespert ch'in conto è collià). Filtrai tenor participant, tip ed onn;
**Telechargiar** avra exact la datoteca tramessa.

![Documents tramess](../screenshots/08k-delivered-documents.png)

Quints sa tschentan qua automaticamain tar la spediziun per e-mail u via **Marcar sco spedì**. Tut
il rest tramettais Vus intenziunadamain:

- **Chargiar si in document** in PDF (sco standard fin 10 MiB) cun titel, per tuts u per participants tschernids.
  Mo persunas ch'èn **ussa** participantas survegnan el, tgi ch'entra pli tard na survegn nagut. Il
  resultat numna il dumber da retschaviders e quants che n'han anc nagin conto.
- **Emetter documents** — il **Quint annual** per in onn (in per participant cun quint tramess
  durant l'onn tschernì), la **Survista fiscala** (ina per producent) u la
  **Survista da las tariffas** (las tariffas che valan oz per tut ils participants actuals). In nov
  document remplazza l'anteriur document en la glista dals participants; l'anteriur document resta
  visibel sco remplazzà. Ils quints annuals e las survistas vegnan generads al mument da l'emissiun.
  Emettai els pir cur che tut ils quints da l'onn èn definitivs.

Participants cun conto survegnan adina in avis en l'app. Omadus dialogs porschan en pli **Avisar ils
participants supplementarmain per e-mail** (deactivà sco standard): el trametta in curt e-mail cun in link sin
**Mes documents** senza agiunta ed il resultat numna il dumber dad e-mails mess en la colonna da spetga e
participants sursiglids senza adressa dad e-mail. Ils admins pon modifitgar il text sut **Plattafurma →
Models → Models dad e-mail**.
- **Retrer** sper **Telechargiar** allontanescha da la glista dals participants ina communicaziun che Vus avais chargià si (p.ex.
  tramessa a la persuna fallada). L'inscripziun e la datoteca vegnan mantegnidas qua sco retratgas.
  Quints, rendaquints ed auters documents emess vegnan curregids cun emetter danovamain, mai
  retratgs.
- **Trametter il contract en la chascha postala** en il menu d'acziun d'in participant sin la pagina
  **Participants**. El trametta il contract ch'è vegnì emess sco ultim; quai na succeda mai
  automaticamain, perquai ch'il contract vegn er emess en cas d'ina prevista u d'ina stampa. Sch'i
  n'è anc betg vegnì fatg in contract, telechargiai l'emprim il contract.

Persunas cun dretg d'invista pon consultar quest tab. Ellas na pon ni chargiar si ni emetter, retrair u trametter documents.

## Quints tenor perioda

Il tab **Quints** mussa mintgamai ina perioda da facturaziun. Vus midais tranter periodas e pudais
filtrar entaifer ina perioda tenor stadi u problems.

### Navigar tranter las periodas

La trav da cumond sisum en il tab mussa:

- Il **Num da la perioda** — `settember 2026` en cas da periodas mensilas, `fanadur – settember 2026` en
  cas da quartals. Passar surora mussa las datas exactas, in clic avra la selecziun da periodas
  recentas cun lur datas.
- **‹** e **›** a sanestra ed a dretga per midar a l'anteriura resp. proxima perioda.
- A dretga **Acziuns collectivas** da la perioda (vesair [Acziuns per ina u pliras
  lingias](#acziuns-per-ina-u-pliras-lingias)).

![Survista dal quint d'ina perioda](../screenshots/08-invoices.png)

In sectur che na furma betg ina perioda da facturaziun cumpletta da la cuminanza (per exempel or
d'in vegl segnapagina u in mais suenter la midada sin rendaquint da quartal) mussa sias datas cun il
badge d'avertiment **Nagina perioda da facturaziun** ed in avis sur la tabella. Quints existents pon
vegnir dads libers, tramess, pajads e da nov creads sco PDF vinavant, novs quints na creescha questa
pagina qua però betg: Il buttun en l'avis (p.ex. **Mussar fanadur – settember 2026**) avra l'entira
perioda, e **‹** / **›** midan a las proximas periodas cumplainas.

La perioda vegn fixada automaticamain a maun da l'interval da facturaziun dal ZEV tschernì.

**Co tscherner e tegnair consistent la perioda:**

- **Standard:** la davosa perioda da facturaziun **terminada** (pli veglia na vegn betg acceptada
  taciturnamain — midai cun **Enavos**).
- **Nova cuminanza:** sch'i na dat anc nagina perioda terminada, avra la pagina l'**emprima perioda
  che correspunda a l'interval da facturaziun tenor il chalender** da la cuminanza enstagl d'ina perioda vida.
- **Deep Links:** in link cun ina perioda (`?period_start=…&period_end=…` — d'ina charta da survista,
  d'in avis u d'in agen segnapagina) mussa exactamain questa **Perioda**, er sch'i sa tracta d'ina
  perioda istorica d'in interval da facturaziun anteriur. Secturs avant ch'i existiva la cuminanza
  vegnan ignorads: i s'avra la perioda da standard e la lingia d'adressas vegn actualisada.
- **Cunfin:** **Enavos** sa ferma tar l'emprima perioda che po vegnir facturada. Il menu da selecziun
  na porscha nagut pli vegl. Suenter ina midada d'interval restan periodas gia terminadas (pajadas
  cumplettamain sut l'interval da pli baud) serradas e colliadas cun il link al quint da cuvrida
  empè da generar, entant che quints bloccads che sa surpostan per part cumparan sco conflict da
  facturaziun cun il link als quints bloccants.

Ina midada da perioda, cuminanza u conto svida tschertga e filter da stadi. Tar la midada da
perioda restan auters parameters da URL mantegnids. Rechargiar e turnar en il navigatur legian la
perioda da l'URL. Tar la midada da cuminanza vegn la perioda mantegnida sche pussaivel. En cas d'in
interval divergent sa tschentais Vus en la perioda che cuntegna la fin da la perioda precedenta
(settember mensil daventa fanadur – settember trimestrialmain e viceversa); ina data avant il
cumenzament da la cuminanza croda enavos sin il standard. In'actualisaziun malgartegiada salva las
lingias chargiadas cun **Empruvar anc ina giada**.

### Tabella da la survista da las periodas

La tabella mussa tut quels ch'èn stads commembers durant la perioda. Commembers senza quintader pon
survegnir energia cuminaivla u taxas u in sboz da nulla, sch'i na resultan nagins custs. Sche datas
da commembranza sa spostan pli tard or da la perioda, pudais Vus avrir vinavant il quint existent ed
administrar la spediziun u il pajament. In sboz ordaifer las datas da commembranza cumpara sut
**Problems**. Tscherni **Examinar il sboz**, curregi las datas da commembranza u stizzai il sboz
antiquà. **Approvar tuts** resta zuppà fin che quests sbozs èn sclerids.

| Colonna | Descripziun |
|---|---|
| **Participant** | Num actual, link al quint e datas da commembranza relevantas. Lieus da quintaders differenzieschan pliras participaziuns da la medema partida. Problems cumparan sut il num. |
| **Progress** | Datas da mesiraziun → Quint → Approvà → Tramess → Pajà. Crutschs marcheschan pass fatgs, rudellas che sa volvan ils pass en curs e segns d'avertiment cotschens problems. La legenda sut la tabella declera ils simbols. |
| **Import (CHF)** | Import dal quint; *-* senza quint activ. |
| **Acziuns** | Proxim pass e **Pli**. Persunas cun dretg d'invista e persunas cun la rolla Administraziun en cuminanzas deactivadas mantegnan **Examinar il conflict**, **Avrir il PDF** e **Mussar la cronologia dals e-mails**. |

- Organisaziuns portan in simbol d'edifizi; ina segunda lingia da num suonda il num. Nums derivan da
  las datas actualas dals participants; il PDF dal quint salva il destinatur quintà. **Entrada** /
  **Sortida** decleran participaziuns entaifer la perioda.
- Il numer dal quint avra ils detagls e salva la perioda per returnar. Lingias senza quint mussan
  **Quint anc betg creà** u **Il quint vegn creà…**; quints stornads mantegnan lur link e na mussan nagin
  import. Sch'in quint è vegnì stornà e la perioda è vegnida generada da nov, mussa la lingia il
  quint nov e sutvart **Remplazza OZV-00014 (Stornà)** cun il link sin quel stornà.
- La glista dals problems mussa mintga quintader cun dis mancants u incumplets, in quint che
  blochescha la perioda pervia d'ina cuvrida parziala (quint gia emess u sboz che tanscha sur la
  perioda ora), in PDF che n'ha betg pudì vegnir creà, in e-mail betg tramess u cun consegna
  intscherta u in quint approvà senza adressa dad e-mail (consegnai il quint sez ed alura cliccai
  sin **Marcar sco spedì**). Il pass da datas da mesiraziun inditgescha, sch'in participant n'ha
  nagins quintaders attribuids en la perioda. In quintader cuminaivel e sias largias cumparan mo en
  la lingia dal participant al qual il quintader è attribuì. Tar ina midada da **Persunal** a
  **Cuminanza** vegn il quintader dumbrà ina suletta giada. Las largias dad omaduas attribuziuns
  vegnan summadas. Tar ina midada da participant resguarda mintga lingia mo ils dis da
  l'attribuziun respectiva.
- **Gia facturà** signifitga ch'in u plirs quints tramess/pajads cuvran la perioda, p.ex.
  quints mensils entaifer in quartal. I na dovra nagin nov quint. Il link avra in quint appartegnent.

Sin visurs stretgs daventa mintga lingia ina charta: num ed import (cun *CHF*) l'emprim, lura
progress ed acziuns.

### Stadi vid

Sche la perioda n'ha ni participants activs ni quints existents, collia la pagina sin:

- **Participants** per agiuntar u per controllar unitads da datas.
- **Puncts da mesiraziun** per examinar attribuziuns.
- **Tariffas** per configurar pretschs.

## Acziuns per ina u pliras lingias

Mintga lingia mussa ses proxim pass sco buttun circumdà **Generar in quint**, **Approvar**,
**Trametter in e-mail** u **Marcar sco pajà**, tut tenor stadi. Sch'ina ulteriura acziun è pronta,
cumpara ella medemamain sco buttun; tar pliras cumparan ellas sut **Pli**.

| Stadi | Proxim pass | Ulteriuras acziuns |
| --- | --- | --- |
| *(nagina)* / Stornà | **Generar in quint** / **Generar danovamain** | Stizzar il quint (stornà), avrir il PDF, generar/generar da nov il PDF |
| Sboz | **Approvar** | Generar da nov il quint (u Examinar il conflict / Mussar il quint che cuvra la perioda, vesair sutvart), stizzar il quint, avrir PDF, generar/generar da nov PDF |
| Approvà | **Trametter in e-mail** u **Controllar la consegna**, uschè ditg ch'i n'è betg cler, sch'in e-mail è arrivà | Marcar sco spedì, avrir PDF, generar/generar da nov PDF |
| Tramess | **Marcar sco pajà** / **Marcar il rest sco pajà** | Registrar il pajament, avrir il PDF, generar/generar da nov il PDF, trametter danovamain l'e-mail |
| Pajà | — | Avrir PDF, generar PDF/generar da nov |

**Pli** gruppescha l'emprim acziuns da quint, lura acziuns da PDF ed e-mail. **Avrir il PDF**
cumpara uschespert ch'il quint ha in document memorisà.

Admins vesan **Stizzar il quint** era tar quints approvads, tramess e pajads senza pajaments u
notas da credit. Per in quint stornà ch'è stà approvà n'è **Stizzar il quint** betg
disponibel per l'administraziun dal ZEV. Il quint resta archivà cun ses numer.

Tar pliras lingias tschertgai il num, il numer dal quint u l'ID dal quintader che manca. Tar
participants cun pliras lingias pudais Vus era tschertgar tenor lieu dal quintader. Vus pudais endatar
ils pleds en mintga successiun. Per exempel chatta `muller 014` il quint `OZV-00014` da Müller.

Cumbinai la tschertga cun **Sbozs**, **Approvads**, **Tramess** u **Problems**. **Problems**
enumerescha lingias cun problems, inclusiv quints approvads senza adressa dad e-mail e quints
pajads cun valurs mesiradas curregidas. Il dumber resta visibel uschè ditg ch'i dat problems, era
sch'il filter è activ. Tscherni **Tuts** u danovamain il filter activ per mantegnair mo la
tschertga. Sch'il filter zuppenta tut ils puncts, fa **Mussar lingias che correspundan als filters** il medem.
**Mussar tut las lingias** metta enavos omadus.

Ils dumbers inditgads e las **Acziuns collectivas** valan per l'entira perioda, inclusiv lingias zuppadas. Il
buttun emplenì mussa l'acziun recumandada e il dumber da quints, per exempel *Approvar 4 quints*. Ulteriuras
acziuns stattan dasperas u sut **Ulteriuras acziuns collectivas**. **Trametter tuts** dumbra
quints approvads cun adressa dad e-mail. El resta deactivà uschè ditg ch'ina spediziun gira u vegn
examinada. L'acziun da lingias **Trametter in e-mail** resta deactivada durant sia atgna controlla
da consegna.

### Exportar posiziuns dal quint sco CSV

Tscherni sut **Facturaziun → Quints** ina perioda e cliccai sin **Posiziuns (CSV)**. La datoteca
cuntegna mintgamai il quint il pli nov da mintga participant per questas datas, inclusiv sbozs,
independentamain da filters. Ella dovra nums actuals che pon divergiar dal PDF. Quints stornads,
versiuns anteriuras e notas da credit separadas èn exclus. Las notas da credit sin il quint
mantegnan lur segn.

Quest extract mumentan na cuntegna ni pajaments ni arrundaziuns sin il nivel dal quint. TPV registrada
vegn agiuntada separadamain al quint; inclusiv la TPV è gia cuntegnida en las lingias pertutgadas.
La summa da las summas da lingias po perquai divergiar dal total dal quint.

Importai la datoteca sco UTF-8 cun comma e punct decimal. Mettai identificaziuns e numers da quints sin
**Text**, per che las nullas a l'entschatta vegnian mantegnidas. Text sumegliant a furmlas po cumenzar cun
in apostrof protectiv.

Tscherni **Empruvar anc ina giada**, sche la creaziun va en in timeout u sche la survista annunzia
datas incumplettas. Uschespert che la survista actualisada ha datas da posiziun cumplettas, pudais
Vus exportar ils quints actuals da la perioda, er sche singuls quints da remplazzament n'èn mai
arrivads.

## Generar quints

1. Navigai tar la perioda da facturaziun giavischada.
2. Controllai il filter **Problems** (mo visibel en cas da problems existents) — verifitgai che las
   datas da mesiraziun sajan cumplettas per ils participants als quals Vus vulais far in quint.
3. Cliccai sin **Generar in quint** en ina lingia u utilisai l'acziun collectiva. Controllai l'emprim
   omadus dumbers. *Crear 1 quint e remplazzar 2 sbozs* calculescha da nov omadus sbozs e surdat
   novs numers da quints. Per tegnair ils sbozs generais Vus il quint che manca individualmain.

Mintga lingia en la colonna da spetga mussa *Il quint vegn creà…* fin ch'il nov quint cumpara.
Durant quest temp na pudais Vus ni approvar ni stizzar quest sboz en la glista. La creaziun
collectiva e l'approvaziun collectiva èn deactivadas.

Il sistem surveglia ils quints en la colonna da spetga e lur PDFs fin a 90 secundas, era uschè ditg ch'il worker
n'ha anc betg fatg il quint. Sch'i dura pli ditg, tscherni **Empruvar anc ina giada** per controllar
il resultat avant che generar danovamain. Ina midada da perioda u ina midada da cuminanza terminescha
la surveglianza da la perioda precedenta.

Il sistem calculescha la repartiziun d'energia, applitgescha las tariffas e fa in **Sboz**.

Las valurs mesiradas dal consum e da la producziun d'ina cuminanza ston duvrar il medem interval per
l'entira perioda da facturaziun. La facturaziun legala da las premias d'alimentaziun pretenda valurs
mesiradas d'in quart d'ura. Summas da di cumpenseschan producziun e consum sur l'entir di, era
sch'ellas èn capitadas da differentas uras. Tariffas staticas dovran la tariffa al cumenzament da la
valur mesirada per l'entir interval. Duvrai valurs mesiradas pli finas per bandas da temp u per il
consum simultan.

Per imports per ura pli vegls guardar [Reparar imports per ura pli
vegls](05-metering-import.md#reparar-imports-per-ura-pli-vegls).

Dumondas da generaziun simultanas per il medem participant van ina suenter l'autra. Las reglas da
regeneraziun qua sutvart valan per periodas da facturaziun che sa surpostan.

Sbagls da las funtaunas da pretschs e da facturaziun porschan **Examinar las tariffas**. Valurs mesiradas betg sustegnidas per
il calcul da la premia porschan **Importar las valurs mesiradas**. Timeouts d'elavuraziun porschan
in'actualisaziun dal stadi. In batch cun in [problem dals pretschs
dinamics](07-tariff-configuration.md#leger-il-pretsch-dina-tariffa-dinamica) enconuschent vegn
franà avant che vegnir mess en retscha.

### Generar da nov il quint existent

Uschè ditg ch'in quint è in **Sboz**, remplazza **Pli → Generar da nov il quint** el cun in
sboz calculà da nov. Nizzegiai quai suenter correcturas da datas da mesiraziun u da tariffas. Quints
approvads, tramess e pajads èn bloccads e na pon betg vegnir generads da nov. Blochescha in auter
quint (in quint gia emess u in sboz che tanscha sur la perioda ora), porscha il menu enstagl **Examinar il
conflict**; sche quints tramess u pajads d'autras periodas cuvran gia il spazi da temp, porscha el
**Mussar il quint che cuvra la perioda**.

Cun crear danovamain il quint restan ils [Custs
supplementars](07-tariff-configuration.md#custs-supplementars) unics. Els vegnan memorisads separadamain ed
agiuntads al nov sboz.

> **Cussegl:** Vus pudais generar quints era tar datas da mesiraziun incumplettas, las summas pon lura
> dentant esser inexactas. Cumplettai sche pussaivel l'emprim las datas che mancan.

### Correcturas da valurs mesiradas per quints gia emess

Ina correctura memorisada da las valurs mesiradas u la stizzada d'in import na mida mai in
quint existent. Ils imports, ils PDFs ed ils mussaments da consegna restan sco tar l'emissiun.
Ils quints pertutgads restan visibels cun il filter **Problems**. Sut **Progress** cumpara in
segn d'exclamaziun cotschen tar las datas da mesiraziun. Cun **Examinar correcturas** sut
**Acziuns** avris Vus ils mussaments dal quint e vesais co proceder. Sin la pagina da detagls
vesan las persunas cun la rolla Administraziun u Invista la funtauna (ID da la consegna u num
da la datoteca CSV) ed ils intervals midads. La controlla sin la **Survista** cumpiglia in pass
**Correctura da datas** cun in link a la pagina da facturaziun da la perioda.

Il link **Avrir protocol d'import**, marcà cun ina frizza, avra las [midadas da las valurs mesiradas
protocolladas](05-metering-import.md#midadas-da-las-valurs-mesiradas-protocolladas) per l'import
oriund cun las datas pertutgadas sco context. Vus vesais vinavant l'entira cronologia memorisada
da l'import. Consultar il protocol na stizza betg la marcaziun dal quint.

| Stadi dal quint | Proceder |
| --- | --- |
| **Sboz** | **Generar da nov il quint** fa suenter la conferma in nov sboz cun las valurs curregidas. |
| **Approvà / Tramess** | Senza pajaments storna **Crear in quint da substituziun** l'original e fa in nov sboz en in pass confermà. In quint tramess cun pajaments dovra l'emprim **Curreger il quint → Stornar il quint**. |
| **Pajà** | Duvrai **Curreger il quint → Stornar il quint**, lura **Crear in quint da substituziun**. Pajaments e notas da credit parzialas laschan avert la marcaziun da controlla. |

Terminai correcturas avant che [allontanar las datas da contact d'in participant ch'è
extrà](03-participant-management.md#allontanar-las-datas-da-contact-suenter-la-sortida). Suenter pudais Vus anc
guardar il quint original, ma betg guardar ina nova calculaziun, betg generar da nov il quint e betg
far in remplazzament.

Avant **Generar da nov il quint** u **Crear in quint da substituziun** mussa la pagina da detagl la
midada spetgada da total ed energia sin basa da valurs mesiradas e tariffas actualas. Sin visurs lads cumpara
ella sper il buttun, sin smartphones sur il buttun. L'import actual, l'import spetgà e la differenza cun il segn plus u minus
cumparan sco text cler. In import betg midà cumpara mo ina giada. In spustament tranter energia locala
e da rait vegn mussà en ina lingia; autras midadas d'energia mussan quantitads veglias e novas. Il
link tar l'import da funtauna resta sut l'acziun. In process da calculaziun che chargia u che n'è
betg reussì impedescha da confermar la nova calculaziun. Ina prevista betg reussida porscha **Empruvar anc ina giada**,
en cas da sbagls da la funtauna da pretsch **Examinar las tariffas**. Questa prevista na mida ni il
quint ni il numer dal quint. Cun confermar vegni calculà da nov; midadas intermediaras pon
influenzar il resultat.

Il PDF memorisà d'in sboz marcà porta la marcaziun **PDF memorisà – las midadas n'èn anc betg
resguardadas**. Il PDF d'in quint emess porta **Quint emess original**: i resta il document emess.
Ina interrupziun u in sbagl lascha vesaivel quest context; il sboz ch'è vegnì calculà da nov cun
success na porta betg pli la marcaziun.

Il quint original emess resta archivà cun ses import oriund e ses PDF. Sche la calculaziun dal
remplazzament d'in quint anc betg pajà na reussescha betg, resta il quint original valaivel.
Il quint da substituziun vegn examinà avant l'approvaziun u
avant la spediziun. Sia communicaziun da resultats cumpareglia summa veglia e nova sco text cler,
menziunescha expressivamain summas nunmidadas ed enumerescha summas d'energia midadas. Persunas cun dretg
d'invista e persunas cun la rolla Administraziun en cuminanzas deactivadas vesan ils mussaments senza acziuns da scriver.

Ina stornaziun cumpletta è disponibla per quints positivs cun pajaments betg bunifitgads u cun ina
nota da credit applitgada. Resta nagin dad omadus, resta la marcaziun averta. Quints cun in total da nulla e
quints cun in pajament als producents na pon betg vegnir stornads.

Participants vesan la marcaziun da controlla sin lur agens quints tramess e pajads, senza mussaments
d'import interns u acziuns administrativas.

## Controllar ils quints

Cliccai sin il numer da quint suttastritgà en la colonna **Participants** per avrir la pagina dals
detagls dal quint.

### Pagina dals detagls dal quint

Duvrai **Copiar** sper **Referenza da pajament** per attribuir in pajament al quint. openZEV
allontanescha ils spazis vids e mantegna las nullas inizialas. En il PDF cumpara la referenza
mo sin la part da pajament QR.

![Pagina dals detagls dal quint](../screenshots/08b-invoice-detail.png)

La pagina da detagl porscha plinavant la proxima acziun da quints: **Approvar** tar in sboz, lura
**Trametter in e-mail** tar in quint approvà. Mintgamai mo in pass cumpara a dretga, sco l'acziun
da correctura. Tar quints tramess resta **Marcar sco pajà** en la charta da pajament. Uschè ditg
che l'e-mail è en la colonna da spetga, resta il buttun da trametter occupà. Sche la spediziun na
reussescha betg, cumpara in messadi da sbagl ed il buttun è puspè disponibel. Correcturas avertas
han prioritad avant questas acziuns normalas. Persunas cun dretg d'invista e persunas cun la rolla
Administraziun en cuminanzas deactivadas
na vesan naginas acziuns da scriver; il PDF sa lascha avrir vinavant.

Sch'in PDF memorisà na sa lascha betg chargiar, chargia **Empruvar anc ina giada** quel danovamain
senza generar da nov il quint. Utilisaders da mo leger na survegnan nagina dumonda da crear in
document.

Il chau da la pagina numna il quint e sper retschavider e perioda da facturaziun ses **Stadi**
actual sco text cler: sboz e **Pajà per part** en aur stgir, approvà, tramess e pajà en verd e
**Stornà** en cotschen en text da sbagl (participants vesan enstagl sche scadì, surpassà u pajà). Il
PDF dal quint sez na stampa nagina lingia da stadi pli; mo in sboz u in quint stornà porta la
designaziun **Sboz** u **Stornà**. Sutvart resumeschan duas retschas da quadrels da cifras
caracteristicas il quint sco il PDF:

- **Total CHF** (la plattina stgira) — la summa da quint definitiva.
- **Summa intermediara CHF** — import avant la TPV.
- **TPV CHF** la TPV registrada sin il quint. En cas d'in ZEV suttamess a la TPV mussa il PDF ina
  summa intermediara da las prestaziuns, sch'el inditgescha separadamain ina indemnisaziun a las
  producentas ed als producents u expensas dadas vinavant suenter la posiziun da la TPV. Questa structuraziun suonda
  la basa da la TPV memorisada. Las notas da credit tiran medemamain a niz la TPV oriunda.

Sche Voss ZEV ch'è suttamess a la TPV ha sbozs d'avant la midada da la TPV d'alimentaziun, generai
da nov quels cun alimentaziun avant l'approvaziun singula u collectiva. L'approvaziun suletta
n'applitgescha betg las [reglas da facturaziun](08-billing-allocation-explained.md#arrundaziun-e-tpv)
actualas.

Sch'il ZEV arrundescha sin 5 raps ([Configuraziun](02-zev-setup.md#arrundaziun-sin-5-raps)),
mussa il champ dal total l'arrundaziun inclusa, p.ex. *incl. Arrundaziun CHF -0.01*.

**Pajaments** (administraziun ed invista) — tge ch'è entrà per il quint: summa retschavida ed anc
averta ed ina lingia per mintga pajament cun data, summa, notizia e persuna che ha registrà. Tar in
quint tramess vesan las persunas cun la rolla Administraziun qua **Registrar in pajament** e **Marcar sco pajà** (vesair
[Registrar pajaments](#registrar-pajaments)). Participants vesan il stadi dal quint, betg las
lingias da pajament.

**Totals d'energia:**

| Cifra da referenza | Descripziun |
|---|---|
| Local kWh | Energia duvrada da la producziun locala (solara). |
| Rait kWh | Energia retratga da la rait externa. |
| Alimentaziun kWh | Energia furnida enavos en la rait. |

**Il document dal quint** — il PDF memorisà è integrà sut las quadras dals indicaturs en ina
prevista dal document cumpletta (la medema datoteca ch'ils participants survegnan per e-mail). El
cuntegna las posiziuns, gruppadas tenor **Categoria da tariffas** (p.ex. Energia, taxa), cun tip,
descripziun, quantitad, pretsch unitar (CHF) e total sco er ina summa intermediara per gruppa. Sch'i
n'è anc betg vegnì creà in PDF, mussa la pagina enstagl **Crear PDF** (mo per l'administraziun dal ZEV e quella da la plattafurma —
participants vesan in simpel messadi che nagin document è disponibel, perquai che l'API refusa lur
emprova da creaziun); la prevista cumpara cura ch'il document exista.

> **Avis:** quints na pon betg vegnir elavurads directamain. Curregiai las datas da basa e generai da
> nov il sboz. Sch'in participant è entrà u extrà durant la perioda, controllai sbozs pli vegls sin
> [Taxas mensilas u annualas](07-tariff-configuration.md#tariffa-da-taxas-fixas) per mais supplementars.
> Generai da nov sbozs pertutgads avant che approvar. Ils quints emess mantegnan lur imports
> oriunds.

## Approvar ils quints

L'approvaziun blochescha in quint e signalisescha ch'el è vegnì controllà.

1. Tschertgai il sboz en la survista da la perioda.
2. Cliccai sin **Approvar** en la lingia u sin la pagina da detagl. Cliccai sin **Approvar tuts**
   per approvar tut ils sbozs da la perioda.

Durant ch'ina singula autorisaziun è en funcziun, pudais Vus midar la vista. Ina conferma u in sbagl
vesais Vus mo, sche Vus restais sin il medem quint u sin la medema perioda.

Il di che Vus approvais il quint daventa la data dal quint. Quel di cumenza er il termin
da pajament. Tramettai perquai il quint curt suenter l'approvaziun. Las datas sin in sboz
èn provisoricas.

**Approvar tuts** mussa quants quints ch'èn vegnids approvads e declera mintga sboz bloccà. In
sboz cun datas da pajament incumplettas sa lascha tuttina avrir, ses PDF mussa in avertiment enstagl
da la part da pajament QR.

- Curregiai adressas mancantas u nunvalaivlas ed approvai danovamain ils quints.
- Creai danovamain il sboz sche l'emettent dal quint u il conto collià cun la referenza è sa midà u
  sch'il sboz ha in QR-IBAN senza referenza QR.

## Generar ed administrar PDFs

La creaziun da PDF è in agen pass separà da la creaziun dal quint.

- **Generar PDF** creescha il PDF per in quint che na posseda anc nagin.
- **Generar da nov** — remplazza in PDF existent (p.ex. suenter l'actualisaziun dal model HTML).
- **Avrir il PDF** avra il PDF generà en in nov tab dal navigatur.

Questas acziuns stattan en cas da basegn en la lingia da quint. **Telechargiar tut ils PDFs** en la
trav da cumond chargia giu tut ils documents da la perioda ensemen.

Sche detagls dal document sa midan cuntinuadamain durant il rendering, po la creaziun cun **PDF
manca** vegnir interrutta. Duvrai danovamain **Generar PDF**, uschespert che questas midadas èn
terminadas. La spediziun dad e-mail repeta automaticamain tals conflicts, èn tut las emprovas
exaustas, cumpara il sbagl en il log d'audit.

Tar agens models che laschan ora la segunda lingia d'adressa, dumandai in admin
d'actualisar il [model da PDF](14-admin-console.md#models-pdf-per-quints), e generai suenter da nov ils PDFs
pertutgads.

## Links d'access per ils participants

Il [code QR dal participant](02-zev-setup.md#access-per-ils-participants-sur-il-quint) opziunal avra in
singul quint senza annunzia. La pagina publica mussa l'[infurmaziun davart la protecziun da datas
dals operaturs](14-admin-console.md#protecziun-da-datas) en la lingua da facturaziun, sche disponibel.

Per in quint cun link betg revocà vesan las persunas che administreschan il ZEV u la plattafurma sin la pagina da detagl la charta
**Link d'access per participants**.

- **Stampà dapi** mussa cura che openZEV ha creà il link.
- **Ultimamain avert** mussa l'ultim clom protocollà u **Mai avert**. openZEV protocollescha
  maximalmain in clom per ura tar l'avertura dals detagls dal quint. Sulet avrir in diagram u in PDF
  na quinta betg.
- **Revocar il link** deactivescha quest link, era sche la cuminanza activescha pli tard puspè l'access
  dals participants.

### Revocar il link

Il link na scada betg automaticamain. Tscherni **Revocar il link**, sch'il quint è ì a la faussa
adressa, sch'ina copia è ida a perder u sch'il link è cumparì en in log partì. Il code QR sin mintga
copia cun quest link na funcziuna lura betg pli. Auters quints salvan lur links. openZEV
protocollescha la revocaziun en il log d'audit.

Suenter il [restabiliment d'ina cuminanza](18-backups.md#tge-che-vus-stuessas-uschiglio-anc-savair)
controllai ils links ch'eran activs il mument da la copia da segirezza. Revocai danovamain ils links
periclitads.

Sch'il participant dovra in remplazzament, generai da nov il PDF cun l'access dal participant
activà. Controllai ch'el haja in nov code avant che Vus al tramettais.

## Trametter quints per e-mail

Uschespert ch'in quint è approvà, al pudais Vus trametter al participant per e-mail.

1. Cliccai sin **Trametter in e-mail** (u sin **Trametter tuts**) en la lingia d'in quint approvà.
2. openZEV metta l'e-mail en la colonna da spetga e controllescha il resultat fin tschintg minutas, inclusiv il temp da
   spetga tranter las repetiziuns automaticas. **Trametter tuts** persequitescha mintga e-mail
   en la colonna da spetga.
3. Durant ch'el spetga mussa il buttun **Vegn tramess…** ed è deactivà.
4. Il pass **Tramess** da la lingia s'actualisescha automaticamain en cas da success u sbagl; in
   sbagl cumpara supplementarmain cotschen sut il participant.

Tar in quint cun il stadi **Tramess** trametta **Pli → Trametter danovamain l'e-mail** in'ulteriura copia.

Sche Vus avais tramess il quint autramain (stampà, surdà persunalmain), tscherni per il quint
approvà **Pli → Marcar sco spedì**. Il quint survegn il stadi **Tramess** senza ch'i vegnia tramess in e-mail.

### Cronologia dals e-mails

Suenter in'emprova dad e-mail tscherni **Mussar la cronologia dals e-mails** en la lingia da quint u
sut **Pli** per controllar il destinatur, il temp, il stadi ed eventuals sbagls.

**Tar ils e-mails** avra gist quest quint. Tscherni là **Mussar la cronologia** per [repeter
in'emprova da spediziun fallada](10-email-configuration.md#cronologia-dals-e-mails).
**Allontanar il filter da quints** mussa puspè la glista da las consegnas. Cun returnar tar
**Quints** vegn mantegnida Vossa perioda da facturaziun.

## Registrar pajaments

Sch'in participant ha pajà l'entir quint, cliccai en la lingia sin **Marcar sco pajà** (visibel tar
quints **Tramess**). Quai registrescha in pajament sur l'import avert cun data dad oz e metta il
stadi sin **Pajà**. I basta in clic. È gia vegnì registrà in import parzial, sa numna la medema
acziun **Marcar il rest sco pajà** e registrescha mo il rest.

Per inditgar l'import u la data da pajament tscherni **Registrar in pajament** en il menu **Pli** da
la lingia u en la charta **Pajaments** dal quint:

![Dialog Registrar pajament](../screenshots/08h-record-payment-dialog.png)

1. Endatai l'import (cumenza tar l'import avert e na dastga betg surpassar quel), la data da
   pajament (betg en il futur) ed opziunalmain ina notizia sco la referenza da banca.
2. Cliccai sin **Registrar in pajament**.

Durant ch'in pajament vegn memorisà, èn acziuns da pajament deactivadas en la tabella u carta
utilisada, er sche Vus serrais il dialog. Suenter memorisar mussa la pagina da detagl ils pajaments
actualisads, il saldo ed il stadi.

In pajament parzial lascha il quint sin **Pajà per part**: uschia è ses stadi ed il pass da
pajament en la tabella da las periodas è marcà sco pass en curs. Uschespert ch'ils pajaments cuvran il total
sa mida il stadi sin **Pajà**. **Marcar il rest sco pajà** registrescha l'entir import restant en ina
giada.

![Charta da pajament d'in quint pajà parzialmain](../screenshots/08f-invoice-payments.png)

In quint da pajament ad in producent (total negativ) na posseda nagin **Registrar in pajament**:
**Marcar sco pajà** registrescha il pajament cumplettamain.

Per curreger in pajament registrà per sbagl al allontanai via il simbol dal chanaster da palpiri en
la charta **Pajaments**. In quint pajà, dal qual ils pajaments restants na cuvran betg pli il total,
turna tar **Tramess**. Pajaments d'in quint stornà na sa laschan betg allontanar.

Per ils quints marcads sco pajads avant l'introducziun da la registraziun dals pajaments è registrà
in pajament per l'entir import cun la data ch'els èn vegnids marcads sco pajads.

## Importar pajaments da la banca

Empè da registrar mintga pajament a maun pudais Vus importar la datoteca da Vossa banca sut
**Facturaziun → Pajaments retschavids**. openZEV registrescha pajaments en CHF che correspundan a
quints tramess. Pussaivels duplicats spetgan sin Vossa controlla.

> **Controllai avant l'import** tgi che ha access a questa cuminanza. Er persunas che pon mo leger
> vesan ils nums ed ils messadis dals pajaders. In conto privat u cuminaivel po cuntegnair pajaments
> che n'han da far nagut cun la cuminanza, cunzunt sche la referenza manca.

### Avant l'emprim import

Sche Vus avais gia registrà pajaments a maun, cumenzai cun datotecas per la perioda suenter l'ultima
registraziun. Pajaments pli vegls ston eventualmain vegnir controllads singularmain.

- **Referenza per l'attribuziun automatica.** Tar in QR-IBAN è ella adina avant maun. Tar in IBAN
  usità activai **Far ina referenza da pajament per quints novs** en las
  [configuraziuns da la facturaziun](02-zev-setup.md#destinatur-dal-pajament).
- **Datoteca.** Telechargiai en Voss e-banking l'avis detaglià dals pajaments retschavids sco
  **camt.054** (XML, versiun 04 u 08, fin 8 MB per datoteca). Tar intginas bancas stuais Vus
  l'emprim empustar l'avis per il conto. Tscherni la varianta cun ils singuls pajaments, betg mo il total
  d'ina registraziun collectiva. PostFinance numna ella *Detailavisierung*, Raiffeisen
  *Sammelbuchungsauflösung*. In extract dal conto (**camt.053**) na po betg vegnir importà.
  Extrahai l'emprim datotecas ZIP.

### Importar ina datoteca

1. Cliccai sin **Importar ina datoteca da la banca**, tscherni ina u pliras datotecas e cliccai sin
   **Importar**.
2. Controllai quants pajaments ch'èn vegnids registrads. Il dumber da pajaments da controllar cumpiglia
   tut ils pajaments da questa cuminanza che spetgan anc sin ina decisiun suenter l'ultima datoteca.

![Pajaments che dovran ina decisiun](../screenshots/08n-bank-payments.png)

openZEV sursiglia pajaments enconuschents e controlla danovamain referenzas betg scleridas. Sche
l'import vegn interrut, pudais Vus importar danovamain la medema datoteca. openZEV na conserva betg la
datoteca.

Duvrai il conto che stat sin Voss quints. Sursiglids vegnan tranter auter pajaments pendents, debits
usitads e pajaments per autras cuminanzas.

> **Impurtant:** Bleras bancas inditgeschan mo pajaments fatgs cun il cedel da pajament. Sch'insatgi
> endatescha sez il numer dal conto e lascha davent la referenza, cumpara il pajament eventualmain mo
> sin l'extract dal conto. Cumparegliai cun l'extract e
> [registrai in tal pajament a maun](#registrar-pajaments).

### Tge che capita cun in pajament

| Pajament | Resultat |
|---|---|
| Correspunda a l'import avert | Il quint vegn mess sin **Pajà**. |
| Pli pitschen che l'import avert | Il quint è **Pajà per part**. |
| Pli grond che l'import avert | Il quint vegn mess sin **Pajà**, il rest resta sut **Da controllar**. |
| Referenza che manca u referenza per in auter conto | **Da controllar** |
| Pussaivel duplicat, er in pajament dal medem import registrà a maun | Controllai l'extract dal conto. Serrai in duplicat senza quint u attribui in pajament separà. |
| Quint gia pajà, stornà u anc betg tramess | **Da controllar** |
| Betg en CHF | **Da controllar**. Registrai a maun sin il quint l'import bunifitgà. |
| Prendì enavos da la banca | In pajament correspundent vegn allontanà ed il quint è puspè avert. Cumparegliai restorns betg sclerids cun l'extract dal conto ed eventualas restituziuns. |

### Decider davart pajaments averts

Mintga pajament sut **Da controllar** inditgescha tge che sto vegnir controllà. Sche la banca ha furnì mo
in total, pliras valutas en ina registraziun collectiva u detagls che na correspundan betg al total,
pudais Vus serrar l'inscripziun, ma betg attribuir ella. Importai la datoteca detagliada per vesair ils
singuls pajaments, er suenter avair serrà il total.

Sche la banca collia pli tard duas inscripziuns che Vus avais gia registrà, controllai omadus quints e
l'extract dal conto. Allontanai la registraziun dubla avant il proxim import. Sche la banca inditgescha
imports, valutas u referenzas differentas per il medem pajament, refusa openZEV l'entira datoteca.
Dumandai a Vossa banca ina datoteca curregida.

- **Attribuir** registrescha il pajament sin in quint. La glista mussa l'emprim ils quints numnads en il
  messadi dal pajament e lura quels cun in import avert correspundent. Sch'in pajament cuvra plirs
  quints, reduci l'import ed attribui lura il rest. **Attribuir** cumpara a partir da la data da
  registraziun da la banca. Sche l'import restant sa mida durant ch'il dialog è avert, serrai il dialog e
  controllai las registraziuns avant che Vus empruvais danovamain.
- **Serrar senza quint** è per daners che n'han da far nagut cun in quint. **Serrar il rest** mantegna las
  registraziuns existentas. Omaduas acziuns stizzan definitivamain il num ed il messadi dal pajader.

Sche Vus allontanais in pajament registrà d'in quint, cumpara el puspè en questa glista. El na vegn betg
registrà danovamain automaticamain.

Sche pliras cuminanzas dovran il medem conto, importai la datoteca en mintgina. Il resultat numna las
autras cuminanzas cun pajaments en la datoteca, sche Vus administrais ellas. In pajament senza referenza
po cumparair en pliras cuminanzas. Mintgina mussa l'import che resta suenter tut las registraziuns.
**Attribuir** svanescha, sch'i na resta nagut. Vesair [transferir cuminanzas cun in conto
cuminaivel](17-zev-transfer.md#pajaments-da-la-banca-sin-in-conto-cuminaivel).

Sco standard vegnan il num ed il messadi dal pajader stizzads suenter 730 dis, u pli baud, sche las datas
persunalas d'in participant vegnan allontanadas. Evitai indicaziuns persunalas en notizias ed en nums da
datotecas. Quellas restan en la cronologia.

## Curreger in quint pajà cun ina nota da credit

In quint pajà (u in tramess cun pajaments) na vegn betg stornà u stizzà, mabain curregì cun ina
**nota da credit**. Avri il quint, cliccai sin **Curreger il quint** en la charta **Notas da
credit** e tscherni:

- **Stornar il quint** bunifitgescha l'entir import retschavì e stornescha il quint. Il quint
  stornà resta cun ses numer. Generai suenter da nov la perioda per emetter in remplazzament. Omadus
  quints èn colliads in cun l'auter: il nov quint mussa **Remplazza…** sut il titel, il
  quint stornà mussa **Remplazzà cun…**.
- **Bunifitgar ina part** bunifitgescha in import (sin il pli la part retschavida che n'è anc betg
  vegnida bunifitgada) e lascha il quint. Nizzegiai quai per ina reducziun sin l'entir quint.

![Dialog Curreger il quint](../screenshots/08i-correct-invoice-dialog.png)

Las notas da credit parzialas repartan la TPV proporziunalmain sin l'entir quint. In quint che
cuntegna mo expensas dadas vinavant dat ina nota da credit senza TPV. Per curreger singulas
posiziuns sin in quint maschadà, stornai il quint, curregi las datas d'entrada e creai in quint da substituziun.

Endatai in **Motiv**; el vegn stampà sin la nota da credit. Las notas da credit survegnan agens
numers (prefix **CN** sco standard, modifitgabel en las configuraziuns da la cuminanza sut
*Facturaziun e pajament*) ed in PDF che Vus pudais avrir en la charta. Il PDF sa basa sin il **Model da nota da credit PDF**, ch'ils admins
elavuran sut *Models*. Participants chattan lur notas da credit sut **Mes documents** (tip *Nota da
credit*), uschespert ch'il PDF exista, e vegnan avisads. Questa copia è fixa: in nov render pli tard
na mida betg quai ch'è vegnì consegnà. Mussa la charta **PDF fallà**, cliccai daspera sin **Crear
PDF**.

![Nota da credit sin in quint stornà](../screenshots/08g-invoice-credit-note.png)

Uschespert ch'ina nota da credit exista, na pon ils pajaments betg pli vegnir allontanads dal quint
ed il quint na po betg pli vegnir stizzà. Quints senza summa d'incassar (pajament als producents) na
sa laschan uschia betg curreger. Ina nota da credit da correctura cumpara er sco lingia negativa en
il quint annual dal participant.

Per controllar la TPV da correcturas anteriuras avri il quint original e sias notas da credit.
Cumparegliai la TPV da questas notas da credit cun la part da la TPV oriunda che correspunda a lur
imports da nota da credit summads avant l'arrundaziun. En cas d'ina divergenza surdais Vus a Vossa
contabilitad il numer dal quint, ils numers da las notas da credit ed ils imports da la TPV per la
reconciliaziun. Las notas da credit emessas mantegnan lur cifras registradas.

### Nota da credit sin il proxim quint

Sco standard na vegn ina nota da credit betg pajada ora. **Ella vegn deducida dal proxim quint
dal participant.** Tar la facturaziun deducescha openZEV las notas da credit avertas dal participant
dal total **suenter la TPV**, a partir da la pli veglia. Las posiziuns, il total intermediar, la TPV
ed il total restan sco calculads. Il quint inditgescha la nota da credit («Nota da credit CN-00001 deducida») e mussa in
import **Da pajar** che la part da pajament QR, l'e-mail e **Registrar in pajament** utiliseschan:

| | |
| --- | --- |
| Total | CHF 108.10 |
| Nota da credit CN-00001 deducida | CHF -50.00 |
| **Da pajar** | **CHF 58.10** |

Sche la nota da credit è pli gronda ch'il quint, importa l'import avert CHF 0.00 (la part QR scroda)
ed il rest vegn transferì sin il proxim quint. In quint cuvert cumplettamain cun ina nota da credit
sto tuttina vegnir muventà vinavant: cliccai sin **Marcar sco pajà**. Cun questa acziun na vegn registrà nagin pajament.

- **Ils sbozs reservan notas da credit.** Ina nota da credit scuntrada sin in sboz è consumada,
  uschè ditg ch'il sboz exista. Generar da nov, stizzar u annullar dat liber la nota da credit, ed
  il remplazzant dovra ella danovamain.
- **Annullar dat liber notas da credit.** **Stornar il quint** dat liber la nota da credit utilisada
  per il proxim quint, er sch'il quint è gia pajà. Il quint stornà mussa vinavant ses stan oriund.
- **Stornar in quint pajà cun nota da credit** bunifitgescha ils pajaments retschavids, minus las
  notas da credit parzialas anteriuras. La nota da credit scuntrada è puspè disponibla. Sche Vus
  stornais in quint pajà **mo cun ina nota da credit**, vegn quella dada libra senza ch'i vegnia
  emessa ina nova nota da credit.
- **Las notas da credit parzialas** na pon betg surpassar ils pajaments retschavids, minus las notas
  da credit parzialas anteriuras. In quint pajà mo cun ina nota da credit stornais Vus e generais al
  da nov.

### Restituir la nota da credit

Sch'insatgi sorta u vul simplamain avair pajà ora ils daners, pajai ora il rest d'ina nota da credit
averta: cliccai sin il simbol da restituziun en la charta **Notas da credit** dal quint per il qual
la nota da credit è vegnida emessa. Inditgai la data da pajament ed opziunalmain ina notizia (p.ex. Referenza da banca) e
cliccai sin **Registrar la restituziun**. openZEV registrescha l'entir import da la colonna **Restant**
sco restituì. La nota da credit mussa lura
**Restituida**. Il transferiment sez succeda ordaifer openZEV. Las notas da credit scuntradas
cun in sboz valan sco consumadas e pon vegnir restituidas pir suenter ch'il sboz è vegnì stizzà u
stornà. Ina nota da credit mussa ses stadi (**Averta**, **Consumada** u
**Restituida**), sia summa restanta e per tge quints ch'ella è vegnida applitgada.

In dabun avert impedescha d'[allontanar las datas da contact d'in anteriur
participant](03-participant-management.md#allontanar-las-datas-da-contact-suenter-la-sortida), er sche l'ultim
quint è pajà.

## Stizzar quints

Quints pon vegnir stizzads per rectifitgar datas falladas u datas da test.

1. Avri **Pli** en la lingia e cliccai sin **Stizzar il quint**.
2. Confermai en il dialog da conferma.

**Reglas da visibilitad per stizzar:**

- L'administraziun po stizzar **sbozs** e **quints stornads** che n'èn mai vegnids approvads
  cun **Pli → Stizzar il quint**.
- **Mintga stadi** Admins pon stizzar uschè ditg ch'i n'existan nagins pajaments u notas da credit.

La stizzada è definitiva. Il quint vegn allontanà da la banca da datas.

## Rapport annual, quints annuals e survistas fiscalas

Avri **Rapports** (`/reports`) e tscherni sura in onn. Standard è l'onn ch'è vegnì terminà sco ultim.

![Pagina da rapports](../screenshots/23-reports.png)

**Ils administraturs da la plattafurma e las persunas cun la rolla Administraziun u Invista** vesan l'emprim il rapport annual dal ZEV tschernì:

- **Indicaturs** **Quota d'agen consum** da l'onn (part da la producziun da ZEV ch'è vegnida
  utilisada en il ZEV), **Grad d'autonomia** (part dal consum da ZEV che è vegnì cuvrì tras l'atgna
  producziun), producziun e consum total, respargn total dals participants e retgav supplementar
  total dals producents envers la tariffa d'alimentaziun. Ha l'onn precedent datas da mesiraziun,
  cumparan sias quotas per cumparegliar sutvart.
- **Andament sur l'onn** — omaduas quotas mais per mais. L'onn precedent è marcà cun stritgs; mais
  senza datas restan vids.
- **Niz per participant** — consum da mintga participant, cumpart dal ZEV, grad d'autonomia e
  respargn: quant che la forza electrica dal ZEV custava, tge che las medemas kWh avessan custà per
  la tariffa da rait media da lur quints e la differenza. Quai èn las medemas cifras da respargn sco
  sin mintga quint annual. I quintan mo quints approvads — nagins sbozs e nagins quints stornads.
  Senza quints en l'onn na cumpara nagin respargn.
- **Vendita locala vs. Indemnisaziun per l'alimentaziun** per producents: tge che la vendita en il
  ZEV ha purtà, quant ch'ils producents avessan gudagnà cun alimentar la medema quantitad d'electricitad en la rait e la differenza (il
  **Retgav supplementar**). La cumparegliaziun resguarda tut las tariffas d'alimentaziun applitgablas
  da mintga interval, inclusiv periodas procentualas sin basa dal pretsch da rait, dals minimums
  contractuals e dals pretschs consultads. In retgav supplementar negativ munta ch'il pretsch dal
  ZEV è stà sut la tariffa d'alimentaziun. In **—** signifitga che la cumparegliaziun n'è betg
  disponibla per questa persuna: in quint da l'onn respectiv è vegnì fatg avant che memorisar quest indicatur
  (generar da nov sbozs per cumplettar el) u ch'ina tariffa necessaria, ina perioda procentuala u in
  pretsch mancava. Pretschs che mancan mo per cumparegliar na blocheschan betg la facturaziun.

Las quotas dovran las medemas definiziuns sco **Bilantscha energetica**, uschia che las cifras
correspundan. In onn senza datas da mesiraziun mussa persuenter in curt avis.

Tscherni il simbol da download sper in chau da diagram u tabella per memorisar questa secziun sco CSV.
**Andament sur l'onn** exportescha kWh mensilas ed las quotas mensilas da l'onn tschernì e da l'onn precedent. Mais senza valurs
mesiradas han nulla kWh e quotas vidas. Downloads da tabellas cuntegnan nums ed IDs da participants
en la successiun mussada senza summas. Cumparegliaziuns che mancan restan vidas.

Utilisai en Excel **Datas → Or da Text/CSV** cun **UTF-8** e **Comma**. Tegnai nums sco text. Sche
Excel spetga commas decimalas, deactivai l'identificaziun automatica dal tip e tscherni **Transfurmar
datas**. Il CSV dovra puncts decimals. Per colonnas da dumbers duvrais Vus [**Midar tip → Cun schema
territorial**](https://learn.microsoft.com/en-us/power-query/data-types#document-or-project-locale)
cun **Dumber decimal** e **Englais (Stadis Unids)**.

È in punct da mesiraziun marcà sco **Producziun davos il quintader** (guardar [Puncts da
mesiraziun](04-metering-points.md#producziun-davos-il-quintader)), deriva il grad d'autonomia dal
participant da ses agen sistem, sch'i èn avant maun avunda datas. Il CSV marchescha questa funtauna
sco `own_system`. Uschiglio mussa la tabella **—** ed il CSV lascha vid la quota. kWh da consum e da
producziun restan intacts. Tar quests quintaders quintan ils indicaturs dal ZEV mo il surpli furnì a
la cuminanza. Las quotas descrivan il barat d'energia al punct da colliaziun ed excludan
l'electricitad consumada directamain davos il quintader d'electricitad.

Sut il rapport, sut **Documents annuals**:

- **Survista fiscala** chargia giu la survista fiscala annuala dal ZEV per producents sco PDF.
- **Quint annual** elavura in ZIP cun ils quints annuals da tut ils participants dal ZEV tschernì.
  Chargiai giu el, cura ch'el è pront. Vus pudais returnar suenter ina nova chargiada, links scadan
  suenter 24 uras. Exports parzials cuntegnan ina datoteca `omitted.txt` cun rendaquints che n'han
  betg pudì vegnir creads.

**Participant:** avri **Quint annual** (`/me/statement`) per leger il quint annual che Vossa
cuminanza ha **emess** u midai al tab **Survista fiscala** per la survista da finanzas. La pagina numna la
data d'emissiun; **Telechargiar il PDF** memorisescha il document. **Avrir en in nov register**
mussa il medem PDF. La glista annuala porscha ils onns cun document avant maun e **Survista
fiscala** cumpara mo sche Vus possedais ina (per producents). Sche Vossa cuminanza n'ha anc betg
emess insatge, annunzia la pagina quai, uschespert ch'ella emetta in document, cumpara quel qua e
sut **Mes documents**. Tscherni **Empruvar anc ina giada**, sche la pagina na po betg vegnir chargiada. La nova
emissiun remplazza il quint annual precedent sin questa pagina (il quint annual precedent resta sut
**Mes documents** sco **Remplazzà**). La survista fiscala mussa ils retgavs nets dals producents
da l'energia locala e da l'indemnisaziun per l'alimentaziun. Quint annual e survista
fiscala quintan ils medems quints sco il rapport annual: quints approvads, betg stornads,
independentamain dal stadi da pajament.

Novs quints mussan venditas e cumpras localas separadamain en la survista fiscala era tar in
pretsch da nulla u sut. Tar in pretsch negativ paja il producent al cumprader.

![Documents annuals dals participants cun rendaquint integrà](../screenshots/23b-participant-annual-statement.png)

Quests documents utiliseschan Voss consum, Voss quints e Voss respargn. L'administraziun da
Vossa cuminanza als emetta per regla suenter la fin da la facturaziun annuala. La
cuminanza tschernida stat sur il titel da la pagina.

## Schliar problems

### En la survista da la perioda na cumparan nagins participants

**Motivs:**
- Nagina commembranza na sa cruscha cun la perioda tschernida ed i na dat nagins quints per
  exact questas datas.
- Igl è selecziunà il fauss ZEV (controllar il num da la cuminanza sur il titel da la pagina).

**Correctura:**
1. Controllai il num da la cuminanza sur il titel da la pagina (cliccai sin quel per tscherner in auter).
2. Controllai che la commembranza dal participant cumpiglia almain in di en la perioda.
   Vesair [Administrar ils participants](03-participant-management.md).

### Ils totals dals quints paran fauss

1. Controllai sche ils [pretschs tariffars](07-tariff-configuration.md) èn corrects per la perioda.
2. Controllai la cumplettadad da [Datas da mesiraziun](06-metering-analysis.md) — valurs mesiradas
   mancantas fan che memia pauca energia vegn messa a quint.
3. Examinai la [logica da facturaziun](08-billing-allocation-explained.md) per la repartiziun
   tranter energia locala e da rait.
4. Curregiai sche necessari las datas e generai da nov il quint, uschè ditg ch'el è in sboz.

### E-mail betg arrivà tar il participant

Examinai [Cronologia dals e-mails](#cronologia-dals-e-mails) e suandai lura ils [Pass en cas da sbagls da
consegna](10-email-configuration.md#e-mail-fallà-u-betg-retschavì).

## Modas da proceder cumprovadas

- **Controllai la cumplettadad da las datas da mesiraziun** avant che generar quints. Il filter
  **Problems** enumerescha tut ils participants cun datas che mancan e mintga lingia numna ils
  quintaders pertutgads ed il dumber da dis che mancan.
- **Approvar suenter examinaziun** avrir la pagina da detagls dal quint e controllar il document dal
  quint integrà (posiziuns e totals) avant che approvar.
- **Generar PDFs avant la spediziun** — betg necessari, ma uschia pudais Vus controllar il document
  avant che trametter quel per e-mail.
- **Approvai il quint pir cur ch'el è definitiv** — ina giada ch'in quint è approvà, na po el betg pli vegnir
  generà da nov. Curregiai las datas e las tariffas uschè ditg ch'el è in sboz.

## Proxims pass

- **Configurar la spediziun dad e-mails:** [Configurar ils e-mails](10-email-configuration.md)
- **Chapir la logica da facturaziun:** [Co funcziunan la repartiziun da l'energia e la
  facturaziun](08-billing-allocation-explained.md)
- **Administrar las tariffas:** [Configurar las tariffas](07-tariff-configuration.md)

Reparaturas da marcas da temp Legacy CSV marcheschan quints medemamain per controllar, era periodas
da mintga vart d'in cunfin da data svizzer. Lur mussament numna ina correctura da la marca da temp
CSV empè d'ina furniziun SDAT u stizzada d'in import.

L'avis davart la controlla da las datas enumerescha a l'entschatta las 20 correcturas las pli novas.
Avri ils detagls dal quint e tscherni **Mussar tuts** per controllar in decurs avert pli lung;
**Mussar ils 20 pli novs** al reducescha puspè. La survista da la perioda mantegna la cifra cumpletta, ma
furnescha mo las 20 pli novas inscripziuns da mussaments per quint.
