# Atgnas datas d'energia

In [quintader cun producziun davostiers](04-metering-points.md#producziun-davos-il-quintader)
registrescha mo l'energia furnida en la rait e l'energia retratga da la rait. El na registrescha
betg l'electricitad solara che Vus duvrais directamain. Colliai Solar Manager u tramettai valurs
mesiradas da Voss agen sistem per vesair la producziun, il consum, l'agen consum e l'autonomia.

![Statistica da Voss agen sistem](../screenshots/24-energy-data-dashboard.png)

!!! note "Mo per la statistica"
    Per la facturaziun dovra openZEV las valurs mesiradas dal gestiunari da la rait. Valurs mancantas u
    faussas da Voss agen sistem na pon betg midar il quint.

La funcziun è activada, uschespert che l'administraziun da la plattafurma ha endrizzà la clav da criptaziun per
integraziuns (`INTEGRATION_ENCRYPTION_KEYS`). Sut **Plattafurma → Configuraziun → Funcziuns** sa
lascha ella puspè deactivar cun `supplementary_energy_data_enabled`. Uschè ditg ch'ella è
deactivada, n'è nagut dal suandant visibel.

## Tgi che po colliar tge

Tge che Vus pudais colliar dependa dal **gener da las datas** e da **l'attribuziun dal punct da mesiraziun**.

| Gener da las datas | Premissa tar il quintader | Tgi po colliar la funtauna? |
|---|---|---|
| **Cronologia** (valurs da 15 minutas per la producziun e l'autonomia) | Il quintader è attribuì a Vus persunalmain **e** marcà cun **Producziun davos il quintader** | Il participant attribuì |
| **Temp real** (valurs actualas) | Mintga quintader attribuì a Vus persunalmain, er in quintader da consum u ina staziun da chargiar | Il participant attribuì |
| **Prognosa** (producziun spetgada) | In quintader da producziun u bidirecziunal cun indicaziuns davart las surfatschas dal tetg ed il lieu da l'edifizi. Vesair [Prognosa da producziun](#prognosa-da-producziun) | Il participant attribuì |

Sch'il quintader è attribuì a Vus persunalmain, pudais Vus colliar ina funtauna persunala u
midar sia clav. L'administraziun da la plattafurma po far quai per Vus. L'administraziun da
la cuminanza n'ha betg quest dretg. Pajar ina part dal consum d'in quintader cuminaivel na
munta betg ch'il quintader saja attribuì a Vus. Per la cronologia supplitgai l'administraziun
d'activar **Producziun davos il quintader**.

L'administraziun dal ZEV collia las funtaunas gestiunadas da la cuminanza, per exempel quintaders
betg attribuids ed il punct da colliaziun a la rait, sut **Configuraziun → Datas d'energia**. Vesair
[Funtaunas da la cuminanza](#funtaunas-da-la-cuminanza-administraziun).

| | Participant attribuì (atgna funtauna) | Administraziun | Invista | Auters participants |
|---|---|---|---|---|
| Colliar, testar, sincronisar, remplazzar clavs, importar tar in quintader **persunal** | gea | na | na | na |
| Colliar, testar, remplazzar clavs tar in quintader **gestiunà da la cuminanza** u il punct da colliaziun a la rait | – | gea | na | na |
| Vesair stadi e valurs | gea | gea | gea (mo leger) | na |
| Activar u deactivar la funtauna d'in **participant**, stizzar las datas da la funtauna u allontanar la funtauna | gea | gea | na | na |
| Separar la funtauna d'in **participant** | gea | mo sur l'API | na | na |

Mintga punct da mesiraziun sin questa pagina ha duas parts. **Quintader dal gestiunari da la rait**
cuntegna il buttun **Consultar las datas dal quintader**; el avra il diagram da las valurs
mesiradas, sin las qualas sa basa la facturaziun. **Atgnas datas d'energia** cuntegna quai che Vus
colliais qua (cronologia, temp real, prognosa). Questas datas vegnan be mussadas e duvradas per la
statistica, mai per la facturaziun, il buttun na las mussa perquai betg.

Sche Vus administrais in ZEV ed in punct da mesiraziun è attribuì a Vus, colliai quel sco tut ils participants:
**Mes puncts da mesiraziun** cumpara en Voss menu. Sche persunas cun la rolla Administraziun collian la prognosa da lur
agen implant, vegnan ellas a savair nua ch'igl è da registrar las surfatschas dal tetg ed il lieu da
l'edifizi (in buttun maina als puncts da mesiraziun). Ils participants vegnan supplitgads da sa
drizzar a lur administraziun.

Cur che l'attribuziun dal punct da mesiraziun a Vus finescha, vegn la colliaziun separada
automaticamain e la clav stizzada. I na vegnan rimnadas naginas novas datas. Las datas gia rimnadas
restan fin che Vus u l'administraziun las stizzais.

## Colliar Solar Manager

![Mes puncts da mesiraziun](../screenshots/24-energy-data-metering-points.png)

1. Creai ina **clav API** en Voss conto da Solar Manager.
2. Avri en openZEV **Mes puncts da mesiraziun**. Tar ils puncts da mesiraziun attribuids a Vus
   chattais Vus las opziuns per endrizzar las datas d'energia. Per la **Cronologia** sto il quintader esser marcà
   supplementarmain cun *Producziun davos il quintader*, datas live e prognosa na dovran betg questa
   marcaziun.
3. Tscherni tar il punct da mesiraziun **Colliar**.
4. Tscherni **Solar Manager**, endatai Voss **Solar Manager ID** (3 fin 24 bustabs u cifras) e la
   **Clav API** e legiai per tge che Vus dais Voss consentiment.
5. Activai la chaschetta per il consentiment ed elegi **Colliar**.

openZEV examinescha la clav tar Solar Manager, **avant che** insatge vegn memorisà. Ina clav faussa
na lascha perquai mai enavos ina funtauna ch'è endrizzada a mesas. La clav vegn memorisada en furma
criptada, vegn duvrada mo per consultar Vossas datas e na vegn mai pli mussada. Las emprimas datas
arrivan entaifer paucas minutas. Suenter cloma openZEV giu mintg'ura novas datas e legia danovamain
ils ultims dus dis per surpigliar correcturas posteriuras.

Mintga giada che la clav vegn duvrada, la remplazza Solar Manager cun ina nova ed openZEV
memorisescha la nova clav. Sche la colliaziun mussa il status **Colliar danovamain**, na funcziuna
la clav betg pli (per exempel perquai che Vus avais revocà la clav). Tscherni **Colliar
danovamain** ed endatai ina nova clav.

### Datas live da Solar Manager

La medema colliaziun da Solar Manager po er furnir **Datas live**: tscherni tar la colliaziun *Temp
real* (sulet u ensemen cun la cronologia) u utilisai tar ina colliaziun existenta **Era trametter
datas live cun questa funtauna**. La clav memorisada vegn duvrada vinavant; Vus confermais mo il
consentiment per datas live. openZEV legia lura la **prestaziun actuala** or da Voss conto da Solar
Manager, ma **be uschè ditg ch'insatgi ha avert la pagina live dal ZEV** (circa mintga 30 secundas).
openZEV chala da consultar las datas curt suenter che la davosa persuna ha bandunà la pagina.
Sche nagin na guarda tiers, n'engrevgescha quai Voss conto cun nagina dumonda. Las datas live
vegnan mussadas, ma mai memorisadas en la cronologia. Sche Solar Manager limitescha las dumondas,
spetga openZEV ed emprova sez danovamain. Las datas live d'in quintader gestiunà dal ZEV u dal
punct da colliaziun a la rait derivan vinavant d'ina funtauna da push. Ina clav da Solar Manager
tutga tar Vossas datas d'access persunalas. Perquai na po l'administraziun dal ZEV betg colliar
ina tala clav per Vus.

### Datas live da Voss agen sistem

In quintader che annunzia mo sia prestaziun actuala na dovra nagina cronologia: sut **Mes puncts da
mesiraziun** stat en sia lingia *Temp real (ussa)* e *Betg collià*, cun in agen buttun **Colliar**.
Tscherni **Agen sistem / datoteca**; Voss sistem (Home Assistant, Shelly, in script) trametta lura
la prestaziun actuala cun in token da push, sco descrit sut [Trametter prestaziun
live](#trametter-prestaziun-live-push). Sch'in punct da mesiraziun po furnir datas per la cronologia
e datas live e nagina da las duas funcziuns n'è anc colliada, pudais Vus endrizzar omaduas cun
**Colliar datas d'energia** giudim la charta. Sche mo ina manca, cumpara **Colliar** mo en sia
lingia. Per ils quintaders senza attribuziun persunala e per il punct da colliaziun a la rait
endrizza l'administraziun dal ZEV la colliaziun per las datas en temp real sut **Datas d'energia**
en la configuraziun (vesair sutvart).

### Tge vegn memorisà

Quatter valurs per quart d'ura en kWh: **Consum**, **Producziun**, **Retratga da la rait** ed
**Alimentaziun en la rait**. openZEV na legia nagut auter da Voss conto da Solar Manager e
memorisescha mo valurs da la perioda durant la quala il punct da mesiraziun era attribuì a Vus.

## Trametter sez datas (push u datoteca)

Sche Vus na duvrais betg Solar Manager, mabain per exempel Home Assistant, n8n u in script, tscherni **Agen
sistem / datoteca** cun colliar. Vus survegnis in **token da push** che vegn mussà **ina giada**.
Copiai il token avant che Vus cliccais sin **Finì**. Tramettai las datas a las adressas inditgadas qua
sutvart. **Finì** serra la fanestra ed avra la nova funtauna. openZEV memorisescha mo in hash.
Perdais Vus il token, emettai in nov (**Nov token da push**); il vegl na funcziuna lura
immediatamain betg pli. Il token cumpara er sut **Conto → Tokens e clavs** cun la data d'emissiun e
l'ultim diever, là pudais Vus emetter in nov u revocar el. Ina revocaziun allontanescha mo il token:
la funtauna e las valurs mesiradas restan, e l'apparat vegn refusà fin che Vus emettais in nov
token.

Tramettai valurs mesiradas cun in `POST` HTTP:

```bash
curl -X POST "https://your-openzev.example.com/api/v1/metering/supplementary/ingest/" \
  -H "Authorization: Bearer ozs_abcd1234_yourtoken" \
  -H "Content-Type: application/json" \
  -d '{"readings": [
        {"timestamp": "2026-07-01T10:00:00+02:00",
         "consumption_kwh": 0.42, "production_kwh": 1.31,
         "import_kwh": 0.05, "export_kwh": 0.94}
      ]}'
```

Resguardai questas reglas per evitar che sbagls restian nunobservads.

- **Ina valur mesirada per quart d'ura**, cun la marca da temp da l'**entschatta** da l'interval
  (`10:00` signifitga 10:00 fin 10:15) sin in cunfin d'in quart d'ura (`:00`, `:15`, `:30`, `:45`) e
  cun offset UTC.
- **kWh durant quest quart d'ura**, betg il stan cumulativ dal quintader u la prestaziun en watts.
  Sche Voss sistem annunzia in stan dal quintader che crescha cuntinuadamain, tramettai la differenza.
- Naginas valurs negativas, naginas marcas da temp en il futur, maximalmain 2000 valurs mesiradas per
  dumonda e radund 120 dumondas per ura.
- Tramettais Vus danovamain la medema marca da temp, remplazza la nova valur l'anteriura. Ina
  repetiziun na fa pia betg donn.
- Mintga valur mesirada nunvalaivla vegn refusada separadamain. Il server inditgescha sia posiziun
  ed il motiv. Las valurs valaivlas da la medema dumonda vegnan tuttina memorisadas.

### Exempel per Home Assistant

Cun in `utility_meter` per valur (ciclus `quarter-hourly`) po in'automatisaziun trametter las valurs dal
quart d'ura precedent curt suenter la fin da mintga interval. Ils nums d'entitads sutvart èn tegnaplazzas per Voss
agens sensurs:

```yaml
rest_command:
  openzev_push:
    url: "https://your-openzev.example.com/api/v1/metering/supplementary/ingest/"
    method: POST
    headers:
      Authorization: "Bearer ozs_abcd1234_yourtoken"
      Content-Type: "application/json"
    payload: >
      {"readings": [{
        "timestamp": "{{ timestamp }}",
        "consumption_kwh": {{ consumption }}, "production_kwh": {{ production }},
        "import_kwh": {{ import_kwh }}, "export_kwh": {{ export }}
      }]}

automation:
  - alias: Send energy data to openZEV
    trigger:
      - platform: time_pattern
        minutes: "/15"
        seconds: 30
    action:
      - service: rest_command.openzev_push
        data:
          timestamp: >
            {{ (now().replace(second=0, microsecond=0, minute=(now().minute // 15) * 15) - timedelta(minutes=15)).isoformat() }}
          consumption: "{{ state_attr('sensor.house_consumption_quarter_hour', 'last_period') | float(0) }}"
          production: "{{ state_attr('sensor.pv_production_quarter_hour', 'last_period') | float(0) }}"
          import_kwh: "{{ state_attr('sensor.grid_import_quarter_hour', 'last_period') | float(0) }}"
          export: "{{ state_attr('sensor.grid_export_quarter_hour', 'last_period') | float(0) }}"
```

### Chargiar si ina datoteca CSV

Per in import unic u per emplenir ina largia tscherni tar la funtauna **Importar CSV**. Las colonnas sa cloman:

```text
timestamp,consumption_kwh,production_kwh,import_kwh,export_kwh
2026-07-01T10:00:00+02:00,0.42,1.31,0.05,0.94
```

Puncts e commas e commas decimalas (sco en in export d'Excel svizzer) vegnan acceptads. Tscherni l'emprim
**Examinar la datoteca**: cun quai vesais Vus ils problems lingia per lingia ed i na vegn importà
nagut. Cun **Importar** vegn la datoteca memorisada mo sche **tut las lingias** èn valaivlas.

## Trametter prestaziun live (push)

Ina funtauna live annunzia la **prestaziun actuala** enstagl da kWh per quart d'ura. Cura che Vus
colliais la funtauna, tscherni *Temp real* ed **Agen sistem / datoteca**. Il token da push vegn mussà
ina giada, gist sco tar la cronologia. Tramettai mintga 10 secundas ina valur (il server accepta mintga 5 secundas
ina e respunda cun `429` ed in header `Retry-After`, sche Vus essas pli spert):

```bash
curl -X POST "https://your-openzev.example.com/api/v1/metering/live/ingest/" \
  -H "Authorization: Bearer ozs_abcd1234_yourtoken" \
  -H "Content-Type: application/json" \
  -d '{"meter_power_w": -3120.5}'
```

- **`meter_power_w`** (obligatori) è la **prestaziun a Voss quintader en watts**. Il segn
  correspunda a quel dal quintader. La valur è **positiva cura che Vus retirais electricitad**
  da la rait u dal ZEV e **negativa cura che Vus alimentais electricitad en la rait u en il ZEV**.
  In implant da producziun trametta pia ina valur negativa, in'abitaziun ina valur positiva ed ina
  chasada cun PV davos il quintader la differenza tranter il consum e la producziun. Al **punct da colliaziun a la rait**
  tramettais Vus la prestaziun netta. Ella è positiva sch'il ZEV retira en total dapli che quai
  ch'el furnescha.
- `timestamp` (opziunal, cun UTC-offset) è il mument da la mesiraziun; senza indicaziun vala il temp
  da recepziun dal server. Ina valur ch'è pli veglia che 60 secundas vegn refusada. Sch'ina valur na
  vegn betg renovada entaifer 60 secundas, vala ella sin la pagina sco mancanta.
- `production_w` e `consumption_w` (opziunal, betg negativ) èn las valurs bruttas da Voss agen
  sistem per la vista *Voss agen sistem*; las valurs dal ZEV sa basan mo sin `meter_power_w`.
- Las valurs vegnan tegnidas be curt per la curva dal di dad oz ed **betg memorisadas sco cronologia**.
  Ellas na servan mai a far giu quint.

### Home Assistant: Trametter prestaziun

Duvrai il sensur che mussa la prestaziun vi da Voss quintader en watts, cun ina valur positiva per
la retratga e negativa per l'alimentaziun (il num sutvart è in tegnaplazza). La cundiziun sursiglia in tact uschè
ditg ch'il sensur n'è betg disponibel, ina largia cumpara uschia sco largia enstagl da nulla:

```yaml
rest_command:
  openzev_live:
    url: "https://your-openzev.example.com/api/v1/metering/live/ingest/"
    method: POST
    headers:
      Authorization: "Bearer ozs_abcd1234_yourtoken"
      Content-Type: "application/json"
    payload: '{"meter_power_w": {{ power }}}'

automation:
  - alias: Send live power to openZEV
    trigger:
      - platform: time_pattern
        seconds: "/10"
    condition:
      - condition: template
        value_template: "{{ states('sensor.grid_power') | is_number }}"
    action:
      - service: rest_command.openzev_live
        data:
          power: "{{ states('sensor.grid_power') | float }}"
```

### Shelly (Gen2 e pli novs): trametter prestaziun per script

Avri **Scripts** sin in Shelly Pro 3EM, creai in script, inseri il suandant code ed activai *Run on
startup*. Il script legia mintga 10 secundas la prestaziun activa totala dal quintader (positiva
per la retratga e negativa per l'alimentaziun):

```javascript
let URL = "https://your-openzev.example.com/api/v1/metering/live/ingest/";
let TOKEN = "ozs_abcd1234_yourtoken";

Timer.set(10000, true, function () {
  let em = Shelly.getComponentStatus("em:0");
  if (!em || typeof em.total_act_power !== "number") {
    return; // nothing to report: send nothing rather than a zero
  }
  Shelly.call("HTTP.Request", {
    method: "POST",
    url: URL,
    headers: { "Authorization": "Bearer " + TOKEN, "Content-Type": "application/json" },
    body: JSON.stringify({ meter_power_w: em.total_act_power }),
    timeout: 5,
  });
});
```

Auters apparats annunzian la medema valur sut in auter num: tar in Shelly EM Gen3 u Pro EM èsi
`em1:0` cun `act_power`, tar in Plug u Pro 1PM `switch:0` cun `apower` (in consument, mai negativ).
Controllai il segn. Sche mo l'implant fotovoltaic producescha electricitad e tut ils consuments èn deactivads, sto la valur esser negativa.
Èsi il cuntrari, emettai `-em.total_act_power`. Il Shelly dovra `https` cun in certificat public,
sco openZEV furnescha el.

## Leger or datas: automatisaziuns

Per metter en funcziun in apparat en cas da prestaziun danvanz, legiai l'atgna vista live cun ina [clav API
persunala](16-api-keys.md) (ina **Clav cun access mo per leger** basta):

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
     https://your-openzev.example.com/api/v1/metering/live/me/
```

```json
{"zevs": [{
  "zev_id": "…", "zev_name": "ZEV Sonnenhof", "tier": "exact", "as_of": "2026-11-03T11:02:10Z",
  "production_w": 8000.0, "surplus_w": 3000.0, "local_share_pct": 100.0,
  "own_consumption_w": 1200.0, "own_local_w": 1200.0,
  "forecast_next_peak": {"from": "2026-11-03T10:00:00Z", "to": "2026-11-03T14:00:00Z", "peak_w": 7900.0}
}]}
```

Vus survegnis ina inscripziun per mintga ZEV al qual Vus As participais. `surplus_w`,
`local_share_pct` e `own_local_w` èn `null`, nun che `tier` saja `exact`; `production_w` è tar `tier`
`none` medemamain `null`. Na tractai betg ina valur che manca sco 0 W: **Controllai `tier`**.
`forecast_next_peak` è la proxima fanestra cun la pli auta producziun spetgada, senza prognosa
`null`. Ina clav dastga far 720 dumondas per ura; mintga 30 secundas tanscha cumplainamain.

### Home Assistant: leger surpli

```yaml
rest:
  - resource: https://your-openzev.example.com/api/v1/metering/live/me/
    scan_interval: 30
    headers:
      Authorization: "Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..."
    sensor:
      - name: openZEV surplus
        unique_id: openzev_surplus
        value_template: "{{ value_json.zevs[0].surplus_w }}"
        unit_of_measurement: W
        device_class: power
        json_attributes_path: "$.zevs[0]"
        json_attributes: [tier, local_share_pct, production_w, own_local_w, forecast_next_peak, as_of]
```

Il sensur è `unknown`, uschè ditg ch'il surpli n'è betg exact enconuschent. In'automatisaziun che
metta en funcziun la maschina da lavar u che chargia l'auto duai perquai duvrar in
`numeric_state`-trigger sin il sensur, per exempel sur 2000 W durant duas minutas, e controllar
`state_attr('sensor.openzev_surplus', 'tier') == 'exact'`. En n8n duvrais Vus in node **HTTP Request**
cun il medem champ da chau HTTP. Persunas cun la rolla Administraziun u Invista pon far la medema dumonda
ad in [assistent d'IA](19-ai-assistants.md) (utensil `live_energy`).

## Tge che Vus vesais

### Mes sistem d'energia

Tut quai che Voss agens apparats annunzian chattais Vus sin la pagina **Mes sistem d'energia** en la
trav laterala. Per persunas cun la rolla Administraziun u Invista ha la medema pagina num
**Energia en temp real**. Vus vesais là l'entira cuminanza e pudais tscherner ina persuna per las
vistas da l'agen sistem. Voss dashboard (**Bilantscha energetica** per l'administraziun dal ZEV)
mussa vinavant las valurs uffizialas
dal gestiunari da la rait e renviescha mo a questa pagina, cun in link sin la medema perioda.

Sisum stat **Ussa**: quai che Vossa cuminanza producescha e dovra en quest mument, mesirà live da
Voss apparats e mai duvrà per la facturaziun. Avais Vus ina funtauna live, cumparan Voss consum individual e
Vossa producziun l'emprim, cun l'indicaziun quant da quai ch'è stà local e quant ch'è vegnì or da la
rait u ì en la rait. I suondan **Producziun dal ZEV**, **Consum dal ZEV**, **Uss vanza** e **Part
locala** dal ZEV, tuts sco quadrels en ina retscha (repartids sin pliras lingias sin visurs stretgs). Sch'il consum
dal ZEV n'è betg enconuschent, di il quadrel en in avis davos il simbol d'info ch'il consum dals
ulteriurs participants è nunenconuschent. Nagut vegn stimà. In quintader che n'annunzia nagut manca
simplamain. Sche Vossa atgna funtauna n'annunzia nagut pli, renda attent sut **Ussa** in avertiment
cun in link tar **Mes puncts da mesiraziun**, nua che Vus pudais controllar la colliaziun. Sch'i na
dat nagina funtauna live, di la pagina quai: las persunas cun la rolla Administraziun ed ils participants survegnan in buttun per
sa colliar, rollas d'invista l'avis che l'administraziun da la cuminanza po far quai.

Las persunas cun la rolla Administraziun u Invista survegnan supplementarmain **Valurs live per punct da
mesiraziun**: ina tabella (sin il telefonin ina pitschna charta per punct da mesiraziun) cun
prestaziun, vegliadetgna da la valur e stadi. La prestaziun stat qua en pleds (*Producziun: 6.2 kW*,
*2.0 kW en la rait*), betg cun il minus dal quintader. La tabella è adina averta. Tar in punct da
mesiraziun da la cuminanza senza funtauna porscha ella **Colliar**, tar in punct da mesiraziun d'in
participant statti che quel collia el.

Sutvart tscherni la vista cun ils tabs **Oz**, **Damaun** (sch'i dat ina prognosa per quai), **7
dis** e **Perioda** (la perioda da facturaziun, cun la tscherna da perioda usitada). Participants
che na pon betg avair ina cronologia (nagin implant davos il quintader) vesan be **Oz**. Las persunas
cun la rolla Administraziun u Invista tschernan sur ils tabs la persuna da la quala ellas vulan
vesair il sistem. Las persunas cun la rolla Administraziun che sa participeschan sezzas cun ina
funtauna colliada u cun in quintader live vesan l'emprim lur agen sistem. Sch'i n'è tschernì nagin
tar **7 dis** e **Perioda**, vegnan ellas supplitgadas da tscherner ina persuna. Sche la cuminanza
n'ha nagina funtauna che pudess furnir datas per la cronologia, datas live u ina prognosa, na datti
ni tabs ni selecziun, mabain be l'avis co colliar ina funtauna. Sche l'administraziun dal ZEV
contempla il sistem d'in'autra persuna, sa refereschan il diagram ed ils avis a quella persuna
enstagl da «Vus».

**Oz** mussa Voss consum individual (e tar in implant fotovoltaic la producziun) en ina lingia: fin a
l'ultima sincronisaziun or da la **Cronologia** da Vossa funtauna (lingia cuntinuanta), alura or da
valurs **Temp real** (lingia stritgada). Ina marcaziun mussa il passadi. Nua che omadus n'han nagina
valur, ha la lingia ina largia; nagut na vegn stimà. Las summas dal ZEV en il medem diagram èn mo
live. Sch'i dat ina prognosa da producziun, cumpara la producziun spetgada sco ina trav per ura (sco
tar **Damaun**) e la pli auta valur spetgada dal di stat sur il diagram. È Vossa atgna lingia bler
pli pitschna che quella dal ZEV, survegn ella a dretga in'atgna axa che vegn numnada en la legenda.
**7 dis** e **Perioda** mussan la charta descritta qua sutvart. Sin visurs stretgs lascha il diagram
da 7 dis davent intginas indicaziuns da datas per ch'el restia legibel.

Cun ina funtauna colliada mussa la charta **Voss agen sistem** producziun, consum, agen consum,
retratga da la rait ed alimentaziun en la rait, Vossas quotas **Autonomia** e **Agen consum** sco er in diagram.
Ella inditgescha adina la perioda cuverta e fa attent che las valurs èn **annunziadas da Voss agen sistem** e betg
legidas giu dal quintader.

- **Autonomia** è la part da Voss consum che na deriva betg da la rait. La formula è
  1 − (retratga da la rait ÷ consum).
- **Agen consum** è la part da Vossa producziun che Vus avais utilisà directamain.

Omaduas quotas vegnan calculadas mo cun las cifras da Voss agen sistem. Uschia vegnan tuttas duas
valurs da mintga fracziun mesiradas a moda identica. Il quintader serva mo per la *Controlla*.

Il **Profil mesaun dal consum per di (24 h)** sut las chartas survegn ina lingia **Consum (agen sistem)**
stritgada cun il consum en media da Voss agen sistem per ura dal di, sper las travs mesiradas
vi dal quintader. In avis sut il diagram declera che Voss agen sistem annunzia la lingia. Sco las
quotas cumpara ella mo cun avunda datas en il spazi da temp.

Il badge **Mesiraziun dal surpli** declera danunder che las valurs derivan: senza funtauna colliada
stat là ch'i na sa lascha betg mussar ina quota; cun ina funtauna ch'il quintader mesira be surpli e
retratga da la rait e ch'il consum, la producziun e la quota derivan da Voss agen sistem.

### Largias cumparan sco stritgs, betg sco quotas bassas

Sco standard mussa openZEV quotas mo, sche almain **95 %** da las valurs da quart d'ura spetgadas èn
avant maun. I quintan mo ils intervals cuvrids da la funtauna durant ils quals il quintader
era attribuì a Vus persunalmain. Sut questa sava vesais Vus **—** cun ina decleraziun. Las
summas d'energia restan visiblas.

### Rapports e rendaquints da la cuminanza

- La **Bilantscha energetica** da l'administraziun mussa la medema quota en la tabella dals
  participants, marcada cun in simbol d'info. Las colonnas **Consum** e **Producziun/export** mantegnan
  la valur dal quintader e mussan sutvart la valur da l'agen sistem (**Agen sistem: x kWh**, medemamain cun simbol d'info e
  mo sche avunda datas). La trav mussa la repartiziun dal consum mesirà. La procentuala deriva da
  l'agen sistem da la persuna e po perquai divergiar da la cumpart da la trav ZEV. Cura che Vus selecziunais ina
  persuna, cumpara la lingia da ses agen sistem en il profil da 24 uras. La charta cumpletta
  chattais Vus sut **Energia en temp real** (per participants **Mes sistem d'energia**); il
  dashboard collia cun quella. Tar persunas cun la rolla Administraziun che sa participeschan sezzas è l'atgna lingia
  marcada cun **Vus**. In nov clic sin ina lingia annullescha la selecziun.
- Il **Rapport annual** mussa la quota per persuna.
- Il PDF da **Quint annual** mussa Vossa autonomia per mintga mais cun avunda datas, per ils
  ulteriurs **—**, e l'indicaziun che las valurs derivan da Voss agen sistem.
- Ils [Utensils per assistents d'IA](19-ai-assistants.md) furneschan las quotas sco
  `gross_self_sufficiency_pct` e `gross_self_consumption_pct`.

## Prognosa da producziun

openZEV stima cura che la producziun è la pli auta oz e damaun tenor l'ura locala svizra. In'auta producziun na
munta betg exnum in surpli. Prognosas n'han nagina influenza sin la facturaziun.

Configurai las suandantas trais chaussas.

1. **Surfatschas da tetg** da l'implant: prestaziun (kWp), pendenza ed orientaziun. Avri en la
   glista dals puncts da mesiraziun il menu dal punct da mesiraziun che producescha e tscherni
   **Surfatschas da tetg**. In implant orientà vers ost e vest ha duas surfatschas. L'orientaziun è 0 per sid,
   90 per vest, -90 per ost e 180 per nord. Mintga surfatscha ha in buttun per modifitgar (rispli)
   ed in per stizzar (chanaster da palpiri), avant che stizzar vegnis Vus dumandads per conferma.
2. **Il lieu da l'edifizi.** Endatai il grad da latituda ed il grad da longhituda en las configuraziuns da
   l'edifizi u tscherni **Localisar tenor l'adressa** per ina [consultaziun
   externa](14-admin-console.md#protecziun-da-datas). Sch'il lieu manca, collia il dialog da las surfatschas
   dal tetg cun l'edifizi.
3. **Ina funtauna da prognosa** al punct da mesiraziun che producescha. **Colliar la prognosa** fa
   diever dal servetsch public gratuit forecast.solar, senza annunzia. Emess vegnan mo il lieu
   arrundà sin circa in kilometer sco er la prestaziun, la pendenza e l'orientaziun da las
   surfatschas dals tetgs. Sche l'implant ha gia ina colliaziun cun Solar Manager, pudais Vus
   enstagl activar la prognosa da quel (**Era nizzegiar la prognosa da Solar Manager**).

Per implants gestiunads dal ZEV collia l'administraziun la prognosa. Las participantas ed ils
participants la collian per in quintader attribuì ad els. L'administraziun registrescha las
surfatschas dal tetg ed il lieu. Suenter la colliaziun vegn la prognosa clamada giu mintg'ura.
**Damaun** cumpara
sin la pagina cura ch'i dat ina prognosa persuenter.

## Van las valurs a prà cun quellas dal quintader?

![Stadi da la funtauna cun cumparegliaziun dal quintader](../screenshots/24-energy-data-status.png)

Suenter mintga sincronisaziun cumpareglia openZEV l'energia furnida en la rait e retratga da la rait
tenor Vossa funtauna cun las valurs dal quintader dal gestiunari da la rait. La cumparegliaziun
resguarda ils ultims dis cun datas da tuttas duas funtaunas. Ella serva mo a la controlla.
Las valurs dal quintader dal gestiunari da la rait restan decisivas ed openZEV na curregia naginas
datas. Il resultat cumpara sper la funtauna.

- **Correspunda a las valurs dal quintader** — la divergenza è sut 10 %.
- **Divergescha da las valurs dal quintader** — la divergenza è pli gronda. Ina raschun tipica è ina faussa unitad
  tar in client da push (Wh enstagl da kWh).
- **Las marcas da temp paran spustadas** — Vossas valurs van in u dus quarts d'ura pli baud u pli
  tard meglier a prà cun il quintader. Per il pli vegnan scumbigliadas l'entschatta e la fin da
  l'interval.
- **Memia paucas datas per cumparegliar** — main che dus dis èn avant maun en omaduas funtaunas, per exempel perquai
  che las datas dals quintaders n'èn anc betg vegnidas importadas.

## Avrir ina funtauna

Sche Vus tschernis sut **Mes puncts da mesiraziun** ina funtauna sin la charta d'in quintader u
**Avrir** sut **Mias colliaziuns** (a partir da duas colliaziuns), s'avran ses detagls **sper las
chartas**. Sin visurs stretgs remplazzan ils detagls las chartas, fin che Vus als serrais cun il X u cun
il buttun enavos dal navigatur. La charta da la funtauna averta è circumdada. L'adressa tegna
endament la selecziun, in nov chargiament u in link partì avra la medema funtauna. Ils detagls
mussan in bloc per mintga tip da datas da la funtauna (cronologia, temp real, prognosa), il buttun
principal (**Sincronisar ussa** u **Colliar danovamain** sche la clav na funcziuna betg pli) ed il
menu **⋯** cun las ulteriuras acziuns. Vus pudais testar la colliaziun, remplazzar la clav, emetter
in nov token da push, activar u deactivar in tip da datas, interrumper la colliaziun, stizzar las datas
u allontanar la funtauna. Solar-Manager-ID, tokens ed adressas per trametter stattan sut
**Indicaziuns tecnicas**. Uschè ditg ch'ina funtauna funcziuna, n'è nagut colurà, be in problem, per
exempel ina funtauna senza novas datas, vegn mussà en colur. Sche Vus avais endatà ina nova clav da
Solar Manager, dumonda openZEV ina conferma avant che serrar la fanestra senza memorisar la clav.
Suenter la colliaziun s'avran ils detagls da la nova funtauna automaticamain.

## Funtaunas da la cuminanza (administraziun)

La glista da puncts da mesiraziun na mussa nagut davart datas d'energia. Quai che l'administraziun
tgira stat en **Configuraziun** sin il tab **Datas d'energia**: tut las funtaunas da la cuminanza en
ina glista, il punct da colliaziun cun la rait l'emprim, cun il participant attribuì e las datas furnidas. Uschè ditg
ch'ina funtauna funcziuna, n'è nagut colurà, tar ina funtauna senza novas datas u cun in sbagl stat il problem
en scrittira cotschna. Tscherni ina funtauna per avrir ses detagls sper la glista. Fin ch'i dat
in'emprima funtauna mussa il tab mo ina decleraziun cun il buttun **Colliar funtauna**; introducziun
e buttun en la trav d'utensils vegnan vitiers cun l'emprima funtauna. Omadus din nua che
participants collian lur atgnas funtaunas: cun in link tar **Mes puncts da mesiraziun**, sche Vus
avais sez in quintader ed avais questa pagina, uschiglio cun il num da la pagina.

Il tab cumpara mo uschè ditg che la funcziun per las datas d'energia è activada. Sch'ella è
deactivada, cumparan sis tabs sut **Configuraziun**. In tab vid cun instrucziuns na gidass betg,
perquai che mo l'administraziun da la plattafurma po activar la funcziun
(**Plattafurma → Configuraziun → Funcziuns**).

- **Atgnas funtaunas da Vossa cuminanza.** **Colliar funtauna** dumonda *Tge datas vulais Vus
  mussar?* ed offrescha il punct da colliaziun a la rait e mintga punct da mesiraziun che n'è
  attribuì a nagin (electricitad per diever cuminaivel, in quintader da reserva). Suenter vesais Vus tge che
  sa lascha anc colliar persuenter: datas live u la prognosa da producziun d'in tal implant. Là
  avais Vus las medemas pussaivladads sco ils participants per lur atgna funtauna.
- **Funtauna d'in participant.** Vus vesais il stadi e pudais deactivar u reactivar la funtauna,
  **Stizzar datas** u **Allontanar funtauna**. Vus na pudais betg testar la colliaziun,
  remplazzar la clav u emetter in nov token da push. Sur l'API po l'administraziun dal ZEV era separar
  la funtauna. Quai stizza la clav u il token memorisà e mantegna las valurs mesiradas.
  Sch'il quintader è attribuì a Vus sezs, renvieschan ils detagls a **Mes puncts da mesiraziun**.
- **Rollas d'invista** vesan glista e stadi, senza acziuns.

## Separar, stizzar, allontanar

| Acziun | Impedescha la recepziun da novas datas | Stizza datas | Mantegn la colliaziun |
|---|---|---|---|
| **Separar** | gea | na (ellas quintan vinavant per la statistica) | na (clavs e tokens vegnan stizzads) |
| **Stizzar datas** | na | gea, tut las valurs mesiradas | gea |
| **Allontanar funtauna** | gea | gea, tut las valurs mesiradas | na |

Mintga acziun pretenda ina conferma. Sche pliras acziuns èn disponiblas, stattan quellas en ils
detagls da la funtauna en l'ultima secziun da **⋯**. È **Allontanar funtauna** la suletta acziun, ha
ella in agen buttun.

Ina funtauna colliada impedescha da stizzar participants. [Sche las datas da contact vegnan
allontanadas suenter la sortida](03-participant-management.md#allontanar-las-datas-da-contact-suenter-la-sortida),
vegnan las funtaunas da la persuna separadas. Las valurs mesiradas restan. Questas funtaunas na pon
betg pli vegnir colliadas e per ellas na pon ins betg pli emetter in token da push. L'administraziun
dal ZEV po vinavant stizzar las datas u allontanar ina funtauna separadamain. Il quintader e sia
attribuziun anteriura restan registrads.

## Schliar problems

**Tar mes punct da mesiraziun manca il buttun «Colliar».** La funcziun è deactivada u il punct da
mesiraziun n'è betg attribuì a Vus persunalmain (ina cumpart d'in quintader communabel na quinta
betg). Per las datas en **Temp real** basti che la funcziun saja activada ed il punct da mesiraziun
attribuì a Vus persunalmain. Per la **Cronologia** (producziun ed autonomia) sto il quintader esser
marcà supplementarmain cun *Producziun davos il quintader*. Dumandai l'administraziun dal ZEV da far
questa marcaziun (**Mes puncts da mesiraziun** renda medemamain attent a quai sut ils quintaders).
In quintader senza attribuziun persunala collia l'administraziun dal ZEV sut **Configuraziun** sin
il tab **Datas d'energia**.

**La clav na vegn betg acceptada cun colliar.** La clav u l'ID da Solar Manager è faussa. Manegià
è l'ID da Vossa installaziun, betg Voss num d'annunzia.

**Las datas en temp real da Solar Manager mussan «Naginas datas».** Las valurs vegnan be clamadas giu uschè ditg ch'insatgi
ha avert la pagina live. Avri la pagina live e spetgai ina mesa minuta. Sche la colliaziun mussa il status
**Colliar danovamain**, na funcziuna la clav ni per la cronologia ni per datas live: tscherni **Colliar
danovamain** ed endatai ina nova clav. **Testar la colliaziun** legia ina valur da prestaziun
actuala per examinar la colliaziun.

**In push al punct final live dat `429`.** Vus tramettais datas pli savens che mintga 5 secundas
u cun plirs scripts che dovran il medem token. Tramettai las datas mintga 10 secundas davent
d'in sulet lieu. `403` signifitga che
la funtauna è tschentada giu u ch'il quintader n'è betg pli attribuì a Vus. `400` cun l'indicaziun
che la valur saja pli veglia che 60 secundas, munta che l'ura da l'apparat va fallà.

**Il server annunzia che la clav na po betg vegnir memorisada.** L'administraziun da la plattafurma
n'ha betg endrizzà la clav da criptaziun per integraziuns (`INTEGRATION_ENCRYPTION_KEYS`). Push ed import da
datotecas funcziunan tuttina.

**La quota resta in stritg.** Controllai *Datas da–fin* tar la funtauna. Sche valurs mesiradas
mancan, empleni las largias cun **Sincronisar ussa** u cun **Importar CSV**.

**«Sincronisar ussa» pretenda da spetgar.** Lubida è ina sincronisaziun manuala mintga tschintg
minutas. La sincronisaziun automatica cuntinuescha mintg'ura.

## Proxims pass

- [Puncts da mesiraziun](04-metering-points.md) — Marcar producziun davos il quintader
- [Analisar datas da mesiraziun](06-metering-analysis.md) — diagrams e vista Qualitad da las datas
- [Rollas e dretgs d'access](11-roles-and-permissions.md)
