# Configurar ils e-mails

## Survista dals e-mails

openZEV trametta ils quints per e-mail en il fund. Mintga cuminanza po adattar tema e text. openZEV
protocollescha emprovas da distribuziun e sbagls e repeta automaticamain fin a trais giadas spediziuns
che n'èn betg gartegiadas.

![Spediziun dad e-mails e repetiziuns](../screenshots/08e-billing-emails.png)

## Configuraziun SMTP (variablas da l'ambient)

La spediziun da l'e-mail vegn configurada cumplettamain sur variablas da l'ambient en Vossa datoteca
`.env` (u en l'ambient da Docker). Per configuraziuns da SMTP na datti nagina interfatscha d'admin.

### Variablas necessarias

| Variabla | Intent | Exempel |
| --- | --- | --- |
| `EMAIL_BACKEND` | Classa da backend d'e-mail da Django | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST` | Num da host dal server SMTP | `smtp.gmail.com` |
| `EMAIL_PORT` | Port dal server SMTP | `587` |
| `EMAIL_USE_TLS` | Activar la criptaziun TLS | `True` |
| `EMAIL_HOST_USER` | Num d'utilisader per autentificaziun SMTP | `your-email@gmail.com` |
| `EMAIL_HOST_PASSWORD` | Pled-clav u token d'applicaziun per autentificaziun SMTP | `app-specific-password` |
| `DEFAULT_FROM_EMAIL` | Adressa dal speditur per tut ils e-mails che van ora | `openzev@example.com` |
| `EMAIL_TIMEOUT` | Secundas fin al timeout dal server SMTP (opziunal) | `20` |

### Svilup e producziun

| Ambient | Valur da `EMAIL_BACKEND` | Effect |
| --- | --- | --- |
| Svilup | `django.core.mail.backends.console.EmailBackend` | Scriva ils e-mails en la consola u en ils logs senza als trametter |
| Producziun | `django.core.mail.backends.smtp.EmailBackend` | Trametta e-mails sur il server SMTP configurà |

Exempel da `.env` per la producziun:

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=openzev@example.com
```

Tar `DEBUG=False` refusa `manage.py check` il backend da la consola sco er ina configuraziun da SMTP
senza `EMAIL_HOST` u `DEFAULT_FROM_EMAIL`. Il model productiv cuntegna questas variablas per che la
spediziun na fineschia betg senza avis en ils logs dals containers.

Suenter midadas vi da las configuraziuns dad e-mail, creai danovamain ils servetschs che tramettan
e-mails. Per ina release exequi il cumond en l'ordinatur da la datoteca da Compose telechargiada.
Per ina versiun cumpilada a partir dal code da funtauna duvrai l'ordinatur principal dal repository.

| Stack | Datoteca da l'ambient | Cumond |
| --- | --- | --- |
| Release | `.env` | `docker compose up -d app worker` |
| Versiun fullstack cumpilada a partir dal code da funtauna | `backend/.env` | `docker compose -f docker-compose.fullstack.yml up -d app worker` |
| Frontend e backend separads | `backend/.env` | `docker compose up -d backend worker` |

Il stack da svilup dovra il backend da consola. Legiai ils messadis dad e-mail en ils logs da backend e worker cun
`docker compose -f docker-compose.dev.yml logs backend worker`. Tegnai datas d'access SMTP ordaifer
la datoteca d'exempel en la controlla da versiuns.

### Avis da l'operatur

Mettai `JOB_FAILURE_ALERT_EMAIL=operations@example.org` sin mintga worker cun ina suletta adressa dad e-mail. Mo ils gestiunaris da l'installaziun dastgan avair access a questa chascha postala. Laschai vid il champ per deactivar [avertiments per jobs
critics](14-admin-console.md#avis-davertiment-tar-jobs-critics) (standard). Creai da nov tut ils
workers suenter midadas. Controllai lur logs da partenza sin avertiments, sche la configuraziun è
sbagliada u cuntegna pliras adressas. Utilisai sin mintga worker la medema banca da datas per il
cache da Valkey ed il medem prefix da clav per supprimer duplicats. Ils avis dovran il backend
dad e-mail configurà survart ed in text fix, independentamain dals models da las cuminanzas.

## Models dad e-mail

Las persunas cun dretgs d'administraziun dal ZEV adatteschan ils e-mails da facturaziun sut **Configuraziun dal ZEV → Documents ed e-mails**.

![Configuraziuns davart documents ed e-mails](../screenshots/06c-zev-documents-settings.png)

Admins fixeschan ils standards da la plattafurma sut **Plattafurma → Models → Models dad e-mail**.
Sis ulteriurs models valan per l'entira plattafurma: per l'invit als participants, la conferma da l'adressa dad e-mail, ils
links d'annunzia da quints QR, ils invits da cuminanzas, las communicaziuns d'access e la consegna
da documents. Lur tegnaplazzas chattais Vus sut [Models dad
e-mail](14-admin-console.md#models-dad-e-mail).

### Champs da model

| Champ | Intent | Standard |
| --- | --- | --- |
| **Object** | Lingia da tema da l'e-mail | `Quint {invoice_number} – {zev_name}` (en la lingua da quint da la cuminanza, vesair sutvart) |
| **Text** | Cuntegn dal messadi dad e-mail | Guardar il model da standard sutvart |

Fixai il tema ed il text independentamain in da l'auter. **Adattar** cumenza cun il text da la
plattafurma. Cun **Duvrar il standard da la plattafurma** vegn il text persunalisà stizzà cur che
Vus memorisais las midadas.

Ina valur persunalisada memorisada ha la precedenza, er sch'ella correspunda al standard actual
da la plattafurma. Midadas posteriuras da la plattafurma pertutgan mo champs ertads. **Betg memorisar**
restabilescha il text memorisà u la prevista ertada.

### Variablas da model

Duvrai tegnaplazzas per persunalisar:

| Tegnaplazza | Remplazzà cun | Exempel |
| --- | --- | --- |
| `{invoice_number}` | Numer dal quint | `INV-2026-001` |
| `{zev_name}` | Num da la cuminanza ZEV | `Solar Cooperative` |
| `{participant_name}` | Num cumplet dal participant | `Alice Mueller` |
| `{period_start}` | Data da cumenzament da la perioda da facturaziun (tenor configuraziuns regiunalas) | `01.01.2026` |
| `{period_end}` | Data finala da la perioda da facturaziun (tenor configuraziuns regiunalas) | `31.01.2026` |
| `{due_date}` | Data da scadenza (tenor configuraziuns regiunalas; vid, sche betg mess) | `14.02.2026` |
| `{total_chf}` | Total dal quint en CHF | `123.45` |
| `{amount_due_chf}` | Import anc da pajar en CHF: il total minus las notas da credit gia deducidas | `98.45` |
| `{inbox_url}` | Link tar **Mes documents** dal participant; vid senza conto | `https://app.example.com/me/documents` |

### Model da standard

Il text predefinì sa drizza tenor la **Lingua dals quints** da la cuminanza (register Facturaziun e
pajament): tudestg, franzos, talian, rumantsch grischun u englais. **Duvrar il standard da la
plattafurma** al mussa en questa lingua. In text memorisà da Vus u da l'administratur da la
plattafurma vegn duvrà senza midadas per mintga lingua e na vegn perquai betg translatà. Qua
sutvart vesais Vus il text rumantsch.

**Object:**
```
Quint {invoice_number} – {zev_name}
```

**Text:**
```
Bun di {participant_name}

En l'agiunta chattais Vus Voss quint d'energia per la perioda dals {period_start} fin ils {period_end}.

Import da pajar: CHF {amount_due_chf}

Cordials salids
{zev_name}
```

Sch'in model cuntegna in tegnaplazza nunvalaivel (sbagl da tippar u variabla betg sustegnida),
protocollescha il sistem in avertiment e dovra il model da standard qua survart.

Duvrai mo tegnaplazzas cun nums simpels. Expressiuns cun attributs u index vegnan refusadas. Ils models dastgan
cuntegnair fin 20'000 segns. Ladezzas e precisiuns dal format dastgan cumpigliar maximalmain quatter
cifras e betg esser pli grondas che 1'000. Er per valurs pli grondas dovra openZEV il model da
standard. Per il tema ed il text vegn il standard duvrà independentamain in da l'auter.
Questas limitas na valan betg per l'entir text generà. Sche Vus duvrais ina variabla pliras giadas, po il text daventar pli lung.

## Avis davart dis senza valurs mesiradas

Lantschai il planisader ed il worker, configurai SMTP e fixai `FRONTEND_URL` sin l'adressa publica
da l'app per ch'ils links avrian la pagina **Qualitad da las datas**. Mintga persuna cun dretgs
d'administraziun activs [activescha ils e-mails per sasezza](06-metering-analysis.md#avis-per-ladministraziun-dal-zev).
Ils messadis han in text fix e vegnan tramess mo a l'adressa dad e-mail dal conto respectiv.
openZEV emprova ina suletta giada da trametter l'e-mail. Sche la spediziun na reussescha betg,
resta l'avis visibel sut il sain.

## Trametter quints

Sche Vus [tramettais in quint approvà](09-invoice-management.md#trametter-quints-per-e-mail),
creescha openZEV in'endataziun en il log dad e-mails cun il stadi `pending` e metta l'adressat ed
il quint en la colonna da spetga per in worker da Celery.

### Process da consegna

1. Il worker generescha il PDF en cas da basegn. Per mintga champ dovra el en questa successiun
   il text persunalisà da la cuminanza, il text persunalisà da la plattafurma u il text integrà.
2. El agiunta `invoice_<number>.pdf` e trametta il messadi via SMTP.
3. Sch'il server accepta il messadi, memorisescha openZEV il temp da spediziun e metta in quint
   approvà sin **Tramess**. Sch'il server refusa il messadi u sch'el n'è betg cuntanschibel,
   memorisescha openZEV il sbagl e [repeta automaticamain la spediziun](#cumportament-da-repetiziun).
   Sche la resposta dal server va a perder, è la [Consegna betg clera](#consegna-betg-clera).

## Stadi da la consegna dals e-mails

| Stadi | Muntada | Acziun |
| --- | --- | --- |
| **Pendent** (`pending`) | En la spetga u gist en spediziun | Spetgai fin ch'il stadi s'actualisescha |
| **Spedì** (`sent`) | Il server da SMTP ha acceptà il messadi | Controllai l'ordinatur da spam sch'el n'è betg arrivà |
| **Betg reussì** (`failed`) | Il server da mail ha refusà l'e-mail u n'è betg stà cuntanschibel, u la spediziun n'ha betg cumenzà | Controllai ils sbagls, empruvai danovamain u curregi l'adressa |
| **Consegna betg clera** (`unknown`) | La spediziun è vegnida interrutta, l'e-mail è eventualmain arrivà | [Decider co vinavant](#consegna-betg-clera) |

### Cronologia dals e-mails

Tscherni **Mussar la cronologia** sut **Facturaziun → E-mails** u **Mussar la cronologia dals e-mails**
en la [lingia dal quint](09-invoice-management.md#cronologia-dals-e-mails). Mintga emprova mussa retschavider,
tema, temp, stadi ed eventuals sbagls.

Sut **Facturaziun → E-mails → Mussar la cronologia** pon las persunas cun dretgs d'administraziun dal ZEV ed ils admins da la plattafurma cun dretgs da scriver
repeter l'ultima emprova, sch'ella ha fatg naufragi tar in quint approvà, tramess u pajà. Il buttun **Trametter
danovamain** dovra l'adressa oriunda. El n'è betg disponibel, sche questa adressa è allontanada u
sch'il participant è vegnì anonimisà.

## Tractar sbagls dad e-mail

### E-mail fallà u betg retschavì

Avri **Facturaziun → E-mails → Mussar la cronologia** ed examinai l'ultima emprova. Cumparegliai il
destinatur cun l'adressa sut [Participants](03-participant-management.md).

- **Emprova fallada, adressa correcta.** Spetgai la fin da las [repetiziuns
  automaticas](#cumportament-da-repetiziun) e tscherni lura **Trametter danovamain** per la medema adressa.
  Quai funcziuna era tar quints pajads, sche l'emprova malgartegiada ha anc in retschavider.
- **Adressa faussa u mancanta.** Controllai e curregi l'adressa dad e-mail dal participant.
  E-mails gia mess en la colonna da spetga, repetiziuns automaticas e **Trametter danovamain** dovran vinavant
  l'adressa oriunda. Per duvrar l'adressa actuala tscherni **Trametter in e-mail** tar in quint
  approvà u **Pli → Trametter danovamain l'e-mail** tar in quint tramess. Tar quints pajads
  tramettais Vus il PDF manualmain.
- **E-mail tramess, ma betg retschavì.** Dumandai il participant da controllar l'ordinatur da spam.
  L'acceptaziun tras SMTP na conferma betg l'entrada en la chascha postala.
- **Distribuziun manuala.** Telechargiai il PDF ed al tramettai al participant. Sch'il quint è anc
  approvà, tscherni **Pli → Marcar sco spedì**.

### Consegna betg clera

Sche openZEV vegn terminà durant la spediziun u sche la colliaziun vegn interrutta avant ch'il
server dad e-mail respunda, na pon ins betg eruir sche l'e-mail è vegnì tramess. openZEV na
trametta mai danovamain in tal e-mail en moda automatica. Uschiglio pudess il participant
survegnir il quint duas giadas.
Era **Trametter tuts** lascha ora il quint.

Il quint mussa en la glista da periodas e sin la **Survista** **Spediziun dad e-mail betg clera**:
immediatamain suenter in'interrupziun da la colliaziun u circa ina mes'ura suenter
in'interrupziun dad openZEV. Per sclerir la situaziun procedai sco suonda:

1. Dumandai il participant, sche l'e-mail è arrivà u controllai il log da Voss mailserver.
2. Avri il quint cun **Controllar la consegna**. Sch'i ston vegnir controlladas er las valurs
   mesiradas, stattan las opziuns da consegna sut l'avis da correctura.
3. Cliccai sin **Marcar sco spedì** sch'el è arrivà, uschiglio sin **Trametter danovamain l'e-mail**.

Sch'in e-mail è vegnì interrut gia avant che vegnir surdà al mailserver, cumpara el sco **Betg
reussì** cun l'indicaziun *Interrut avant la spediziun*. El n'è betg vegnì tramess. Vus al pudais
pia trametter danovamain. Sche l'incumbensa era anc en la spetga, po quai durar quatter uras u dapli.

### Problems frequents

| Problem | Raschun probabla | Soluziun |
| --- | --- | --- |
| Spediziun resta sin `pending` | Il worker spetga u n'ha anc registrà nagin resultat | Controllai ils logs dal worker, dal planisader e da SMTP avant che Vus tramettais danovamain. openZEV [marquescha ils e-mails interruts](#consegna-betg-clera) automaticamain |
| La spediziun da tut ils e-mails fa naufragi | Configuraziun SMTP u datas d'access faussas | Examinai `.env` e creai da nov ils containers da l'applicaziun e dals workers |
| E-mails na gartegian betg per singuls participants | Adressa dad e-mail nunvalaivla | Actualisai l'adressa dad e-mail sut [Participants](03-participant-management.md) |
| La spediziun dad e-mails na reussescha betg per in'entira domena | Il purschider blochescha u restrenscha | Contactai il purschider e controllai las endataziuns SPF/DKIM/DMARC |

## Cumportament da repetiziun

Sch'il server dad e-mail refusa in e-mail u n'è betg cuntanschibel, repeta Celery la spediziun
fin a trais giadas en intervals da circa 60 secundas. Per mintga emprova datti in'atgna
endataziun en il log. Uschè ditg che la proxima emprova spetga, mussa il quint **Vegn tramess…**.
Suenter tschintg minutas smetta la pagina dal quint da controllar il status automaticamain.
Cun actualisar il status na tramettais Vus nagin ulteriur e-mail. Sche er l'ultima emprova
na gartegia betg, controllai l'adressa avant che repeter la spediziun a maun. En cas d'ina
[consegna betg clera](#consegna-betg-clera) na repeta openZEV mai la spediziun automaticamain.

Suenter ina repetiziun manuala s'actualisescha il status automaticamain. Sch'el n'è betg sa midà
suenter 90 secundas, tscherni **Controllar il status** per actualisar senza trametter danovamain l'e-mail. In retard
sulet na munta betg in sbagl da spediziun.

## Archivaziun ed observanza da las prescripziuns

La cronologia da spediziun mussa l'emprim las emprovas las pli novas. Per proteger las datas
stizza openZEV mintga di las adressas dals destinaturs ed ils messadis d'errur ch'èn pli vegls
che 730 dis tenor la configuraziun da standard (`PRIVACY_EMAIL_LOG_RETENTION_DAYS`). Senza
destinatur en l'endataziun dal log na pudais Vus betg repeter la spediziun.
Vesair [Administraziun da la plattafurma](14-admin-console.md).

## Modas da proceder cumprovadas

- Controllai messadis **mo en svilup** cun il backend dad e-mail da consola.
- Duvrai in pled-clav specific per l'app, sch'il purschider d'e-mails porscha in tal.
- Quints betg consegnads correctamain cumparan sin **Survista**. Controllai il decurs sut
  **Facturaziun → E-mails** e tegnai actualisadas las adressas sut
  [Participants](03-participant-management.md).

## Proxims pass

- **Trametter quints:** [Administrar ils quints](09-invoice-management.md#trametter-quints-per-e-mail)
- **Administrar ils participants:** [Administrar ils participants](03-participant-management.md)
- **Endrizzar il ZEV:** [Endrizzar e configurar il ZEV](02-zev-setup.md)
