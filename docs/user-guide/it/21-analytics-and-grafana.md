# Dati di analisi e Grafana

!!! warning "Beta"
    Le colonne, i limiti delle richieste, la configurazione dei token e la dashboard di esempio
    possono cambiare. Al momento dell’aggiornamento consulti le note di rilascio e segnali eventuali
    problemi nella [discussione su GitHub](https://github.com/splattner/openzev/issues/1058).

Per collegare Grafana, un foglio di calcolo o uno script usi l’endpoint di sola lettura delle
**serie di analisi**. openZEV applica i suoi diritti di accesso e distingue tra energia locale,
prelievo dalla rete e immissione in rete. Le [connessioni dirette alla banca
dati](#accesso-diretto-di-grafana-alla-banca-dati-non-supportato) non sono supportate.

## Struttura dei dati

A ogni intervallo di tempo e a ogni direzione corrisponde una riga per punto di misura,
partecipante o RCP, a seconda del raggruppamento scelto.

| Colonna | Significato |
| --- | --- |
| `bucket_start` | Inizio dell’intervallo, ora svizzera con scarto rispetto all’UTC (`2026-06-10T12:00:00+02:00`) |
| `metering_point` | ID del contatore, distinto dall’UUID del punto di misura (solo per il raggruppamento per punto di misura) |
| `participant`, `participant_id` | A chi viene attribuita l’energia |
| `direction` | `in` è consumo, `out` è produzione |
| `total_kwh` | Energia nell’intervallo |
| `local_kwh` | `in`: coperta dalla produzione della comunità. `out`: consumata nella comunità |
| `grid_kwh` | Solo `in`: prelevata dalla rete |
| `feed_in_kwh` | Solo `out`: immessa in rete |
| `source` | `metering` |

Per i consumi orari per partecipante o RCP, il formato JSON include anche
`hourly_load_coverage`. Per la potenza media oraria usi solo le righe con
`complete`. `partial` indica intervalli incompleti o sovrapposti. Per i totali
giornalieri scelga intervalli di un giorno o più. Se manca un
contatore, la potenza può comunque risultare sottostimata.

Giorni, settimane, mesi e anni seguono il calendario svizzero. I giorni del cambio dell’ora durano
quindi 23 o 25 ore. Per i contatori delle parti comuni con ripartizione per peso, openZEV
suddivide i consumi fra i partecipanti in base ai rispettivi pesi, come in fattura.

## Chi vede quali dati

- Gli **amministratori**, i **gestori** e gli **utenti con accesso in lettura** vedono tutte le
  righe del RCP a cui hanno accesso.
- I **partecipanti** vedono solo le proprie righe. Se a un partecipante è attribuita una quota del
  consumo rilevato dal contatore di un vicino, il suo consumo include anche questa quota, senza
  indicare il contatore del vicino.
- I **totali del RCP** (`group_by=zev`) sono visibili ai partecipanti solo se la comunità raggiunge
  la soglia di protezione dei dati ogni giorno del periodo richiesto. In questo modo, in una
  comunità di due economie domestiche, nessuna può dedurre per sottrazione il consumo dell’altra.

La soglia predefinita è di cinque partecipanti. Gli amministratori possono modificarla in
**Piattaforma → Impostazioni → Sicurezza → Privacy delle analisi**. Se il campo è vuoto, vale
`ANALYTICS_MIN_PARTICIPANTS_FOR_ZEV_AGGREGATE`. Il minimo è tre.

Sono esclusi i dati del proprio impianto a valle del contatore (si veda [Dati energetici
personali](20-energy-data.md)).

## Limiti

- `insufficient_resolution` (422) indica che il periodo di aggregazione è più
  breve dell’intervallo di misura. Per i totali giornalieri scelga almeno un giorno.
- `inconsistent_readings` (422) indica che la ripartizione non è affidabile.
  Verifichi i valori negativi e le assegnazioni. Tutti i contatori devono usare
  lo stesso intervallo per ogni giorno civile svizzero. Per i totali giornalieri
  deve coincidere anche l’istante di inizio.

Poiché i dati sono calcolati al momento della richiesta, si applicano i limiti seguenti.

| Granularità | Periodo massimo |
| --- | --- |
| 15 minuti | 14 giorni |
| ora | 100 giorni |
| giorno | 400 giorni |
| settimana, mese, anno | 10 anni |

Per impostazione predefinita, openZEV rifiuta richieste che riguardano più di 300’000 letture nel
RCP o che restituiscono più di 200’000 righe. Con intervalli di 15 minuti e una lettura per
intervallo, 25 contatori raggiungono il primo limite in circa quattro mesi. Se raggiunge uno dei
limiti, richieda periodi più brevi anche per i grafici mensili o annuali.

## Lettura dei dati con l’account o una chiave API

Acceda con il suo account o usi una [chiave API](16-api-keys.md). È sufficiente una chiave di sola
lettura.

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?zev=<zev-id>&from=2026-01-01&to=2026-12-31&granularity=month&group_by=zev&direction=in"
```

Aggiunga `&format=csv` per ottenere un file CSV da aprire ad esempio in un foglio di calcolo.

| Parametro | Valori |
| --- | --- |
| `zev` | ID del RCP (si veda `GET /api/v1/zev/zevs/`) |
| `from`, `to` | Primo e ultimo giorno, `YYYY-MM-DD` |
| `granularity` | `15min`, `hour`, `day` (valore predefinito), `week`, `month`, `year` |
| `group_by` | `metering_point` (valore predefinito), `participant`, `zev` |
| `direction` | `in` o `out`. Se omette il parametro, ottiene entrambe le direzioni |
| `participant`, `metering_point` | UUID del partecipante o del punto di misura. Per `metering_point` non usi l’ID del contatore riportato nella colonna omonima. Questi filtri non sono disponibili con `group_by=zev` |

## Token di analisi

Quando entra in vigore l’obbligo per gli account con privilegi, acceda con due fattori e sostituisca
i token per un’intera comunità o altri partecipanti anche nel pannello collegato. Il token per la propria
partecipazione attiva continua a funzionare. La reimpostazione dei fattori revoca i token di analisi
emessi dopo l’accesso con due fattori.

Una chiave API conferisce i diritti dell’intero account. Per uno strumento che deve solo tracciare
grafici crei un **token di analisi**. Consente l’accesso in lettura unicamente a questo endpoint per
un RCP o un singolo partecipante. Ha una scadenza e può essere revocato singolarmente.

![Scheda Token e chiavi con un token di analisi](../screenshots/16c-account-api-keys.png)

Poiché il token consente di trasmettere dati da openZEV al sistema su cui viene eseguito lo
strumento, un amministratore deve prima attivare `analytics_tokens_enabled` in **Piattaforma →
Impostazioni → Funzioni**.

Apra **Account → Token e chiavi → Nuovo token di analisi**. Assegni un nome al token, scelga quali
dati potrà leggere (un’intera comunità a cui ha accesso o solo i propri dati al suo interno) e
indichi la scadenza. Gli amministratori possono scegliere qualsiasi comunità. Il token è visibile
**una sola volta**.

```text
oza_3f9a1c04b7e2_kR8vN2pQ...
```

Lo copi subito. openZEV conserva solo un hash. Lo usi come token Bearer.

```bash
curl -H "Authorization: Bearer oza_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?from=2026-06-01&to=2026-06-30"
```

Il token identifica il RCP, quindi può omettere il parametro `zev`. Può consultare e revocare i suoi
token in **Account → Token e chiavi** o tramite `GET /api/v1/analytics/tokens/` e
`DELETE /api/v1/analytics/tokens/<id>/`. Gli amministratori possono consultare e revocare tutti i
token. La creazione e la revoca figurano nel registro di audit. Il token smette di funzionare se chi
lo ha creato perde l’accesso alla comunità o al partecipante interessato.

## Grafana

1. Installi la [fonte dati
   Infinity](https://grafana.com/grafana/plugins/yesoreyeram-infinity-datasource/)
   (`GF_INSTALL_PLUGINS=yesoreyeram-infinity-datasource`).
2. Crei un token di analisi come indicato sopra.
3. Aggiunga la fonte dati con il file di configurazione
   [`deploy/grafana/provisioning/datasources/openzev.yaml`](https://github.com/splattner/openzev/blob/main/deploy/grafana/provisioning/datasources/openzev.yaml)
   impostando `OPENZEV_URL` e `OPENZEV_ANALYTICS_TOKEN` nell’ambiente di Grafana. In alternativa usi
   l’interfaccia e scelga **Bearer token** per l’autenticazione e l’indirizzo di openZEV in
   **Allowed hosts**.
4. Importi la dashboard di esempio
   [`deploy/grafana/dashboards/openzev-analytics.json`](https://github.com/splattner/openzev/blob/main/deploy/grafana/dashboards/openzev-analytics.json)
   e imposti `baseUrl` sull’indirizzo della sua istanza di openZEV. In alternativa usi l’intera
   cartella `deploy/grafana/` per la configurazione automatica.

I grafici mensili del grado di autosufficienza e del consumo per partecipante seguono il periodo
della dashboard. Il grafico orario confronta energia locale ed energia di rete negli **ultimi 7
giorni**. Se specifica entrambe le date, tutti e tre i grafici usano il periodo impostato. Il
[limite per i dati orari](#limiti) è di **100 giorni**, date iniziale e finale comprese.

Per aggiornare una dashboard importata, imposti **Query options → Relative time** su `7d` nel
pannello orario. Se usa il provisioning, aggiunga `"timeFrom": "7d"` al pannello 3 del file JSON di
origine.

Per i suoi pannelli scelga **JSON** come tipo di query e **URL** come origine. Nel campo **Root
selector** inserisca `results`. Interroghi
`https://your-openzev.example.com/api/v1/analytics/series/` con `from` =
`${__from:date:YYYY-MM-DD}` e `to` = `${__to:date:YYYY-MM-DD}` e aggiunga i parametri
`granularity`, `group_by` e `direction`. Grafana formatta le date nel fuso orario del browser.
openZEV le interpreta secondo l’ora svizzera.

Assegni il tipo **Timestamp** alla colonna `bucket_start` e il tipo **Number** alle colonne in
kWh. Per ottenere una linea per ciascun partecipante applichi *Partition by values* a
`participant`.

### Accesso diretto di Grafana alla banca dati (non supportato)

L’accesso diretto a PostgreSQL aggira i diritti di accesso alle comunità di openZEV. L’API calcola
anche la ripartizione tra energia locale e di rete e raggruppa le letture secondo il calendario
svizzero. Usi l’endpoint di analisi per entrambe le operazioni.

## Privacy

A ogni richiesta di un grafico i dati sono trasmessi allo strumento che li richiede. Per Grafana può
trattarsi del suo server o di Grafana Cloud. Prima di collegare un RCP con dati di consumo di altre
persone, verifichi dove viene eseguito Grafana.
