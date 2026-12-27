# Puncts da mesiraziun

## Tge è in punct da mesiraziun?

In **punct da mesiraziun** inditgescha il lieu nua ch'ins mesira in fluss d'energia,
independentamain dal quintader fisic che furnescha las valurs.

- L'attribuziun ad in participant vala per ina perioda determinada. Il participant na daventa
  betg il proprietari dal punct da mesiraziun. Vesair [Periodas da validitad da las
  attribuziuns](#periodas-da-validitad-da-las-attribuziuns).
- El mesira il consum u la producziun d'energia.
- El registrescha las valurs en intervals regulars, per regla mintga 15 minutas.
- Las valurs servan da basa per calcular ils quints.

![Pagina dals puncts da mesiraziun](../screenshots/04-metering-points.png)

In participant po avair plirs puncts da mesiraziun attribuids, p.ex. in per la producziun
fotovoltaica sin il tetg ed in per il consum da la chasada.

Mintga punct da mesiraziun è situà en in **edifizi**. Vesair [Edifizis](#edifizis).
Il champ per il lieu inditgescha tge unitad entaifer l'edifizi che vegn mesirada. La pagina
gruppescha ils puncts da mesiraziun tenor edifizi. Sch'i dat plirs edifizis, chattais Vus
il filter **Edifizi** en la trav d'utensils.

Ils tabs sur la glista inditgeschan il dumber da puncts da mesiraziun e mussan mintgamai ina
vista. Vus pudais tscherner tranter **Tuts**, **Activ**, **Inactiv**, **Basegn d'agir** e
**Senza attribuziun** (oz attribuids a nagin participant). Cliccai danovamain sin il tab activ
per mussar tuts. La cifra da colur d'aur sper **Basegn d'agir** cumpiglia er ils avertiments
sper ils sbagls grevs. Sut **Basegn d'agir** cumparan puncts activs senza valurs mesiradas,
cun largias confermadas en las datas u cun valurs mesiradas senza in'attribuziun valaivla oz.
Sche las infurmaziuns davart la qualitad da las datas u l'attribuziun mancan, na quinta openZEV
quai betg sco problem confermà. Durant il chargiar ed en cas d'ina nova emprova inditgeschan
avis sch'ils resultats pudessan esser incumplets.

Questa vista mussa per tge puncts da mesiraziun activs ch'i dovra in'intervenziun. Ella na
di betg sche tut è pront per la facturaziun. Sut **Qualitad da las datas** èn ils problems
descrits cun text cotschen u da colur d'ambra. Tscherni il stadi suttastritgà per examinar
il problem. Sch'i manca in'attribuziun valaivla oz, vesais Vus quai sut **Attribuziun**.
Questas indicaziuns pertutgan ils medems puncts che vegnan dumbrads sut **Basegn d'agir**.
Las IDs dals puncts restan text normal.

Tabs vids na cumparan betg. Tschertgai tenor ID primara u secundara dal quintader, lieu,
edifizi u participant. Vus pudais cumbinar pleds en in urden da Vossa tscherna e laschar
davent ils accents. Endatai per exempel il num d'in edifizi ed ina part da l'ID d'in
quintader. Sche la cuminanza utilisescha plirs tips da quintaders, pudais Vus filtrar
la glista tenor tip en ina segunda retscha da tabs.

Sch'ils filters zuppentan tut ils resultats da la tschertga, tscherni **Mussar ils puncts da
mesiraziun adattads** per mantegnair la tschertga ed allontanar ils auters filters.
**Reinizialisar ils filters** stizza er la tschertga. En omadus cas resta la successiun la medema.

En il menu **Ordinar** pudais Vus ordinar la glista tenor **ID dal punct da mesiraziun** (standard),
**Attribuziun**, **Lieu** u **Ultima mesiraziun** (la pli veglia l'emprim, quintaders senza valurs
mesiradas sisum). Vus pudais invertir mintga successiun. Er sin in telefonin pudais Vus cliccar
sin **Punct da mesiraziun**, **Attribuziun** u **Ultima mesiraziun** sur la glista.
La frizza cumpara pir cun tscherner ina successiun. L'emprim clic ordinescha la glista en
successiun ascendenta, il proxim clic inverta la successiun. L'urden vala per mintga edifizi
separadamain. Tar in sulet quintader èn ils titels text normal. Ils filters e l'urden restan
en l'adressa da la pagina, uschia ch'in segnapagina u in link partì avra la medema vista.

Sch'ina actualisaziun na reussescha betg, pudais Vus vinavant duvrar l'ultima glista chargiada e
mintga formular avert. Utilisai **Empruvar anc ina giada** en l'avertiment per actualisar la glista.

Ils puncts da mesiraziun inactivs cumparan sin ina lingia grischa cun ina marcaziun grischa
**Inactiv**. Las acziuns per quests puncts restan disponiblas.

![Punct da mesiraziun inactiv](../screenshots/04c-metering-point-inactive.png)

## Acziuns per plirs puncts da mesiraziun a la giada

L'administraziun dal ZEV ed ils administraturs da la plattafurma pon actualisar ils puncts da
mesiraziun ed exportar l'inventari da la cuminanza tschernida. En ina cuminanza deactivada dastgan
mo ils administraturs da la plattafurma far quai.

1. Filtrai la glista, avri il menu **…** sper **Nov punct da mesiraziun** e tscherni
   **Tscherner** per mussar las chaschettas da controlla. Activai la chaschetta da controlla sper
   ina ID dal quintader u cliccai sin la lingia. **Selecziunar tut ils puncts da mesiraziun
   visibels** ha in effect sur ils edifizis ora. In stritg signifitga che mo intgins puncts da
   mesiraziun visibels èn selecziunads. Zuppentar ina lingia l'allontanescha da la selecziun.
   **Interrumper** u Escape schlia la selecziun e zuppenta las chaschettas da controlla.
2. Tscherni **Activar** u **Deactivar**. Controllai il dumber e confermai. Puncts da mesiraziun
   ch'èn gia en il stadi giavischà vegnan sursiglids.
3. Sche singulas actualisaziuns na reusseschan betg, legiai ils motivs sper las IDs dals
   quintaders. Las midadas reussidas restan memorisadas. Ils puncts ch'i n'è betg reussì
   d'actualisar e ch'èn anc visibels restan selecziunads per ina nova emprova.

Ils puncts da mesiraziun inactivs na cumparan betg pli en las datas en temp real ed en las
prognosas da producziun. Las attribuziuns e la facturaziun restan senza midadas.
Per terminar la facturaziun, [terminai l'attribuziun](#prender-ord-funcziun-il-punct-da-mesiraziun).

**Exportar CSV** en il medem menu **…** chargia giu tut ils puncts da mesiraziun visibels en
la successiun da la glista, independentamain da la selecziun. La datoteca cuntegna per mintga
punct l'ID, il tip, il stadi, il lieu, il participant al qual il punct è attribuì oz, las
datas da l'attribuziun ed il modus da repartiziun. Utilisai **Empruvar anc ina giada**,
sche las datas necessarias n'han betg pudì vegnir chargiadas.

Sche Excel mussa mo ina colonna, importai la datoteca sur **Datas → Or da text/CSV** e tscherni
UTF-8 e la comma sco segn da separaziun. Importai ils champs da text sco text. Sche Vus memorisais
ed avris danovamain ina datoteca CSV, po la protecziun cunter furmlas da la calculaziun da
tabellas ir a perder.

## Tips da puncts da mesiraziun

openZEV sustegna trais tips da puncts da mesiraziun:

| Tip | Intent | Utilisaziun |
| --- | --- | --- |
| **Consum** | Mesira energia retratga da la rait/da la cuminanza | Chasadas, biros |
| **Producziun** | Mesira energia furnida en la rait/en la cuminanza | Implants solars |
| **Bidirecziunal** | Quintader cumbinà (consum e producziun) | Chasada cun atgna PV vi d'in quintader |

## Edifizis

In **edifizi** è il lieu nua ch'ils puncts da mesiraziun sa chattan. Per mintga edifizi
registrais Vus il num, l'adressa e facultativamain l'identificatur federal d'edifizis
(**EGID**). L'adressa da quint d'in participant po esser in'autra che l'adressa da l'edifizi
cun ses quintaders. openZEV memorisescha omaduas adressas. Sin questa pagina administrai Vus
ils edifizis.

- In nov ZEV cumenza cun in edifizi e surpiglia l'adressa da l'emettent dal quint, sche l'adressa
  da l'emettent e quella da la colliaziun a la rait han il medem numer postal. Tar in singul edifizi
  na dumonda il formular dal punct da mesiraziun betg suenter in edifizi.
- **Agiuntar in edifizi** (sper **Nov punct da mesiraziun**) creescha in'endataziun per in edifizi. Vus pudais
  surpigliar l'adressa d'in participant u d'in auter contact. Ils proprietaris da terren
  colliads cun in edifizi (guardar [Persunas ed access](02-zev-setup.md#register-persunas-ed-access))
  vegnan numnads en il chau.
- Ils puncts da mesiraziun èn **gruppads tenor edifizi**. Ils edifizis èn ordinads tenor num.
  Mintga edifizi ha in'atgna charta, er sch'i dat mo in edifizi. Il chau mussa l'adressa,
  l'EGID, ils proprietaris da terren ed il dumber da puncts da mesiraziun. Suenter il simbol
  dal rispli **Modifitgar edifizi** suonda **Agiuntar in punct da mesiraziun** (cun quest
  edifizi preselecziunà). Sch'in edifizi è vid, cumpara «En quest edifizi na datti anc nagins
  puncts da mesiraziun». La tschertga ed ils auters filters valan entaifer las gruppas.
  Il filter **Edifizi** mussa ina singula gruppa.
- Vus pudais stizzar in edifizi mo sch'el è vid. Spustai u stizzai l'emprim ses puncts da
  mesiraziun. Alura cumpara il simbol dal chanaster da palpiri **Stizzar edifizi** en il chau.
  Las registraziuns dals proprietaris da terren restan mantegnidas senza indicaziun da l'edifizi.

> **Examinai ils edifizis d'ina cuminanza existenta.** Tar l'introducziun da questa funcziun ha
> openZEV creà automaticamain in u plirs edifizis per mintga cuminanza existenta. In ZEV ha survegnì in edifizi cun tut
> ils puncts da mesiraziun. In vZEV survegniva in edifizi per differenta adressa da participant, nua
> che mintga punct da mesiraziun sa tschentava en l'edifizi da ses participant attribuì; quintaders
> senza attribuziun clera vegnivan tar l'edifizi da l'emettent dal quint. Quai è ina **stimaziun** cun
> adressas da quints che na correspundan betg adina al lieu dal quintader (locaturs cun abitaziun
> vida, chasa da vacanzas). Controllai e curregi las gruppas: spustai puncts da mesiraziun e
> stizzai alura l'edifizi vid.

## Crear in punct da mesiraziun

**Administraturs dal ZEV** creeschan puncts da mesiraziun sut **Puncts da mesiraziun** per la
cuminanza tschernida. En ina cuminanza deactivada ha l'administraziun dal ZEV mo access da lectura.
Ils administraturs da la plattafurma mantegnan il dretg da scriver. Sche la glista da las cuminanzas
na sa lascha betg chargiar, utilisai l'emprim **Empruvar anc
ina giada**.

1. Cliccai sin **Nov punct da mesiraziun**, u sin **Crear in punct da mesiraziun**, sche la pagina
   n'ha anc naginas gruppas d'edifizis u puncts da mesiraziun.
2. Registrai las indicaziuns:
   - **ID dal punct da mesiraziun** — Champ obligatoric, identificaziun univoca per attribuir valurs
     mesiradas importadas. Duvrai l'identifitgader furnì da Vossa funtauna da datas.
   - **ID secundara dal punct da mesiraziun** — segunda ID dal medem quintader fisic, sche avant
     maun (SDAT-CH furnescha consum ed alimentaziun sut differentas IDs d'in quintader d'electricitad).
     Opziunal; laschar vid mo tar ina ID u per stizzar ina existenta. Omaduas IDs dastgan cumparair
     en datotecas d'import.
   - **Tip** **Consum**, **Producziun** u **Bidirecziunal**
   - **Activ** — stadi en l'inventari (activà sco standard)
   - **Edifizi** — il formular dumonda suenter l'[edifizi](#edifizis) mo sche la cuminanza ha
     plirs edifizis. Tar in sulet edifizi vegn il quintader attribuì automaticamain a quel.
   - **Unitad en l'edifizi** (opziunal, p.ex. «abitaziun 3», «electricitad generala», «implant PV tetg»)
   - **Producziun davos il quintader** — visibel mo tar **Bidirecziunal** u **Producziun**; vesair
     [Producziun davos il quintader](#producziun-davos-il-quintader) sutvart

3. Cliccai sin **Crear in punct da mesiraziun**

4. Per pudair facturar l'energia mesirada cun quest quintader, attribui il punct da mesiraziun ad
   in participant. Cliccai en la lingia sin **Attribuir in participant** e fixai la perioda da
   validitad da l'attribuziun (vesair sutvart).

Mintga ID da quintader sto esser unica en tut las cuminanzas da l'instanza. Quai vala er per
las IDs secundaras. openZEV refusa IDs dublas cura che Vus creais u modifitgais in quintader
u duvrais l'assistent da configuraziun. Sch'in import da SDAT annunzia ina ID ambigua en datas
pli veglias, supplitgai in admin da curreger las IDs avant d'importar las datas danovamain.

> **Cussegl:** per terminar la facturaziun d'in quintader,
> [terminai l'attribuziun](#prender-ord-funcziun-il-punct-da-mesiraziun). Deactivar il quintader
> na mida nagut vi da la facturaziun.

## Producziun davos il quintader

En in vZEV è l'indriz fotovoltaic d'in producent per il pli **davos** ses agen quintader da
colliaziun a la rait ch'è bidirecziunal. Quest quintader registrescha mo quai che traversa il punct
da colliaziun — il **Surpli** che vegn furnì suenter che il consum da la chasada è cuvert e
la **Retratga da la rait** restanta per temps senza surpli. Quai sa numna **Mesiraziun dal surpli** e
sa differenziescha da la **Mesiraziun brutta** (producziun) che dovra in agen quintader da
producziun separà e che mesira tut l'energia fotovoltaica producida.

Il quintader dal surpli na registrescha betg l'electricitad solara che la chasada consumescha
directamain. Perquai na cumpara quella en las statisticas dad openZEV ni sut **Producziun**
ni sut **Agen consum**. Quai n'ha nagina influenza sin la facturaziun, perquai ch'in vZEV po
repartir mo l'energia che traversa il punct da colliaziun. Il grad d'autonomia dal producent po
dentant parer memia bass. Il calcul resguarda mo l'energia retratga dal pool cuminaivel e lascha
davent l'electricitad solara consumada directamain.

Activai **Producziun davos il quintader (mesiraziun dal surpli)** tar in punct da mesiraziun dal tip
**Bidirecziunal** u **Producziun**, sche quai constat (tar **Consum** è il quadret da controlla
zuppà, perquai ch'in quintader da consum pur na po betg avair ina producziun davostiers). È el
activà:

- Il participant al qual il quintader è attribuì cun la repartiziun **Persunal** na vesa nagliur pli ina quota d'autonomia sin basa
  dal quintader. **Bilantscha energetica**, ses agen dashboard, il **Rapport annual** ed il
  PDF dal **quint annual** mussan enstagl **—** cun ina curta decleraziun, sch'el na collia
  betg ses agen sistem (vesair sutvart).
- Las summas da kWh e quotas dal ZEV vegnan **betg** midadas u exclusas — l'energia è reala e la
  facturaziun dependa da quai. Enstagl cumpara dapertut là, nua ch'in ZEV ha in quintader marcà, in
  avis explicativ sper las cifras en tut il ZEV.
- Glistas e tabellas dals puncts da mesiraziun mussan sper l'ID dal quintader in badge **Mesiraziun dal surpli**.

Sche Vus agiuntais pli tard in vair quintader da producziun (che mesira l'entira producziun da PV,
betg mo il surpli), laschai deactivada questa chaschetta da controlla tar quest quintader separà.

Per inditgar la vaira autonomia d'in tal participant po el colliar l'indriz davos il quintader
(Solar Manager u atgnas datas via push u datoteca). Las valurs servan mo a la statistica, mai a la
facturaziun e vegnan mussadas sco annunziadas da l'agen sistem. Vesair [Atgnas datas
d'energia](20-energy-data.md). Las colliaziuns sezzas n'èn betg en la glista dals puncts da
mesiraziun. En il tab **Datas d'energia** da las configuraziuns pudais Vus sco administraziun
vesair e deactivar ina colliaziun, stizzar sias datas u allontanar la colliaziun. Vus na vesais
mai la clav dal participant e na l'endatais mai.

## Periodas da validitad da las attribuziuns

Ils puncts da mesiraziun sezs n'han nagins champs `valid_from` / `valid_to`. La perioda da
validitad sa referescha a l'**attribuziun dal punct da mesiraziun** ad in participant.

- **Vala a partir da** — emprim di da l'attribuziun (p.ex. 2026-01-01)
- **Vala fin** — ultim di da l'attribuziun. Laschai vid il champ sche la data finala n'è anc betg fixada.

![Fanestra «Attribuir in participant»](../screenshots/04b-metering-points-assign.png)

La perioda da validitad determinescha

- a tge participant ch'il quintader è attribuì in tschert di
- sche las valurs mesiradas importadas pon vegnir attribuidas per la facturaziun
- tge valurs che vegnan messas a quint. Mo ils dis cun in'attribuziun valaivla entaifer la
  perioda da facturaziun vegnan resguardads.

Formulars da puncts da mesiraziun e d'attribuziun betg memorisads sa serran, sche Voss conto, la
cuminanza tschernida u Voss dretgs da scriver sa midan. In'actualisaziun malgartegiada da la medema
cuminanza tegna avert Voss sboz. Deactivar la cuminanza serra medemamain dialogs da
l'administraziun. Ina midada da cuminanza n'interrumpa betg in process da memorisar tramess;
controllai il resultat en la cuminanza oriunda.

### Exempels da periodas da validitad

**Scenari 1: Nov implant solar amez l'onn**
- Installaziun dal quintader: 2026-06-15
- Far l'attribuziun cun **Vala a partir da** = 2026-06-15
- Laschar vid **Vala fin** (senza data finala)
- Resultat: La facturaziun resguarda producziun solara a partir dal zercladur

**Scenari 2: Nov identificatur dal punct da mesiraziun communitgà da la funtauna**
- La funtauna annunzia l'identificatur vegl l'ultima giada ils 2026-12-31
- Creai in punct da mesiraziun per il nov identificatur annunzià l'emprima giada ils 2027-01-01
- Attribuziun veglia: **Vala fin** = 2026-12-31
- Nova attribuziun: **Vala a partir da** = 2027-01-01
- Resultat: naginas largias da facturaziun e naginas periodas da facturaziun che sa cruschan

Il sulet remplazzament d'in quintader fisic na pretenda betg in nov punct da mesiraziun e betg ina
nova attribuziun, uschè ditg che la funtauna da datas communitgescha vinavant la medema
identificaziun dals puncts.

## Puncts da mesiraziun cuminaivels (electricitad per diever cuminaivel)

In quintader general — illuminaziun da stgalas, ascensur, lavandaria, pumpa da chalur, colliaziun
cuminaivla — mesira energia che l'entira cuminanza dovra, betg ina singula chasada. Mintga
attribuziun posseda ina configuraziun **Repartiziun** che determinescha tgi che paja per quella:

| Repartiziun | Tgi paja |
| --- | --- |
| **Persunal** (standard) | Sulet il participant attribuì. Uschia sa cuntegneva mintga quintader avant l'introducziun da questa regulaziun. |
| **Cuminanza** | Tut ils participants dal ZEV. Ils custs vegnan repartids tenor lur [Pais da repartiziun](03-participant-management.md#pais-da-repartiziun). |

> **Il participant attribuì na sa mida betg.** Er per in quintader cuminaivel resta registrà
> in participant responsabel, per regla l'administraziun u il pedel. Quest participant resta
> responsabel en l'app, tar las controllas da la qualitad da las datas ed en il protocol d'audit.
> **Cuminanza** mida mo **a tgi che l'energia e las taxas vegnan messas a quint**. L'attribuziun
> dal quintader resta la medema. Il participant responsabel paja sia part tenor ses pais da
> repartiziun, sco tut ils auters.

En la glista dals puncts da mesiraziun èn las attribuziuns cun questa repartiziun marcadas cun
**Cuminanza**. Vesair il quintader cuminaivel sin il [maletg dal visur
sura](#tge-è-in-punct-da-mesiraziun).

### Midar l'attribuziun d'in quintader sin «Cuminanza»

1. Avri **Puncts da mesiraziun**
2. Tscherni tar il quintader **⋯ → Modifitgar attribuziun**
3. Mettai **Repartiziun** sin **Cuminanza**
4. Cliccai sin **Memorisar l'attribuziun**

Creai danovamain ils **Sbozs** pertutgads per surpigliar la midada. Quints gia tramess èn protegids
e na sa midan betg — vesair [Administrar ils quints](09-invoice-management.md).

### Midar amez la perioda è segir

openZEV determinescha la repartiziun **per mintga valur mesirada**. Sch'in quintader ha la
repartiziun **Persunal** il schaner e **Cuminanza** a partir dal favrer, vegnan las valurs dal
schaner messas a quint cumplettamain al participant al qual il quintader è attribuì. Las valurs mesiradas a partir dal favrer vegnan repartidas tranter ils participants da la cuminanza. Uschia na va
nagina valur a perder e nagina na vegn messa a quint duas giadas.

### Tge che vegn partì

Tar in quintader cuminaivel vegn repartì il suandant tenor il pais attribuì:

- Energia consumada (tant part locala/solara sco part da la rait), inclusiv tut las taxas e tariffas
  procentualas sin quellas
- Energia producida, sch'igl è in quintader da producziun u bidirecziunal — notas da credit suondan
  ils medems pais sco ils custs
- Taxas per ils puncts da mesiraziun (guardar [Configurar las tariffas](07-tariff-configuration.md))

Lingias da quint per ina part cuminaivla portan la designaziun **Part da la cuminanza**, uschia
ch'ellas èn da differenziar tgunschamain dal consum individual dal participant.

### Il dretg vegn determinà per mintga di

A mintga participant vegn messa a quint mo sia part da las valurs mesiradas ils dis ch'el era
commember. Tgi che entra amez la perioda na paja nagut per energia cuminaivla avant sia data
d'entrada. La part dals commembers che sortan finescha cun lur data da sortida.

Annunzias da qualitad da datas sco **Naginas valurs mesiradas** e **Largias en las datas** dovran in
triangul d'avertiment. Administraturs, admins e rollas d'invista pon cliccar sin in messadi
suttastritgà per avrir **Qualitad da las datas**. Participants vesan l'annunzia sco text normal.

> **Avis:** **Activ** inditgescha il stadi en l'inventari. Er sch'in punct da mesiraziun
> cuminaivel u persunal è deactivà, vegnan l'energia e las taxas per il punct vinavant messas a
> quint. Las datas da l'attribuziun determineschan la perioda da facturaziun. Las valurs
> mesiradas en il passà restan disponiblas.

## Tge mussa la lingia d'in punct da mesiraziun?

Mintga lingia mussa l'ID dal punct da mesiraziun, il tip, il lieu ed in'eventuala segunda ID. La
legenda sut la glista declera ils simbols da tip ed il triangul per **Basegn d'agir**. ID e nums da
participants sa laschan copiar or da la lingia.

**Ultima mesiraziun** e **Emprima mesiraziun** numnan data ed uras. In stritg munta ch'i na dat
nagina valur mesirada. **Qualitad da las datas** mussa il stadi dals ultims 30 dis cumplets (**En
urden**, **Largias en las datas**, **Datas periclitadas**, **Naginas valurs mesiradas** u **Betg disponibel**) e quantas valurs
mesiradas ch'il quintader ha en tut. Admins, administraturs e rollas d'invista pon tscherner il
stadi per controllar la qualitad da las datas dal quintader. **Diagram** mussa las valurs mesiradas
en il decurs dal temp.

**Attribuziun** e **Validitad** mussan a tgi ch'il quintader è attribuì oz ed a tgi ch'el
vegn attribuì la proxima giada. **Cuminanza** marchescha ina repartiziun cuminaivla.
Ils participants vesan lur valurs mesiradas senza las colonnas d'attribuziun.

Sch'i dat in'unica attribuziun anteriura, cumparan il participant e las datas directamain en
la lingia. Sch'i dat duas u dapli, tscherni **Cronologia** per vesair las attribuziuns
anteriuras, la pli nova l'emprim. Tschertgai tenor num u onn. `2024` chatta mintga attribuziun
ch'è stada valaivla durant almain ina part da l'onn 2024. Sin visurs stretgs remplazza la
cronologia la glista. Cun **Serrar** u cun turnar en il navigatur turnais Vus tar il quintader.

Administraturs ed admins agiunschan cun **⋯ → Attribuir in participant** in'attribuziun u midan cun
**⋯ → Modifitgar attribuziun** l'actuala. In'attribuziun anteriura en la lingia ha in agen menu
**⋯**. Las attribuziuns futuras e las endataziuns en **Cronologia** han buttuns cun in rispli ed in
chanaster da palpiri. **Allontanar l'attribuziun** As lascha confermar participants, quintaders e
datas avant che stizzar l'unitad da datas. Tar ina midada da locatari mettais Vus ina data finala,
per mantegnair la cronologia da l'attribuziun.

## Mantegniment dals quintaders

### Actualisar il punct da mesiraziun

1. Avri **Puncts da mesiraziun**
2. Avri **⋯ → Modifitgar**
3. Actualisai ID, ID secundara, tip, stadi activ, lieu u l'opziun [Producziun davos il
   quintader](#producziun-davos-il-quintader)
4. Cliccai sin **Memorisar las midadas**

Sche l'ID secundara correspunda a l'ID primara u secundara d'in auter quintader, cumpara sper
il champ in messadi da sbagl cun la valur respectiva. Nagut na vegn memorisà. Per allontanar
l'ID secundara, svidai il champ. L'ID secundara cumpara en la lingia dal punct da mesiraziun.
La tschertga chatta tant l'ID primara sco er l'ID secundara.

> **Avertiment:** sche Vus midais ina ID, sa mida er l'attribuziun da las valurs mesiradas
> importadas al punct da mesiraziun. Sche la funtauna furnescha da nov in auter identificatur,
> creai in punct da mesiraziun per quel ed adattai las periodas da validitad da las attribuziuns.
> Sche Vus remplazzais mo l'apparat e l'identificatur resta il medem, na duvrais Vus nagin
> nov punct da mesiraziun.

In punct cun valurs mesiradas facturablas u retegnidas na po betg vegnir stizzà, spustà en in'autra
cuminanza u midà sin in auter tip da quintader. Uschè ditg ch'el ha valurs mesiradas u ina funtauna
d'energia colliada, è l'acziun **Stizzar** en il menu **⋯** deactivada. Il menu inditgescha il motiv.
Quai protegia ils rendaquints anteriurs. Sche Vus vulais propi stizzar las datas, utilisai la
procedura protegida per stizzar imports u supplitgai in admin d'exequir l'emprim **Stizzar datas**.
Cun stizzar valurs mesiradas vegnan ils quints pertutgads marcads per l'examinaziun. Per prender
ord funcziun in quintader e mantegnair sia cronologia, terminai l'attribuziun e deactivai il
quintader sco descrit sutvart.

L'attribuziun passada d'in [participant
archivà](03-participant-management.md#allontanar-las-datas-da-contact-suenter-la-sortida) vegn mantegnida per
l'istorgia da facturaziun vi dal quintader. Vus na pudais ni elavurar ni allontanar questa
attribuziun e betg stizzar il quintader, er sch'el n'ha naginas valurs mesiradas.

### Prender ord funcziun il punct da mesiraziun

Uschia fermais Vus la facturaziun d'in quintader:

1. Tscherni tar il quintader **⋯ → Modifitgar attribuziun**
2. Mettai **Vala fin** sin l'ultim di per il qual il punct da mesiraziun duai vegnir resguardà en la facturaziun
3. Cliccai sin **Memorisar l'attribuziun**

Sch'il quintader è vegnì demontà, avri alura il menu **⋯**, cliccai sin **Modifitgar**,
deactivai **Activ** e cliccai sin **Memorisar las midadas**. Il quintader na cumpara alura
betg pli en la vista **Basegn d'agir** da questa pagina. Per terminar la facturaziun da
l'energia e da las taxas per il punct da mesiraziun stuais Vus terminar l'attribuziun per
la data giavischada. Las datas istoricas restan disponiblas en omadus cas.

## Punct da mesiraziun e facturaziun

Per far ils quints proceda openZEV sco suonda.

1. Per mintga participant eruescha openZEV ils puncts da mesiraziun attribuids tenor data.
2. Per mintga punct chargia openZEV las valurs mesiradas durant la perioda da facturaziun.
3. openZEV reparta l'energia en energia locala ed energia da la rait
   (vesair [Repartiziun da l'energia](08-billing-allocation-explained.md)).
4. openZEV creescha las posiziuns dal quint tenor tip da punct da mesiraziun.

Sche **valurs mesiradas** mancan durant ina perioda da facturaziun, na fa openZEV naginas
stimaziuns. Per ils intervals che mancan na metta openZEV nagin'energia a quint. Avant che Vus
generais ils quints, inditgescha la controlla sin la **Survista** sch'i dat largias en las
datas da la perioda. Uschia pudais Vus importar las datas che mancan. Vesair
[Qualitad da las datas](06-metering-analysis.md).

## Proxims pass

- **Importar valurs mesiradas:** [Importar datas da mesiraziun](05-metering-import.md)
- **Examinar la qualitad da las datas:** [Analisar datas da mesiraziun](06-metering-analysis.md)
- **Configurar las tariffas:** [Configurar las tariffas](07-tariff-configuration.md)
- **Chapir la facturaziun:** [Co funcziunan la repartiziun da l'energia e la
  facturaziun](08-billing-allocation-explained.md)
