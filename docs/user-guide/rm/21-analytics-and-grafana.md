# Datas d'analisa e Grafana

!!! warning "Beta"
    Las colonnas, las limitas da las dumondas, la configuraziun dals tokens e il dashboard
    d'exempel pon sa midar. Legiai las indicaziuns davart la versiun cura che Vus actualisais
    openZEV ed [annunziai problems sin GitHub](https://github.com/splattner/openzev/issues/1058).

Via il punct final per las **serias temporalas d'analisa** pudais Vus colliar Grafana, in
program da calculaziun da tabellas u in script. L'access è limità a la lectura. openZEV
resguarda Voss dretgs d'access e reparta las valurs mesiradas sin energia locala, energia da
la rait ed alimentaziun. [Colliaziuns directas cun la banca da
datas](#grafana-directamain-sin-la-banca-da-datas-betg-sustegnì) na vegnan betg sustegnidas.

## Structura da las datas

Mintga lingia cumpiglia in interval da temp ed ina direcziun. Las lingias èn gruppadas tenor
punct da mesiraziun, participant u ZEV.

| Colonna | Significaziun |
| --- | --- |
| `bucket_start` | Cumenzament da l'interval, temp svizzer cun offset (`2026-06-10T12:00:00+02:00`) |
| `metering_point` | ID dal punct da mesiraziun (mo en cas da gruppaziun tenor punct da mesiraziun) |
| `participant`, `participant_id` | A tgi che l'energia vegn attribuida |
| `direction` | `in` è consum, `out` è producziun |
| `total_kwh` | Energia en l'interval |
| `local_kwh` | `in`: energia cuvrida da l'atgna producziun da la cuminanza. `out`: energia duvrada entaifer la cuminanza |
| `grid_kwh` | mo `in`: energia retratga da la rait |
| `feed_in_kwh` | mo `out`: energia furnida a la rait |
| `source` | `metering` |

Dis, emnas, mais ed onns suondan il chalender svizzer. Ils dis da la midada da l'ura han perquai 23
u 25 uras. Il consum registrà d'in quintader cuminaivel per las zonas communablas vegn repartì
sin ils participants tenor lur pais, gist sco sin ils quints.

## Tgi che vesa tge

- **Ils administraturs da la plattafurma e las persunas cun dretgs d'administraziun u d'invista
  en in ZEV** vesan tut las lingias da quest ZEV.
- **Ils participants** vesan mo lur atgnas lingias. Sche Vus survegnis ina part dal consum d'in
  quintader attribuì ad ina vischina u ad in vischin, quinta questa part tar Voss consum. Il
  quintader na vegn betg numnà.
- **Summas per l'entir ZEV** (`group_by=zev`) survegnan ils participants mo sche la cuminanza
  cuntanscha mintga di da la perioda la limita da protecziun da datas. Uschia na po ina chasada en
  ina cuminanza cun dus commembers betg eruir il consum da l'auter cun subtracziun.

Sco standard è la limita da tschintg participants. Ils administraturs la pon adattar sut **Plattafurma →
Configuraziun → Segirezza → Protecziun da datas tar analisas**. Sch'il champ resta vid, vala
`ANALYTICS_MIN_PARTICIPANTS_FOR_ZEV_AGGREGATE`. Il minimum è trais.

Datas da Voss agen sistem davos il quintader (vesair [Atgnas datas d'energia](20-energy-data.md))
na tutgan betg tar quest'unitad da datas.

## Limitas

Las valurs vegnan calculadas pir tar la consultaziun. Perquai è mintga dumonda limitada:

| Granularitad | Durada maximala |
| --- | --- |
| 15 minutas | 14 dis |
| Ura | 100 dis |
| Di | 400 dis |
| Emna, mais, onn | 10 onns |

Sco standard refusa openZEV dumondas che cumpiglian dapli che 300'000 valurs mesiradas dal ZEV u che
furnissan dapli che 200'000 lingias. Tar intervals da 15 minutas cuntanschan 25 quintaders cun ina
valur mesirada per interval l'emprima limita suenter radund quatter mais. Sche Vus cuntanschais ina
da las duas limitas, consultai las datas per periodas pli curtas, er per diagrams mensils u annuals.

## Leger datas cun Voss conto u ina clav API

Duvrai Vossa annunzia normala u ina [clav API](16-api-keys.md) (ina clav cun dretg da lectura basta):

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?zev=<zev-id>&from=2026-01-01&to=2026-12-31&granularity=month&group_by=zev&direction=in"
```

Cun `&format=csv` survegnis Vus ina datoteca CSV, per exempel per ina calculaziun da tabellas.

| Parameter | Valurs |
| --- | --- |
| `zev` | l'ID dal ZEV (guardar `GET /api/v1/zev/zevs/`) |
| `from`, `to` | emprim e davos di, `YYYY-MM-DD` |
| `granularity` | `15min`, `hour`, `day` (standard), `week`, `month`, `year` |
| `group_by` | `metering_point` (standard), `participant`, `zev` |
| `direction` | `in` u `out`; senza indicaziun omaduas direcziuns |
| `participant`, `metering_point` | mo quellas lingias (IDs) |

## Tokens d'analisa

Ina clav API n'è betg limitada a las datas d'analisa d'ina singula cuminanza. Per in utensil che
dissegna mo diagrams creai in **token d'analisa**. El po leger mo quest punct final per in ZEV
(u in participant en quel), scada e sa lascha revocar singulmain.

![Tab «Tokens e clavs» cun in token d'analisa](../screenshots/16c-account-api-keys.png)

In admin activescha l'emprim sut **Plattafurma → Configuraziun → Funcziuns** ils tokens
d'analisa, perquai che datas cun in token bandunan openZEV ed arrivan al sistem nua che l'applicaziun externa funcziuna.

Avri **Conto → Tokens e clavs → Nov token d'analisa**, endatai in num e tscherni tge ch'il token
dastga leger (in'entira cuminanza che Vus pudais consultar u mo Vossas atgnas datas en quella) ed
ina data da scadenza. Admins pon tscherner mintga cuminanza. Il token vegn mussà **ina giada**:

```text
oza_3f9a1c04b7e2_kR8vN2pQ...
```

Copiai immediat il token. openZEV memorisescha mo in hash. Duvrai il token copià sco token Bearer:

```bash
curl -H "Authorization: Bearer oza_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?from=2026-06-01&to=2026-06-30"
```

Il token determinescha il ZEV. Vus pudais laschar davent il parameter `zev`. Vus vesais e revocais
Voss agens tokens sut **Conto → Tokens e clavs** u sur `GET /api/v1/analytics/tokens/` e `DELETE
/api/v1/analytics/tokens/<id>/`. Admins pon vesair e revocar tut ils tokens. La creaziun e la
revocaziun stattan en il log d'audit. In token na funcziuna betg pli, sche la persuna che l'ha creà
perda l'access necessari a la cuminanza u la participaziun.

## Grafana

1. Installai la [funtauna da datas
   Infinity](https://grafana.com/grafana/plugins/yesoreyeram-infinity-datasource/)
   (`GF_INSTALL_PLUGINS=yesoreyeram-infinity-datasource`).
2. Creai in token d'analisa sco descrit survart.
3. Configurai la funtauna da datas automaticamain cun
   [`deploy/grafana/provisioning/datasources/openzev.yaml`](https://github.com/splattner/openzev/blob/main/deploy/grafana/provisioning/datasources/openzev.yaml)
   (mettai `OPENZEV_URL` e `OPENZEV_ANALYTICS_TOKEN` en l'ambient da Grafana) u manualmain en
   l'interfatscha cun l'autentificaziun **Bearer token** e Vossa adressa openZEV sut **Allowed hosts**.
4. Importai il dashboard d'exempel
   [`deploy/grafana/dashboards/openzev-analytics.json`](https://github.com/splattner/openzev/blob/main/deploy/grafana/dashboards/openzev-analytics.json)
   e mettai la variabla `baseUrl` sin Vossa adressa u configurai automaticamain Grafana cun l'entir ordinatur `deploy/grafana/`.

Ils diagrams mensils davart l'autonomia ed il consum per participant sa drizzan tenor la perioda
tschernida en il dashboard. Il diagram d'uras cumpareglia l'energia locala e quella da la rait
dals **ultims 7 dis**. Sche Vus fixais explicitamain omaduas datas, dovran tuts trais diagrams
quest spazi da temp. La [limita per las valurs per ura](#limitas) munta a **100 dis**, inclus
l'emprim ed il davos di.

Per adattar in dashboard gia importà mettai **Query options → Relative time** (opziuns da
consultaziun → temp relativ) sin `7d` en il diagram d'uras. Tar in dashboard configurà automaticamain
agiuntai `"timeFrom": "7d"` tar il panel 3 en la datoteca da funtauna JSON.

Tscherni per agens panels il tip da consultaziun **JSON**, la funtauna **URL** e sco **Root
selector** `results`. Dumandai `https://your-openzev.example.com/api/v1/analytics/series/` cun
`from` = `${__from:date:YYYY-MM-DD}`, `to` = `${__to:date:YYYY-MM-DD}` sco er `granularity`,
`group_by` e `direction`. Grafana formatescha datas en la zona da temp da Voss navigatur. openZEV
interpretescha questas datas sco dis dal chalender svizzer.

Attribui a `bucket_start` il tip **Timestamp** (marca da temp) ed a las colonnas da kWh il tip
**Number** (numer). Per ina lingia per participant applitgai *Partition by values* sin `participant`.

### Grafana directamain sin la banca da datas (betg sustegnì)

In access direct a PostgreSQL guntgescha ils dretgs da las cuminanzas en openZEV. Plinavant
calculescha pir l'API la repartiziun en energia locala ed en energia da rait e gruppescha valurs
mesiradas tenor il chalender svizzer. Per omaduas operaziuns duvrai il punct final d'analisa.

## Protecziun da datas

Mintga consultaziun dal diagram trametta Vossas datas a l'utensil che fa la consultaziun. Tar
Grafana è quai Voss agen server u Grafana Cloud. Controllai nua che Vossa installaziun funcziuna
avant che colliar in ZEV che cuntegna datas davart il consum d'autras persunas.
