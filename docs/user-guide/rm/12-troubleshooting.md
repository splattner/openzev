# Schliar problems

## Problems generals

### L'applicaziun na parta betg

**Problem:** Ils servetschs dad openZEV na partan betg u s'interrumpan durant la partenza.

**Diagnosa:**
```bash
docker compose logs
```

**Raschuns frequentas:**

| Sintom | Motiv | Soluziun |
| --- | --- | --- |
| Port gia occupà | Autra app sin 8080 (Dev-Stack: 5173, 8001, 5432, 6379) | `lsof -i :8080` e fermar il process che occupa il port u midar l'attribuziun dal port en la datoteca Compose |
| App cumenza permanentamain da nov, Log numna `accounts.E0xx` u `SECRET_KEY` | Ina configuraziun productiva necessaria en `.env` (`backend/.env` tar il build dal code da funtauna) manca u è faussa | Curreger la configuraziun numnada — vesair [Manaschi en producziun cun Docker Compose](01-getting-started.md#2-configurar-env) |
| Errur da colliaziun cun la banca da datas | PostgreSQL na va betg | Examinar il servetsch `db` cun `docker compose ps` |
| Permissiun refusada | Problem d'autorisaziun da datotecas | `docker compose down && docker compose up -d` |

### Nagin access al frontend

**Problem:** http://localhost:8080 na chargia betg.

**Examens:**
1. Curra il container d'applicaziuns ed è el `healthy`? `docker compose ps` — vesair [Nov start e
   stadi](01-getting-started.md#nov-start-e-stadi)
2. Empruvai da lantschar da nov: `docker compose restart app`
3. Controllai ils logs: `docker compose logs app`
4. Conflict da port? È il port 8080 occupà? `lsof -i :8080`

### Nagin access a l'API

**Problem:** Las dumondas a l'API furneschan in sbagl u na reusseschan betg a stabilir ina colliaziun.

**Diagnosa:** Clamai in punct final che na dovra nagina annunzia e che legia la banca da datas:

```bash
curl -i https://your-openzev.example.com/api/v1/auth/privacy-notice/
```

Sche backend e banca da datas funcziunan, furnescha el `200` ed ina inscripziun per lingua, per exempel
`{"en":"","de":"","fr":"","it":"","rm":""}`. En il manaschi productiv duvrais Vus l'adressa publica:
`localhost` furnescha `400`, sch'i na stat betg scrit en `ALLOWED_HOSTS`. Il demo-stack respunda sut
`http://localhost:8080`, il dev-stack (`docker-compose.dev.yml`) sut `http://localhost:8001`.

**Examens** tar mintga autra resposta:

1. Va il backend? `docker compose ps`
2. Controllai ils logs: `docker compose logs app` (`backend` tar la construcziun da code da funtauna
   da dus containers)
3. È la banca da datas colliada? `docker compose logs db`
4. Per tschertgar ulteriurs sbagls examinai Valkey per Celery.

## Autentificaziun ed access

### Annunzia betg pussaivla

| Sintom | Raschun probabla | Soluziun |
| --- | --- | --- |
| «L'annunzia n'è betg reussida. Controllai Vossa adressa dad e-mail e Voss pled-clav.» | Adressa dad e-mail faussa u pled-clav fauss | S'annunziar cun l'adressa dad e-mail, betg cun il num d'utilisader. Examinai ils [Contos da demonstraziun](01-getting-started.md#contos-da-demonstraziun); tar ina nova instanza da producziun [crear l'emprim conto d'administratur](01-getting-started.md#crear-lemprim-conto-dadministratur) |
| Participants n'han mai mess in pled-clav | Link d'invit betg duvrà u scadì | Tar in conto exclusivamain da participant trametta l'administraziun via **⋯** en la lingia in nov link d'invit. En cas da dretgs d'administraziun/d'invista utilisais Vus enstagl l'invit d'access |
| Ils participants han emblidà il pled-clav ch'els han tschernì sezs. | Pled-clav actual nunenconuschent | As annunziai sur in link d'invit u d'annunzia d'in quint, terminai l'eventuala verificaziun a dus facturs ed avri **Conto → Segirezza → Redefinir il pled-clav** entaifer 15 minutas. Vesair [Emblidà il pled-clav](03-participant-management.md#emblidà-il-pled-clav) |
| Restabiliment dal pled-clav scadì | Passa 15 minutas dapi la terminaziun da l'annunzia cun il link | Danovamain s'annunziar via in link da participant e repeter. Contos cun access independent dovran lur login normal |
| Memorisà il pled-clav, ma ils detagls dal conto n'han betg pudì vegnir actualisads | Il pled-clav è vegnì memorisà, l'actualisaziun da la pagina dal conto ha lura fallì | Chargiar da nov la pagina. Sche Vus vegnis intimads d'As annunziar, duvrai il nov pled-clav |
| Ils codes da Vossa app d'autentificaziun na pon betg vegnir controllads | Il server na po betg leger las configuraziuns da las apps d'autentificaziun, per il solit suenter in restabiliment u ina midada da clav | Duvrai in code da restabiliment u ina passkey u As drizzai ad in administratur. Vesair [Bloccà?](11-roles-and-permissions.md#bloccà) |
| «Permission denied» (access refusà) | Voss conto n'ha nagin access u mo access da lectura a questa cuminanza | Dumandar l'access a l'administraziun dal ZEV (u admin) sut **Endrizzar → Configuraziun → Persunas ed access** |
| Tut las sesidas èn terminadas senza che Vus hajas tschernì da sortir | Midà pled-clav u e-mail, reinisialisà il segund factur u exequì **Terminar tut las sesidas** per Voss conto | Danovamain s'annunziar; en cas nunspetgà midar il pled-clav ed infurmar l'administratur |
| Link per midar e-mail «na funcziuna betg» | Link gia duvrà, pli vegl che 24 uras u pled-clav/adressa midà suenter | Danovamain dumandar midada sut **Conto → Profil** |
| Link per refar pled-clav «na funcziuna betg» | Link gia duvrà, pli vegl ch'ina ura u pled-clav/adressa midà suenter | Dumandai in nov link sut **Emblidà il pled-clav?** sin la pagina d'annunzia |
| «La dumonda è fallada. Empruvai per plaschair danovamain.» | Problem da colliaziun u server ha interrut la dumonda | Examinar la colliaziun. È in link dad e-mail gia vegnì duvrà, turnar a l'annunzia u dumandar in nov link |
| «Memia bleras dumondas» (HTTP 429) | Memia bleras emprovas en curt temp | Spetgar il temp da spetga inditgà u empruvar pli tard danovamain. En cas d'in link d'annunzia u da conferma avri danovamain il link da l'e-mail suenter il temp da spetga. Sche persunas en differentas raits tutgan la medema limita, duai l'operatur [controllar las configuraziuns da proxy](#errurs-429-che-pertutgan-pliras-persunas) |
| «La registraziun n'è temporarmain betg disponibla. Empruvai pli tard danovamain.» | Il servetsch per limitar emprovas da registraziun n'è temporarmain betg disponibel | Empruvar da sa registrar pli tard |

### Emblidà il pled-clav

Tscherni sin la pagina d'annunzia **Emblidà il pled-clav?**, endatai l'adressa dad e-mail da
Voss conto e cliccai sin **Trametter il link per redefinir il pled-clav**. Il link vala ina suletta giada e scada
suenter in'ura. Vus al pudais er duvrar, sche Vus avais activà il conto cun As registrar u cun
acceptar in invit, ma n'avais anc betg tschernì in pled-clav.

Cun definir in nov pled-clav terminais Vus tut las sesidas sin tut ils apparats. As annunziai
danovamain cun il nov pled-clav e, sche Vus duvrais in segund factur, cun quel.

La conferma è per mintga adressa tuttina. Sche nagin e-mail arriva, controllai l'adressa e
l'ordinatur da spam. Sche Vus avais gia dumandà in link en las ultimas 15 minutas, duvrai
quel u spetgai avant ina nova dumonda. Sche Vus n'avais anc betg activà il conto, utilisai l'e-mail
da conferma u d'invit oriund.

- **Contos senza pled-clav che han mo la rolla da participant:** Dumandai l'administraziun da trametter danovamain il
  link d'invit (**Participants → ⋯ → Trametter il link d'invit**). El As annunzia e Vus pudais tscherner in
  pled-clav. Sche Voss quint ha in code da QR da participant, pudais Vus medemamain dumandar in link
  d'annunzia sur la pagina averta.
- **Contos cun annunzia exclusiva sur purschiders externs:** Faschai diever da quest purschider.

### Errurs «Unauthorized» e «403 Forbidden»

**Problem:** Vus na pudais betg avrir ina pagina u betg far in'acziun.

**Motiv:** Voss access a questa cuminanza na permetta betg quai (p.ex. Rolla d'invista).

**Correctura:**
1. Dumandai l'administraziun dal ZEV (u l'admin) d'examinar Voss access sut **Endrizzar → Configuraziun
   → Persunas ed access**
2. Dumandai access extendì sche necessari
3. Controllai cun la selecziun da la cuminanza sche Vus avais tschernì il dretg ZEV.

### Auters ZEV betg visibels

**Cumportament spetgà:** Vus vesais mo las cuminanzas, a las qualas Vus avais access u a las qualas
Vus As participais.

**En cas che Vus duvrais access:** Dumandai l'administraziun da quest ZEV (u in admin) per access.

### Errurs 429 che pertutgan pliras persunas

Persunas davos il medem router da biro partan savens in'adressa dad IP publica ed uschia las medemas
limitas d'annunzia e da registraziun. Il header `Retry-After` inditgescha, sche avant maun, il temp
da spetga en secundas. Sche persunas da differentas raits cuntanschan il medem mument la limita,
dumbra openZEV eventualmain lur dumondas cunter in'adressa da proxy.

Cumparegliai sco admin da la plattafurma `ip_address` en eveniments `auth.login` pli novs da
differentas raits en l'[API d'audit](14-admin-console.md#protocols-daudit). In'adressa nunvalaivla
cumpara sco `null`. Examinai tge endataziuns da `X-Forwarded-For` che cuntanschan il backend e a
quantas ch'el fida (`NUM_PROXIES`).

- **Colliaziuns directas** dovran sco standard `0`. Laschai `0`, sche clients pon cuntanscher
  directamain il backend u sche Vus na fidais betg al proxy.
- **La configuraziun da Compose per il manaschi en producziun** dovra `1`, l'adressa il pli a
  dretga. Il nginx furnì remplazza il champ da chau cun l'adressa da ses peer. Cun in proxy TLS
  collià davant nginx è quai l'adressa dal proxy. In augment da la valur na po betg restabilir
  las adressas dals clients ch'èn vegnidas eliminadas.

Dumbrai tar agens deployments mo adressas fidablas da dretga. Ina valur positiva activescha plinavant
la fidanza en `X-Forwarded-Proto`. Restrenschi l'access al backend a proxys fidabels e suandai il
[Mussavia per configurar proxys](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies)
avant che midar il dumber. Laschai activadas las limitas dal dumber da dumondas per unitad da temp.

## Import da datas e mesiraziun

### «Metering point not found» tar l'import

L'import na gartegia betg, perquai ch'in'identificaziun en la datoteca na correspunda a nagin punct da mesiraziun en openZEV.
Vesair [Importar datas da mesiraziun → Tractament da sbagls
d'import](05-metering-import.md#tractament-da-sbagls-dimport).

### Valurs mesiradas importadas che mancan sin il quint

Durant l'import na vegnan las periodas d'attribuziun betg controlladas. Sche nagin participant
n'è attribuì al punct da mesiraziun quel di, vegn la valur mesirada memorisada, ma betg facturada.
Sut **Datas da mesiraziun → Qualitad da las datas** cumpara per tals quintaders l'avertiment
**… valurs mesiradas durant … dis senza attribuziun — betg facturadas**. Curregi
las datas da validitad da l'attribuziun — vesair [Puncts da mesiraziun → Periodas da validitad da
las attribuziuns](04-metering-points.md#periodas-da-validitad-da-las-attribuziuns) e generai da nov sbozs
pertutgads.

### In upload d'archiv na gartegia betg

Sche la datoteca è memia gronda, chargiai si in archiv pli pitschen. Sche la dumonda n'è betg
reussida, controllai Vossa colliaziun ed empruvai danovamain da generar la prevista. Sche Vus
avais gia cumenzà l'import, controllai la glista dals ZEV avant che trametter danovamain.

### L'import è bloccà u surpassa la limita da temp

**Problem:** L'upload d'ina gronda datoteca resta pendì.

**Motivs:**
- Datoteca memia gronda (limita: 50 MB per datoteca)
- Timeout da la rait
- Elavuraziun da backend plauna

**Correctura:**
1. Dividi las datotecas grondas tenor mais.
2. Procurai per ina colliaziun stabila cun l'internet.
3. Controllai ils logs dal backend: `docker compose logs backend`
4. Lantschai da nov il servetsch: `docker compose restart backend`

### La qualitad da las datas mussa per il pli «Manca»

Blers quintaders mussan «Manca». Examinai las largias cun [Analisar datas da
mesiraziun](06-metering-analysis.md) avant che reimportar.

## Facturaziun e quints

### «Quints na pon betg vegnir generads»

**Problem:** L'acziun da generar manca u furnescha in sbagl.

**Examens:**
1. Importà datas da mesiraziun? Controllai sut **Datas da mesiraziun → Diagrams**
2. Configurà las tariffas? Controllai sut **Tariffas**
3. Participant activ? Controllai sut **Participants**
4. Qualitad da datas en urden? Controllai sut **Datas da mesiraziun → Qualitad da las datas**
5. Inditgescha la lingia ch'in quint existent cuvra l'entira perioda u ina part da quella? Quints d'in interval da
   facturaziun anteriur blocheschan la creaziun — suandai lur link al quint bloccant

### Ils totals dals quints paran fauss

**Correctura da sbagls:**
1. Consultai il [model da repartiziun per la facturaziun](08-billing-allocation-explained.md) per chapir la calculaziun
2. Controllai ils pretschs da tariffa sut **Tariffas**
3. Controllai sch'i dat largias en las datas.
4. Controllai a maun ina lingia d'exempel:
   - Energia (kWh) × pretsch (CHF/kWh) = total da la lingia (CHF)
   - Cumparegliai cun il quint

**Sch'il total è anc adina fauss:**
- Dai vinavant il **numer dal quint e la perioda da facturaziun** al support u als sviluppaders per ch'els possian controllar il quint
- Mettai a disposiziun valurs mesiradas bruttas e configuraziun da las tariffas per questa perioda

### «Quint na po betg vegnir tramess» / E-mail fallà

Controllai adressat e sbagls en [Cronologia dals e-mails](09-invoice-management.md#cronologia-dals-e-mails).
Suandai ils [pass en cas da sbagls da
consegna](10-email-configuration.md#e-mail-fallà-u-betg-retschavì) per empruvar
danovamain da trametter ad in'adressa curregida u da trametter il PDF manualmain.

### Quint cumpara, ma participants n'han survegnì nagin e-mail

**Problem:** Il status mussa **Tramess**, participants n'han però survegnì nagin e-mail.

**Examen:**
1. Supplitgar ils participants da controllar l'ordinatur da spam/junk
2. Controllar l'adressa dad e-mail sut **Participants**
3. Examinar il status da consegna sut **Facturaziun → E-mails**
4. Tar il status **Betg reussì** tramettai l'e-mail danovamain a maun u curregi l'adressa avant che repeter la spediziun.

## Prestaziun

### Applicaziun è plauna

**Problem:** Las paginas chargian plaun u proceduras da creaziun van en timeouts.

**Examens:**
1. Banca da datas memia gronda? Controllar l'arcun: `docker compose exec db du -sh /var/lib/postgresql/data`
2. Quant gronda è l'utilisaziun da la memoria da lavur? `docker stats`
3. Lantschai da nov ils servetschs: `docker compose restart`

### Preschentaziun dal diagram è plauna

**Problem:** Il diagram da datas da mesiraziun chargia plaun.

**Correctura:**
1. Limitar il temp (7 dis empè d'in onn)
2. Tscherner ina resoluziun pli groppa (per di enstagl da per ura)
3. Tscherner in singul punct da mesiraziun empè da l'entir ZEV

## Banca da datas

### Banca da datas na cumenza betg

```bash
docker compose logs db
```

Sbagls frequents:
- **Permissiun refusada:** dretgs da possess dal volumen da la banca da datas
  ```bash
  docker compose down
  docker compose up -d  # Nov cumenzament
  ```
- **Disc plain:** far urden en las datas veglias per liberar spazi u engrondir il volumen
- **Donns:** eventualmain necessari da restabilir ord ina copia da segirezza
  ([co](18-backups.md#restabilir-linstanza))

### Copia da segirezza da la banca da datas

Utilisai la funcziun integrada per far copias da segirezza. Quellas cumpiglian la banca da datas
**e** ils quints en format PDF. Vus pudais criptar e controllar las copias. Vesair [Copias da
segirezza](18-backups.md). Per il restabiliment sin ina nova installaziun, sur ina existenta u mo
per ina cuminanza vesair [Restabilir ina instanza](18-backups.md#restabilir-linstanza) e
[Restabilir ina singula cuminanza](18-backups.md#restabilir-ina-cuminanza).

Annunzia la pagina **Copias da segirezza** **Las copias da segirezza èn en retard**, controllai en questa
successiun: È il **worker** da Celery en funcziun (**Survista → Integritad dal sistem**)?
Funcziuna il **scheduler (beat)**? È l'ultima emprova fallida (il motiv stat en la lingia)? È la destinaziun cuntanschibla
(**Testar**)? Sche la copia da segirezza u il restabiliment cun *La datoteca da segirezza n'è betg
pli disponibla* na reussescha betg, n'accedan il worker ed il process web betg al medem
register local: utilisai in volumen cuminaivel u ina destinaziun S3. Vesair [Planisar e conservar
copias da segirezza](18-backups.md#planisar-e-conservar-copias-da-segirezza).

### Spustar la banca da datas Compose e medias sin novs volums

Utilisai questa procedura per spustar in'installaziun existenta sin il medem host da Docker
tranter projects da Compose. In dump SQL sulet na cuntegna betg ils PDFs dals quints. Per ina copia da
segirezza creada en openZEV duvrai enstagl il [restabiliment da
l'instanza](18-backups.md#restabilir-linstanza).

Quests cumonds partan da la banca da datas da standard, da l'utilisader da standard e dals volums da
standard numnads. Exequi tut ils cumonds en la medema sesida da shell. **Fermai tar mintga sbagl.** Tegnai a disposiziun la
datoteca da Compose oriunda, l'ambient, la versiun da PostgreSQL e la via d'access al punct da muntada. Surpigliai
ils secrets d'applicaziun e las clavs da criptaziun oriundas en la nova configuraziun.

#### 1. Controllar la funtauna e fermar ils process da scriver

Tscherni en il register da projects oriund la datoteca utilisada fin ussa. Remplazzai ils nums
d'exempel dal project. Controllai l'emprim `docker compose ls -a` e `docker volume ls`. Ils volums
da funtauna ston exister. Il nov num dal project ed omadus volums da destinaziun ston esser nunduvrads.

```bash
old=openzev
new=openzev-migrated
export COMPOSE_FILE=docker-compose.yml
docker compose ls -a
docker volume ls
docker volume inspect "${old}_postgres_data" "${old}_backend_media"
docker compose -p "$old" ps -a
```

Bloccai il traffic entrant e fermai tut ils process externs che scrivan datas. Fermai il stack
e lantschai lura mo la banca da datas oriunda. Spetgai fin che `pg_isready` annunzia la
prontezza da colliaziun.

```bash
docker compose -p "$old" stop
docker compose -p "$old" start db
docker compose -p "$old" exec -T db pg_isready -h 127.0.0.1 -U openzev
```

#### 2. Segirar omadus volums

Controllai avant il dump, sch'ils nums da las cuminanzas correspundan a las aspectativas. Salvai il dump SQL
e l'archiv da medias ensemen en in register privat ordaifer ils volums.

```bash
docker compose -p "$old" exec -T db psql -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
umask 077
backup=$(mktemp -d "$HOME/openzev-move.XXXXXXXX")
docker compose -p "$old" exec -T db pg_dump -U openzev openzev > "$backup/database.sql"
docker run --rm -v "${old}_backend_media:/media:ro" postgres:19-alpine \
  tar -C /media -cf - . > "$backup/media.tar"
ls -lh "$backup"
docker compose -p "$old" stop db
```

#### 3. Restabilir las datas en il nov project

Midai en il register da la nova configuraziun e defini il num da sia datoteca en `COMPOSE_FILE`.
Lantschai mo la banca da datas. Creai il volumen da medias cun ils labels dal project per
che Compose al possia reutilisar avant che Vus lantschais in worker.

```bash
export COMPOSE_FILE=docker-compose.yml
docker compose -p "$new" up -d db
docker volume create --label "com.docker.compose.project=$new" \
  --label com.docker.compose.volume=backend_media "${new}_backend_media"
docker volume inspect "${new}_postgres_data" "${new}_backend_media"
docker compose -p "$new" exec -T db pg_isready -h 127.0.0.1 -U openzev
```

Spetgai fin che la banca da datas accepta colliaziuns. Controllai, sch'ils volums tutgan tar il nov
project, sche la banca da datas n'ha naginas tabellas e sch'il volumen da medias è vid.

```bash
docker compose -p "$new" exec -T db psql -U openzev -c '\dt'
docker run --rm -v "${new}_backend_media:/media:ro" postgres:19-alpine ls -A /media
```

Cuntegna in da quels datas, fermai e tscherni in nov num da project. Restabili uschiglio omaduas
copias da segirezza e cumparegliai la glista da las cuminanzas cun l'original.

```bash
docker compose -p "$new" exec -T db psql -X -v ON_ERROR_STOP=1 -U openzev openzev < "$backup/database.sql"
docker run --rm -i -v "${new}_backend_media:/media" postgres:19-alpine \
  tar -C /media -xf - < "$backup/media.tar"
docker compose -p "$new" exec -T db psql -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
```

#### 4. Examinar l'applicaziun restabilida

Lantschai il nov stack cun `docker compose -p "$new" up -d`. As annunziai, controllai quints actuals
ed avri plirs PDFs avant che lubir traffic. Duvrai vinavant il nov num dal project per cumonds da
Compose futurs. Tegnai ils vegls volums fin a l'examen terminà. Sche controllas na reusseschan betg,
fermai il nov project e lantschai da nov l'oriund cun la datoteca originala, il num dal project ed
l'ambient.

## E-mail e jobs asincrons

### E-mail na vegn betg tramess

Quints mussan **Pendent**, **Betg reussì** u **Consegna betg clera**. Vesair [Configurar ils e-mails
→ Tractar sbagls dad e-mail](10-email-configuration.md#tractar-sbagls-dad-e-mail). Savens n'è il worker
da Celery betg en funcziun. Controllai `docker compose logs worker`.

### Incumbensas bloccadas en il fund

**Problem:** L'import u la creaziun dals quints na vegnan mai terminads.

Vegniva il worker terminà durant la lavur (savens perquai ch'il server n'aveva betg pli avunda memoria da lavur), remartga openZEV sez quai. Jobs cumenzads vegnan marcads suenter circa ina mes'ura, tals che
spetgan suenter quatter uras u pli tard. Nagut vegn repetì automaticamain:

| Vus vesais | Quai pudais Vus far |
| --- | --- |
| **PDF fallà** tar in quint | **Generar PDF** tar il quint u **Crear da nov tut ils PDFs** per la perioda |
| **PDF fallà** tar ina nota da credit | **Crear PDF** daspera sin la pagina dal quint |
| Avis che la facturaziun n'è betg reussida | Avrir perioda e puspè generar quints che mancan |
| E-mail **Betg reussì**, *Interrut avant la spediziun* | **Trametter danovamain** sut **Facturaziun → E-mails** |
| E-mail **Consegna betg clera** | [Dumandar suenter avant che Vus tramettais danovamain l'e-mail](10-email-configuration.md#consegna-betg-clera) |

Quest examen dovra il Scheduler (Beat).

**Sch'i na sa mida nagut:**

1. Lantschai da nov il worker: `docker compose restart worker`
2. Examinai Valkey: `docker compose logs valkey`
3. Controllai il stadi dal worker e dal scheduler (beat) sut **Plattafurma → Survista → Integritad dal sistem**

## Survegnir agid

### Logs

Ils blers problems sa laschan diagnostitgar via logs:

```bash
# Tut ils servetschs
docker compose logs

# Servetsch specific
docker compose logs backend
docker compose logs frontend
docker compose logs worker
docker compose logs db

# Cun marcas da temp
docker compose logs -t

# Suandar en temp real (tail)
docker compose logs -f backend
```

### Exportar logs per support

```bash
docker compose logs > openzev_logs.txt
```

Avant che dar vinavant allontanai datas d'access, datas persunalas da facturaziun e links privats.
Mintga persuna cun in [Link dal quint dal
participant](02-zev-setup.md#access-per-ils-participants-sur-il-quint) valaivel po avrir quest quint
senza annunzia. [Revocai in link ch'è vegnì divulgà](09-invoice-management.md#revocar-il-link) sin il quint
pertutgà.

### Infurmaziuns dal sistem

En cas da messadis d'errur inditgai per plaschair:
- Versiun da Docker: `docker --version`
- Versiun da Docker Compose: `docker compose --version`
- Sistem operativ: Linux, Mac, Windows
- Quantitad da datas: dumber da participants, quints, puncts da mesiraziun
- Reproducibladad: Adina? Mintgatant? Suenter in import?

## Proxims pass

- Legiai il chapitel adattà per Voss problem (p.ex. [Importar datas da mesiraziun](05-metering-import.md))
- Controllai [Configurar ils e-mails](10-email-configuration.md) tar problems dad e-mail
- Visitai [GitHub Issues](https://github.com/splattner/openzev/issues) per tschertgar Voss problem u
  per annunziar in nov
