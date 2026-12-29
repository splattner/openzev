# Dati energetici personali

Un [contatore con produzione a valle](04-metering-points.md#produzione-dietro-il-contatore) registra
l’eccedenza in uscita e il prelievo residuo. Parte dell’eccedenza può essere consumata da altri
partecipanti del RCP. Il contatore non registra l’energia solare consumata
direttamente sul posto. Colleghi Solar Manager o invii le letture del suo impianto per conoscere la
produzione, il consumo, l’autoconsumo e il grado di autosufficienza.

![Statistiche del proprio sistema](../screenshots/24-energy-data-dashboard.png)

!!! note "Solo per le statistiche"
    Per la fatturazione openZEV usa le letture del gestore di rete. Eventuali dati mancanti o
    errati del suo impianto non incidono sulla fattura.

L’amministratore gestisce l’accesso in **Piattaforma → Impostazioni → Funzioni**.

- **Dati energetici personali** (`supplementary_energy_data_enabled`). Finché l’amministratore
  non sceglie diversamente, la funzione è attiva se è impostata la chiave di cifratura
  `INTEGRATION_ENCRYPTION_KEYS`. Se la funzione è disattivata, le opzioni descritte in questo
  capitolo non sono visibili.
- **Dati in tempo reale, previsioni e fonti della comunità**. Occorre attivare anche l’opzione
  `live_energy_data_enabled`, disattivata per impostazione predefinita.

## Chi può collegare quali fonti

La possibilità di collegare una fonte dipende dal **tipo di dati** e dal **titolare del punto di
misura**.

| Tipo di dati | Requisiti del contatore | Chi collega la fonte |
|---|---|---|
| **Storico (15 min)** (produzione e grado di autosufficienza) | Il contatore è intestato a lei **e** contrassegnato con **Produzione dietro il contatore**. | Il titolare |
| **In tempo reale (ora)** | Basta che il contatore sia intestato a lei. Può essere anche un normale contatore di consumo o quello di una stazione di ricarica per veicoli elettrici. | Il titolare |
| **Previsione** (produzione prevista) | Occorre un contatore di produzione o bidirezionale. Devono essere registrate le falde del tetto e l’ubicazione dell’edificio (si veda [Previsione di produzione](#previsione-di-produzione)). | Il titolare |

Se è titolare del contatore, può collegare una fonte personale o sostituirne la chiave. Solo un
amministratore della piattaforma può farlo per suo conto. Se le viene attribuita una quota del
consumo di un contatore comune, non per questo ne diventa titolare. Per lo storico chieda a un
gestore di attivare **Produzione dietro il contatore**.

Per i contatori senza assegnazione e per il punto di allacciamento alla rete, il gestore collega
le fonti in **Impostazioni → Dati energetici**. Si veda [Fonti della
comunità](#fonti-della-comunità-gestori).

| Operazione | Titolare (propria fonte) | Gestore del RCP | Utente con accesso in lettura al RCP | Altri partecipanti |
|---|---|---|---|---|
| Collegare, verificare e sincronizzare la fonte di un contatore **intestato al partecipante**, sostituire la chiave o importare dati | sì | no | no | no |
| Collegare e verificare la fonte di un contatore **gestito dalla comunità** o del punto di allacciamento alla rete e sostituire la chiave | non applicabile | sì | no | no |
| Consultare lo stato e i valori | sì | sì | sì (sola lettura) | no |
| Attivare o disattivare la fonte di un **partecipante**, eliminarne i dati o rimuovere la fonte | sì | sì | no | no |
| Scollegare la fonte di un **partecipante** | sì | solo tramite API | no | no |

Per ogni punto di misura la pagina presenta due sezioni. In **Contatore del gestore di rete**
il pulsante **Mostra i dati del contatore** apre il grafico delle letture su cui si basa la
fatturazione. In **I suoi dati energetici** trova invece i dati delle fonti che ha collegato
(storico, dati in tempo reale e previsioni). Servono esclusivamente alla visualizzazione e
alle statistiche e **non vengono mai usati per la fatturazione**. Per questo motivo non compaiono
nel grafico aperto con il pulsante.

Se gestisce un RCP ed è anche titolare di un punto di misura, può collegare una fonte in **I miei
punti di misura** come qualsiasi altro partecipante. Quando collega la previsione per il proprio
impianto, può aprire la pagina dei punti di misura con l’apposito pulsante e inserire le falde del
tetto e l’ubicazione dell’edificio. Ai partecipanti senza diritti di gestione viene indicato di
rivolgersi al gestore.

Al termine dell’assegnazione del punto di misura, openZEV disattiva il collegamento, elimina la
chiave e interrompe la raccolta dei dati. I dati già acquisiti restano disponibili finché non li
elimina lei o un gestore.

## Collegamento di Solar Manager

![I miei punti di misura](../screenshots/24-energy-data-metering-points.png)

1. Crei una **chiave API** nel suo account Solar Manager.
2. In openZEV apra **I miei punti di misura**. Può configurare le fonti per i punti di misura a
   lei assegnati. Per lo **storico** il contatore deve anche essere contrassegnato con *Produzione
   dietro il contatore*. Per i dati in tempo reale e le previsioni questo requisito non si
   applica.
3. Scelga **Collega** nella riga dei dati desiderati. Se compare la domanda **Cosa desidera
   collegare?**, selezioni i dati da collegare e prema **Avanti**.
4. Scelga **Solar Manager**, compili i campi **ID Solar Manager** (da 3 a 24 lettere o cifre) e
   **Chiave API** e legga le condizioni di consenso.
5. Selezioni la casella di consenso e scelga **Collega**.

openZEV verifica la chiave con Solar Manager **prima** di salvare i dati. In questo modo una chiave
errata non lascia una fonte configurata solo in parte. La chiave è salvata in forma cifrata, è usata
solo per recuperare i dati e non viene più mostrata. I primi dati arrivano entro pochi minuti. In
seguito openZEV recupera i nuovi dati ogni ora e rilegge gli ultimi due giorni per includere le
correzioni tardive.

Solar Manager sostituisce la chiave a ogni utilizzo e openZEV conserva la più recente. Se compare
**Riconnessione necessaria**, la chiave non funziona più, ad esempio perché l’ha revocata. Scelga
**Ricollega** e inserisca una nuova chiave.

### Dati in tempo reale da Solar Manager

Lo stesso collegamento a Solar Manager può fornire anche **dati in tempo reale**. Al momento del
collegamento scelga *In tempo reale (ora)*, da solo o insieme a *Storico (15 min)*. Se ha già
collegato la fonte, scelga **Invia dati in tempo reale anche con questa fonte**. openZEV
riutilizza la chiave memorizzata. Occorre solo confermare il consenso per i dati in tempo reale.

openZEV legge la **potenza attuale** dal suo account Solar Manager **solo mentre qualcuno tiene
aperta la pagina dei dati in tempo reale del RCP**. Le richieste avvengono circa ogni 30 secondi e
cessano poco dopo che l’ultima persona ha chiuso la pagina. Se nessuno la consulta, il suo account
non riceve richieste. I valori sono visualizzati senza essere memorizzati nello storico. Se Solar
Manager limita le richieste, openZEV attende e riprova automaticamente.

Per un contatore gestito dal RCP o per il punto di allacciamento alla rete, i dati in tempo reale
provengono sempre da una fonte push. La chiave Solar Manager è una credenziale personale. Un gestore
non può collegarla per suo conto.

### Dati in tempo reale dal proprio impianto

Per un contatore che trasmette solo la potenza istantanea non occorre uno storico. In **I miei
punti di misura** la riga indica *In tempo reale (ora)* e *Non collegata* e presenta il pulsante
**Collega**. Scelga **Sistema proprio / file** per inviare la potenza istantanea da Home
Assistant, da un dispositivo Shelly o da uno script con un token push, come descritto in [Invio
della potenza in tempo reale](#invio-della-potenza-in-tempo-reale-push).

Se il punto di misura permette di collegare sia lo storico sia i dati in tempo reale e
nessuno dei due collegamenti è attivo, in fondo alla scheda trova un unico pulsante **Collega i
dati energetici** per configurarli insieme. Se manca un solo collegamento, compare soltanto
**Collega** sulla riga corrispondente. Per i contatori senza titolare individuale e per il punto
di allacciamento alla rete, il gestore della comunità collega i dati in tempo reale in
**Impostazioni → Dati energetici** (si veda più avanti).

### Dati memorizzati

Per ogni quarto d’ora openZEV legge dal suo account Solar Manager solo i valori in kWh di
**consumo**, **produzione**, **prelievo dalla rete** e **immissione in rete**. Conserva
esclusivamente i dati relativi al periodo in cui il punto di misura era intestato a lei.

## Invio diretto dei dati (push o file)

Se usa Home Assistant, n8n o uno script al posto di Solar Manager, scelga **Sistema proprio / file**
al momento del collegamento. Copi il **token push** prima di selezionare **Fatto**, perché
openZEV lo mostra **una sola volta**. Usi gli indirizzi riportati di seguito per inviare i dati.
Con **Fatto** chiude la finestra e apre la nuova fonte. openZEV memorizza solo un hash del token.
Se lo perde, ne emetta uno nuovo con **Nuovo token push**. Il precedente cessa immediatamente di
funzionare.

In **Account → Token e chiavi** può emettere un nuovo token o revocare quello esistente.
La revoca conserva la fonte e le sue letture. Per inviare di nuovo i dati, il dispositivo
deve ricevere un nuovo token.

Invii le letture del contatore con una richiesta HTTP `POST`.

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

Per trasmettere correttamente le letture rispetti queste regole.

- Invii **una lettura ogni quarto d’ora**. La marca temporale indica l’**inizio dell’intervallo**
  (`10:00` indica il periodo dalle 10:00 alle 10:15), deve cadere su un quarto d’ora (`:00`,
  `:15`, `:30`, `:45`) e deve includere lo scarto rispetto all’UTC.
- Indichi l’**energia in kWh del singolo quarto d’ora**. Se il suo sistema registra il valore
  cumulativo del contatore, invii la differenza tra due letture consecutive. Non invii valori
  cumulativi né potenze in watt.
- I valori negativi e le marche temporali future non sono ammessi. Può inviare al massimo 2000
  letture per richiesta e circa 120 richieste all’ora.
- Se ripete l’invio con la stessa marca temporale, il valore precedente viene sostituito senza
  creare duplicati.
- Se una lettura non è valida, openZEV la rifiuta indicandone la posizione e il motivo, ma salva
  le altre letture valide della stessa richiesta.

### Esempio con Home Assistant

Con un `utility_meter` per ciascun valore (ciclo `quarter-hourly`), un’automazione può inviare
i dati del quarto d’ora appena concluso. Sostituisca i nomi delle entità nell’esempio con quelli
dei suoi sensori.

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

### Caricamento di un file CSV

Per un’importazione una tantum o per colmare una lacuna, apra la fonte e scelga **Importa CSV**.
Usi le colonne indicate nell’esempio.

```text
timestamp,consumption_kwh,production_kwh,import_kwh,export_kwh
2026-07-01T10:00:00+02:00,0.42,1.31,0.05,0.94
```

Assegni un nome univoco a ogni colonna e inserisca tutti e cinque i valori in ogni riga.
Se usa la virgola decimale, separi le colonne con il punto e virgola oppure racchiuda il valore
tra virgolette (`"0,25"`) in un file separato da virgole.
Scelga prima **Verifica il file** per individuare gli errori riga
per riga senza importare i dati. Con **Importa** openZEV salva i dati solo se **tutte le righe**
sono valide.

## Invio della potenza in tempo reale (push)

Una fonte in tempo reale trasmette la **potenza istantanea** in watt. Per lo storico si trasmette
invece l’energia in kWh per quarto d’ora. Quando collega la fonte, scelga *In tempo reale (ora)* e
**Sistema proprio / file**. Come per lo storico, il token push viene mostrato una sola volta.
Invii un valore ogni 10 secondi. Il server accetta al massimo un valore ogni 5 secondi. Se supera
questa frequenza, riceve una risposta `429` con l’intestazione `Retry-After`.

```bash
curl -X POST "https://your-openzev.example.com/api/v1/metering/live/ingest/" \
  -H "Authorization: Bearer ozs_abcd1234_yourtoken" \
  -H "Content-Type: application/json" \
  -d '{"meter_power_w": -3120.5}'
```

- **`meter_power_w`** (obbligatorio) indica la **potenza in watt al suo contatore**. Mantenga il
  segno del contatore. Il valore è positivo quando preleva energia dalla rete o dal RCP e
  **negativo quando immette energia**. Un impianto di produzione trasmette quindi un valore
  negativo, un appartamento che consuma energia un valore positivo. Un’economia domestica con un
  impianto fotovoltaico a valle del contatore trasmette la differenza tra consumo e produzione.
  Per il **punto di allacciamento alla rete** indichi la potenza netta in quel punto, positiva
  quando il RCP nel suo insieme preleva energia dalla rete.
- `timestamp` (facoltativo) indica l’istante della misurazione, con lo scarto rispetto all’UTC. Se
  lo omette, fa stato l’ora di ricezione sul server. Il server rifiuta i valori che risalgono a
  più di 60 secondi prima. Se un valore non viene aggiornato entro 60 secondi, la pagina lo
  segnala come mancante.
- `production_w` e `consumption_w` (facoltativi, entrambi non negativi) indicano i valori lordi di
  produzione e consumo per la vista *Il suo sistema*. Per i valori del RCP conta solo
  `meter_power_w`.
- openZEV conserva i valori per il breve tempo necessario a tracciare la curva di oggi. **Non li
  salva nello storico** e non li usa mai per la fatturazione.

### Invio della potenza da Home Assistant

Scelga il sensore che indica la potenza al contatore in watt, positiva per il prelievo e negativa
per l’immissione. Sostituisca il nome di esempio con quello del sensore. Se il sensore non è
disponibile, la condizione impedisce l’invio del valore. Nel grafico resterà così una lacuna al
posto di uno zero.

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

### Invio della potenza da uno script Shelly (Gen2 e successivi)

Su uno Shelly Pro 3EM apra **Scripts**, crei uno script, incolli il codice seguente e attivi *Run
on startup* (esecuzione all’avvio). Ogni 10 secondi lo script legge la potenza attiva totale al
contatore, positiva per il prelievo e negativa per l’immissione.

```javascript
let URL = "https://your-openzev.example.com/api/v1/metering/live/ingest/";
let TOKEN = "ozs_abcd1234_yourtoken";

Timer.set(10000, true, function () {
  let em = Shelly.getComponentStatus("em:0");
  if (!em || typeof em.total_act_power !== "number") {
    return; // Nessun dato disponibile. Salta l’invio per evitare di trasmettere uno zero.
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
Su altri dispositivi lo stesso dato ha un nome diverso. Per uno Shelly EM Gen3 o Pro EM usi
`em1:0` con `act_power`, per un Plug o Pro 1PM usi `switch:0` con `apower` (solo consumo, mai un
valore negativo). Verifichi il segno quando l’impianto produce e tutti gli apparecchi sono spenti.
Il valore deve essere negativo. Se è positivo, invii `-em.total_act_power`. Per collegarsi a
openZEV il dispositivo Shelly richiede `https` con un certificato pubblico.

## Lettura dei dati per le automazioni

Per accendere un apparecchio in funzione della potenza disponibile, consulti i dati in tempo reale
del partecipante con una [chiave API personale](16-api-keys.md). Basta una chiave di **sola
lettura**.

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

La risposta contiene una voce per ogni RCP a cui partecipa. I valori `surplus_w`, `local_share_pct`
e `own_local_w` sono `null` se `tier` è diverso da `exact`. Con il livello `none` anche
`production_w` è `null`. **Verifichi il livello** e non interpreti un valore mancante come zero.
`forecast_next_peak` indica il prossimo intervallo di massima produzione prevista ed è `null` in
assenza di previsioni. Il limite è di 720 richieste all’ora per chiave. Una richiesta ogni 30
secondi è più che sufficiente.

### Lettura dell’eccedenza con Home Assistant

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

Se il valore dell’eccedenza non è esatto, il sensore indica `unknown`. Per avviare automaticamente
la lavatrice o la ricarica dell’auto usi un trigger `numeric_state` sul sensore (ad esempio oltre
2000 W per due minuti) e verifichi che `state_attr('sensor.openzev_surplus', 'tier') == 'exact'`. In
n8n usi un nodo HTTP Request con la stessa intestazione. I gestori e gli utenti con accesso in
lettura possono ottenere le stesse informazioni da un [assistente IA](19-ai-assistants.md) con lo
strumento `live_energy`.

## Dati visualizzati

### Il mio sistema energetico

Nella barra laterale, **Il mio sistema energetico** raccoglie tutti i dati trasmessi dai suoi
dispositivi. Per i gestori e gli utenti con accesso in lettura la pagina si chiama **Energia in
tempo reale**. Mostra l’intera comunità e permette di scegliere un partecipante per consultarne i
dati personali. Il pannello di controllo (**Bilancio energetico** per i gestori) continua a mostrare
i dati ufficiali del gestore di rete e contiene un link che apre questa pagina per lo stesso
periodo.

In alto, **In questo momento** mostra produzione e consumo della comunità misurati dai dispositivi
in tempo reale. Questi dati non sono mai utilizzati per la fatturazione. Se ha collegato una fonte
in tempo reale, vede prima il suo consumo e la sua produzione, con la quota locale, il prelievo e
l’immissione in rete. Seguono **Produzione del RCP**, **Consumo del RCP**, **Disponibile ora** e
**Quota locale**, su un’unica riga o su più righe negli schermi stretti.

Se il consumo del RCP non è noto, l’icona informativa spiega che mancano i consumi degli altri
partecipanti. Se un contatore non trasmette dati, i valori mancanti non vengono stimati. Se la sua
fonte smette di trasmettere, sotto **In questo momento** compare un avviso con un link a **I miei
punti di misura** per controllare il collegamento. Se non ci sono fonti in tempo reale, i gestori
con diritto di scrittura possono aprire le impostazioni dei dati energetici della comunità.
I partecipanti possono collegare una fonte se in questa comunità sono titolari di un punto
di misura idoneo senza fonte in tempo reale. Se la fonte è già collegata,
la verifichi in **I miei punti di misura**.

I gestori e gli utenti con accesso in lettura vedono anche **Valori in tempo reale per punto di
misura**. La tabella, sempre aperta, indica potenza, tempo trascorso dall’ultima lettura e stato di
ogni punto. Sul telefono compare una scheda per punto. Il testo indica la direzione del flusso (*6.2
kW prodotti*, *2.0 kW immessi in rete*) al posto del segno negativo del contatore. Per un punto
di misura comune senza fonte, i gestori con diritto di scrittura possono scegliere **Collega**.
Per un punto personale la pagina indica chi può collegare la fonte.

Più in basso può scegliere **Oggi**, **Domani** (se è disponibile una previsione), **7 giorni** o
**Periodo** (periodo di fatturazione con il consueto selettore). Se nessuno dei suoi contatori
è contrassegnato con **Produzione dietro il contatore**, come partecipante vede **Oggi** e, se
è disponibile la previsione per il giorno successivo, anche **Domani**.

I gestori e gli utenti con accesso in lettura selezionano il partecipante sopra le schede.
Se il gestore è anche partecipante con una fonte collegata o un contatore in tempo reale,
vede dapprima i propri dati. Se il partecipante indicato in un link salvato non è più
nell’elenco, ne scelga un altro per visualizzarne le letture.

Se la comunità non ha fonti per lo storico, i valori in tempo reale o le previsioni, al posto
delle schede e del selettore compaiono solo le istruzioni per collegare una fonte. Quando il gestore
consulta i dati di un’altra persona, il grafico e le note fanno riferimento a quella persona.

In **Oggi** una linea rappresenta il consumo e, per chi ha un impianto fotovoltaico, una seconda
linea rappresenta la produzione. Il tratto continuo mostra lo **storico** fino all’ultima
sincronizzazione, quello tratteggiato i valori **in tempo reale** successivi. Un indicatore segnala
il passaggio. Dove mancano entrambi i valori la linea si interrompe, senza stime. I totali del RCP
nello stesso grafico provengono solo dai dati in tempo reale.

Come in **Domani**, la produzione prevista è rappresentata da una barra per ora. Il picco previsto
della giornata è indicato sopra il grafico. Se i suoi valori sono molto inferiori a quelli del RCP,
la sua linea ha un asse dedicato a destra, indicato nella legenda. Le schede **7 giorni** e
**Periodo** mostrano i dati descritti di seguito. Sugli schermi stretti il grafico settimanale
omette alcune date per mantenere leggibili le altre.

Con una fonte collegata, la scheda **Il suo sistema** mostra produzione, consumo, autoconsumo,
prelievo dalla rete, immissione in rete, **grado di autosufficienza** e **tasso di autoconsumo**,
insieme a un grafico. Sono sempre indicati il periodo e l’origine dei dati. I valori sono
**trasmessi dal suo sistema** e non provengono dalle letture del contatore.

- **Grado di autosufficienza** — quota del consumo che non proviene dalla rete. Si calcola
  sottraendo da uno il rapporto tra prelievo dalla rete e consumo.
- **Tasso di autoconsumo** — quota della produzione consumata direttamente sul posto.

Entrambi gli indicatori si basano esclusivamente sui dati del suo sistema, in modo che numeratore e
denominatore siano misurati con lo stesso metodo. Le letture del contatore servono solo per la
*verifica*.

Nel **Pannello di controllo** apra il grafico **Profilo medio di consumo giornaliero (24 h)**.
Le barre mostrano i valori misurati dal contatore. La linea tratteggiata **Consumo (sistema
proprio)** indica il consumo medio rilevato dal suo sistema per ogni ora del giorno. Una nota sotto
il grafico indica l’origine della linea. Come i due indicatori, la linea compare solo se il periodo
contiene dati sufficienti.

La dicitura **Misurazione dell’eccedenza** spiega l’origine dei dati. Senza una fonte collegata
indica che non è possibile mostrare le percentuali. Con una fonte collegata precisa che il contatore
misura solo l’eccedenza e il prelievo dalla rete, mentre consumo, produzione e percentuali
provengono dal suo sistema.

### Trattini per i dati mancanti

Per impostazione predefinita openZEV mostra le percentuali se dispone di almeno il **95%** delle
letture al quarto d’ora previste. Contano soltanto gli intervalli coperti dalla fonte nel periodo
in cui era titolare del contatore. Sotto questa soglia compare **—** con una spiegazione. I totali
dell’energia rimangono visibili.

### Rapporti e conteggi della comunità

- Nel **Bilancio energetico** del gestore del RCP, la tabella dei partecipanti riporta lo stesso
  grado di autosufficienza, contrassegnato da un’icona informativa. Nelle colonne **Consumo** e
  **Produzione/Immissione** resta il valore del contatore. Se i dati sono sufficienti, sotto
  compare anche il valore dell’impianto personale (**Sistema proprio: x kWh**), anch’esso con
  un’icona informativa. La barra mostra come si ripartisce il consumo misurato dal contatore.
  La percentuale deriva invece dal sistema del partecipante e può differire dalla quota del RCP
  indicata nella barra. Se seleziona un partecipante, nel profilo di 24 ore compare la curva
  del suo sistema. Dalla panoramica può aprire la scheda completa in **Energia in tempo reale**
  (**Il mio sistema energetico** per il partecipante). Se anche il gestore partecipa al RCP,
  la sua riga è contrassegnata con **Lei**. Per annullare la selezione scelga di nuovo la riga.
- Il **Rapporto annuale** riporta il grado di autosufficienza per ciascun partecipante.
  Sia nella panoramica sia nel rapporto annuale, una nota sotto la tabella spiega quali
  valori provengono dai sistemi dei partecipanti.
- Nel PDF del **conteggio annuale** trova il suo grado di autosufficienza per ogni mese con dati
  sufficienti, **—** per gli altri e una nota che precisa la provenienza dei dati dal suo sistema.
- Gli [strumenti degli assistenti IA](19-ai-assistants.md) riportano i due valori come `gross_self_sufficiency_pct` e
  `gross_self_consumption_pct`.

## Previsione di produzione

openZEV stima a che ora si raggiungerà il picco di produzione oggi e domani, secondo l’ora
svizzera. Anche al picco di produzione non è detto che vi sia energia in eccedenza. Le previsioni
non incidono sulla fatturazione.

Per ottenere una previsione occorrono tre elementi.

1. **Falde del tetto**. Nell’elenco dei punti di misura apra il menu del punto di produzione e
   scelga **Falde del tetto**. Se i moduli sono orientati in parte a est e in parte a ovest,
   registri due falde. Per ciascuna indichi la potenza di picco (kWp), l’inclinazione e
   l’orientamento (0° per il sud, 90° per l’ovest, −90° per l’est e 180° per il nord). Usi la
   matita per modificare una falda e il cestino per eliminarla. Prima dell’eliminazione le verrà
   chiesta conferma.
2. **Ubicazione dell’edificio**. Inserisca la latitudine e la longitudine nelle impostazioni
   dell’edificio oppure scelga **Trova dall’indirizzo** per effettuare una [ricerca
   esterna](14-admin-console.md#privacy). Se manca l’ubicazione, la finestra delle falde del tetto
   contiene un link all’edificio.
3. **Fonte delle previsioni**. Sul punto di misura di produzione scelga **Collega la previsione**
   per usare forecast.solar, un servizio pubblico gratuito che non richiede la registrazione.
   openZEV trasmette solo l’ubicazione approssimata al chilometro e, per ciascuna falda, la
   potenza di picco, l’inclinazione e l’orientamento. Se l’impianto è già collegato a Solar
   Manager, può scegliere in alternativa **Usa anche la previsione di Solar Manager**.

Per gli impianti gestiti dal RCP è il gestore a collegare la previsione. Se il contatore è
intestato a un partecipante, spetta a quest’ultimo collegarla. Il gestore inserisce comunque le
falde del tetto e l’ubicazione. Una volta stabilito il collegamento, openZEV recupera la
previsione ogni ora. La scheda **Domani** compare non appena è disponibile una previsione per il
giorno successivo.

## Confronto con il contatore

![Stato della fonte e confronto con le letture del contatore](../screenshots/24-energy-data-status.png)

Dopo ogni sincronizzazione openZEV confronta i dati di immissione e di prelievo del suo impianto
con le letture del contatore del gestore di rete. Il confronto riguarda gli ultimi giorni per cui
sono disponibili entrambi i dati. Si tratta di un semplice controllo. Fanno sempre stato le
letture del contatore e openZEV non corregge alcun valore. Nei dettagli della fonte compaiono le
indicazioni seguenti.

- **Corrisponde al contatore** — lo scarto rientra nella tolleranza, di norma del 10 %.
- **Differisce dal contatore** — lo scarto supera la tolleranza. Verifichi le unità di misura del
  client push. Potrebbe ad esempio aver inviato valori in Wh anziché in kWh.
- **Possibile sfasamento delle marche temporali** — i dati corrispondono meglio alle letture del
  contatore se li si sposta di uno o due quarti d’ora in avanti o indietro. Di solito è stata
  indicata la fine dell’intervallo anziché l’inizio o viceversa.
- **Dati insufficienti per il confronto** — i dati di entrambe le fonti coprono meno di due giorni
  in comune. È possibile, ad esempio, che le letture del contatore non siano ancora state
  importate.

## Apertura di una fonte

In **I miei punti di misura** selezioni una fonte nella scheda del contatore. Se ha almeno due
collegamenti, può anche scegliere **Apri** in **Le mie connessioni**. I dettagli della fonte si
aprono **accanto alle schede**. Un bordo evidenzia la scheda corrispondente. Su uno schermo
stretto i dettagli sostituiscono le schede finché non li chiude con la X o con il pulsante
Indietro del browser. L’indirizzo della pagina include la fonte selezionata. Se ricarica la pagina
o condivide il link, si apre la stessa fonte.

I dettagli comprendono una sezione per ciascun tipo di dati fornito (storico, dati in tempo reale,
previsione). Il pulsante principale è **Sincronizza ora** oppure, se la chiave non funziona più,
**Ricollega**. Dal menu **⋯** può verificare la connessione, sostituire la chiave, emettere un
nuovo token push, attivare o disattivare un tipo di dati, scollegare la fonte, eliminarne i dati o
rimuoverla.

In **Dettagli tecnici** trova l’ID Solar Manager, il prefisso del token push e gli indirizzi a cui inviare i dati.
Il colore segnala solo eventuali problemi, ad esempio se una fonte non trasmette più dati. Se
inserisce una nuova chiave Solar Manager senza salvarla, prima della chiusura le viene chiesta
conferma per evitare di perderla. Quando collega una nuova fonte, i dettagli si aprono
automaticamente.

## Fonti della comunità (gestori)

Per gestire le fonti apra **Impostazioni → Dati energetici**. L’elenco dei punti di misura non
riporta questi dati. La scheda elenca tutte le fonti della comunità a partire dal punto di
allacciamento alla rete e indica chi ne è titolare e quali dati fornisce. Se una fonte non
trasmette più dati o segnala un errore, compare una spiegazione in rosso. Se funziona regolarmente
non compare alcun colore particolare. Selezioni una fonte per aprirne i dettagli accanto all’elenco.

Se i dati in tempo reale sono attivi ed è disponibile un collegamento, i gestori con
diritto di scrittura possono scegliere **Collega una fonte**. Per un punto di misura
di cui è titolare, apra **I miei punti di misura**.

La scheda compare solo quando la funzione è attiva. Se è disattivata, nelle impostazioni della
comunità restano sei schede. Solo un amministratore della piattaforma può attivare la funzione in
**Piattaforma → Impostazioni → Funzioni**.

- **Fonti gestite dalla comunità.** Scelga **Collega una fonte**. Se c’è un solo punto
  disponibile, lo vede direttamente. Se ce ne sono diversi, selezioni il punto di
  allacciamento alla rete o un punto di misura senza titolare individuale, ad esempio
  il contatore delle parti comuni. Scelga poi, in base alla disponibilità, i dati in
  tempo reale o la previsione di produzione. Se nel frattempo un altro gestore ha
  collegato la fonte, scelga **Indietro** per vedere le opzioni rimaste. Per una nuova
  fonte push, copi il token prima di scegliere **Fatto**. Il token compare una sola volta.
  Dispone delle stesse azioni di un partecipante sulla propria fonte.
- **Fonti dei partecipanti.** Può consultare lo stato di una fonte, disattivarla o riattivarla,
  eliminarne i dati o rimuoverla. Non può verificare il collegamento, sostituire la chiave o
  emettere un nuovo token push. Tramite l’API i gestori possono anche scollegare la fonte.
  L’operazione elimina la chiave o il token memorizzati e conserva le letture. Se il contatore
  è intestato a lei, i dettagli rimandano a **I miei punti di misura**.
- **Utenti con accesso in lettura.** Possono consultare l’elenco e lo stato delle fonti, senza
  apportare modifiche.

## Scollegamento, eliminazione e rimozione

| Azione | Interrompe la ricezione di nuovi dati | Elimina i dati | Mantiene il collegamento |
|---|---|---|---|
| **Scollega** | sì | no, i dati restano disponibili per le statistiche | no, elimina la chiave e il token |
| **Elimina i dati** | no | sì, tutte le letture | sì |
| **Rimuovi la fonte** | sì | sì, tutte le letture | no |

Ogni azione richiede conferma. Se sono disponibili più azioni, le trova in fondo al menu **⋯**
nei dettagli della fonte. Se è disponibile solo **Rimuovi la fonte**, compare un pulsante separato.

Non può eliminare un partecipante con una fonte ancora collegata. La [rimozione dei dati di
contatto dopo l’uscita](03-participant-management.md#rimozione-dei-dati-di-contatto-dopo-luscita)
scollega le fonti del partecipante e ne conserva le letture. Non è più possibile ricollegarle né
emettere nuovi token push. I gestori possono ancora eliminare i dati o rimuovere le singole fonti.
Il contatore e le assegnazioni precedenti restano registrati.

## Risoluzione dei problemi

**Sul mio punto di misura non compare il pulsante per collegare una fonte.** Verifichi che il
punto di misura sia intestato a lei. Una quota di un contatore comune non basta. Chieda
all’amministratore di controllare `supplementary_energy_data_enabled` e, per i dati **in tempo
reale** e le **previsioni**, anche `live_energy_data_enabled`. Per lo **storico**
(produzione e autosufficienza) chieda al gestore del RCP di attivare anche *Produzione dietro
il contatore*. Solo un gestore può farlo, come indicato sotto i contatori in **I miei punti di
misura**. Per i contatori senza titolare individuale il gestore collega la fonte in
**Impostazioni → Dati energetici**.

**Durante il collegamento Solar Manager non accetta la chiave.** Verifichi la chiave e l’ID di Solar Manager.
Usi l’ID del suo impianto, diverso dal nome utente.

**Per i dati in tempo reale di Solar Manager compare «Nessun dato».** I valori vengono recuperati
solo mentre qualcuno tiene aperta la pagina dei dati in tempo reale. La apra e attenda mezzo
minuto. Se compare **Riconnessione necessaria**, la chiave non è più valida né per lo storico
né per i dati in tempo reale. Scelga **Ricollega** e inserisca una nuova chiave. Con **Verifica la connessione**
può controllare il collegamento leggendo il valore attuale della potenza.

**L’endpoint per i dati in tempo reale risponde con `429`.** Sta inviando dati a intervalli
inferiori a 5 secondi o da più script con lo stesso token. Li invii da un solo punto ogni
10 secondi. Il codice `403` indica che la fonte è disattivata o che il contatore non è più
intestato a lei. Il codice `400` con l’indicazione *oltre 60 secondi* segnala che l’orologio del
dispositivo non è regolato correttamente.

**Il server non può salvare la chiave.** L’amministratore della piattaforma non ha configurato
la chiave di cifratura per le integrazioni (`INTEGRATION_ENCRYPTION_KEYS`). L’invio tramite push
e l’importazione di file restano disponibili.

**Al posto della percentuale compare un trattino.** Controlli il *Periodo coperto* nei dettagli
della fonte. Se mancano letture, usi **Sincronizza ora** o **Importa CSV** per colmare le lacune.

**Con «Sincronizza ora» compare un invito ad attendere.** Può avviare una sincronizzazione
manuale ogni cinque minuti. La sincronizzazione automatica oraria prosegue comunque.

## Passi successivi

- [Punti di misura](04-metering-points.md) — indicare la produzione dietro il contatore
- [Analisi dei dati di misura](06-metering-analysis.md) — grafici e qualità dei dati
- [Ruoli e autorizzazioni](11-roles-and-permissions.md)
