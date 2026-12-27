# Calculatur da rentabilitad per in vZEV

Stimai ils custs ed ils respargns d'in vZEV planisà e guardai co ch'els sa repartan tranter
producents e consuments. Vus pudais er partir senza valurs mesiradas. Il calculatur lascha Voss ZEV
senza midadas.

![Calculatur da rentabilitad cun endataziuns e resultats](../screenshots/18-feasibility-calculator.png)

## Access e navigaziun

- Disponibel en la trav laterala per **Admins**, **Administraziun** e **Invista**.
- Avri **Rentabilitad** en la trav laterala. Per duvrar il calculatur na duvrais Vus nagin ZEV existent.
- El è **deactivà sco standard**. Sche l'inscripziun manca en la trav laterala, al metta in admin en
  funcziun sut **Plattafurma → Configuraziun → Funcziuns** (`feasibility_calculator_enabled`).

Sche la disponibladad na sa lascha betg controllar, tscherni **Empruvar anc ina giada**. In'annunzia
davart la deactivaziun munta ch'il calculatur è tschentà giu sin questa instanza.

## Cun tge ch'el cumpareglia (scenari da referenza)

Il scenari da referenza parta dal fatg ch'ils producents furneschian tut lur producziun en la
rait e survegnian per quella l'indemnisaziun per l'alimentaziun en la rait. Ils consuments
retiran tut lur electricitad da la rait al pretsch ordinari. Il calculatur cumpareglia Voss
vZEV cun quest scenari per eruir ils respargns, la durada d'amortisaziun, la rendita (ROI) e
la valur actuala netta (NPV).

## Endatar scenari

Sin visurs lads stattan las endataziuns a sanestra sper ils resultats, sin stretgs stattan ils
resultats sutvart. Las trais secziuns per endatar las datas èn descrittas sutvart. Ils resultats s'actualiseschan
directamain durant l'endataziun.

### Implant ed energia

Cun l'interruttur sisum pudais Vus midar tranter **Total** e **Participants**.

- **Total** — in total per l'entira cuminanza:
  - **Producziun annuala da PV** — endatai directamain la producziun en kWh u midai sin **da kWp** ed endatai la grondezza
    da l'implant sco er il retgav specific (en Svizra circa 850–1050 kWh/kWp/onn tut tenor direcziun
    e lieu).
  - **Consum annual da tut ils participants (kWh)** — la summa da la cuminanza.
- **Participants** — Agiuntai ina lingia cun num per mintga producent, consument u prosumer
  (ina persuna che producescha e consuma electricitad). Las summas dal scenari resguardan mo las
  lingias cun num. Ils resultats mussan la repartiziun per commember.
- **Quota d'agen consum** — la part da la producziun che vegn consumada il medem mument al lieu. Quai
  influenzescha il resultat il pli ferm. Valurs tipicas èn tranter 30 e 70 %. Cun preemplenir ils
  champs po il calculatur determinar questa quota sin basa da datas realas (vesair sutvart).

### Tariffas

Tut ils pretschs èn en CHF/kWh.

| Champ | Significaziun |
| --- | --- |
| **Pretsch d'electricitad da la rait, total** | Tge ch'in consument paja a la rait: energia + diever da la rait + taxas |
| **Indemnisaziun per l'alimentaziun** | Tge che la rait paja per surpli furnì |
| **Pretsch d'energia intern** | Tge ch'ils consuments pajan al producent per l'energia locala entaifer il vZEV |

Il pretsch d'energia intern po vegnir endatà sco **CHF/kWh** u sco **% dal pretsch da
l'electricitad da la rait** («local = 60 % dal pretsch da l'electricitad da la rait»). Sche Vus
midais tranter ils dus modus d'endataziun, resta il pretsch effectiv il medem. En in vZEV cumpiglia
il pretsch local mo l'energia. I na dat nagina taxa separada per l'utilisaziun da la rait interna.

### Custs e supposiziuns

- **Custs da gestiun annuals** — servetsch da mesiraziun, administraziun, plattafurma.
- **Custs d'installaziun** — ils custs unics da mesiraziun/administraziun per fundar il vZEV.
- **Perioda da consideraziun (onns)** e **Tschains da discont (%)** — per calcular la valur actuala netta (NPV).

## Preemplenir cun datas d'in ZEV existent

Tscherni sut **Preemplenir cun datas d'in ZEV existent** in ZEV visibel per Vus e cliccai sin
**Chargiar**.

- **Participants** — ina lingia per commember activ. Il calculatur extrapolescha la producziun
  ed il consum a basa da las valurs mesiradas fin ussa. El marquescha ils commembers senza
  valurs mesiradas ed attribuescha ad els ina valur da standard approximativa.
- **Quota d'agen consum** — il calculatur conferma la quota sch'el la po deducir da las valurs mesiradas.
- **Tariffas** — il pretsch da l'electricitad da la rait cumpiglia ils custs per l'utilisaziun
  da la rait e las contribuziuns. Las stimaziuns dal pretsch local e da l'indemnisaziun per
  l'alimentaziun resguardan er ils pretschs d'energia fixads sco procentuala dal pretsch da la rait.

Per tariffas dinamicas dovra il calculatur la medema media sco la survista da las tariffas.
El resguarda ils intervals cun in pretsch e ponderescha ils pretschs tenor la durada dals
intervals. Tar ina part fixa dal producent dovra el la media dal di dad oz mo sch'igl è avant
maun in pretsch per mintga interval da l'entir di. Controllai sche quests pretschs èn adattads
per Vossa stimaziun annuala.

Sch'in pretsch n'è betg disponibel, mantegna il calculatur Vossa configuraziun actuala. Sch'il
pretsch intern manca e Vus avais fixà quel sco procentuala, s'adattescha el al pretsch actualisà
da la rait. Er in pretsch da nulla vala sco pretsch disponibel.

Sch'in pretsch è negativ u munta ad almain 1'000 CHF/kWh, zuppenta il calculatur ils resultats
fin che Vus avais adattà la valur da planisaziun u la procentuala.

## Leger ils resultats

### Indicaturs

| Indicatur | Significaziun |
| --- | --- |
| **Niz net annual** | La valur annuala ch'il vZEV creescha suenter avair deducì ils custs da gestiun |
| **Durada da l'amortisaziun** | Onns fin ch'il niz net cuvra ils custs d'installaziun |
| **Rendita (ROI)** | Niz net annual ÷ custs d'installaziun |
| **Valur actuala netta (NPV)** | Summa da las valurs actualas dal niz net da mintga onn, calculadas cun il tschains da discont, minus ils custs d'installaziun. |
| **Agen consum** | kWh producidas e consumadas localmain |
| **Grad d'autonomia** | Part dal consum cuvrida cun energia locala |

### Tgi profitescha?

Il calculatur reparta la valur annuala tranter **Consuments** (respargn envers retratga da la rait) e
**Producents** (surpli da retgav envers l'alimentaziun en la rait). La contribuziun locala da mintga
commember sa drizza tenor sia part da la producziun cuminaivla. La quantitad ch'el retira dal
pool dependa da sia part dal consum da la cuminanza.

### Fluss d'energia

En il modus per participants mussa in diagram da Sankey co che la producziun locala totala
dals producents sa reparta tranter l'agen consum e l'alimentaziun en la rait. El mussa er
quanta energia ch'ils consuments retiran da la rait.

### Diagrams

- **Sensibilitad a la quota d'agen consum** mussa co ch'il niz net annual sa mida, sche la quota d'agen consum
  divergescha da Vossa stimaziun. Il diagram marquescha Voss scenari e, sche quella è
  cuntanschibla, la quota stimada per cuvrir ils custs da gestiun annuals (senza custs d'installaziun).
- **È il pretsch intern gist?** — co che la valur sa reparta tranter producent e consument tar pretsch
  d'energia intern variabel, cun sectur recumandà e marcaziun «Repartiziun eguala». Ina
  repartiziun eguala n'è betg exnum gista: il producent porta sulet ils custs d'installaziun e la
  responsabladad per il manaschi; il sectur recumandà garantescha perquai che ses gudogn cuvra er
  sia part dals custs currents.
- **Cashflow cumulà** — il saldo cumulà durant la perioda examinada. El è negativ a l'entschatta tar ils
  custs d'installaziun e surpassa nulla tar l'amortisaziun.

## Bun da savair

- Ils resultats èn ina **stimaziun da planisaziun**. Els na servan betg a la facturaziun. Il calculatur na mida nagut en Voss ZEV.
- Il pretsch intern da l'energia *reparta* il profit mo tranter il producent ed ils consuments. El na
  mida betg la valur totala dal vZEV.
- La NPV suppona in niz annual constant sur la perioda da consideraziun (senza degradaziun da PV u
  augment da la tariffa).
- Cun preemplenir ils champs dovra il calculatur ina tariffa represchentativa per stimar las
  tariffas autas e bassas (HT/NT). Il pretsch intern cumpiglia mo l'energia. Examinai perquai
  cun quità las valurs preemplenidas.

## Temas parentads

- [Configurar las tariffas](07-tariff-configuration.md) — las tariffas che vegnan duvradas per preemplenir ils champs
- [Co funcziunan la repartiziun da l'energia e la facturaziun](08-billing-allocation-explained.md)
  — il model d'agen consum ch'il calculatur reflectescha
- [Glossari](15-glossary.md) — Noziuns sco vZEV, agen consum e grad d'autonomia
