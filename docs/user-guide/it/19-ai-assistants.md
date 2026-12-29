# Collegamento di un assistente IA

Con il [Model Context Protocol](https://modelcontextprotocol.io) (MCP) può chiedere a un
assistente IA se ci sono tutti i dati necessari per la fatturazione, che cosa è cambiato in una
fattura o perché un’importazione non è riuscita. openZEV accetta richieste in sola lettura da
client come Claude Code, Claude Desktop, Codex, Cursor e n8n. Gli strumenti rispettano i diritti
di accesso alla comunità. openZEV annota ogni chiamata nel registro di audit.

## Nota sulla protezione dei dati

L’assistente può trasmettere al fornitore del modello i nomi dei partecipanti, i consumi, gli
importi delle fatture e la cronologia degli eventi, anche al di fuori della Svizzera. Prima di
attivare MCP o condividere una chiave, verifichi dove il fornitore tratta i dati e se la comunità
acconsente a questo utilizzo.

## Attivazione

La funzione è disattivata per impostazione predefinita. Se è amministratore, può attivarla come
segue.

1. Apra **Piattaforma → Impostazioni → Funzioni**.
2. Attivi `mcp_server_enabled`.

Finché la funzione è disattivata, l’endpoint MCP risponde con `404` a chiunque, anche dopo
l’autenticazione.

## Creazione di una chiave per l’assistente

1. Apra **Account → Token e chiavi → Nuova chiave API**.
2. Assegni alla chiave un nome descrittivo, ad esempio `claude-code-mcp`, e imposti una scadenza.
3. Selezioni **Chiave di sola lettura**. Potrà usare tutti gli strumenti MCP limitando al contempo i
   diritti della chiave nel resto dell’API.
4. Scelga **Crea chiave** e copi il valore. openZEV lo mostra una sola volta.

Possono usare l’endpoint MCP gli amministratori, i gestori e gli utenti con accesso in lettura. Se
la chiave appartiene a un account con il solo ruolo di partecipante, openZEV risponde con `403`.

## Collegamento di un client

L’endpoint `https://<your-openzev-host>/api/v1/mcp/` usa il trasporto *Streamable HTTP* di MCP.
Invii la chiave come token Bearer.

### Claude Code

```bash
claude mcp add --transport http openzev \
  https://your-openzev.example.com/api/v1/mcp/ \
  --header "Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
```

### Configurazione generica di un client MCP

La maggior parte dei client desktop (Claude Desktop tramite un bridge locale da HTTP a stdio, Cursor
ecc.) accetta un blocco JSON con il nome del server.

```json
{
  "mcpServers": {
    "openzev": {
      "url": "https://your-openzev.example.com/api/v1/mcp/",
      "headers": {
        "Authorization": "Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
      }
    }
  }
}
```

### n8n

Aggiunga un nodo **MCP Client** e imposti **Endpoint** su
`https://your-openzev.example.com/api/v1/mcp/`. In **Authentication** scelga l’autenticazione
tramite intestazione HTTP, ad esempio `Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ...`.

## Esempi di domande

Formuli la domanda con parole sue. L’assistente ha a disposizione gli strumenti seguenti.

| Strumento | Domande ed esempi d’uso |
| --- | --- |
| `list_zevs` | Quali RCP posso vedere? È la prima chiamata da fare per ottenere l’ID di un RCP. |
| `list_participants` | Chi fa parte di questo RCP, da quando e con quali punti di misura? Solo nomi e date, senza e-mail, telefono, indirizzo o IBAN. |
| `period_readiness` | Si può fatturare questo periodo? Che cosa lo impedisce? |
| `find_invoices` | Quali fatture corrispondono al partecipante, al periodo o allo stato indicato? |
| `explain_invoice` | Quali sono le singole voci della fattura e come sono cambiate rispetto alla fattura precedente del partecipante? |
| `import_triage` | Come sono andate le ultime importazioni di dati di misura? Quali errori si sono verificati? |
| `consumption_summary` | Quali sono i consumi, la produzione e l’autoconsumo nel periodo scelto, per mese, giorno o ora? Il dettaglio orario è disponibile per un massimo di una settimana. Per l’intero RCP sono indicati anche il consumo di ciascun partecipante e la quota coperta dall’energia del RCP. |
| `consumption_profile` | In una giornata tipo, quanta energia consuma il partecipante in ciascuna ora e quanta ne forniscono gli impianti fotovoltaici del RCP? |
| `data_gaps` | Per quali punti di misura e per quali intervalli mancano letture? |
| `live_energy` | Quanto produce e consuma il RCP in questo momento? Qual è la potenza in eccesso in questo momento, se disponibile? Quali punti di misura trasmettono dati e quando è previsto il picco di produzione? Solo con dati energetici in tempo reale attivi, a titolo indicativo e mai per la fatturazione. |
| `audit_query` | Chi ha fatto cosa e quando? |

Provi a chiedere «Si può fatturare il secondo trimestre per il RCP Sonnenhof?», «Perché l’importo
della fattura OZV-00013 è aumentato rispetto al trimestre scorso?» o «Per quali contatori ci sono
lacune negli ultimi 30 giorni?».

## Limiti

- **Solo lettura.** L’assistente non può modificare i record, approvare o inviare fatture.
- **Consumi aggregati.** Gli strumenti raggruppano le letture per mese, giorno o ora. I risultati
  orari coprono al massimo una settimana. Non sono disponibili letture al quarto d’ora.
- **Chiave API richiesta.** I client devono poter trasmettere una chiave API nell’intestazione
  `Authorization` (`Bearer` o `Api-Key`). I client che supportano solo OAuth non possono
  connettersi.
- **Numero di risultati limitato.** La ricerca delle fatture per nome esamina le 500 fatture
  più recenti. Per trovare fatture più vecchie, restringa il periodo o specifichi l’ID del
  partecipante. Per le importazioni l’assistente esamina le 250 importazioni più recenti tra tutte
  le comunità a cui ha accesso. Se i conteggi sono parziali, controlli la
  [cronologia delle importazioni](05-metering-import.md) anche se non sono emersi problemi.

## Revoca dell’accesso

Scelga **Account → Token e chiavi → Revoca**. Già alla richiesta successiva l’assistente non avrà
più accesso ai dati. [Anche un amministratore può revocare la
chiave](16-api-keys.md#revoca-da-parte-di-un-amministratore).

## Registro di audit

openZEV registra lo strumento, gli argomenti, il prefisso della chiave e, se disponibile, la
comunità. Nel registro di audit della piattaforma cerchi **Richiesta dell’assistente IA** con
origine **Assistente IA**. Gli amministratori possono filtrare per `mcp.tool.call` in **Filtri
tecnici**. Può anche chiedere all’assistente di consultare il registro con `audit_query`.

## Risoluzione dei problemi

| Sintomo | Causa |
| --- | --- |
| `404` sull’endpoint | Chieda a un amministratore di controllare `mcp_server_enabled`. |
| `401` | Chiave mancante, sbagliata, revocata o scaduta. Le cause sono le stesse delle altre chiavi API. Si veda [Chiavi API → Risoluzione dei problemi](16-api-keys.md#risoluzione-dei-problemi). |
| `403` | L’account associato alla chiave non ha diritti di gestione o consultazione in nessuna comunità (ad esempio è solo un partecipante) o l’accesso è stato revocato. Possono usare MCP solo gli amministratori, i gestori e gli utenti con accesso in lettura. |
| L’assistente segnala l’errore «Permission denied» (autorizzazione negata) o «not found» (elemento non trovato) | Verifichi l’ID della comunità o della fattura e i suoi diritti di accesso alla comunità. |
| Le risposte sembrano poco aggiornate | Chieda all’assistente di richiamare lo strumento. MCP legge sempre i dati in tempo reale, senza usare una cache. |
