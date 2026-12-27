# Pretschs da l'electricitad per evcc e Home Assistant

openZEV furnescha pretschs actuals da l'electricitad e prognosas dals pretschs ad utensils externs. Mintga token legia
ils pretschs **d'ina cuminanza**. El na po ni leger or quintaders ni midar configuraziuns.

Tar ina [part fixa dal producent](07-tariff-configuration.md#part-fixa-dal-producent) dovra
`component=local` il pretsch da la rait, l'indemnisaziun da basa per l'alimentaziun e tut ils
supplements che la tariffa includa. Uschè ditg ch'in pretsch da quartal n'è betg publitgà, po la
prognosa locala restar vida.

## Colliar l'apparat

1. Dumandai in admin d'activar **price_feed_enabled** sut **Plattafurma → Configuraziun →
   Funcziuns**. Alura pon ils commembers da **mintga cuminanza activa** emetter tokens.
2. Avri **Conto → Tokens e clavs → Nov token per ils pretschs da l'electricitad**. Dai in num a
   la colliaziun, tscherni Vossa cuminanza ed ina data da scadenza e cliccai sin **Crear in token**.
3. Copiai il token uschè ditg ch'el è visibel. Duvrai in agen token per mintga program e tegnai
   el secret. Tramettai el via HTTPS en il champ da chau HTTP `Authorization`. Na scrivai mai il token en in
   URL e na dai vinavant nagina configuraziun ch'al cuntegna.
4. Remplazzai las tegnaplazzas per il host ed il token en ils exempels sutvart. Duvrai il token
   cumplet cun il prefix `ozp_`.

Cun **Revocar** sin il medem register interrumpais Vus la colliaziun. Er in admin po revocar in
token. La proxima dumonda vegn refusada sch'il token scada, sche Voss access finescha u sch'in
admin deactivescha la cuminanza u la funcziun. Sche Vus perdais in token u sch'el daventa
public, remplazzai el e revocai il token vegl.

## evcc

Integrai questas [tariffas definidas da
l'utilisader](https://docs.evcc.io/en/reference/configuration/tariffs) en Vossa configuraziun evcc.
Duvrai per omaduas tariffas il medem token per evcc. Laschai davent `feedin`, sche Vus n'avais nagina
tariffa d'alimentaziun. **Mantegnai la lingia jq** per che evcc legia mintga `price` sco `value`.
In `value` che manca po cumparair sco nulla.

```yaml
tariffs:
  currency: CHF
  grid:
    type: custom
    interval: 15m  # Actualisar la prognosa mintga 15 minutas
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=grid&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
  feedin:
    type: custom
    interval: 15m  # Actualisar la prognosa mintga 15 minutas
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=feed_in&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
```

L'opziun `resolution=15m` furnescha mo intervals cumplets da 15 minutas cun in sulet pretsch per
interval. Sch'il pretsch sa mida a las 12:05, na survegn evcc nagin pretsch per 12:00–12:15.
Senza questa opziun pon intervals pli curts impedir che evcc chargia la prognosa.

Exequi `evcc tariff` e cumparegliai in interval publitgà cun openZEV. Omaduas valurs èn en CHF per
kWh. Controllai, sche las uras necessarias èn avant maun: evcc po chargiar ina prognosa vida u
incumpletta senza annunziar in sbagl. Na registrai naginas taglias e taxas supplementaras tar
questas tariffas, uschiglio vegnan ellas dumbradas duas giadas.

## Home Assistant

Tschentai la valuta da Home Assistant sin **CHF**. Memorisai il champ da chau HTTP en `secrets.yaml`.

```yaml
openzev_price_header: "Bearer ozp_REPLACE_ME"
```

Agiuntai in [sensur REST](https://www.home-assistant.io/integrations/rest/) en `configuration.yaml`.
Sche Vus avais gia ina glista `rest`, agiuntai questa inscripziun.

```yaml
rest:
  - resource: "https://openzev.example.org/api/v1/price-feed/current/?component=grid&vat=incl"
    headers:
      Authorization: !secret openzev_price_header
    scan_interval: 60
    sensor:
      - name: "openZEV grid price"
        unique_id: openzev_grid_price
        unit_of_measurement: "CHF/kWh"
        value_template: "{{ value_json.price | default(none) if value_json is defined else none }}"
```

1. Chargiai da nov las entitads REST u lantschai da nov Home Assistant. Controllai sut
   **Settings → Tools → States** (configuraziun → utensils → stadis, en versiuns pli veglias
   **Developer tools → States**, utensils da sviluppaders → stadis), sche
   `sensor.openzev_grid_price` mussa ina valur numerica cun l'unitad `CHF/kWh`.
2. Avri **Settings → Dashboards → Energy** (configuraziun → dashboards → energia) e là il register
   **Electricity** (electricitad). Agiuntai ina colliaziun a la rait u modifitgai ina colliaziun
   existenta. Tscherni sut **Energy imported from grid** (energia retratga da la rait)
   Voss quintader existent per kWh.
3. Tscherni sut **Cost tracking** (registraziun dals custs) l'opziun **Use an entity with current
   price** (duvrar in'entitad cun il pretsch actual) e lura il nov sensur **openZEV grid price**.
   Memorisai la configuraziun.
4. Per l'alimentaziun en la rait agiuntai ina segunda endataziun REST cun `component=feed_in`, in auter
   num ed in agen `unique_id`. Tscherni quest sensur per l'indemnisaziun per l'alimentaziun.

Respunda openZEV cun HTTP 404 pervia d'in pretsch mancant, mussa il sensur `unknown` ed il dashboard
d'energia annunzia eventualmain in pretsch betg numeric fin a la proxima consultaziun reussida.
Mantegnai l'interval da consultaziun dad ina minuta per betg surpassar la limita dal token.

Sche Vus applitgais il pretsch da la rait ad in quintader che registrescha er energia locala,
survegnis Vus mo ina stimaziun da Voss custs. La repartiziun effectiva per la facturaziun determinescha openZEV.

## Pretschs e disponibladad

- `component=grid` (standard) è il pretsch da cumpra, `local` il pretsch d'energia da la cuminanza e
  `feed_in` l'indemnisaziun per l'alimentaziun. Sch'ella è negativa, custa l'alimentaziun
  en la rait daners.
- Il total summescha tut las tariffas valaivlas per kWh, inclusiv periodas da tariffa, pertschients,
  taxas e contribuziuns. Taxas fixas e custs supplementars unics n'èn betg cuntegnids. Ils pretschs valan
  per l'entira cuminanza.
- `vat=incl` (standard) applitgescha las reglas da la TPV da la cuminanza per il di respectiv
  dal chalender svizzer. `vat=excl` dovra ils pretschs registrads avant l'adattaziun da la TPV. Pervia
  da l'arrundaziun e pervia da la tariffa da la TPV a la fin da la perioda da facturaziun po il
  quint final divergiar.
- `GET /api/v1/price-feed/current/` furnescha `price`, `unit`, `valid_from`, `valid_until`,
  `component` e `vat`. Cun `?format=plain` survegnis Vus mo la valur numerica. Sch'i n'è betg disponibel in
  pretsch actual, è la resposta HTTP 404.
- `GET /api/v1/price-feed/series/` furnescha ina glista platta d'inscripziuns cun `start`, `end` ed
  ina valur numerica per `price`. Ella cumenza tar il quart d'ura actual e cumpiglia sco standard 48 uras.
  Per in di dal chalender svizzer duvrai `?from=2026-10-25&to=2026-10-26`. La fin n'è betg inclusa. Marcas
  da temp cun offset funcziunan era. Codifitgai in segn plus sco `%2B`. La limita munta a 168 uras
  effectivamain passadas. Reparti ina dumonda da set dis sin pliras dumondas sch'ella cumpiglia la
  midada da l'ura l'atun.
- Pretschs betg publitgads vegnan laschads davent. Ina retscha cun largias dat tuttina HTTP 200 cun
  `X-Price-Feed-Complete: false`, schizunt tar ina glista vida. Er in pretsch da referenza da
  quartal anc betg publitgà po chaschunar ch'i mancan pretschs d'alimentaziun. Evitai automatisaziuns
  che remplazzan in pretsch nunenconuschent tras nulla.
- HTTP 401 signifitga ch'il token u l'access appartegnent n'è betg pli valaivel. HTTP 429 vul dir
  che l'utensil duai consultar pli pauc savens. La limita da standard munta a 240 dumondas per ura e
  token per omadus puncts finals ensemen.
