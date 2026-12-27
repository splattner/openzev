# Prezzi dell’elettricità per evcc e Home Assistant

openZEV fornisce i prezzi attuali e previsti dell’elettricità a strumenti esterni. Ogni token
permette di consultare i prezzi di **una sola comunità**. Non consente di leggere i contatori né
di modificare le impostazioni.

Se la tariffa prevede una [quota fissa del
produttore](07-tariff-configuration.md#quota-fissa-del-produttore), per `component=local` servono
il prezzo di rete, il prezzo di immissione di base e gli eventuali supplementi inclusi nella
tariffa. Se il prezzo trimestrale non è ancora stato pubblicato, la previsione del prezzo
dell’energia locale può risultare vuota.

## Collegamento di un dispositivo

1. Chieda a un amministratore di attivare `price_feed_enabled` in **Piattaforma → Impostazioni →
   Funzioni**. A quel punto i membri di **ogni comunità attiva** potranno creare token.
2. Apra **Account → Token e chiavi → Nuovo token del flusso prezzi**. Dia un nome alla connessione,
   scelga la comunità e la scadenza, quindi selezioni **Crea token**.
3. Copi il token finché è visibile. Usi un token diverso per ogni strumento e lo mantenga segreto.
   Lo trasmetta tramite HTTPS nell’intestazione `Authorization`. Non lo inserisca mai nell’URL e non
   condivida configurazioni che lo contengono.
4. Sostituisca i segnaposto host e token qui sotto. Usi il token completo, incluso il prefisso `ozp_`.

Per scollegare uno strumento scelga **Revoca** nella stessa scheda. Anche un amministratore può
revocare un token. Se il token scade, il diritto di accesso termina o l’amministratore disattiva la
comunità o il flusso prezzi, la richiesta successiva non va a buon fine. Se perde un token o se
diventa accessibile a terzi, lo sostituisca e revochi il precedente.

## evcc

Aggiunga queste [tariffe personalizzate](https://docs.evcc.io/en/reference/configuration/tariffs)
alla configurazione di evcc. Usi lo stesso token evcc per entrambe le tariffe. Ometta `feedin` se
non ha una tariffa di immissione. **Mantenga la riga jq** affinché evcc legga ogni `price` come
`value`. Se manca `value`, il prezzo può apparire pari a zero.

```yaml
tariffs:
  currency: CHF
  grid:
    type: custom
    interval: 15m  # Aggiorna la previsione ogni 15 minuti
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=grid&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
  feedin:
    type: custom
    interval: 15m  # Aggiorna la previsione ogni 15 minuti
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=feed_in&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
```

Con `resolution=15m` vengono richiesti solo quarti d’ora interi con un prezzo costante per tutto l’intervallo. Se il
prezzo cambia alle 12:05, evcc non riceve alcun prezzo per l’intervallo 12:00–12:15. Senza questa
opzione, intervalli più brevi possono impedire a evcc di caricare la previsione.

Esegua `evcc tariff` e confronti il prezzo di un intervallo già pubblicato con quello indicato in
openZEV. Entrambi i valori sono espressi in CHF/kWh. Verifichi che la previsione copra le ore che
le interessano. evcc può caricare una previsione vuota o incompleta senza segnalare errori. Eviti
di aggiungere altri tributi e oneri a queste tariffe per non conteggiarli due volte.

## Home Assistant

Imposti la valuta di Home Assistant su **CHF**. Salvi l’intestazione in `secrets.yaml`.

```yaml
openzev_price_header: "Bearer ozp_REPLACE_ME"
```

Aggiunga un [sensore REST](https://www.home-assistant.io/integrations/rest/) in
`configuration.yaml`. Se esiste già un elenco `rest`, vi aggiunga questa voce.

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

1. Ricarichi le entità RESTful o riavvii Home Assistant. In **Impostazioni → Strumenti → Stati**
   (**Strumenti per sviluppatori → Stati** nelle versioni precedenti) verifichi che
   `sensor.openzev_grid_price` abbia un valore numerico in `CHF/kWh`.
2. In **Impostazioni → Plance → Energia** apra **Elettricità** e aggiunga o modifichi un
   allacciamento alla rete. Selezioni il contatore kWh esistente in **Energia importata dalla
   rete**.
3. In **Monitoraggio dei costi** scelga **Utilizza un’entità con il prezzo corrente** e selezioni il
   nuovo sensore **openZEV grid price**. Salvi le modifiche.
4. Per l’immissione aggiunga una seconda voce REST con `component=feed_in`, un nome diverso e un
   valore distinto per `unique_id`. Selezioni questo sensore per la remunerazione dell’immissione
   in rete.

Quando manca un prezzo e openZEV risponde con HTTP 404, il sensore mostra `unknown`. La plancia
Energia può segnalare un prezzo non numerico fino alla prima richiesta riuscita. Mantenga
l’intervallo di un minuto tra le richieste per rispettare il limite del token.

Se il contatore registra anche l’energia locale, il calcolo al prezzo di rete fornisce solo una
stima dei costi. Per la fatturazione openZEV calcola la ripartizione effettiva.

## Prezzi e disponibilità

- `component=grid` (predefinito) indica il prezzo di prelievo dalla rete, `local` il prezzo
  dell’energia della comunità e `feed_in` il prezzo di immissione. Se quest’ultimo è negativo,
  immettere energia in rete comporta un costo.
- Il totale comprende tutte le tariffe applicabili per kWh, comprese le fasce orarie, le
  percentuali, gli oneri e i tributi. Sono esclusi i canoni fissi e i costi una tantum. I prezzi
  valgono per l’intera comunità.
- `vat=incl` (predefinito) applica le regole IVA della comunità per la data in questione secondo
  l’ora svizzera. `vat=excl` usa i prezzi inseriti prima dell’adeguamento IVA. L’arrotondamento e
  l’aliquota IVA in vigore a fine periodo possono comportare differenze in fattura.
- `GET /api/v1/price-feed/current/` restituisce `price`, `unit`, `valid_from`, `valid_until`,
  `component` e `vat`. Aggiunga `?format=plain` per ottenere solo il numero. Se il prezzo attuale
  non è disponibile, la risposta è HTTP 404.
- `GET /api/v1/price-feed/series/` restituisce un elenco di intervalli con `start`, `end` e un
  valore numerico `price`. Inizia al quarto d’ora corrente e copre di norma 48 ore. Per un giorno
  civile svizzero usi `?from=2026-10-25&to=2026-10-26`. La data finale è esclusa. Sono ammesse anche
  marche temporali con scarto rispetto all’UTC. Codifichi il segno più come `%2B`. Il limite è di
  168 ore effettive. Suddivida in due una richiesta di sette giorni che comprende il passaggio
  all’ora solare.
- I prezzi non pubblicati sono omessi. Anche con lacune o un elenco vuoto la risposta è HTTP 200 con
  `X-Price-Feed-Complete: false`. Se manca il prezzo di riferimento trimestrale, anche i prezzi di
  immissione possono non essere disponibili. Eviti automatismi che sostituiscono con zero un prezzo
  sconosciuto.
- HTTP 401 significa che il token o il relativo accesso non è più valido. HTTP 429 indica che
  occorre ridurre la frequenza delle richieste. Il limite predefinito per i due endpoint insieme è
  di 240 richieste all’ora per token.
