# Copias da segirezza

Segirai l'entira instanza u ina singula cuminanza en in register local u en in arcun cumpatibel cun
S3. Admins administreschan copias da segirezza sut **Plattafurma → Configuraziun → Copias da
segirezza** (`/admin/system-settings?tab=backup`).

> Per [restabilir ina singula cuminanza](#restabilir-ina-cuminanza) duvrai il tab **Copias da segirezza**.
> Per [restabilir l'entira instanza](#restabilir-linstanza) duvrai la lingia da cumond dal server.
> [Planisai copias da segirezza regularas](#planisar-e-conservar-copias-da-segirezza) e
> [Examinai Voss archivs](#examinar-la-copia-da-segirezza).

**Integritad dal sistem** mussa il stadi actual. **Activitad dal sistem** avra il log d'audit da la
plattafurma, filtrà sin eveniments dal sistem inclusiv copias da segirezza e restabiliments. Sch'in
tschancun na sa lascha betg chargiar, tscherni là **Empruvar anc ina giada**. Sch'ina actualisaziun
na gartegia betg, resta l'ultim stadi enconuschent visibel cun in avertiment.

[Zavrai](01-getting-started.md#zavrar-tabellas) tenor **Stadi** u en la glista da copias da
segirezza tenor **Integritad** per vesair l'emprim sbagls. Tabellas mussan fin 100 lingias per
pagina. Sut **Restabiliments** metta **Data da la copia da segirezza** las pli novas copias da
segirezza a l'entschatta ed archivs senza data a la fin.

## Tge ch'ina copia da segirezza cuntegna

Ina copia da segirezza da l'entira instanza cumpiglia las datas da tut las cuminanzas e las datas
cuminaivlas da la plattafurma.

| Datas da la plattafurma | Datas da las cuminanzas |
|---|---|
| Contos, clavs API, passkeys ed apparats per l'autentificaziun a dus facturs | Configuraziuns, dretgs d'access, partidas, rollas, participants e links d'invit |
| Configuraziuns regiunalas, interrutturs da funcziuns, tariffas da la TPV, purschiders dad OAuth | Edifizis, puncts da mesiraziun, surfatschas da tetg ed attribuziuns |
| Models da PDF e d'e-mail | Tariffas, periodas da tariffa e custs supplementars unics |
| Retschas da pretschs dinamicas e funtaunas | Valurs mesiradas, valurs retegnidas e cronologia dals imports |
| Eveniments d'audit senza cuminanza | Atgnas funtaunas da datas d'energia e lur valurs mesiradas, tokens d'analisa |
| Contracts emess per cuminanzas stizzadas | Quints, pajaments, notas da credit, PDFs, links d'access e cronologia dad e-mails |
| | Contracts emess, documents tramess e la senda d'audit da la cuminanza |

openZEV copiescha PDFs da quints, PDFs da notas da credit e datotecas consegnadas en l'archiv. In `pg_dump`
simpel na cuntegna betg las datotecas en il volumen da medias.

La copia da segirezza na cuntegna betg sesidas, tokens d'annunzia e da conferma da curta durada, downloads d'export
temporars, communicaziuns, destinaziuns da copias da segirezza, uraris e clavs da criptaziun. Tegnai en salv las
clavs separadamain, per che Vus possias restabilir l'archiv.
Suenter in restabiliment sto mintga persuna cun la rolla Administraziun puspè activar ils
[e-mails davart dis senza valurs mesiradas](06-metering-analysis.md#avis-per-ladministraziun-dal-zev)
per ses agen conto.

Las copias da segirezza cuntegnan las valurs mesiradas importadas e lur cronologia.
Las datotecas, ils mussaments da recepziun, las vias da transmissiun, ils mandats e las
cumprovas da la [chascha postala SDAT](05-metering-import.md#chascha-postala-sdat) èn exclus.
Avant in restabiliment dumandai il gestiunari da controllar las furniziuns pendentas e da
conservar las datotecas originalas necessarias per il restabiliment.

## Criptar las copias da segirezza

**Ina copia da segirezza è la datoteca la pli sensibla che openZEV po crear.** Senza
criptaziun pon ins leger ils hashs dals pleds-clav, ils nums, las adressas ed ils profils da
consum dals participants, tut ils quints ed il secret dal client OAuth.

> **Avis per l'actualisaziun.** En producziun (`DEBUG=False`) è la criptaziun ussa
> **obligatorica** tenor la configuraziun da standard. Senza clav na po openZEV crear naginas
> novas copias da segirezza. Ils archivs existents restan nunmidads. Per in restabiliment
> che pretenda ina copia preventiva duvrais Vus tuttina ina clav. En l'ambient da svilup
> (`DEBUG=True`) èn copias betg criptadas anc adina lubidas, nun che Vus hajas definì autramain.
>
> 1. Creai ina clav da criptaziun cun il cumond sutvart. Conservai las clavs gia configuradas.
>    Questa nova regla na pretenda betg da remplazzar ellas.
> 2. Conservai ina copia protegida ordaifer quest server, per exempel en il gestiunader da
>    pleds-clav dals operaturs. L'instrucziun per restabilir las datas sto esser accessibla er
>    sche Vus perdais il server.
> 3. Configurai la medema glista da clavs e la medema regla per il backend, ils workers, beat
>    e las lingias da cumond administrativas. Creai da nov u reaviai ils process pertutgads
>    sco usità per Vossa installaziun. Midadas da la datoteca env n'han nagin effect sin
>    process en curs. Adattai tut ils lieus nua che quests ambients èn definids (datotecas Compose,
>    valurs da Helm) per che la proxima installaziun na revoceschia betg la midada.
> 4. Creai ina copia da segirezza, controllai sia inscripziun `encrypted` e verifitgai la
>    copia. [Exercitai il restabiliment](#exercitai-il-restabiliment-per-il-cas-durgenza) sin
>    in'instanza provisoria avant che As fidar da la copia.
> 5. Conservai las copias veglias fin che Vus avais verifitgà la nova. La configuraziun na
>    criptescha betg retroactivamain las datotecas existentas.
>
> Per permetter explicitamain copias da segirezza betg criptadas defini
> `BACKUP_REQUIRE_ENCRYPTION=False`. Per far ina suletta copia betg criptada senza midar
> la configuraziun dal server web u dals workers, defini la valur mo per quest cumond.
> Ils operaturs ston sezs avair protegì il register.
>
> ```bash
> BACKUP_REQUIRE_ENCRYPTION=False python manage.py openzev_backup --path /secure/backups
> ```
>
> En mintga process che fa diever da questa excepziun èn er lubidas copias preventivas betg
> criptadas. Clavs valaivlas configuradas cripteschan vinavant las datas. Clavs nunvalaivlas
> chaschunan vinavant in sbagl.

La criptaziun activais Vus cun metter `BACKUP_ENCRYPTION_KEYS` sin il server. Creai ina clav cun:

```bash
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

- Sche copias da segirezza betg criptadas èn permessas, avertescha la pagina che las copias
  na vegnan betg criptadas. Quest avis stat sut in eventual avertiment urgent pervia da copias
  antiquadas. Sche clavs obligatoricas mancan u sche las clavs èn inutilisablas, resta la creaziun
  bloccada. Tar mintga copia vegn registrà sch'ella è criptada.
- openZEV criptescha las copias da segirezza cun AES-256-GCM. Vus pudais inditgar pliras clavs,
  separadas cun commas. L'emprima serva a criptar, tut las clavs pon decriptar. Per midar la clav
  mettai la nova **a l'entschatta** e faschai novas copias. Allontanai la clav veglia pir cura che
  nagina copia che Vus duvrais anc e nagin secret memorisà per ina destinaziun na dovran pli
  questa clav. Novas copias na cripteschan betg da nov las datas d'access memorisadas.
- **Conservai ina copia da la clav ordaifer il server.** Senza ella na po nagin avrir ina copia
  criptada, era nus betg. Questa clav è in secret separà da `MFA_ENCRYPTION_KEYS` e `SECRET_KEY`.
  Ella n'è betg cuntegnida en la copia da segirezza.
- Conservai las clavs oriundas `MFA_ENCRYPTION_KEYS` per las apps d'autentificaziun e
  `INTEGRATION_ENCRYPTION_KEYS` per las datas d'access memorisadas da las funtaunas d'energia.
  Il [restabiliment d'ina instanza](#restabilir-linstanza) po reussir er senza questas clavs.
  openZEV na po lura betg leger ils secrets da las apps d'autentificaziun u las datas d'access
  da las funtaunas d'energia pertutgadas.

### Actualisar e turnar a la versiun precedenta

Novas copias da segirezza criptadas, er copias preventivas, dovran **OZBK2**. Mintga
copia da segirezza survegn in'atgna clav che vegn deducida da Vossa clav da copia da segirezza
existenta. Il num da la datoteca finescha vinavant cun `.zip.enc`. openZEV po er examinar e
restabilir copias da segirezza pli veglias en il format **OZBK1** cun lur clavs oriundas. La glista da clavs e
datas d'access S3 memorisadas pon restar talas e qualas.

1. **Avant che far l'upgrade** faschai e controllai ina copia da segirezza cun la versiun veglia. Tegnai en
   salv ina copia protegida ordaifer la conservaziun automatica, e la clav separadamain, fin ch'i
   n'è betg pli necessari da returnar a la versiun anteriura. Versiuns che legian mo OZBK1 na pon ni
   examinar ni restabilir datotecas dad OZBK2.
2. Actualisai ensemen il backend, ils workers ed eventualas installaziuns separadas per la lingia da
   cumond u per il restabiliment d'urgenza. In vegl worker na duai betg examinar u restabilir copias
   da segirezza d'ina versiun pli nova.
3. **Suenter l'upgrade** faschai ina nova copia da segirezza,
   [examinai quella](#examinar-la-copia-da-segirezza) ed exercitai il restabiliment. Tegnai
   a disposiziun la versiun actualisada per restabilir copias pli novas. Sche Vus restabilis
   la copia d'avant l'upgrade, van las midadas posteriuras a perder.

## Destinaziuns

Cun il simbol dal rispli modifitgais Vus ina destinaziun, cun **Testar** la controllais Vus e cun il chanaster da
palpiri la stizzais Vus.

En ina destinaziun vegnan scrittas copias da segirezza finidas. Agiuntai ina cun **Agiuntar destinaziun**.

**Register local** — ina via d'access absoluta sin il server. Il register sto sa chattar ordaifer
il register da medias. Ils archivs cuntegnan datas confidenzialas ed il cuntegn dal register da
medias vegn tramess als navigaturs. Sch'il register manca, vegn el fatg. Mo l'utilisader dal server po leger las datotecas. Tar in container
muntai là in volumen, uschiglio svaneschan las copias da segirezza cun il container. Il worker
scriva l'archiv e legia quel pli tard per il restabiliment ed il process da web furnescha il
download. Il register sto damai esser **per worker e process web il medem arcun** — in volumen
cuminaivel, betg dus containers cun mintgin in'atgna copia da la senda. Sch'in restabiliment cun *La
datoteca da segirezza n'è betg pli disponibla* na reussescha betg, controllai quai l'emprim.

**Arcun cumpatibel cun S3** — Amazon S3, MinIO, Garage, Wasabi, Backblaze B2 e sumegliants.
Inditgai il **Bucket** ed opziunalmain in **Prefix da clav** ed ina **Regiun**. Per tut ils
servetschs cun excepziun dad Amazon S3 endatai er l'**URL dal punct final**.

Per las datas d'access S3 ha l'emprima funtauna disponibla la precedenza.

1. **L'ambient dal server** `BACKUP_S3_ACCESS_KEY_ID` e `BACKUP_S3_SECRET_ACCESS_KEY`. Quels han
   la precedenza sur tut las autras datas d'access ed il secret na vegn gnanc en la banca da datas.
2. **Datas memorisadas tar la destinaziun** — endatai l'**ID da la clav d'access** e la **Clav
   d'access secreta**. openZEV criptescha la clav secreta cun `BACKUP_ENCRYPTION_KEYS` e na la
   mussa betg pli. Per la memorisar sto `BACKUP_ENCRYPTION_KEYS` esser configurà.
3. **Ina rolla d'instanza** — laschai vids omadus champs per datas d'access (per exempel per rollas
   IAM da contos da servetsch sin Kubernetes).

**Testar** scriva e stizza in pitschen object da test a la destinaziun. Duvrai **Testar** avant che Vus
As fidais da la destinaziun. Stizzar ina destinaziun na stizza mai ils archivs gia scrits là.

## Far ina copia da segirezza

Tscherni en la glista da las copias da segirezza **Segirar uss**, alura *Instanza cumpletta* u *Ina
cuminanza* ed ina destinaziun e confermai. La copia da segirezza vegn fatga en il fund e la glista mussa il
progress. **Detagls** mussa il cuntegn d'ina copia da segirezza finida, inclusiv ils PDFs dals quints,
als quals i vegn renvià, ma che mancavan en l'arcun. **Telechargiar** datti per archivs en in
register local, archivs en S3 prendais Vus or dal bucket.

**Sin la lingia da cumond** — Per quai na dovri nagin worker. I funcziuna pia era cun cron:

```bash
python manage.py openzev_backup --destination nightly
python manage.py openzev_backup --path /var/backups/openzev
python manage.py openzev_backup --destination nightly --zev "Sonnenhof"
```

Il cumond avertescha sin l'ediziun da sbagl da standard, sche l'archiv na vegn betg criptà,
inditgescha il lieu, la grondezza ed il SHA-256 dal resultat e finescha tar in sbagl cun in code
d'exit different da nulla.

La copia da segirezza sa basa sin in stadi consistent da la banca da datas. Tegnai liber avunda
spazi per in archiv en il register temporar dal server u fixai cun `BACKUP_WORK_DIR` in auter
register.

## Examinar la copia da segirezza

Controllai l'archiv suenter che Vus l'avais copià en l'arcun, dal qual Vus al vulais restabilir.

**En l'app:** Cliccai tar ina copia da segirezza sin **Controllar**. openZEV legia danovamain la
datoteca memorisada — or dal register local u per download or da S3 — e memorisescha il resultat tar
la copia da segirezza: *Intact* cun data u *Examen fallà* cun raschun. L'emprim vegn cumpareglià,
sch'ils bytes correspundan anc a quels ch'èn vegnids scrits (a maun da la summa da controlla ch'è
vegnida memorisada da quel temp; uschia dat ina datoteca donnegiada u manipulada en egl er sche Vus
na la pudais betg decriptar). Suenter vegn la datoteca decriptada e mintga part examinada: sch'i n'è
vegnì agiuntà u allontanà nagut e sche tut las parts prescrittas èn avant maun. Midà na vegn qua
nagut.

**Sin la lingia da cumond**, per ina copia da la datoteca:

```bash
python manage.py openzev_backup_verify /var/backups/openzev/openzev-backup-….zip.enc
```

Duvrai per quai ina copia che ha prendì la medema via sco en cas d'urgenza (telechargiada dal bucket, copiada dal server). Uschia scuvrias Vus sbagls tant tar la transmissiun sco er tar l'arcunaziun.

## Planisar e conservar copias da segirezza

### Plan da termins

Sut **Copias da segirezza → Plan da termins** activais Vus las copias automaticas per mintga di
u mintg'emna. L'ura sa referescha a la zona da temp dal server inditgada sper il champ. Mintga
giada vegn fatga ina copia da **l'entira instanza en mintga destinaziun activa**. Sche la copia
precedenta per ina destinaziun n'è anc betg terminada, sursiglia openZEV mo questa destinaziun per
l'execuziun actuala. La nova copia na vegn betg messa en la colonna da spetga.

Per che las copias vegnian fatgas tenor il plan da termins ston duas cundiziuns esser ademplidas.
La pagina las inditgescha tuttas duas.

- **Celery Beat ed il worker ston esser en funcziun.** Senza Celery Beat vegn l'urari bain memorisà, ma mai activà. La
  pagina Copias da segirezza ed il tab *Integritad dal sistem* vegnan cotschens sch'el na
  lavura betg pli — vesair sutvart.
- **Defini l'emprim `BACKUP_ENCRYPTION_KEYS`.** Sche la criptaziun è obligatorica, na reusseschan
  las copias planisadas betg senza clav. In messadi d'errur inditgescha il motiv. Sche la
  criptaziun è facultativa, vegnan las copias scrittas senza criptaziun. Cun in plan activ
  inditgescha la pagina tge che vala e `python manage.py check --database default`
  annunzia en quest cas `backups.W001`.

Midadas valan senza nov start.

### Quantas copias da segirezza vegnan conservadas?

Mintga destinaziun ha il champ **Tegnair las pli novas**. Cun la valur `7` vegnan conservadas,
suenter mintga nova copia terminada, las set copias las pli novas da mintga tip. Quai vala
separadamain per l'entira instanza e per mintga cuminanza. Las datotecas pli veglias vegnan stizzadas.

- **La valur da standard è `0` (conservar tut).** Fin che Vus activais la limitaziun na vegn stizzà nagut.
- Las datotecas veglias vegnan stizzadas pir *suenter* ch'ina nova copia è reussida. Uschia
  resta adina ina copia er sche Vus vulais conservar mo ina suletta.
- La copia la pli nova da mintga tip e las copias che vegnan gist legidas per in restabiliment
  u ina controlla na vegnan mai stizzadas.
- Suenter ch'ina datoteca è vegnida stizzada **resta l'inscripziun en la glista** cun l'indicaziun
  «Datoteca allontanada perquai ch'il dumber maximal da copias conservadas è vegnì surpassà».
  Vus na pudais dentant betg pli restabilir, telechargiar u controllar la copia.
- Las copias creadas cun `--path` senza destinaziun memorisada administrais Vus sezs.
  openZEV n'enconuscha betg ils cunfins da quest register e na stizza mai insatge là.

Cun quest cumond vesais Vus tge datotecas che la configuraziun *stizzass*.

```bash
python manage.py openzev_backup_sweep --dry-run
```

La medema operaziun da nettegiament ha lieu automaticamain mintg'ura ed al cumenzament ed a la fin da mintga copia da
segirezza. Exequi `openzev_backup_sweep` cun cron, sche Vus n'avais nagin scheduler.

**Copias preventivas** vegnan fatgas immediatamain avant che restabilir ina cuminanza.
Ellas na quintan betg tar las copias regularas per la limitaziun descritta survart.
Ellas **scadan suenter 30 dis**. Cun `BACKUP_SAFETY_RETENTION_DAYS` sin `0` restan ellas
mantegnidas. Cun ina copia preventiva pudais Vus restabilir las datas da la cuminanza.
Las datas d'access dals contos, las clavs API, ils tokens per ils pretschs e las sesidas
revocadas durant il restabiliment na vegnan betg reactivadas.

### Stizzar sez la datoteca

Cun **Stizzar la datoteca** allontanais Vus suenter la conferma la datoteca da la destinaziun.
L'endataziun resta en la glista. Uschè ditg ch'in restabiliment u in examen dovra la copia da
segirezza, na pudais Vus betg stizzar la datoteca. Per stizzar ina destinaziun stuais Vus
l'emprim stizzar sias datotecas da segirezza. Vus pudais er simplamain deactivar la destinaziun.

### Co vesais Vus sche las copias da segirezza èn actualas?

La pagina Copias da segirezza e **Survista → Integritad dal sistem** mussan sche l'instanza
è propi protegida. Cun in plan da termins activà valan las copias da segirezza sco **en retard**,
sche l'ultima copia terminada da l'entira instanza è pli veglia che **duas giadas l'interval dal
plan da termins** u sch'i n'è anc mai vegnida terminada ina copia. In'execuziun omessa vegn
tolerada, duas èn in problem.
La charta è er cotschna sche l'ultima emprova suenter l'ultim success è fallada u sch'ina
destinaziun activa n'ha anc mai survegnì ina copia reussida. Senza destinaziun activa è ella
grischa (betg endrizzada). Cun ina destinaziun activa distingua la charta tranter copias
bloccadas e copias permessas senza criptaziun.

I quintan be copias da segirezza da l'entira instanza. La copia da segirezza d'ina cuminanza u ina
copia preventiva protegia mo questa ina cuminanza.

## Restabilir l'instanza

Il restabiliment d'ina entira instanza reconstruescha tut quai che la copia da segirezza
cuntegna. Quai cumpiglia ils contos, las configuraziuns, ils models, las serias da pretschs, tut
las cuminanzas cun lur valurs mesiradas e quints **inclusiv las datotecas PDF**, ils contracts
emess ed il protocol d'audit. Tut las IDs restan las medemas. Uschia pudais Vus **crear ina nova
installaziun a partir d'ina copia da segirezza** u **restabilir in stadi anteriur da la medema
installaziun**.

Questa funcziun è disponibla mo sco cumond sin il server. Il restabiliment remplazza tut ils
contos, er quel da l'admin che cliccass sin in buttun.

### Sin ina nova installaziun

1. **Installai openZEV e creai ina banca da datas vida.** Duvrai sche pussaivel la versiun, cun la
   quala la copia da segirezza è vegnida creada: ina copia da segirezza sa lascha restabilir mo en
   la structura da la banca da datas, da la quala ella deriva. `openzev_backup_verify` dat ora
   questa versiun ed il cumond da restabiliment As di exact tge far en cas da divergenzas.
2. **Mettai las clavs necessarias** en l'ambient da la nova installaziun:
   - `BACKUP_ENCRYPTION_KEYS` la clav cun la quala la copia da segirezza è vegnida criptada, sch'ella è criptada.
   - `MFA_ENCRYPTION_KEYS` las clavs oriundas per las apps d'autentificaziun dals commembers. Avais
     Vus rotà clavs, dovra ina copia da segirezza pli veglia eventualmain anc ina clav pli veglia.
   - `INTEGRATION_ENCRYPTION_KEYS` las clavs oriundas per funtaunas d'energia colliadas. Senza ellas
     ston ils utilisaders dar en da nov lur clavs API per che la sincronisaziun cuntinueschia.
3. **Creai la structura da la banca da datas**, e nagut auter:

   ```bash
   python manage.py migrate
   ```

   Na creai betg utilisaders u cuminanzas. In superuser creà per l'installaziun na disturba betg;
   el vegn remplazzà dals contos da la copia da segirezza.
4. **Mettai l'archiv sin il server** — Copiai la datoteca u legiai ella directamain da l'arcun
   cumpatibel cun S3 (pass 6).

   Tar il chart da Helm copiai l'archiv en il pod dal backend. Mo quel ha las clavs d'autentificaziun.
   Laschai en funcziun mo in pod dal backend fin a la fin dal restabiliment. In nov start stizza la copia. Per release
   e namespace `openzev`:

   ```bash
   kubectl -n openzev exec -i deploy/openzev-backend -- \
       sh -c 'cat > /tmp/backup.zip.enc' < openzev-backup-….zip.enc
   ```
5. **Examinai l'emprim.** In gir da prova exequescha tut ils pass senza scriver datas:

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc --dry-run
   ```

   El examinescha l'archiv e sch'el sa cunfa cun questa installaziun, legia mintga unitad da datas
   ed enumerescha tge che vegniss restabilì. Sche insatge na constat betg, sa ferma el qua e numna
   la raschun. Sin Kubernetes exequi il cumond en il pod dal backend:

   ```bash
   kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py openzev_restore \
       --mode instance --from /tmp/backup.zip.enc --dry-run
   ```

   In avertiment inditgescha quants secrets da las apps d'autentificaziun che na pon betg vegnir
   legids. El na blochescha betg il restabiliment. Per pudair leger ils secrets agiuntai las clavs
   oriundas a `MFA_ENCRYPTION_KEYS` e lantschai da nov il backend avant u suenter il restabiliment.
   Sche las clavs èn persas, dovran ils utilisaders pertutgads in code da restabiliment u in admin
   sto metter enavos lur autentificaziun a dus facturs.
6. **Restabili.** Fermai l'emprim ils process da web e worker ed exequi lura il medem cumond senza `--dry-run`:

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc
   ```

   Sin Kubernetes sto il backend-pod ir vinavant per il cumond. Bloccai l'access d'ordaifer e
   redimensiunai `openzev-beat` sin nulla. Cur che las incumbensas en curs èn terminadas, redimensiunai
   `openzev-worker` sin nulla.

   Tar in arcun cumpatibel cun S3 inditgais Vus l'adressa da l'object. Las datas d'access derivan da
   `BACKUP_S3_ACCESS_KEY_ID` / `BACKUP_S3_SECRET_ACCESS_KEY` u da la rolla dal server:

   ```bash
   python manage.py openzev_restore --mode instance \
       --from s3://my-bucket/openzev/openzev-backup-….zip.enc \
       --region eu-central-1 [--endpoint-url https://s3.example.com]
   ```
7. **Lantschai ils process da web e worker** ed As annunziai cun in conto or da la copia da
   segirezza. Sin Kubernetes lantschai da nov il backend, fixai puspè il dumber oriund da replicas e
   dai lura liber l'access.

Il restabiliment succeda en in sulet pass: sch'insatge va en malura, na vegn midà nagut e PDFs da
quints gia scrits vegnan puspè allontanads. A la fin dat il cumond ora quantas unitads da datas da
mintga gener ch'el ha restabilì e noda il restabiliment en il log d'audit.

### Tge As spetga

- **Tut è sco il mument da la copia da segirezza** er la senda d'audit, uschia ch'ina instanza
  restabilida porta cun sai tut sia istorgia. Quai ch'è vegnì suenter n'è betg en la copia da
  segirezza.
- **PDFs da quints survegnan puspè ils medems nums.** In PDF che mancava gia tar la copia da
  segirezza na sa lascha betg restabilir. Il cumond inditgescha quants PDFs che mancan. Per als restabilir generai danovamain ils PDFs dals quints pertutgads.
- **Novas endataziuns funcziunan sco usità.** Il restabiliment metta ils dumbraders da la banca
  da datas suenter las endataziuns restabilidas. Uschia na survegnan novs utilisaders u novas
  endataziuns naginas IDs gia occupadas.
- **Ils [tokens per ils pretschs da l'electricitad](23-price-feed.md) n'èn betg cuntegnids.**
  Emettai novs tokens suenter il restabiliment da l'instanza.
- **Il restabiliment da l'entira instanza svida la chascha postala SDAT e stizza sias vias
  da transmissiun.** Cumparegliai las furniziuns cun il gestiunari avant che configurar
  danovamain las vias da transmissiun.
- **Destinaziuns ed uraris na vegnan betg restabilids.** Las destinaziuns da las copias da segirezza
  tutgan tar la configuraziun da l'instanza e pon cuntegnair datas d'access dal vegl ambient.
  Agiuntai ellas da nov sut **Copias da segirezza**.

### Remplazzar in'installaziun cun datas existentas

Per standard na tutga il cumond betg in'installaziun che ha gia cuminanzas u contos: restabilir
in'entira instanza remplazza **tut**, e sin il fauss server fiss quai desastrus. Sche Vus vulais far
quai sapientivamain, agiuntai `--force` al cumond. Faschai l'emprim `--dry-run --force`; cun quai vesais Vus
quantas unitads da datas existentas che vegnissan stizzadas.

Segirai l'emprim il stadi actual, sche Vus al duvrais forsa anc.

### Sch'il cumond refusa

Il cumond dat ora sias annunzias per englais.

| Il messadi cuntegna | Significaziun | Tge ch'è da far |
|---|---|---|
| *not a backup* | Igl è in archiv da transfer d'ina cuminanza, betg ina copia da segirezza | Importar el enstagl sco [Archiv dal ZEV](17-zev-transfer.md) |
| *single community* | Igl è la copia da segirezza d'ina singula cuminanza | Per in'entira instanza dovri ina copia da segirezza d'instanza, restabili questa cuminanza sut **Copias da segirezza → Restabilir la cuminanza** |
| *newer version of openZEV* | La copia da segirezza deriva d'ina versiun pli nova che questa | Actualisai openZEV e restabili lura puspè |
| *has not applied migrations* | La structura da la banca da datas è pli veglia che quella da la copia da segirezza | Exequi `python manage.py migrate` |
| *predates migrations required by SDAT reception* | Per adattar la banca da datas a questa copia da segirezza stuess ins stizzar la chascha postala SDAT e las vias da transmissiun | Restabili la copia da segirezza en in'installaziun separada da la versiun dad openZEV che ha creà la copia. Actualisai lura questa installaziun. |
| *schema is newer than the backup* | La structura da la banca da datas è pli nova che quella da la copia da segirezza | Suandai las instrucziuns en il messadi. |
| *already has data* | L'installaziun n'è betg vida | Restabili en ina nova installaziun u duvrai sapientivamain `--force` |
| *encrypted under a key this instance does not have* | En `BACKUP_ENCRYPTION_KEYS` manca la clav | Agiuntai la clav (l'impronta digitala da la clav stat en l'annunzia) |
| *failed verification* | La datoteca è donnegiada u incumpletta | Duvrai in'autra copia; ils problems èn enumerads |

### Exercitai il restabiliment per il cas d'urgenza

Exercitai da restabilir ina copia da segirezza actuala sin in'installaziun da test che Vus pudais
stizzar suenter. Nodai quant ditg ch'il restabiliment dura, tge clavs che Vus duvrais e nua che
quellas èn da chattar, sch'il server oriund n'è betg disponibel.

## Restabilir ina cuminanza

Restabili ina singula cuminanza suenter in sbagl d'import, in'elavuraziun collectiva u ina stizzada. Il
decurs da l'audit vegn mantegnì e las datas d'autras cuminanzas restan intactas. Legiai l'emprim
[co che contos vegnan tractads](#co-che-contos-vegnan-tractads), sche la cuminanza ha in emettent dal
quint u in represchentant.

Il restabiliment d'ina cuminanza svida sia chascha postala SDAT e revochescha ses mandats
SDAT. Las autras cuminanzas mantegnan lur chaschas postalas e lur mandats. Dumandai il
gestiunari da renovar ils mandats e da dumandar danovamain tut las furniziuns che mancan
en las valurs mesiradas restabilidas.

Vus chattais la funcziun sut **Plattafurma → Configuraziun → Copias da segirezza →
Restabilir la cuminanza** e sin la lingia da cumond (sutvart). Vus duvrais ina copia da segirezza
terminada che cuntegna questa cuminanza: ina copia da segirezza d'instanza cuntegna tuttas, la copia da
segirezza d'ina singula cuminanza mo quella.

### Pass per pass

1. Tscherni la **Copia da segirezza** e la **Cuminanza** e cliccai sin **Examinar il
   restabiliment**. Latiers na vegn midà nagut. L'examinaziun cumpareglia cun las datas actualas e
   mussa per mintga tip da datas quantas unitads da datas che la copia da segirezza cuntegna e
   quantas ch'i dat ussa. Tar **Endataziuns d'audit** stat *na vegnan mai restabilidas, mo cumplettadas*.
2. **Legiai ils problems.** I dat duas sorts:
   - *pretenda Vossa conferma* — il restabiliment stizzass in **quint tramess u pajà** u
     midass ses status, u stizzass in **contract emess** u in **document consegnà**.
     Confermai mo sche Vus acceptais questas perditas.
   - *bloccant* — cuntinuar chaschunass ulteriurs donns. Exempels èn ina **ID dal punct da mesiraziun**
     da la copia da segirezza che tutga en il fratemp ad in'autra cuminanza, in **pajament da la
     banca** sin in conto cuminaivel che vegniss duvrà duas giadas, ina funtauna da pretschs, a la quala la copia da segirezza renviescha e che n'exista betg pli, u in **export
     en curs u in auter restabiliment en curs** da questa cuminanza. Curregi quai l'emprim ed
     examinai lura danovamain.
3. **Tscherni la destinaziun da la copia preventiva.** Avant che midar insatge fa openZEV ina
   copia da la cuminanza actuala. Sche quai na reussescha betg, na vegn restabilì nagut.
   Sche la configuraziun da la criptaziun impedescha novas copias, resta il buttun bloccà fin
   che la configuraziun dal server è curregida. Per ina controlla u per crear danovamain ina
   cuminanza stizzada na dovri nagina copia preventiva. Cun quella copia pudais Vus restabilir
   las datas da la cuminanza. Las midadas da segirezza dals contos descrittas sutvart restan.
4. **Endatai il num da la cuminanza** e cliccai sin **Uss restabilir**. L'entir restabiliment
   succeda en in pass. En cas d'in sbagl resta la cuminanza exactamain sco avant.

### Co che contos vegnan tractads

openZEV attribuescha mintga persuna per adressa dad e-mail ad in conto existent, e sche nagin na
correspunda, per num d'utilisader. Controllai en l'examen mintga attribuziun mancanta u ambigua.
Colliaziuns opziunalas restan vidas. Sch'i manca in conto obligatoric, per exempel quel da la
persuna che ha creà in token d'analisa, po il restabiliment far naufragi malgrà che la controlla è
reussida. Il restabiliment d'ina singula cuminanza na creescha ni stizza contos.

Ils dretgs d'access existents e las offertas avertas da las squadras restan mantegnids. Numna l'examen
in'organisaziun colliada cun ina squadra, schliai la colliaziun avant il restabiliment sut
**Endrizzar → Configuraziun → Persunas ed access**. En cas da basegn designai l'emprim in'autra
administraziun. Controllai suenter las rollas e colliai da nov las organisaziuns. La reconstrucziun
d'ina entira instanza cumpiglia squadras, commembranzas, offertas e colliaziuns d'organisaziuns.

Ina cuminanza creada da nov cumenza senza dretgs d'access concedids individualmain. La rolla
**Emettent dal quint** u **Represchentanza** restabilida po dar access administrativ ad in conto
collià. Controllai il resultat sut **Endrizzar → Configuraziun → Persunas ed access**.

In conto che survegn dretgs d'administraziun en il ZEV dovra ina metoda d'annunzia independenta u in invit avert.
Sche la controlla annunzia in login mancant, curregi quai l'emprim. Sche openZEV protegia per
l'emprima giada in conto administrativ, mantegna el las metodas d'annunzia independentas, ma allontanescha datas
d'access ch'èn vegnidas endrizzadas sur links da participants, inclusiv pleds-clav ed apparats da
dus facturs. El terminescha sesidas e revochescha clavs API, [tokens per ils pretschs da l'electricitad](23-price-feed.md) e links d'annunzia per participants en tut las cuminanzas dal conto.

### Tge che Vus stuessas uschiglio anc savair

- **Controllai links e tokens restabilids.** La copia da segirezza inditgescha sche tokens d'analisa,
  links d'invit e links d'access al quint èn stads revocads. Revocai quels ch'èn puspè daventads
  valaivels tras il restabiliment.
- **Ina cuminanza stizzada vegn restabilida** cun tut las datas cuntegnidas en la copia da
  segirezza. Ils eveniments d'audit da pli baud restan nunmidads.
- **PDFs da quints** vegnan restabilids sut lur nums oriunds. Datotecas tar quints ch'i na dat betg
  pli restan en l'arcun.
- **Na restabili betg la cuminanza durant la generaziun da quints en seria.** openZEV na
  po betg vesair quai, Vus stuais guardar sez. In export annual en curs vegn percurschì e blochescha
  il restabiliment.
- Il restabiliment cumpara sut **Restabiliments** sin la medema pagina ed en la senda d'audit
  (`restore.created`, `restore.started`, `zev.restored` u `restore.failed`). In examen vegn fixà sco
  `restore.previewed`.

### Sin la lingia da cumond

```bash
# Tge capitass? (Code da sortida different da nulla en cas da refusa)
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --dry-run

# Exequir il restabiliment e memorisar la copia preventiva en in register da Vossa tscherna
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --path /var/backups/openzev/safety
```

`--zev` prenda il num u l'ID da la cuminanza; ina cuminanza **stizzada** inditgais Vus per ID
(`openzev_backup_verify` enumerescha las IDs d'ina copia da segirezza). Per ina destinaziun memorisada
duvrais Vus `--destination NAME` empè da `--path`. Cun `--force` cuntinuais Vus malgrà ils problems
che *pretendan Vossa conferma*. `--from` po er esser in'adressa `s3://`, sco tar il [restabiliment d'ina
instanza](#restabilir-linstanza).

### Sch'il restabiliment vegn refusà

| Il messadi cuntegna | Significaziun | Tge ch'è da far |
|---|---|---|
| *does not contain that community* | La copia da segirezza cuntegna autras cuminanzas | Tscherni in'autra copia da segirezza |
| *would delete or roll back N issued record(s)* | Quints tramess u pajads, contracts emess u documents consegnads giessan a perder | Legiai la glista en l'examen; cuntinuai mo, sche Vus vulais quai propi |
| *cannot be overridden* | Guardar pass 2 survart | Schliai il problem ed examinai danovamain |
| *safety backup failed* | La copia preventiva n'ha betg pudì vegnir scritta | Curregi la destinaziun (**Testar** sut destinaziuns); i n'è vegnì restabilì nagut |
| *Backups require encryption* / *BACKUP_ENCRYPTION_KEYS entry is shorter* | Cun las configuraziuns da clav actualas na sa lascha betg crear ina copia preventiva | Defini ina valur valaivla per `BACKUP_ENCRYPTION_KEYS` e reaviai il backend ed ils workers. I n'è vegnì restabilì nagut |
| *newer version* / *migrations* | La copia da segirezza deriva d'ina autra versiun | Sco tar [Restabiliment d'ina instanza](#schil-cumond-refusa) |

## Limitas d'ina copia da segirezza

- **Midadas suenter che la copia da segirezza è vegnida fatga èn persas**, uschenavant ch'il restabiliment
  remplazza las unitads da datas. Copias da segirezza pli frequentas reduceschan questa largia. Per
  in restabiliment pli fin cumplettai la banca da datas cun ina Point-in-Time-Recovery cun
  l'archivaziun WAL, per exempel cun pgBackRest u wal-g.
- **Ella na cumprova betg ch'il restabiliment funcziuna.** Il resultat *Intact* conferma be
  l'archiv. [Exercitai il restabiliment](#exercitai-il-restabiliment-per-il-cas-durgenza), avant che Vus As fidais da quai.
- **Ella na restabilescha betg l'urari.** Agiuntai da nov las destinaziuns suenter avair restabilì
  in'entira instanza ed activai puspè il plan da termins e la limitaziun dal dumber da copias conservadas.

## Survista da las configuraziuns

| Configuraziun | Intent |
|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Clavs separadas cun commas cun almain 32 segns per clav. L'emprima serva a criptar, tuttas pon decriptar. En producziun è la criptaziun obligatorica per novas copias tenor la configuraziun da standard. Senza clav vegn la creaziun refusada, nun che Vus hajas permess explicitamain copias senza criptaziun. |
| `BACKUP_REQUIRE_ENCRYPTION` | Refusar novas copias da segirezza, sch'i n'è betg endrizzada ina clav duvrabla. Standard `True` en producziun (`DEBUG=False`), `False` en svilup; ina valur fixada explicitamain ha en omadus cas la precedenza. |
| `BACKUP_S3_ACCESS_KEY_ID`, `BACKUP_S3_SECRET_ACCESS_KEY` | Datas d'access S3 da l'ambient. Ellas han la precedenza envers quellas memorisadas a la destinaziun. |
| `BACKUP_WORK_DIR` | Nua che archivs vegnan mess ensemen avant da memorisar. Dovra plaz per in archiv cumplet. |
| `BACKUP_RUNNER_TIMEOUT_S` | Temp previs per far ina copia da segirezza. Standard 10800 (3 uras). In'incumbensa che resta bler pli ditg en il stadi `running` vegn marcada sco betg reussida durant il nettegiament. |
| `BACKUP_SAFETY_RETENTION_DAYS` | Quant ditg ch'ina copia preventiva resta (avant che restabilir ina cuminanza). Standard 30; cun `0` resta ella fin a la stizzada. |
