# Chiavi API

Usi una chiave API per chiamare openZEV da uno script senza memorizzare la password o aggiornare un
token di sessione. Ogni chiave ha il proprio nome nel registro di audit e può essere revocata in
modo indipendente.

![Scheda chiavi API dell’account](../screenshots/16c-account-api-keys.png)

!!! note "Token e chiavi"
    In **Account → Token e chiavi** trova le chiavi API, i [token del flusso
    prezzi](23-price-feed.md), i [token di analisi](21-analytics-and-grafana.md#token-di-analisi) e
    i [token per i dati energetici](20-energy-data.md#invio-diretto-dei-dati-push-o-file). Qui può
    controllare le autorizzazioni, l’ultimo utilizzo e la scadenza oppure revocare una credenziale.
    Selezioni un tipo per filtrare l’elenco. **Tutti** o **Cancella filtro** ripristinano l’elenco
    completo.

## Creazione di una chiave

1. Apra **Account → Token e chiavi**.
2. Scelga **Nuova chiave API**.
3. Assegni alla chiave un nome che identifichi lo script o l’attività, ad esempio
   `nightly consumption export`.
4. Scelga la scadenza. La durata predefinita è di un anno.
5. Se lo script legge soltanto i dati, selezioni **Chiave di sola lettura** (si veda sotto).
6. Scelga **Crea chiave**.
7. Confermi la sua identità con una passkey esistente o con la password e l’eventuale secondo fattore.

La chiave è mostrata **una volta**:

```text
ozv_3f9a1c04b7e2_kR8vN2pQ...
```

La copi subito. openZEV conserva solo un hash e non può più mostrarla. Se la perde, la revochi e ne
crei una nuova.

## Uso di una chiave

Invii la chiave nell’intestazione `Authorization` con lo schema `Api-Key`.

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
     https://your-openzev.example.com/api/v1/zev/zevs/
```

Questo esempio completo mostra come elencare i RCP a cui ha accesso e le fatture di uno di essi.

```bash
#!/usr/bin/env bash
set -euo pipefail

OPENZEV_URL="https://your-openzev.example.com"
OPENZEV_KEY="ozv_3f9a1c04b7e2_kR8vN2pQ..."

api() {
  curl -sS -H "Authorization: Api-Key ${OPENZEV_KEY}" "${OPENZEV_URL}/api/v1/$1"
}

# A quali RCP ha accesso questa chiave?
api "zev/zevs/" | jq -r '.results[] | "\(.id)  \(.name)"'

# Fatture di un solo RCP
ZEV_ID=$(api "zev/zevs/" | jq -r '.results[0].id')
api "invoices/invoices/" \
  | jq -r --arg zev "$ZEV_ID" \
      '.results[] | select(.zev == $zev) | "\(.invoice_number)  \(.status)  CHF \(.total_chf)"'
```

Nell’esempio il filtro si applica in `jq`. Gli endpoint che restituiscono elenchi includono tutti i
dati a cui il suo account ha accesso e **ignorano i parametri di ricerca sconosciuti** senza
segnalare errori. Un parametro come `?zev_id=...` può quindi sembrare valido anche se i risultati
non sono filtrati. Applichi i filtri sul client o limiti i risultati tramite la paginazione.

Le risposte sono suddivise in pagine di 50 elementi (`count`, `next`, `previous`, `results`). Per
ottenere i risultati successivi segua `next`.

Anche un assistente IA legge i dati di openZEV con una chiave API. Se desidera porre domande su un
RCP tramite Claude, Cursor o n8n, consulti [Collegamento di un assistente IA](19-ai-assistants.md).

Per i grafici, [Analisi e Grafana](21-analytics-and-grafana.md) descrive l’endpoint di sola lettura
e i token di analisi. Grazie ai loro diritti più limitati, questi token sono particolarmente adatti
a una dashboard.

## Ricerca degli endpoint

Lo schema OpenAPI della sua installazione, disponibile in `/api/schema/`, elenca gli endpoint e i
campi delle richieste e delle risposte. È generato dal codice e non include alcuni filtri e
contenuti delle risposte. Per consultarlo non occorre una chiave. Lo scarichi in formato JSON. Senza
`?format=json` riceve YAML.

```bash
curl -fsS -o openzev-schema.json \
     "https://your-openzev.example.com/api/schema/?format=json"

# Elenco di tutti gli endpoint
jq -r '.paths | to_entries[] | .key as $path | .value | keys[]
       | ascii_upcase + " " + $path' openzev-schema.json
```

Per esaminare i campi e provare le chiamate, importi il file sul suo computer in un client API
compatibile con OpenAPI 3.0. Imposti come URL di base l’indirizzo dell’installazione, ad esempio
`https://your-openzev.example.com`. Il file non specifica un server e i percorsi includono già
`/api/v1/`. Non incolli mai una chiave in un sito web per la visualizzazione degli schemi o in
Swagger UI, se abilitato. Questi strumenti possono eseguire script di terzi.

## Possibilità e limiti di una chiave

Ogni chiave **ha i diritti del suo account**. La chiave di un partecipante consente di consultare
solo i dati di quel partecipante. Quella di un gestore dà accesso ai RCP che può consultare. Creare
una chiave non conferisce mai diritti supplementari.

### Chiavi di sola lettura

Con una chiave di sola lettura, l’API REST rifiuta `POST`, `PUT`, `PATCH` e `DELETE`
(`403 This API key is read-only.`). L’[endpoint MCP](19-ai-assistants.md) accetta `POST` anche con
una chiave di sola lettura, perché tutti i suoi strumenti si limitano a leggere i dati.

Anche una chiave di sola lettura permette di consultare nomi, indirizzi postali ed e-mail e profili
di consumo dei partecipanti a cui ha accesso il suo account. La protegga con la stessa cura con cui
protegge un’esportazione di questi dati.

### Endpoint inaccessibili con una chiave

Gli endpoint seguenti rifiutano l’autenticazione tramite chiave API indipendentemente dal ruolo.
Restituiscono `403` con il messaggio `This endpoint cannot be used with an API key. Sign in
instead.`

| Endpoint | Motivo |
| --- | --- |
| `auth/token/refresh/` | Una chiave non deve poter essere trasformata in una sessione del browser |
| `auth/me/change-password/`, `auth/me/set-initial-password/`, `auth/me/reset-password/` | Chi ottenesse la chiave potrebbe impedire l’accesso al titolare dell’account |
| `auth/me/` (PATCH), `auth/me/email-change/` | Cambiando l’indirizzo e-mail dell’account si trasferisce anche il recupero della password |
| `auth/me/sessions/revoke/`, `auth/users/<id>/revoke-sessions/` | Una chiave non deve poter chiudere le sessioni del titolare |
| Scrittura su `auth/users/`, `auth/users/<id>/impersonate/` | La chiave di un amministratore non permette di assumere l’identità di un altro utente |
| `auth/me/api-keys/` | Se con una chiave se ne potessero creare altre, revocare una chiave compromessa non servirebbe |
| `auth/me/reauth/` | La conferma richiede una persona che abbia effettuato l’accesso e disponga di una credenziale esistente |

Il principio è che una chiave non può intervenire su credenziali o sessioni. Così una chiave
compromessa può essere revocata senza che chi ne è entrato in possesso possa appropriarsi
definitivamente dell’account.

Una chiave di scrittura di un amministratore consente di usare `zev/zevs/create-with-owner/`
con un account esistente. La creazione di un **nuovo account** restituisce `403 reauth_unavailable`.
Acceda come amministratore e completi la procedura guidata nel browser.

Alcune operazioni di lettura restano disponibili. `GET auth/me/` funziona con qualsiasi chiave.
`GET auth/users/` elenca gli utenti dell’intera istanza ed è consentito solo con la chiave di un
amministratore.

## Limiti di richieste

Per impostazione predefinita, per ogni chiave sono consentite **600 richieste all’ora**. L’amministratore può configurare questo
limite con `API_KEY_THROTTLE_RATE`. Se lo supera, riceve HTTP 429 con `"code": "throttled"` e un
messaggio esplicativo nel campo `detail`.

Questo limite generale vale per ogni chiave. L’elenco degli eventi di audit e l’esportazione JSON
hanno un limite separato, di norma pari a 60 richieste al minuto per account, condiviso tra tutte le chiavi e le
sessioni del browser dell’account (`AUDIT_LIST_THROTTLE_RATE`). Alle sessioni del browser non si
applica il limite generale per chiave. Gli endpoint per accesso, registrazione, rinnovo, verifica,
accesso OAuth e scambio OAuth hanno limiti specifici per indirizzo IP (impostazioni
`AUTH_*_THROTTLE_RATE`).

Se il server può stimare il tempo di attesa, l’intestazione `Retry-After` e `params.wait_seconds`
indicano lo stesso numero di secondi. Attenda questo intervallo prima di riprovare. Se mancano
entrambi, usi il normale intervallo previsto dallo script.

## Scadenza

Nell’elenco delle chiavi vede la data di scadenza di ciascuna chiave. Negli ultimi 14 giorni
compare **In scadenza**. Come per una chiave revocata, se usa una chiave scaduta riceve `401`.

Non è previsto il rinnovo automatico. Per evitare interruzioni crei prima una nuova chiave, aggiorni
lo script e solo allora revochi la vecchia chiave.

## Revoca di una chiave

Scelga **Revoca** accanto alla chiave. La revoca ha effetto dalla **richiesta successiva**. Poiché
non viene usata una cache, non c’è alcun periodo in cui la chiave revocata rimane valida.

Revochi la chiave nei casi seguenti.

- Lo script che la usa non è più in servizio.
- La chiave potrebbe essere stata divulgata, ad esempio in un repository, in una segnalazione di
  errore o in una chat.
- Una persona che aveva accesso alla chiave lascia l’organizzazione.

La revoca è irreversibile. Qualsiasi script che usa ancora la chiave riceve subito `401`. Prima di
revocarla verifichi quindi dove viene usata. Nei dettagli della chiave controlli la data
dell’ultimo utilizzo o l’indicazione «nessun utilizzo».

### Revoca da parte di un amministratore

In **Piattaforma → Account → Token e chiavi** (`/admin/accounts/tokens`) gli amministratori possono
consultare titolare, prefisso, ambito, ultimo utilizzo e scadenza di ogni chiave e revocarla. Nel
registro di audit figurano la chiave e l’amministratore che l’ha revocata. Solo lei può creare una
chiave per il suo account in **Account → Token e chiavi**. La chiave può restare valida dopo la fine
di una sessione. Le richieste sono attribuite al suo account.

### Il cambio di password non revoca le chiavi

La modifica della password chiude le altre sessioni del browser. Le chiavi API sono credenziali
separate e restano valide, così le automazioni continuano a funzionare anche dopo un normale cambio
di password. Se però cambia la password **perché sospetta che il suo account sia stato
compromesso**, revochi anche le chiavi. Il solo cambio di password non impedisce a chi le possiede
di accedere.

## Registro di audit

Il registro di audit indica **Chiave API** come origine della richiesta e riporta il nome della
chiave. Anche dopo la revoca può risalire alle azioni eseguite con quella chiave.

## Risoluzione dei problemi

| Sintomo | Causa |
| --- | --- |
| `401 Invalid or expired API key.` | La chiave è errata, revocata, scaduta o incompleta, oppure l’account del titolare è disattivato. Il messaggio è volutamente identico in tutti questi casi. |
| `403 This API key is read-only.` | La chiave è di sola lettura e la richiesta è diversa da `GET`/`HEAD`/`OPTIONS`. Crei una nuova chiave senza selezionare l’opzione di sola lettura. |
| `403 This endpoint cannot be used with an API key.` | Consulti [Endpoint inaccessibili con una chiave](#endpoint-inaccessibili-con-una-chiave). |
| `429 Request was throttled.` | Ha superato il limite orario della chiave o, per gli eventi di audit, il limite al minuto dell’account. Attenda il tempo indicato da `Retry-After` o riduca la frequenza delle richieste dello script. |
| `401` su una chiave che ha funzionato ieri | Controlli la scadenza. Se i diritti o i requisiti di accesso sono cambiati, acceda con due fattori, sostituisca le chiavi contrassegnate e aggiorni lo script. |

## Indicazioni di sicurezza

- **Protegga la chiave come una password.** La conservi in una variabile d’ambiente o in un sistema
  di gestione dei segreti. Non la inserisca mai in un file incluso nel repository. Il prefisso
  `ozv_` consente agli strumenti di rilevamento dei segreti di riconoscere le chiavi divulgate per
  errore.
- **Usi una chiave per ogni attività.** Così può revocare una chiave compromessa senza interrompere
  le altre attività e il registro di audit indica quale script ha eseguito ogni operazione.
- **Preferisca la sola lettura** se lo script deve soltanto leggere i dati.
- **Imposti una scadenza** per disattivare automaticamente le credenziali inutilizzate.
