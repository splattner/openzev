# Importar datas da mesiraziun

## Survista d'imports

- **CSV u Excel** — Chargiai si la datoteca ed examinai l'attribuziun da colonnas e la prevista.
  openZEV scriva valurs mesiradas pir suenter che Vus confermais.
- **SDAT-CH via Nov import** — openZEV importescha immediat la datoteca XML ebIX. Sch'i vegnan
  sursiglidas datas u sch'i dat in sbagl, s'avra il protocol d'import automaticamain.

![Pagina d'import](../screenshots/09-imports.png)

Mintga import posseda in protocol en la cronologia dals imports. Ina midada da la cuminanza u la perdita
da dretgs da scriver metta enavos l'assistent e serra confermas da stizzar e da surscriver. In
import u in process da stizzar gia cumenzà po vegnir terminà en la cuminanza oriunda senza
influenzar dialogs en la nova.

En in ZEV deactivà ha l'administraziun dal ZEV mo access da lectura. La prevista CSV resta disponibla,
ma imports CSV/Excel e SDAT-CH vegnan refusads fin ch'in administratur da la plattafurma activescha
puspè il ZEV. Ils administraturs da la plattafurma pon vinavant importar datas en in ZEV deactivà.

## Import CSV/Excel

### Datotecas d'exempel

L'assistent d'import porscha dus exempels da datotecas per telechargiar che van a prà cun las
demodatas (`CH-DEMO-CONS-0001`, `CH-DEMO-CONS-0002`, `CH-DEMO-PROD-0001`):

- `standard-readings.csv` — valurs mesiradas da 15 minutas, ina valur per lingia
  (`meter_id,timestamp,energy_kwh,direction`)
- `daily-15min-profile.csv` — in di per lingia cun 96 valurs da quart d'ura; mettai **Emprima
  colonna d'interval** suenter la selecziun sin `00:00`

Veglias datotecas `.xls` vegnan refusadas. Las memorisai l'emprim sco `.xlsx` u CSV. La
grondezza maximala da la datoteca è 50 MB.

### Format da datoteca

Preparai Vossas datas sco CSV u Excel. I vegnan sustegnids dus layouts da lingias (tscherna sut
**Format da lingia** en l'assistent):

**Standard 1 valur mesirada per lingia**

Laschai **Interval** sut **Opziuns** sin **Automaticamain**. La prevista examinescha l'entira
datoteca per quintader e direcziun. Valurs mesiradas cun segn positiv u negativ d'in quintader bidirecziunal furman ina retscha. Lingias dastgan esser nunordinadas auter che tar l'ura d'atun
repetida.

- Sche la seria ha largias u mo ina singula marca da temp, controllai la funtauna e tscherni **15
  minutas** u **1 ura**. Valurs mesiradas che mancan restan mancantas. Vossa elecziun sto
  correspunder a la distanza la pli curta en mintga retscha cun duas u dapli marcas da temp. Largias
  pli lungas ston esser multiplis entirs da quest interval.
- Importai separadamain differents intervals. Tar intervals betg sustegnids sco 30 minutas dumandais
  Vus in nov export. Per summas per di duvrais Vus **Profil dal di** cun ina valur per di e **1
  di**.

| Colonna | Necessari | Format | Exempel |
| --- | --- | --- | --- |
| `meter_id` | ✓ | ID dal quintader sco text | `CH-DEMO-CONS-0001` |
| `timestamp` | ✓ | ISO 8601 u **Format da data/ura** sutvart | `2026-01-15 14:00:00` |
| `energy_kwh` | ✓ | Dumber decimal (kWh; `,` vegn er acceptà sco segn da separaziun decimal) | `1.2500` |
| `direction` | ✗ | `in`, `out` u code OBIS (en cas d'in champ vid deducì dal tip da quintader) | `in` |

**Profil dal di — in di per lingia cun N valurs d'interval:**

| Colonna | Necessari | Format | Exempel |
| --- | --- | --- | --- |
| `meter_id` | ✓ | ID dal quintader sco text | `CH-DEMO-CONS-0001` |
| `date` | ✓ | Data dal chalender (vesair **Format da data/ura**) | `15.01.2026` |
| `direction` | ✗ | `in`, `out` u code OBIS — vala per l'entira lingia | `1-1:1.29.0*255` |
| `00:00` … `23:45` | ✓ | N valurs d'interval decimalas (standard: 96 × 15 min.) | `0.2500` |

Duvrai temps da cumenzament u da fin consecutivs sco titels da l'ura. Dai a la colonna dal total
a la fin in titel sco `Total` u `Summe`. En datotecas senza lingia da chau allontanai questa colonna.
Valurs numericas supplementaras ordaifer ils intervals tschernids mainan ad in sbagl da lingia.

Cellas d'interval vidas vegnan sursiglidas. Ina lingia dal di senza naginas valurs vegn refusada
tant en la prevista sco era tar l'import cun `Row contains no interval values.`. Sco segn da separaziun pudais Vus duvrar mintga singul segn (p.ex. `,`, `;`, `|` u Tabulator) u `\t` (sco Escape per Tabulator).

### Import pass per pass

1. **Avri la cronologia d'import** (trav laterala **Datas da mesiraziun** → tab **Cronologia dals
   imports**, u directamain `/metering/imports`). Tscherni il ZEV da destinaziun cun cliccar sin il
   num da la cuminanza sur il titel da la pagina. La prevista e l'import da CSV dovran questa
   indicaziun (`zev_id`, uschiglio sbagl 400 da l'API). Mo ils quintaders da quest ZEV vegnan
   importads. Ils auters vegnan annunziads sco mancants.

2. **Chargiai si la datoteca**
   - Tscherni **Nov import** sper ils filters u en la cronologia vida. Persunas cun dretg d'invista pon leger protocols,
     ma betg cumenzar u stizzar imports.
   - Tscherni ina datoteca CSV u Excel u pliras a medem temp (clic cun **Ctrl** u **Shift**
     en il dialog da selecziun). Mintga datoteca survegn in'atgna charta cun in buttun **Allontanar**
   - Cliccai sin **Proxim pass: configuraziun**. Sin in telefonin scrollai da la vart en la tabella da
     prevista per vesair tut las sis colonnas.

   Tut las datotecas tschernidas vegnan importadas cun **las medemas configuraziuns** (attribuziun da
   colonnas, format da data, modus da surscriver), tscherni perquai datotecas cun in layout identic.
   Mintga datoteca survegn in'atgna endataziun en la cronologia dals imports ed in agen protocol. Ina nova
   selecziun da datoteca remplazza la selecziun actuala.

3. **Examinai las configuraziuns renconuschidas**
   - openZEV legia l'emprima datoteca ed emplenescha automaticamain las configuraziuns: segn da
     separaziun, lingia da chau, ina valur per lingia u in di per lingia (cun interval e dumber da
     valurs), colonna ID dal quintader, colonna data/ura e direcziun sco er il format da data. In
     avis davart las configuraziuns mussa tge ch'è vegnì identifitgà.
   - Controllai tut las configuraziuns che l'assistent n'ha betg pudì identifitgar. Tar profils dal
     di tschernis Vus l'interval da funtauna, sche **Interval** è vid.
   - Midai valurs faussas; Vossas midadas restan tar l'ir enavant ed enavos. **Renconuscher
     danovamain** las sbitta e legia da nov la datoteca.
   - Tar pliras datotecas derivan las preferenzas da l'emprima datoteca. Importai separadamain
     differents intervals. La prevista controllescha mintga datoteca sin titels da l'ura
     cuntradictorics e colonnas d'interval supplementaras.

   **Configurar l'attribuziun** (mo necessari, nua che l'identificaziun na constat betg)
   - Attribui las colonnas da Vossa datoteca als champs openZEV:
     - **Colonna cun l'ID dal punct da mesiraziun** → tge colonna?
     - **Colonna da la marca da temp** u **Colonna da data** → tge colonna?
     - **Colonna d'energia** u **Emprima colonna d'interval** → tge colonna?
     - **Colonna da direcziun** (opziunal) → tge colonna differenziescha consum ed alimentaziun en la rait?
   - Endatai per mintga attribuziun obligatorica in num da colonna u index. Las inscripziuns che
     consistan mo da spazis vids valan sco mancantas en la prevista.
   - Endatai **Format da data/ura** sco muster Python `strptime` (p.ex. `%d.%m.%Y`,
     `%Y-%m-%dT%H:%M:%S%z`), u laschai vid il champ per la constataziun automatica. Il format sto
     cuntegnair la data dal chalender cumpletta (onn + mais + di); `%d.%m` vegn refusà. Il di da
     l'onn (`%Y-%j`) vegn acceptà.
   - Tschentai **Marcas da temp senza indicaziun da la differenza envers UTC vegnan interpretadas sco** sin *Temp svizzer (CET/CEST)* (standard) u
     *UTC* — vesair [Tractament da las marcas da temp](#tractament-da-las-marcas-da-temp).
   - Mettai tar profils dal di **Intervals per lingia** e **Interval**. Tscherni **15 minutas**, **1
     ura** u **1 di**. Ina summa per di tutga en l'emprima colonna d'interval. Mettai **Intervals
     per lingia** sin **1** u laschai tut las autras cellas d'interval vidas. Tar la midada da temp
     da primavaira svizra dovra ina datoteca cun 23 valurs da l'ura senza surtitel da l'ura la
     tscherna explicita **1 ura**. Per auters intervals sco 30 minutas dumandais Vus in export da la
     funtauna cun interval sustegnì.

   Il **Format da data/ura** vala mo per cellas da text. openZEV legia las cellas da data
   nativas dad Excel senza las midar, en la zona orara tschernida survart.

4. **Prevista (necessaria per CSV)**
   - Cliccai sin **Chargiar la prevista**. Midadas da la configuraziun, inclusiv midar l'opziun da
     surscriver, fan la prevista nunvalaivla. Chargiai danovamain la prevista avant l'import. Era tscherner
     u allontanar ina datoteca pretenda ina nova prevista. Tar pliras datotecas survegn mintgina
     in'atgna part da prevista, ina datoteca cun sbagls blochescha l'entir import e mintga quintader
     che manca vegn inditgà ina giada.
   - Controllai **Interval** per mintga datoteca cun l'export original. La constataziun automatica
     avertescha, sche la valur mesirada memorisada sco ultima dovra in auter interval. In export
     d'in quart d'ura, nua che trais da quatter valurs mesiradas mancan, para sco mintg'ura. Sche
     l'interval è fauss, pretendais Vus in export cumplet.
   - Controllai **Punct da mesiraziun avant maun** per lingia, IDs che mancan vegnan enumeradas cun
     opziuns per copiar u telechargiar las IDs e blocheschan **Importar** fin ch'ils quintaders existan.
   - Controllai **Direcziun**. Quintaders da consum acceptan `in`, quintaders da producziun `out` e
     quintaders bidirecziunals omadus. Ina valur differenta da nulla en la faussa direcziun refusa
     l'entira lingia, tar lingias dal di cun tut ils intervals, e blochescha **Importar** per tut
     las datotecas selecziunadas. Controllai l'attribuziun da la **Colonna da direcziun** ed il tip
     dal quintader e chargiai lura da nov la prevista. Lingias en la faussa direcziun che cuntegnan
     mo nullas sursiglia openZEV.
   - Controllai **Datas existentas**: La banca da datas cuntegna gia questa valur mesirada (lingias
     da standard) u il di cuntegna gia valurs mesiradas per quest quintader/questa direcziun (lingias
     dal di). Sche la surscripziun è activa, mussa la prevista quantas valurs mesiradas existentas
     che correspundan. Surscriver actualisescha las valurs d'energia u intervals midads en omadus layouts.
     Valurs mesiradas cun ina valur d'energia ed in interval identics mantegnan lur funtauna oriunda
     e lur batch.
   - Controllai **Errur**: sbagls da parse e lingias dal di vidas. Valurs sur 99999999.9999 kWh
     vegnan refusadas: ellas na pon betg vegnir memorisadas. Lingias quotidianas per part dublas na
     mussan nagin sbagl. Ils intervals gia avant maun vegnan sursiglids e quels che mancan importads (emplenida da
     largias).

5. **Examinai las opziuns d'import**
   - **Surscriver valurs mesiradas existentas** per il medem punct da mesiraziun + marca da temp +
     direcziun (deactivà sco standard). Sche l'opziun è activa, remplazza in reimport valurs
     mesiradas existentas midadas; sch'ella è deactivada, vegnan valurs mesiradas existentas
     mantegnidas e duplicats vegnan sursiglids per mintga slot. Surscripziuns cumparan sco
     **Indicaziun** en il protocol (`Overwrote N existing readings.`), betg sco sbagls.
   - Chargiai da nov la prevista suenter avair midà questa opziun. Lingias dal di ch'èn
     cumplettamain avant maun vegnan sursiglidas sco standard e remplazzadas cun ina surscripziun
     activada. Valurs nunvalaivlas blocheschan l'import en omadus modus.

6. **Confermai l'import**
   - Cliccai sin **Importar** (bloccà uschè ditg che la prevista manca, è antiquada, cuntegna sbagls
     u enumerescha quintaders che mancan)
   - Cun surscriver activà numna ina conferma las datotecas, la cuminanza e las valurs mesiradas correspundentas da la prevista. Cliccai sin **Importar e surscriver** per cuntinuar
   - Il sistem scriva las datas e mussa in messadi da resultat. Imports cun sbagls u indicaziuns da
     surscripziun avran plinavant **Protocol d'import**; auters protocols sa laschan avrir or da la
     tabella da la cronologia.

### Reparar imports per ura pli vegls

Imports pli vegls han memorisà valurs mesiradas per ura eventualmain sco valurs per quart d'ura.
Duvrai suenter avair examinà l'export original il medem ZEV, il medem format da lingia, la medema
attribuziun da colonnas, direcziun e zona orara. Tscherni **1 ura**, activai **Surscriver valurs
mesiradas existentas** e rechargiai la prevista. Controllai las valurs mesiradas correspundentas avant che
confermar.

La surscripziun curregia mo marcas da temp correspundentas. Tar datotecas da standard blochescha
ina valur mesirada senza correspundenza cun in auter interval per il medem di svizzer, il medem
quintader e la medema direcziun l'import. Ina datoteca cun valurs per ura na po per exempel betg
allontanar ina valur mesirada da las 00:15
memorisada. Examinai il batch oriund e curregi questas valurs mesiradas separadamain.

Controllai avant che far danovamain la facturaziun l'entira perioda da facturaziun sin intervals
maschadads. L'import marchescha quints pertutgads per l'[examen](09-invoice-management.md#correcturas-da-valurs-mesiradas-per-quints-gia-emess). Ina valur
mesirada SDAT midada daventa ina correctura CSV che futurs imports SDAT na pon betg remplazzar.

### Protocol d'import

Tscherni **Avrir il protocol** (simbol dals egls) en la tabella da la cronologia. Smatgai **Escape** per serrar.

![Protocol d'import SDAT-CH cun resultat da correctura structurà](../screenshots/09b-import-protocol.png)

Il **Protocol d'import** mussa summas (**Dumber total da lingias / Lingias importadas / Lingias
sursiglidas**), in tschancun **Infurmaziuns** (p.ex. il dumber da valurs surscrittas) ed ina tabella
**Raschuns per lingias sursiglidas** (lingia, quintader, motiv). Surscripziuns mussan in messadi da
success; mo vairs sbagls mussan in messadi da sbagl. Tant sbagls sco er indicaziuns da surscripziun
avran automaticamain il protocol.

Tar datotecas SDAT-CH mussa il protocol il resultat structurà empè da las summas da lingias:
**Acceptà — importà datas facturablas** (valurs facturablas memorisadas),
**Acceptà — retegnì datas betg facturablas** (mo valurs en quarantina, er quai è in success),
**Acceptà — naginas midadas** (repetiziun valaivla), **Acceptà — applitgà correcturas** (mo
surscripziuns, naginas novas lingias) u **Refusà — memorisà nagut**. Ina bilantscha d'observaziun
dumbra las observaziuns novas, surscrittas, retegnidas, surpigliadas da la quarantina en la
facturaziun, dublas, antiquadas, exclusas e refusadas. Las valurs surpigliadas da la quarantina
èn gia cumpigliadas en las lingias novas u surscrittas e na represchentan nagina energia supplementara.
Mintga constataziun inditgescha il motiv stabil, il quintader da funtauna, il bloc u document, la
furniziun e la posiziun. Per pudair suandar la furniziun inditgescha il protocol er sia identitad
(ID da la furniziun, marca da temp da la creaziun, speditur e destinatur).

Tractament da duplicats: Il medem punct da mesiraziun + marca da temp + direcziun vegn memorisà ina
giada. Lingias dal di ch'èn avant maun cumplettamain mussan in avis da prevista che na blochescha
betg, uschia ch'ina datoteca cun dis existents e novs po vegnir importada communablamain. In
reimport senza surscriver sursiglia slots existents ed importa quels che mancan; lingias
cumplettamain dublas vegnan sursiglidas cun il sbagl `Duplicate reading`.

## Chascha postala SDAT

Avri **Datas da mesiraziun → Cronologia dals imports → Chascha postala SDAT** per controllar
las furniziuns per la cuminanza tschernida. La chascha postala cumpara sch'i dat mussaments
da recepziun u ina via da transmissiun disponibla per chargiar si datotecas. Cun il dretg
d'invista pudais Vus controllar il stadi da las furniziuns. L'administraziun dal ZEV ed ils
administraturs da la plattafurma pon inoltrar datotecas per ina cuminanza activa cun ina via
da transmissiun configurada.

1. Tscherni il speditur ed il profil sco er l'emprim e l'ultim di da la furniziun. Omadus
   dis èn inclus. Sche Vus chargiais si la datoteca cun retard ed ina recepziun anteriura
   è vegnida verifitgada, duvrai la referenza dal mussament da recepziun che Vus avais
   survegnì dal gestiunari da l'instanza.
2. Tscherni ina suletta datoteca XML che cuntegna mo datas da questa cuminanza. Ella dastga
   avair maximalmain 500 MB avant la cumpressiun e 50 MB sch'ella è cumprimida cun gzip.
   Cliccai sin **Chargiar si per la controlla**.
3. Suenter in'interrupziun tscherni exactamain la medema datoteca tar la transmissiun
   incumpletta e cliccai sin **Cuntinuar a chargiar si**. Sche tut ils bytes èn arrivads,
   tscherni **Inoltrar per la controlla**. Per interrumper definitivamain la transmissiun
   controllai la referenza curta avant che Vus confermais cun **Interrumper la transmissiun**.
   Quai stizza las datas chargiadas si e las attribuziuns da questa transmissiun. Sche la
   controlla è fallada, tscherni **Repeter la controlla**. Sche l'elavuraziun da las valurs
   mesiradas è fallada, tscherni **Repeter l'elavuraziun**, sche l'opziun è disponibla.
4. Sch'i dovra ina conferma per in punct da mesiraziun, controllai la funtauna e la direcziun
   avant che tscherner in punct local existent. Tscherni **Controllar l'attribuziun**,
   controllai omadus identificaturs cumplets e cliccai sin **Confermar l'attribuziun**.
   La tscherna vala mo per questa furniziun.

La chascha postala suonda l'elavuraziun da las valurs mesiradas pendentas ed actualisescha
la cronologia dals imports uschespert che l'elavuraziun è terminada. Cliccai sin **Actualisar
il stadi** per tschertgar novas furniziuns. **Elavurà** signifitga che l'import è terminà.
Cun **Avrir il protocol** vesais Vus il resultat. **Refusà — memorisà nagut** signifitga
che naginas valurs mesiradas n'èn vegnidas importadas. Il protocol declera il motiv.
Il rendaquint da la LEG vegn fatg separadamain.

Sch'ina furniziun vegn refusada u na po betg vegnir elavurada vinavant, mussa la chascha
postala il motiv.

- **En spetga da l'approvaziun** signifitga che l'approvaziun per questa cuminanza e questa
  via da transmissiun manca u è scadida. Sche la via è activa, vegn l'elavuraziun repetida
  entaifer in'ura suenter la renovaziun. Sche la via sezza è scadida u vegnida revocada,
  dumandai il gestiunari d'organisar ina nova furniziun per las valurs mesiradas che mancan.
- **En pausa** po avair dus motivs. Sche la persuna che ha chargià si la datoteca na po betg
  pli administrar la cuminanza, tscherni **Interrumper la transmissiun** e chargiai si
  danovamain la datoteca. Sche l'ID u la direcziun d'in punct da mesiraziun è sa midada dapi
  la recepziun, controllai ils puncts da mesiraziun e tscherni **Repeter l'elavuraziun**.
  La chascha postala As dumonda lura d'attribuir mintga punct ch'ella na chatta betg.
- Sch'ina datoteca originala è vegnida stizzada suenter 30 dis senza resultat, la pudais Vus
  chargiar si danovamain.
- Sche la chascha postala è plaina, terminai u interrumpi las transmissiuns avertas.
  Per cuminanza èn admessas a medem temp quatter transmissiuns incumplettas e datotecas
  memorisadas da totalmain 1 GB.
- Ina furniziun cun passa 100 MB da valurs mesiradas per questa cuminanza è memia gronda.
  Quai correspunda a circa 370 puncts da mesiraziun cun valurs mintga quart d'ura durant
  in mais. Dumandai il speditur da divider la furniziun en periodas pli curtas.
- Per datotecas cun puncts da mesiraziun da barat duvrai **Nov import**.

openZEV stizza la datoteca originala uschespert che tut las valurs mesiradas èn importadas,
uschiglio suenter 30 dis.

## Format SDAT-CH

openZEV importescha **Datotecas E66-`ValidatedMeteredData` per la facturaziun dal ZEV/vZEV**:
furniziuns d'energia activa validadas per clients/producents, chargiadas si manualmain sco XML
(`.xml`) u XML cumprimì cun gzip (`.xml.gz`, `.gz`). Questa secziun descriva l'import immediat
via **Nov import**. La chascha postala SDAT tracta la recepziun separadamain. Las confermas
da recepziun tranter ils participants al martgà ed il rendaquint da la LEG na fan betg part
da l'assistent d'import.

1. Avri **Datas da mesiraziun → Cronologia dals imports** e cliccai sin **Nov import**
2. Tscherni il format **SDAT-CH (ebIX XML)**
3. Chargiai si Vossa datoteca SDAT-CH u pliras a medem temp (in import per datoteca)
4. openZEV legia las IDs dals puncts da mesiraziun, la marca da temp UTC (cun `Z` a la fin) e las valurs (kWh)
5. I na dat nagina prevista: l'import va immediat ed il protocol d'import s'avra automaticamain, en
   cas che lingias èn vegnidas sursiglidas u falladas. Pliras datotecas vegnan importadas ina
   suenter l'autra, sche singulas na gartegian betg, restan las ulteriuras importadas e mo las
   datotecas betg gartegiadas restan selecziunadas per ina nova emprova.

### Profil sustegnì

openZEV renconuscha omaduas ediziuns da l'E66. Las [datas da barat da la
VSE](https://www.strom.ch/de/media/13631/download) van dals 24 da mars 2026 fin ils 12 d'avrigl 2027
per **SDAT-CH 2025 (1p6)**. A partir dals 13 d'avrigl 2027 vala **SDAT-CH 2026 (2p0)**. Vus pudais
importar vinavant valurs mesiradas istoricas e correcturas en omadus formats suenter la midada.

| Aspect | Sustegnì | Exclus / spustà |
| --- | --- | --- |
| Messadi | E66 original (`9`) u remplazzament (`5`) | Annullaziuns (`1`), agregats E31, quittanzas, messadis da sbagls, auters elements da root |
| Emettur e sectur | MDR, ASP u DEC cun datas d'electricitad (`23`) | Autras rollas d'emettur u secturs |
| Cas da fatschenta | `E88` rendaquint, `C38` infurmaziun | `C40` administraziun cuminaivla, consultaziuns, midadas, datas da basa |
| Product / unitad | Energia activa (`8716867000030`) en kWh | Energia reactiva, products da LEG, autras unitads |
| Direcziun | Consum da client/producent (`IN`) e producziun (`OUT`) | Puncts da cupla da rait (da barat) |
| Resoluziun | Intervals da 15 minutas | Resoluziuns per ura ed autras |
| Qualitad | Valurs E88 betg marcadas e stimadas (`56`) èn facturablas | Provisoricas (`21`) e tut las valurs da C38 vegnan retegnidas |
| Transport | Upload manual da datotecas (XML, gzip) | Barat automatisà, annunzias da ACK/da sbagls |

Omaduas ediziuns pretendan ina ID da document dad 1 fin 35 segns per la furniziun e mintga bloc.
Datotecas cun ina decleraziun dal tip da document (`DOCTYPE`) vegnan refusadas. Sch'il protocol
annunzia ina ID, in emettur u in sectur nunvalaivel, supplitgai il gestiunari da la rait per in export
curregì.

Tips da messadis, motivs, products ed unitads betg sustegnids mainan a la refusa da la datoteca;
blocs d'energia reactiva, da LEG e da barat vegnan protocollads sco omissiuns sapientivas. Barat
automatisà, quittanzas ed autras rollas da martgà na vegnan betg sustegnidas da l'import manual.

Las variantas da datotecas realas dals gestiunaris da las raits da distribuziun ed il volumen da barat cumplain da 50 MB n'èn anc
betg vegnids experimentads en il manaschi productiv.

### Intervals cumplets e refusa da l'entir import

Mintga bloc da facturaziun sto cuntegnair **mintga posiziun da ses interval declerà** e sto esser
cuntegnì cumplettamain en la perioda `ReportPeriod` da la furniziun. Sia direcziun IN/OUT sto correspunder al tip da
quintader configurà; puncts bidirecziunals acceptan omadus. In sbagl en ina datoteca (quintader
nunenconuschent u betg univoc, unitad incumpatibla, posiziun che manca u ch'è ordaifer ils limits,
valurs cuntradictoricas, product nunenconuschent) ha per consequenza che la datoteca vegn refusada
**en tut**. I na vegn memorisada nagina observaziun, las datas existentas restan nunmidadas ed il
protocol inditgescha la raschun, il quintader, il bloc e la posiziun pertutgads. Blocs d'energia
reactiva, da LEG e da barat vegnan sursiglids intenziunadamain ed annunziads sco avis empè
da sbagls. Singulas datotecas d'in upload multipel salvan resultats independents.

### Correcturas

Ina simpla midada da la versiun dal schema n'ha nagin effect sin valurs mesiradas existentas.

Ina furniziun da remplazzament (`Status 5`) cun `Creation` pli nov surscriva las valurs
facturablas numnadas; ina repetiziun identica è idempotenta e na mida nagut, entant ch'ina valur
divergenta tar il medem `Creation` maina a la refusa da la datoteca; il protocol numna tuttas duas
identitads da document. En cas da cruschadas cun valurs mesiradas importadas via CSV u registradas a maun vegn la datoteca
refusada e las datas existentas vegnan mantegnidas. En periodas gia facturadas vegnan ils quints
pertutgads da correcturas marcads per la controlla. Els restan nunmidads. Vesair [Administrar ils
quints](09-invoice-management.md#correcturas-da-valurs-mesiradas-per-quints-gia-emess).

Furniziuns da stornaziun (`Status 1`) vegnan refusadas cun in sbagl da stornaziun en il protocol
d'import senza midar valurs mesiradas u quints u bloccar la facturaziun. Per valurs mesiradas
curregidas dumandais Vus ina furniziun substitutiva (`Status 5`) tar Voss gestiunari da la rait.

Uploads da SDAT-CH avran il protocol dals resultats er tar datotecas cun valurs exclusivamain
retegnidas e cun repetiziuns nunmidadas. Las cifras dal protocol distinguan valurs facturablas memorisadas, valurs retegnidas ed omissiuns intenziunadas. In upload multipel avra in protocol; las
ulteriuras datotecas restan disponiblas en la cronologia dals imports.

### Midadas da las valurs mesiradas protocolladas

Avri il **Protocol** d'in import e midai sin **Midadas da las valurs mesiradas**. La cronologia mussa il
quintader, la marca da temp, la direcziun, las valurs d'energia ed il document da funtauna, sche
disponibel. Correcturas da resoluziun mussan intervals vegls e novs, sche quai è protocollà.
Surpigliar ina valur retegnida en la facturaziun signifitga ch'ella è daventada facturabla.

Paginas mussan fin a 50 eveniments ed il dumber total memorisà. In avertiment d'incumplettadad
signifitga ch'i n'èn betg vegnids memorisads eveniments supplementars; lur dumber è nunenconuschent
e sfegliar na permetta betg d'als restabilir. Logs istorics vids na cumprovan betg ch'i n'ha dà naginas
midadas, imports confermads senza midadas e cronologia da metadatas vegnan marcads separadamain.

Sche la chargiada na gartegia betg, duvrai **Empruvar anc ina giada**. La cronologia chargiada avant
resta visibla suenter in sbagl d'actualisaziun temporar, ma vegn zuppentada, sche l'import vegn
stizzà u sche l'access vegn refusà. Ils administraturs da la plattafurma, l'administraziun dal ZEV
e las persunas cun dretg d'invista pon consultar questa vista.

### Valurs retegnidas (betg facturablas)

Valurs da spira furniziun d'infurmaziuns (`C38`) e valurs provisoricas (cundiziun `21`) vegnan
**messas en quarantina** ed exclusas da la facturaziun, dals diagrams e dals quints. Ina datoteca cun
sulettamain valurs retegnidas vala vinavant sco import reussì (`held`, nagin sbagl). Ina furniziun
validada po scriver datas facturablas per in slot retegnì, sch'ella è nova avunda, ed allontanescha
latiers l'antecessur retegnì. In'observaziun pli nova ch'è vegnida retegnida po restar.

Vus pudais consultar las valurs retegnidas sezzas:

- **En il protocol d'import.** **Valurs retegnidas restantas** enumerescha lingias actualas da quest
  import. Ses quintaders descrivan l'import oriund; furniziuns posteriuras pon remplazzar lingias
  retegnidas u las surpigliar en la facturaziun. Perquai pon restar damain lingias u naginas. Er la valur mesirada
  renconuschida inditgada daspera è l'actuala, betg quella dal mument da l'import.
- **En la tabella da datas crivas.** Avri **Datas da mesiraziun → Diagrams**, tscherni il
  quintader e la perioda ed utilisai **Valurs retegnidas** sut la tabella da datas nunelavuradas —
  guardar [Qualitad da las valurs mesiradas e valurs
  retegnidas](06-metering-analysis.md#qualitad-da-la-valur-mesirada).

Valurs retegnidas na cumparan mai en summas da consum, d'alimentaziun u da facturaziun renconuschidas,
ed ina valur retegnida na remplazza betg ina valur mesirada renconuschida per il medem interval.
Valurs retegnidas na sa laschan betg administrar en l'interfatscha: per ina correctura dovri ina
furniziun da remplazzament validada da Voss gestiunari da la rait. La glista po mo vegnir legida.
Ils administraturs da la plattafurma, l'administraziun dal ZEV e las persunas cun dretg d'invista
pon consultar la glista. Ils participants na la vesan betg.

Uploads XML e gzip èn limitads a 50 MB, cun ina limita da 100 MB suenter la decumpressiun.

## Tractament da las marcas da temp

openZEV arcunescha mintga valur mesirada cun il mument exact da la mesiraziun ed exequescha tut las lavurs da chalender
— dis, periodas da facturaziun, uras da tariffa, diagrams — en **Temp svizzer**. Tar l'import quinta
co ch'ina marca da temp vegn legida en Vossa datoteca:

- Ina marca da temp **cun** indicaziun da la differenza envers UTC (`2026-01-15T14:00:00+01:00`,
  sco en datotecas SDAT-CH, u `…Z` per UTC) vegn legida exactamain sco inditgà.
- Ina marca da temp **senza** indicaziun da la differenza envers UTC (`2026-01-15 14:00:00`) vegn
  legida en la zona orara tschernida sut **Marcas da temp senza indicaziun da la differenza envers UTC
  vegnan interpretadas sco**. Sco standard vala *Temp svizzer (CET/CEST)*, sco tar ils exports
  svizzers da quintaders e dals gestiunaris da las raits da distribuziun. Tscherni *UTC* mo per
  funtaunas che exporteschan propi UTC senza indicaziun.
- Ina lingia da profil dal di cuvra ses di chalendar svizzer: l'emprim interval cumenza a las 00:00 temp svizzer.

Il **Temp da stad/enviern** vegn tractà correct per datotecas dal temp svizzer:

- L'ultima dumengia en **october** cumpara 02:00–02:59 duas giadas. Enumerescha ina datoteca duas
  giadas quest'ura per in quintader, vegn l'emprima cumparsa legida sco temp da stad e la segunda
  sco temp d'enviern. Omaduas vegnan importadas.
- L'ultima dumengia en **mars** n'exista 02:00–02:59 betg. Lingias cun energia 0 da questas uras
  vegnan sursiglidas cun in avertiment en il protocol d'import; ina lingia cun energia vegn
  annunziada sco sbagl.
- Ina lingia dal profil dal di ha 92 quarts d'ura il di da la midada da l'ura il mars, 96 ils dis
  normals e 100 il di da la midada da l'ura l'october. Tar la midada il mars pudais Vus laschar
  vidas las quatter cellas da las 02:00 fin a las 02:59 en ina lingia da 96 colonnas u endatar 0
  en quellas. Vus pudais er laschar vidas las ultimas quatter colonnas. Il di da la midada l'october
  dovri 100 quarts d'ura u 25 colonnas d'ura en successiun cronologica, inclusiv omaduas uras da
  las 02:00. Laschai per mintga valur mesirada che manca ina cella vida. Ina summa per di sco
  `Summe` na po betg remplazzar in interval che manca.
- Posseda la lingia d'october chaus da l'ura ordinads sco `02:00 CEST` suandà da `02:00 CET` en ina
  datoteca da las uras, pudais Vus mantegnair la configuraziun normala per **Intervals per lingia**.
  Tar datotecas senza chaus da l'ura controllai, sche la lingia d'october cuntegna tut ils intervals
  ed importai ellas separadamain cun **Intervals per lingia** sin 100 u 25. Tegnai ina colonna da
  summa declerada en ses agen champ, era sche sia valur è vida.

Il protocol d'import mussa tge zona orara che mintga import CSV ha duvrà.

Il champ **Format da data/ura** è in muster Python-`strptime` per leger en marcas da temp da text;
vid signifitga identificaziun automatica (l'emprim ISO, lura fallback europeic cun di l'emprim sco
`07.01.2026`). Il muster sto cuntegnair la data cumpletta `%d.%m.%Y`, `%Y-%m-%dT%H:%M:%S%z`, `%Y-%j`,
entant che `%d.%m` u `%H:%M` vegnan refusads.

Tscherni la zona orara per datoteca confurm al cuntegn: ina datoteca UTC importada sco temp
svizzer sa tschenta ina u duas uras memia baud, ina datoteca da temp svizzer importada sco temp UTC
ina u duas uras memia tard.

### Imports d'avant l'october 2026

Versiuns pli veglias legevan marcas da temp senza indicaziun da la differenza envers UTC sco UTC.
Sche Vossas datotecas eran en il temp
svizzer, èn questas valurs mesiradas in'ura (enviern) u duas uras (stad) memia tard: las emprimas
uras d'in mais cumparan l'ultim di dal mais precedent, ed uras da tariffa e cunfins da perioda èn
spustads per la medema summa. Il protocol d'in tal import mussa *UTC (import avant l'october 2026)*.

Voss operatur dal server po spustar quests imports sin il dretg temp cun in cumond da management. El
enumerescha ils imports pertutgads e mussa tge che sa midass senza memorisar nagina midada.
El applitgescha las midadas pir sin dumonda:

```bash
python manage.py reanchor_readings --list
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id>
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id> --apply
```

Tscherni ensemen tut ils mais d'in quintader. Las emprimas uras d'in mais sa spostan sin las ultimas
uras dal mais precedent. Mintga import po vegnir spustà mo ina giada. Sche quints gia approvads,
tramess u pajads cuvran las valurs mesiradas spustadas, pretenda il cumond `--allow-invoiced`;
quests quints sezs na sa midan mai. Generai silsuenter da nov ils quints da sboz.

## Scenaris d'import frequents

### Scenari 1: Datas da solar e da consum mintga ura

**Datoteca:** `readings_2026-01.csv`

```
meter_id,timestamp,energy_kwh
CH12345-solar,2026-01-15 00:00:00,0.000
CH12345-solar,2026-01-15 01:00:00,0.000
CH12345-solar,2026-01-15 12:00:00,2.150
CH12346-load,2026-01-15 00:00:00,0.750
CH12346-load,2026-01-15 01:00:00,0.630
```

1. Chargiai si la datoteca
2. Attribui las colonnas (meter_id, timestamp, energy_kwh)
3. Tscherni **1 ura** perquai che las valurs mesiradas solaras han ina largia. Examinai il format da
   la marca da temp e la prevista (2 quintaders, ina lingia per valur mesirada).
4. Importai la datoteca

### Scenari 2: export da SDAT-CH dal gestiunari da la rait

Il gestiunari da la rait d'electricitad furnescha la datoteca `20260315_metering.xml` (u `.xml.gz`)

1. Cliccai sin **Nov import** e tscherni **SDAT-CH (ebIX XML)** (tscherni l'emprim il ZEV da destinaziun).
2. openZEV legia automaticamain las metadatas
3. L'import va senza prevista; controllai en il protocol sch'i dat lingias sursiglidas

## Tractament da sbagls d'import

### «Metering point not found» (punct da mesiraziun betg chattà)

La datoteca CSV renviescha ad ina ID da quintader che n'exista betg en il ZEV tschernì. Soluziuns:
1. Controllai la scripziun da l'ID dal punct da mesiraziun en la CSV
2. Creai ils puncts che mancan sut **Puncts da mesiraziun**. En la prevista chattais Vus in link
   direct e pudais copiar u telechargiar las IDs che mancan.
3. Chargiai da nov la prevista ed importai danovamain la datoteca. **Importar** resta bloccà uschè ditg ch'i mancan quintaders.

### «Duplicate reading for metering_point + timestamp + direction» (valur mesirada dubla)

La valur mesirada exista gia. Senza surscriver vegnan sursiglidas cumplettamain lingias dublas; tar lingias dal di ch'èn dublas mo per part vegnan emplenids ils intervals che mancan. Tar **Surscriver valurs
mesiradas existentas** activà vegnan actualisadas valurs mesiradas correspundentas cun valurs divergentas
ed il protocol noda `Overwrote N existing readings.`

**Duas datotecas per il medem quintader, ina giada consum ed ina giada alimentaziun en la rait?** Ils gestiunaris da
raits d'electricitad furneschan in export da profil savens sco ina datoteca per code OBIS —
retratga da la rait sco `1.29.0`, alimentaziun sco `2.29.0` — cun la medema ID dal punct da
mesiraziun e valurs positivas en omaduas datotecas. Sch'ellas vegnan importadas senza **Colonna da direcziun**,
vesa la segunda datoteca ora sco in duplicat da l'emprima e mintga lingia vegn sursiglida.

Tar in quintader bidirecziunal attribui la colonna OBIS sco **Colonna da direcziun**.
En quests exports è quai la segunda colonna (index `1`). Controllai che la prevista mussia
il consum per ina datoteca e l'alimentaziun per l'autra.

**Na duvrai betg** l'opziun **Surscriver valurs mesiradas existentas** per sfurzar l'import
da la segunda datoteca. Uschiglio remplazzan las valurs da la segunda datoteca quellas da
l'emprima sut la direcziun da l'emprima datoteca. Las datas gia importadas van a perder
senza ch'i cumparia in avertiment.

### «Row contains no interval values.» (La lingia na cuntegna naginas valurs d'interval.)

Ina lingia dal profil dal di na cuntegneva naginas valurs d'interval. Empleni almain ina cella
d'interval. Tant la prevista sco l'import refusan ina lingia vida.

### «Date is out of range for a daily profile» (data ordaifer il profil dal di)

Il di da la lingia u in da ses temps d'interval è ordaifer il spazi da marca da temp sustegnì.
Curregi la data en la datoteca da funtauna. L'upload sursiglia la lingia pertutgada e po importar
lingias valaivlas da la medema datoteca.

### «Value parse error» (errur da lectura d'ina valur)

La valur mesirada n'è betg numerica (p.ex. «N/A»).

Soluziuns:
1. Curregi la datoteca CSV. Remplazzai valurs da sbagl betg numericas cun `0.000` (u tar profils dal di
   laschai vida la cella per sursiglir il slot)
2. Curregi las lingias nunvalaivlas. Il protocol d'import enumerescha las lingias sursiglidas u
   cun sbagls.
3. Importai danovamain la datoteca

## Importar danovamain (correcturas ed actualisaziuns)

Sche Vus chattais sbagls en datas importadas:

1. Preparai la datoteca CSV curregida
2. Avri **Datas da mesiraziun → Cronologia dals imports**
3. Activai **Surscriver valurs mesiradas existentas** mo per remplazzar valurs correspundentas
   (medem punct da mesiraziun + marca da temp + direcziun). Deactivà (standard, segir): novas valurs
   mesiradas vegnan agiuntadas, existentas vegnan tegnidas, duplicats per slot vegnan sursiglids.
4. Chargiai si la datoteca e controllai la prevista
5. Confermai l'import

> **Recumandaziun:** laschai deactivada la surscripziun, nun che Vus veglias midar
> intenziunadamain la cronologia. Per allontanar cumplettamain imports cun sbagls stizzai il protocol
> d'import singul u ils protocols d'ina perioda. Per stizzar tenor perioda valan ils **dis
> chalendars svizzers** che correspundan a la creaziun dals imports. Quai èn ils medems dis
> che Vus vesais en la cronologia.

## Stizzar imports

Tscherni en ina lingia **Stizzar import** per allontanar il protocol e tut las valurs mesiradas anc
colliadas cun il batch, inclusiv valurs da SDAT-CH retegnidas. Ina stizzada collectiva allontanescha
las medemas datas per mintga import tschernì. Cun **Stizzar ils imports** confermais Vus la stizzada collectiva. Omaduas modas da stizzar actualiseschan las datas da mesiraziun e
marcheschan quints pertutgads per l'[examen](09-invoice-management.md#correcturas-da-valurs-mesiradas-per-quints-gia-emess).

**Imports che han remplazzà valurs facturablas u valurs retegnidas na pon betg vegnir stizzads.**
openZEV na po betg restabilir las valurs precedentas. Il protocol declera, pertge che l'acziun da
stizzar n'è betg disponibla. Per curreger las valurs mesiradas importai valurs curregidas cun la
surscripziun activada u dumandai ina correctura pli nova da SDAT-CH tar il purschider.

- In import protegì blochescha l'entira stizzada collectiva. Il dialog enumerescha fin a tschintg
  datotecas bloccantas cun temp da creaziun e dumbra il rest. Tscherni in spazi da temp ch'excluda
  tut ils imports protegids. Filters da tabella na restrenschan betg il spazi da stizzar.
- Prevista e stizzada dovran omaduas la data da creaziun da l'import en temp svizzer, inclusiv
  l'emprim ed il davos di tschernì.
- L'administraziun dal ZEV na po betg stizzar imports d'ina cuminanza deactivada.

## Examinaziuns da la qualitad da las datas

Controllai suenter l'import sut **Datas da mesiraziun → Qualitad da las datas** (`/metering/quality`):
- Cuvrida per punct da mesiraziun
- Valurs mesiradas mancantas
- Largias en cumparegliaziun cun periodas d'attribuziun/da commembranza
- Valurs mesiradas betg attribuidas / avertiments d'attribuziuns che sa cruschan

Detagls chattais Vus sut [Analisar datas da mesiraziun](06-metering-analysis.md).

## Generar datas d'exempel (CLI)

Duvrai il suandant cumond da management per generar valurs mesiradas d'exempel cun musters da consum quotidians.

### Utilisaziun

```bash
python manage.py generate_metering_data <meter_id> <type> --start <date> --days <n> [--interval <interval>]
```

| Argument | Necessari | Descripziun |
| --- | --- | --- |
| `meter_id` | ✓ | ID dal quintader (p.ex. `CH1234567890120000000006666665030`) u UUID dal punct da mesiraziun |
| `type` | ✓ | `consumption`, `production` u `bidirectional` |
| `--start` | ✓ | Data da partenza en il format `YYYY-MM-DD` |
| `--days` | ✓ | Dumber da dis da generar |
| `--interval` | | `15min` (standard) u `hourly` |
| `--peak-kwh` | | Surscriver la valur maximala en kWh per interval calculada automaticamain |
| `--net-metering` | | Simulaziun dals quintaders da colliaziun a la rait: la producziun vegn messa a quint cun il consum. Activà automaticamain per `bidirectional` |
| `--dry-run` | | Mussar statisticas senza scriver en la banca da datas |

### Exempels

```bash
# Consum durant 30 dis en intervals da 15 minutas
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --interval 15min

# Producziun solara durant 90 dis en intervals d'ina ura
python manage.py generate_metering_data CH9876543210987000000000044440859 production \
    --start 2026-01-01 --days 90 --interval hourly

# Datas bidirecziunalas durant 60 dis (mesiraziun dal surpli activada automaticamain)
python manage.py generate_metering_data CH1234567890120000000006666665030 bidirectional \
    --start 2026-01-01 --days 60

# Quintader da consum davos in implant solar (quintader a la colliaziun cun la rait)
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --net-metering

# Prevista senza memorisar
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 7 --dry-run
```

En cas d'ina execuziun a Docker:

```bash
docker compose exec backend python manage.py generate_metering_data \
    CH1234567890120000000006666665030 consumption --start 2026-01-01 --days 30
```

### Profils da datas

Las datas generadas dovran musters realistics:

- **Consum:** profil da chargia d'ina chasada cun ils pizs da la damaun e da la saira, cun in
  consum bass durant la notg e cun ina variaziun durant ils lavurdis e durant las fins d'emna.
- **Producziun:** curva en furma da zain da la producziun solara cun piz a las 13:00, variaziun stagiunala
  (pli auta la stad) ed effects casuals da nibels.
- **Bidirecziunal:** producescha tant valurs mesiradas da consum sco er da producziun cun mesiraziun
  dal surpli (activ automaticamain).
- **Mesiraziun dal surpli (`--net-metering`):** simula in quintader da colliaziun a la rait, nua che
  la producziun solara locala vegn quintada directamain cun il consum. Il quintader registrescha mo la
  differenza. `IN` inditgescha la retratga da la rait (il consum surpassa la producziun),
  `OUT` l'alimentaziun en la rait (la producziun surpassa il consum).

Valurs mesiradas dublas (medem punct da mesiraziun, marca da temp e direcziun) vegnan sursiglidas
automaticamain.

## Proxims pass

- **Examinar la qualitad da las datas:** [Analisar datas da mesiraziun](06-metering-analysis.md)
- **Installar tariffas:** [Configurar las tariffas](07-tariff-configuration.md)
- **Far quints:** [Administrar ils quints](09-invoice-management.md)

### Sendas da correctura protegidas

Via l'API e l'administraziun da Django pudais Vus mo leger las singulas valurs mesiradas e las
indicaziuns davart lur derivanza. Curregi
quantitads cun ina surscripziun explicita cun CSV u cun ina furniziun da remplazzament pli nova SDAT. Ina
furniziun originala pli nova na po betg remplazzar valurs existentas; il protocol annunzia quests
originals sursiglids separadamain da las repetiziuns. Il protocol SDAT mussa constataziuns translatadas
sco er identificaziuns, valurs e lieus da sbagls XML relevants, sche quai è protocollà. Logs pli
vegls pon cuntegnair damain detagls. Il text da diagnosa oriund resta en il log API; el na vegn betg
agiuntà per englais a l'annunzia translatada. Per codes da constataziun nunenconuschents cumpara
in messadi da substituziun translatà cun il code. Il num da la datoteca ed il resultat stattan
l'emprim. Ina correctura acceptada è in import cun success. Las midadas da las valurs mesiradas
cumparan avant la resumaziun da las valurs, avant las indicaziuns tecnicas ed avant las constataziuns.

openZEV na sustegna betg furniziuns da stornaziun. En cas excepziunals po in admin stizzar las
valurs mesiradas d'in punct per ina perioda determinada cun **Stizzar datas**. Questa acziun
stizza las valurs senza restabilir las valurs remplazzadas. Vus stuais tuttina controllar ils
quints pertutgads. Dumandai las datas da funtauna curregidas avant che las importar danovamain.

Il profil E66 sustegnì pretenda ina resoluziun explicita da 15 minutas e posiziuns d'interval
cumplettas. Auters volums E66 che correspundan al schema senza resoluziun, serias d'uras ed observaziuns da periodas
da tariffa na vegnan betg sustegnids. Las observaziuns retegnidas vegnan conservadas sco
cumprova, senza las facturar. Examinai la datoteca chargiada si u l'archiv da la cuminanza.
Ina furniziun validada po surpigliar questas valurs en la facturaziun. Vus na las pudais betg
approvar a maun.

Operaziuns directas da creaziun, d'actualisaziun e da stizzada sin valurs mesiradas via API
restitueschan `405`; correcturas vegnan fatgas sur imports u sur il process da stizzar protegì.
PostgreSQL è necessari per las garanzias en il manaschi productiv en cas da correcturas da las
valurs mesiradas e da midadas simultanas vi dals identificaturs dals quintaders.

Sch'in import CSV transferescha valurs mesiradas cun la medema quantitad d'energia e la medema resoluziun, vegnan
mantegnidas la cumprova da la funtauna e l'attribuziun a l'import oriund. Sch'i vegn midada
l'energia u la resoluziun d'ina valur mesirada SDAT, vala ella da nov sco valur da mesiraziun CSV:
la derivanza SDAT vegn stizzada e l'interval vegn protegì da la substituziun tras SDAT. La conferma
declera quai avant l'import. La tschertga dal quintader CSV utilisescha IDs primaras; alias
secundars da SDAT n'èn betg identificaziuns CSV.

L'annunzia finala differenziescha novas valurs mesiradas, correcturas, valurs retegnidas e datotecas
betg midadas. Annunzias da batch dumbran quellas separadamain. Midadas da las valurs mesiradas e
stizzadas actualiseschan il stadi da la controlla dals quints e l'indicaziun sche tut è pront per la facturaziun.
**Stizzar datas** allontanescha observaziuns facturablas e retegnidas en la perioda tschernida ed
annunzia omaduas cifras.

Midadas istoricas d'attribuziun restan in'operaziun administrativa separada: las marcaziuns da
correctura descrittas qua persequiteschan imports, stizzadas protegidas e reparaziun da la marca da
temp, betg mintga midada da periodas d'attribuziun. Controllai periodas da facturaziun pertutgadas,
sche Vus midais attribuziuns istoricas.
