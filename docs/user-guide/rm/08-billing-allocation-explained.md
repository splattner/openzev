# Co funcziunan la repartiziun da l'energia e la facturaziun

## Princip da basa d'ina repartiziun gista

openZEV reparta l'electricitad solara disponibla proporziunalmain al consum da mintga participant en
il medem interval da mesiraziun. La rait furnescha il rest. In interval po esser 15 minutas, in'ura
u in di.

![Bilantscha d'energia: Repartiziun da l'electricitad solara e da l'electricitad da la rait tranter ils participants](../screenshots/02c-energy-balance.png)

## Datas d'entrada per in quint

Per mintga interval da la perioda da facturaziun summescha openZEV il consum (`IN`) e la producziun (`OUT`) da
tut ils quintaders relevants da la cuminanza. In quintader senza attribuziun en quest interval
contribuescha tuttina a las summas.

Tar in quintader persunal va la valur mesirada al participant, dal qual l'attribuziun cuvra la **data
dal chalender svizzer** da la valur mesirada, inclusiv l'emprim ed il davos di da l'attribuziun. Sche
nagin'attribuziun na cuvra quest di, na vegn questa valur mesirada messa a quint a nagin. [Consum
d'electricitad per diever cuminaivel](#quintader-da-la-cuminanza-electricitad-per-diever-cuminaivel) vegn partì si. openZEV applitgescha las
tariffas da la cuminanza per la perioda da facturaziun.

## Repartiziun per mintga marca da temp

Mintga mument $t$ (p.ex. in'ura) calculescha openZEV:

### 1) Pool local

Il pool local è la valur pli pitschna da producziun e consum en il medem interval.

$$L(t) = \min(P_z(t), C_z(t))$$

Latiers vala:
- $P_z(t)$ = entira producziun dal ZEV a la marca da temp $t$
- $C_z(t)$ = consum total dal ZEV a la marca da temp $t$
- $L(t)$ = pool local

### 2) Quota d'energia locala per participant

In participant che dovra en in interval 20 % dal consum total da la cuminanza survegn 20 % dal pool local,
maximalmain dentant uschè bler sco ch'el consumescha sez.

$$E_{local,p}(t) = \begin{cases}
\min\left(C_p(t),\; L(t) \cdot \frac{C_p(t)}{C_z(t)}\right) & \text{sche } C_z(t) > 0 \\
0 & \text{sche } C_z(t) = 0
\end{cases}$$

Latiers vala:
- $C_p(t)$ = consum dal participant al temp $t$
- $C_z(t)$ = consum total dal ZEV il mument $t$
- $E_{local,p}(t)$ = quota d'energia locala dal participant

### 3) Energia da rait per participant

La rait furnescha il rest dal consum da mintga participant.

$$E_{grid,p}(t) = C_p(t) - E_{local,p}(t)$$

La producziun va en il pool communabel. In participant che producescha dapli che quai ch'el dovra po
tuttina avair ina retratga da la rait, sche la cuminanza sco tala dovra en quest interval energia da
la rait.

## Aggregaziun sur la perioda

Per l'entira perioda da facturaziun (p.ex. in mais chalendar) vegnan summadas las valurs mesiradas:

- **Energia locala da la perioda:** summa da $E_{local,p}(t)$ sur tut las marcas da temp
- **Energia da rait da la perioda:** summa da $E_{grid,p}(t)$ sur tut las marcas da temp
- **Alimentaziun durant la perioda:** quota dal participant vi dal surpli exportà en la rait, summà
  sur tut ils intervals

Exempel: Sur il schaner (744 uras)
- Alice ha retratg: 168 kWh local + 98 kWh rait = 266 kWh total
- Bob ha retratg: 240 kWh local + 147 kWh rait = 387 kWh total

## Applicaziun da las tariffas

Uschespert che l'energia è repartida, vegnan applitgadas las tariffas tenor il tip d'energia:

| Tip d'energia | Tariffa applitgada | Pretsch |
| --- | --- | --- |
| Energia locala | Tariffa locala, per exempel HT/NT u part fixa dal producent | p.ex. 0.10–0.12 CHF/kWh |
| Energia da la rait | Tariffa da la rait (HT/NT per ura) | p.ex. 0.18–0.28 CHF/kWh |
| Producziun alimentada | Tariffa d'alimentaziun u [Pertschient dal pretsch da rait](07-tariff-configuration.md#procent-da-las-tariffas-denergia) | p.ex. 0.08 CHF/kWh |

Tar ina [part fixa dal producent](07-tariff-configuration.md#part-fixa-dal-producent) correspunda
il pretsch local al pretsch d'alimentaziun (cun supplements, sche la tariffa als includa) plus la part
dal producent vi da la differenza tranter quest pretsch ed il pretsch da la rait. Sche la
tariffa prevesa ina limita superiura, limitescha quella il pretsch local. En mintga interval
pajan ils cumpraders e survegnan ils producents il medem pretsch. Las lingias dal quint
mussan la media ponderada tenor ils agens kWh.
Dus participants pon perquai vesair medias differentas.

**Cuntinuaziun da l'exempel:**

Custs dad Alice (schaner, tariffas d'exempel):
- Energia locala: 168 kWh × 0.11 CHF/kWh (media HT/NT) = **CHF 18.48**
- Energia da rait: 98 kWh × 0.23 CHF/kWh (media HT/NT) = **CHF 22.54**
- Indemnisaziun per l'alimentaziun (sche avant maun): 5 kWh × 0.08 CHF/kWh = **CHF −0.40**
- Taxa fixa: CHF 50/mais = **CHF 50.00**

**Total intermediar:** 18.48 + 22.54 − 0.40 + 50.00 = **CHF 90.62**

Tar in ZEV ch'è suttamess ad ina TPV dad 8.1 % reducescha la bunificaziun per l'alimentaziun da CHF 0.40
l'import da pajament dad Alice. Sia basa da la TPV cumpiglia l'energia consumada e la taxa.

- **Basa da la TPV** = 18.48 + 22.54 + 50.00 = **CHF 91.02**
- **TPV** = 91.02 × 0.081 = **CHF 7.37** (arrundà)
- **Total dal quint** = 90.62 + 7.37 = **CHF 97.99** avant in'eventuala arrundaziun sin 5 raps

## Co vegnan calculadas las taxas fixas?

Per las [Taxas](07-tariff-configuration.md#tariffa-da-taxas-fixas) individualas e communablas quinta in
sulet di, durant il qual la commembranza, la perioda da facturaziun e la versiun da la tariffa sa
cuvran, sco mais entir. Taxas divididas vegnan repartidas sin ils commembers che vegnan resguardads per la repartiziun. En cas da
taxas annualas correspunda l'import mensil ad in dudeschavel dal pretsch annual. Pretschs negativs cumparan
sco bunificaziuns.

| Taxa vala per | Tariffa mensila | Tariffa annuala |
| --- | --- | --- |
| Mintga participant | `monthly_fee` | `yearly_fee` |
| Mintga punct da mesiraziun activ | `per_metering_point_monthly_fee` | `per_metering_point_yearly_fee` |
| L'entira cuminanza, repartida gulivamain u tenor pais | `shared_monthly_fee` | `shared_yearly_fee` |

**Exempel:** ZEV cun 3 participants, mintgamai 1 quintader

Da schaner, per participant:
- Taxa mensila d'administraziun: CHF 50 → **CHF 50 per persuna**
- Taxa per il quintader (1 quintader d'electricitad per persuna): CHF 5 → **CHF 5 per persuna**
- Taxa da pedel dividida, CHF 90 per la cuminanza → **CHF 30 per persuna**

Mintga quint dal schaner cuntegna pia CHF 85 taxas fixas ed il ZEV incassescha 3 × 50 + 3 × 5 + 90 =
**CHF 255**.

Resguardai la differenza: ina **taxa mensila** da CHF 50 munta CHF 50 *per participant* (CHF 150
entradas), entant ch'ina taxa **dividida** da CHF 90 munta totalmain CHF 90 per la cuminanza,
independentamain dal dumber da commembers.

### Repartir las taxas en cas da midadas da commembranza

openZEV calculescha da nov la repartiziun **mintga mais** per mintga versiun da tariffa. Sche nagin
commember na vegn resguardà, na paja nagin la taxa da quest mais.

**Exempel — CHF 60/mais dividì, quintà giu schaner fin mars:**

| | Schaner | Favrer | Mars | Total |
|---|---|---|---|---|
| Alice (entira perioda) | 20.00 | 20.00 | 20.00 | 60.00 |
| Bob (entira perioda) | 20.00 | 20.00 | 20.00 | 60.00 |
| Carol (entrada 1. favr) | — | 20.00 | 20.00 | 40.00 |
| Dave (sortida ils 31 da schan.) | 20.00 | — | — | 20.00 |
| **Total** | 60.00 | 60.00 | 60.00 | **180.00** |

Dave survegn vinavant in quint per la perioda, sco tut ils commembers ch'èn stads activs durant
ina part da quella. El paja per il mais da sia commembranza. La taxa dal schaner vegn dividida
tras trais, perquai che Dave era anc commember. Er las taxas dal favrer e dal mars vegnan
divididas tras trais, perquai che Carol l'ha remplazzà.

Sche la summa na va betg guliv, arrundescha mintga quint per sai sin ils raps, uschia che la
cuminanza incassescha paucs raps pli pauc u dapli: CHF 100 sin 3 participants dat 33.33 per persuna
(total CHF 99.99); sin 6 datti 16.67 per persuna (total CHF 100.02). Vesair [Arrundaziun e
TPV](#arrundaziun-e-tpv) sutvart.

Ina taxa dividida po er vegnir repartida tenor **Pais da repartiziun** empè da per persuna — vesair
[Clav da repartiziun](07-tariff-configuration.md#co-vegn-repartida-ina-taxa-cuminaivla). La
logica mensila sura è identica; mo il numnader sa mida.

## Quintader da la cuminanza (electricitad per diever cuminaivel)

In quintader general mesira il consum cuminaivel, p.ex. en stgalas, en ascensurs, en lavandarias u
en ina pumpa da chalur cuminaivla.

Tar in'[attribuziun a la cuminanza](04-metering-points.md#puncts-da-mesiraziun-cuminaivels-electricitad-per-diever-cuminaivel)
divida openZEV il consum dal quintader en energia locala ed energia da la rait. openZEV reparta
omaduas parts tranter ils participants che vegnan resguardads per la repartiziun, tenor lur
[pais da repartiziun](03-participant-management.md#pais-da-repartiziun) ed applitgescha las
tariffas usitadas per mintga part. Il participant al qual il quintader è attribuì paja sia part
sco tut ils auters.

**Exempel 12 kWh electricitad generala en in di, quatter participants:**

| Participants | Pais | Part | Quintà |
| --- | --- | --- | --- |
| Alice | 1 | 12.5 % | 1.5 kWh |
| Bob | 1 | 12.5 % | 1.5 kWh |
| Carol | 2 | 25.0 % | 3.0 kWh |
| Dave | 4 | 50.0 % | 6.0 kWh |
| **Total** | **8** | **100 %** | **12 kWh** |

Quests kWh vegnan adids a las atgnas valurs `total_local_kwh` / `total_grid_kwh` da mintga
participant e lur lingias da quint portan la marcaziun **Part da la cuminanza**, per che la cumpart
cuminaivla saja visibla sper il consum persunal.

### Per mintga di vegn controllà tgi che sa participescha a la repartiziun

Per reparter l'energia cuminaivla è decisiva la **data** da la mesiraziun, betg il mais. Tgi
ch'entra ils 16 da favrer na paja nagut per l'electricitad cuminaivla dals 15 da favrer. La
cumpart dals commembers che sortan finescha cun lur data da sortida.

> **Taxas quintan per mais, energia per di.** La taxa per punct da mesiraziun d'in quintader cuminaivel
> è ina taxa mensila. Tgi ch'è stà commember *insacura* durant il mais paja sia part da la taxa.
> Per l'*energia* cuminaivla quintan mo ils dis da commembranza effectivs. La medema distincziun
> vala per las taxas e l'energia persunalas.

### La producziun vegn repartida tenor las medemas reglas

Sch'il quintader cuminaivel è in quintader da producziun u in quintader electric bidirecziunal, vegn
sia producziun mesirada bunifitgada tenor ils medems pais sco il consum. Per decider tgi che
vegn resguardà per la repartiziun valan las medemas reglas sco per il consum.

### In quintader po midar amez la perioda

La repartiziun vegn calculada per mintga valur mesirada. Sche la repartiziun è **Persunal** il
schaner e **Cuminanza** a partir dal favrer, paja il participant al qual il quintader è attribuì
sulet l'entir consum dal schaner. A partir dal favrer partan ils participants ils custs. Nagina
valur na va a perder e nagina na vegn messa a quint duas giadas.

## Arrundaziun e TPV

**Precisiun:**
- Quantitads d'energia: 4 plazzas decimalas (0.0001 kWh), arrundaziun commerziala (half-up)
- Pretschs unitars: 5 plazzas decimalas (p.ex. 0.12345 CHF/kWh)
- Summas da las posiziuns: arrundadas sin 2 plazzas decimalas (CHF 0.01)
- Total intermediar: arrundà sin 2 plazzas decimalas

**TPV** sa drizza tenor il [tractament da la TPV](02-zev-setup.md#configuraziun-da-la-tpv) dal ZEV.

- **Suttamess a la TPV** — openZEV agiunta la TPV a las prestaziuns dal ZEV al participant. Il
  consum, las taxas ed ils custs supplementars suttamess a la taglia quintan tar la basa da la TPV.
  Rabats sin questas prestaziuns reduceschan la basa da la TPV. Indemnisaziuns a producents e [restituziuns
  d'expensas](07-tariff-configuration.md#tpv) restan ordaifer.
- **Betg suttamess a la TPV – includer la TPV en ils pretschs** — ils pretschs per l'energia da la
  rait, l'utilisaziun da la rait, las taxas e la mesiraziun vegnan augmentads per la TPV tenor la
  tariffa valaivla. Sin il quint na datti nagina lingia separada per la TPV.
- **Betg suttamess a la TPV** — nagina TPV
- Decisiva è la tariffa valaivla a la fin da la perioda da quint or da [Plattafurma → Configuraziun
  → TPV](14-admin-console.md#configuraziuns-da-la-tpv)
- Sche nagina tariffa da la TPV n'è activa, vala sco standard ina TPV da 0 %.

L'alimentaziun individuala e quella cuminaivla restan ordaifer la basa da la TPV dal participant,
er sch'in pretsch d'alimentaziun negativ chaschuna in debit. Examinai Voss contract da rait ed
eventualas obligaziuns da producents da pajar la TPV cun Vossa cussegliaziun fiduziara u fiscala.

**Import final**

$$\text{Total dal quint} = \text{Total intermediar} + \text{TPV} + \text{Differenza d'arrundaziun}$$

## Diagram da la procedura da facturaziun

```mermaid
flowchart TD
  A[Cumenzar a crear ils quints] --> B[Chargiar las valurs IN/OUT dals participants per la perioda]
  B --> C[Chargiar las summas IN/OUT dal ZEV per mintga marca da temp]
  C --> D[Chargiar las tariffas activas e lur periodas]
  D --> E[Per mintga marca da temp IN dal participant]
  E --> F[Calcular la quantitad locala = minimum da la producziun e dal consum dal ZEV]
  F --> G[Attribuir la part locala proporziunalmain]
  G --> H[Calcular la retratga restanta da la rait]
  H --> I[Applitgar las tariffas localas e da rait dal mument respectiv]
  I --> J[Creditar las venditas localas e valitar l'alimentaziun tenor la tariffa d'alimentaziun]
  J --> K[Applitgar las taxas fixas tenor las reglas per mais e punct da mesiraziun]
  K --> L[Arrundar las summas da las posiziuns ed il total intermediar]
  L --> M[Applitgar la TPV tenor il tractament fiscal dal ZEV]
  M --> N[Crear il quint e las posiziuns]
  N --> O[Fin]
```

Referenza d'implementaziun: `backend/invoices/engine.py` (`generate_invoice`).

## Fidanza e verificabladad

Controllai la perioda da facturaziun e cumparegliai alura valurs mesiradas e tariffas cun il quint.

1. Energia locala plus energia da rait dat il consum. Controllai separadamain l'alimentaziun.
2. Ils pretschs correspundan a las tariffas applitgablas. In pretsch d'alimentaziun positiv dat ina
   bunificaziun, in pretsch negativ in debit.
3. Summas da posiziun e TPV èn arrundadas sin raps. La summa intermediara plus la TPV ch'è
   eventualmain vegnida declerada separadamain e la differenza d'arrundaziun dat il total dal quint.

## Pertge repartir l'energia per mintga marca da temp?

Duas chasadas pon consumar tuttina blera energia durant in mais e pajar imports differents. Cun valurs da quart d'ura u
d'ura proveda electricitad solara producida da mezdi apparats che van lura. Suenter la tramuntada dal
sulegl na po ella betg cuvrir il consum. Las valurs mesiradas dal di cumpiglian l'entir di, uschia che
schizunt il consum da la saira survegn ina part da la producziun da mezdi.

## Cas spezials

### Nagin consum en l'entira cuminanza

Sche nagin dovra energia è il pool local nulla. L'entira producziun va en la rait e vegn indemnisada
per la tariffa d'alimentaziun.

### Mesiraziun parziala

Sch'i mancan valurs mesiradas en ina perioda vi dal quintader d'in participant:
- Nagut vegn stimà — per ils intervals che mancan vegn quintà cun 0 kWh
- L'examinaziun da la prontezza da la perioda sin **Survista** annunzia la largia avant che generar
- Importai las datas che mancan e generai lura da nov il sboz dal quint

### Midada dal quintader

Datas d'attribuziun cumpiglian omadus dis marginals. Sch'il nov quintader cumenza il 1. da favrer,
mettai **Vala fin** da l'attribuziun veglia sin ils 31 da schaner e **Vala a partir da** da la nova attribuziun sin
il 1. da favrer.

## Exempel da quint cun dus intervals d'ina ura

| Interval | Producziun | Consum | Pool local | Alice (local + rait) | Bob (local + rait) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Avantmezdi | 10 kWh | 20 kWh | 10 kWh | 4 + 4 kWh | 6 + 6 kWh |
| Suentermezdi | 30 kWh | 12 kWh | 12 kWh | 6 + 0 kWh | 6 + 0 kWh |
| **Total** | **40 kWh** | **32 kWh** | **22 kWh** | **10 + 4 kWh** | **12 + 6 kWh** |

Il suentermezdi exportescha la cuminanza ils ulteriurs 18 kWh. Participants pajan mo per ils 12 kWh
ch'els dovran.

Tar CHF 0.10/kWh per energia locala e CHF 0.30/kWh per l'energia da rait paja Alice 10 × 0.10 + 4 ×
0.30 = **CHF 2.20** per energia.
