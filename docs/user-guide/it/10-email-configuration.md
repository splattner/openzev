# Configurazione della posta elettronica

## Panoramica delle e-mail

openZEV invia le e-mail di fatturazione in background. Ogni comunità può personalizzare l’oggetto e
il testo. openZEV registra i tentativi di invio e gli errori. Se l’invio non riesce, riprova
automaticamente fino a tre volte.

![Invii per e-mail e relativi tentativi](../screenshots/08e-billing-emails.png)

## Configurazione SMTP (variabili d’ambiente)

La configurazione SMTP avviene esclusivamente tramite variabili d’ambiente nel file `.env` o
nell’ambiente Docker. Queste impostazioni non sono disponibili nelle pagine di amministrazione.

### Variabili obbligatorie

| Variabile | Funzione | Esempio |
| --- | --- | --- |
| `EMAIL_BACKEND` | Classe del backend di posta elettronica di Django | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST` | Nome host del server SMTP | `smtp.gmail.com` |
| `EMAIL_PORT` | Porta del server SMTP | `587` |
| `EMAIL_USE_TLS` | Attivazione della cifratura TLS | `True` |
| `EMAIL_HOST_USER` | Nome utente di autenticazione SMTP | `your-email@gmail.com` |
| `EMAIL_HOST_PASSWORD` | Password di autenticazione SMTP o token dell’app | `app-specific-password` |
| `DEFAULT_FROM_EMAIL` | Indirizzo mittente per tutte le e-mail in uscita | `openzev@example.com` |
| `EMAIL_TIMEOUT` | Tempo di attesa della risposta del server SMTP in secondi (facoltativo) | `20` |

### Sviluppo e produzione

| Ambiente | Valore di `EMAIL_BACKEND` | Effetto |
| --- | --- | --- |
| Sviluppo | `django.core.mail.backends.console.EmailBackend` | Scrive i messaggi nella console e nei log senza inviarli |
| Produzione | `django.core.mail.backends.smtp.EmailBackend` | Invia le e-mail tramite il server SMTP configurato |

Esempio `.env` per la produzione:

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=openzev@example.com
```

Con `DEBUG=False`, `manage.py check` rifiuta il backend della console e le configurazioni SMTP prive
di `EMAIL_HOST` o `DEFAULT_FROM_EMAIL`. Il modello per la produzione include queste variabili per
evitare che le e-mail finiscano nei log dei container senza che nessuno se ne accorga.

Dopo aver modificato le impostazioni della posta elettronica ricrei i servizi che inviano e-mail. Se
usa una release, esegua il comando nella cartella del file Compose scaricato. Se crea le immagini
dai sorgenti, lo esegua dalla cartella principale del repository.

| Stack | File ambiente | Comando |
| --- | --- | --- |
| Release | `.env` | `docker compose up -d app worker` |
| Immagine fullstack dai sorgenti | `backend/.env` | `docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d app worker` |
| Frontend e backend separati | `backend/.env` | `docker compose up -d backend worker` |

Per una build fullstack senza file di override, ometta `-f docker-compose.override.yml`.

Lo stack di sviluppo usa il backend della console. Legga i messaggi nei log del backend e dei worker
con `docker compose -f docker-compose.dev.yml logs backend worker`. Non inserisca le credenziali
SMTP nel file di esempio incluso nel repository.

### Avvisi per il gestore dell’istanza

Su ogni worker imposti `JOB_FAILURE_ALERT_EMAIL=operations@example.org` indicando una casella
riservata ai gestori dell’installazione. Lasci il campo vuoto per disattivare gli [avvisi sulle
attività critiche](14-admin-console.md#avvisi-sulle-attività-critiche) come previsto
dall’impostazione predefinita. Dopo ogni modifica ricrei tutti i worker. Se il valore non è valido o
contiene più indirizzi, nei log di avvio compare un avviso.

Per evitare doppioni, usi su tutti i worker la stessa banca dati della cache Valkey e lo stesso
prefisso delle chiavi. Gli avvisi usano il backend di posta indicato sopra e un testo fisso
indipendente dai modelli della comunità.

## Modelli di e-mail

I gestori personalizzano le e-mail di fatturazione sotto **Impostazioni del RCP → Documenti ed
e-mail**.

![Impostazioni per documenti ed e-mail](../screenshots/06c-zev-documents-settings.png)

Gli amministratori definiscono i modelli predefiniti in **Piattaforma → Modelli → Modelli e-mail**.
Gli altri sette modelli valgono per tutta la piattaforma e riguardano gli inviti ai partecipanti,
la verifica dell’indirizzo e-mail, i link di accesso richiesti dalla fattura, gli inviti al team,
gli inviti e gli avvisi di accesso alla comunità e la consegna dei documenti. Per i segnaposto
consulti [Modelli di e-mail](14-admin-console.md#modelli-di-e-mail).

### Campi del modello

| Campo | Funzione | Valore predefinito |
| --- | --- | --- |
| **Oggetto** | Oggetto dell’e-mail | `Fattura {invoice_number} – {zev_name}` (nella lingua di fatturazione della comunità, si veda sotto) |
| **Messaggio** | Testo dell’e-mail | Si veda il modello predefinito qui sotto |

Può impostare separatamente l’oggetto e il testo del messaggio. Con **Personalizza** parte dal testo
della piattaforma. Con **Usa lo standard della piattaforma** la personalizzazione viene rimossa al
salvataggio.

Una personalizzazione salvata ha la precedenza anche quando coincide con il testo predefinito. Le
modifiche successive del modello della piattaforma si applicano solo ai campi ereditati. **Scarta**
ripristina il testo salvato o l’anteprima del testo ereditato.

### Variabili del modello

Usi i segnaposto per personalizzare le e-mail:

| Segnaposto | Sostituito con | Esempio |
| --- | --- | --- |
| `{invoice_number}` | Numero di fattura | `INV-2026-001` |
| `{zev_name}` | Nome della comunità RCP | `Solar Cooperative` |
| `{participant_name}` | Nome completo del partecipante | `Alice Mueller` |
| `{period_start}` | Data iniziale del periodo di fatturazione nel formato regionale | `01.01.2026` |
| `{period_end}` | Data finale del periodo di fatturazione nel formato regionale | `31.01.2026` |
| `{due_date}` | Scadenza del pagamento nel formato regionale, vuota se non impostata | `14.02.2026` |
| `{total_chf}` | Totale della fattura in CHF | `123.45` |
| `{amount_due_chf}` | Importo ancora da pagare in CHF: il totale meno qualsiasi nota di credito applicata | `98.45` |
| `{inbox_url}` | Link alla pagina **I miei documenti** del partecipante; vuoto quando il partecipante non ha un account | `https://app.example.com/me/documents` |

### Modello predefinito

Il testo predefinito segue la **lingua della fattura** scelta nella scheda **Fatturazione e
pagamento** della comunità (tedesco, francese, italiano o inglese). **Usa lo standard della
piattaforma** mostra il testo in quella lingua. Un testo personalizzato salvato da lei o da un
amministratore vale invece per tutte le lingue, senza traduzione automatica. Ecco il modello
italiano.

**Oggetto:**
```
Fattura {invoice_number} – {zev_name}
```

**Messaggio:**
```
Buongiorno {participant_name},

In allegato trova la sua fattura energetica per il periodo dal {period_start} al {period_end}.

Importo da pagare: CHF {amount_due_chf}

Cordiali saluti,
{zev_name}
```

Se un segnaposto non è valido (errore di battitura o variabile non supportata), il sistema registra
un avviso e usa il modello predefinito.

Usi nomi semplici per i segnaposto. Le espressioni con attributi o indici sono rifiutate. Ogni
modello può contenere fino a 20’000 caratteri. La larghezza e la precisione del formato possono
avere al massimo quattro cifre e un valore non superiore a 1’000. Anche il superamento di questi
limiti comporta il ripristino del testo predefinito, separatamente per l’oggetto e per il messaggio.
La lunghezza totale del risultato può essere maggiore, ad esempio se si ripete una variabile.

## Avvisi sulle letture mancanti

Avvii il servizio di pianificazione e il worker, configuri SMTP e imposti `FRONTEND_URL`
sull’indirizzo pubblico dell’applicazione affinché i link aprano **Qualità dei dati**.
Ogni gestore attivo può [scegliere per ciascuna comunità](06-metering-analysis.md#avvisi-per-i-gestori)
se ricevere gli avvisi anche per e-mail.
Il testo è fisso e il messaggio viene inviato solo all’indirizzo e-mail dell’account del gestore.
openZEV tenta l’invio una sola volta. Se l’invio non riesce, la notifica resta visibile nella campanella.

## Invio delle fatture

Quando [invia una fattura approvata](09-invoice-management.md#invio-delle-fatture-per-e-mail),
openZEV crea una voce con stato `pending` nel registro delle e-mail e mette in coda destinatario e
fattura per un worker Celery.

### Procedura di invio

1. Il worker genera il PDF se necessario. Per ogni campo cerca dapprima il testo personalizzato
   della comunità, poi quello della piattaforma e infine il testo integrato in openZEV.
2. Allega `invoice_<number>.pdf` e invia il messaggio tramite SMTP.
3. Quando il server accetta il messaggio, openZEV registra l’ora dell’invio e porta la fattura
   approvata allo stato **Inviata**. Se il server rifiuta il messaggio o non è
   raggiungibile, openZEV registra l’errore e [riprova automaticamente](#nuovi-tentativi-di-invio).
   Se la risposta del server va persa, [l’esito della consegna è
   sconosciuto](#esito-della-consegna-sconosciuto).

## Stato di consegna delle e-mail

| Stato | Significato | Azione |
| --- | --- | --- |
| **In attesa** | Messaggio in coda o in corso di invio | Attenda l’aggiornamento dello stato |
| **Inviato** | Il server SMTP ha accettato il messaggio | Se l’e-mail non è arrivata, controlli i filtri antispam |
| **Fallito** | Il server di posta ha rifiutato l’e-mail o non era raggiungibile oppure l’invio non è iniziato | Controlli l’errore, riprovi o corregga l’indirizzo e-mail del destinatario |
| **Consegna incerta** | L’invio si è interrotto e l’e-mail potrebbe essere arrivata | [Come procedere](#esito-della-consegna-sconosciuto) |

Se visualizza le fatture interessate tramite l’avviso, cambia solo il filtro per stato.
Nessuna e-mail viene inviata di nuovo.

### Cronologia delle e-mail

Scelga **Mostra cronologia** in **Fatturazione → E-mail** o **Mostra cronologia e-mail** sulla [riga
della fattura](09-invoice-management.md#cronologia-delle-e-mail). Per ogni tentativo sono indicati
il destinatario, l’oggetto, l’ora, lo stato e l’eventuale errore.

In **Fatturazione → E-mail → Mostra cronologia**, i gestori e gli amministratori con diritti di
scrittura possono ripetere l’invio di una fattura approvata, inviata o pagata solo se l’ultimo
tentativo non è riuscito. **Rispedisci** utilizza l’indirizzo originale e non è disponibile se
l’indirizzo è stato rimosso o i dati del partecipante sono stati anonimizzati.

## Gestione degli errori di invio

### Invio non riuscito o e-mail non ricevuta

Apra **Fatturazione → E-mail → Mostra cronologia** e controlli l’ultimo tentativo. Confronti il
destinatario con l’indirizzo in [Partecipanti](03-participant-management.md).

- **Indirizzo corretto, invio non riuscito.** Attenda la fine dei [tentativi
  automatici](#nuovi-tentativi-di-invio), quindi scelga **Rispedisci** per inviare allo stesso
  indirizzo. È possibile anche per una fattura pagata, purché per il tentativo non riuscito figuri
  ancora un destinatario.
- **Indirizzo errato o mancante.** Verifichi l’indirizzo e-mail del partecipante e lo corregga se
  necessario. I messaggi già in coda, i tentativi automatici e **Rispedisci** usano ancora l’indirizzo
  originale. Per usare l’indirizzo aggiornato scelga **Invia e-mail** per una fattura approvata o
  **Altro → Invia nuovamente e-mail** per una fattura inviata. Per una fattura pagata invii il PDF
  manualmente.
- **Invio riuscito, messaggio non ricevuto.** Chieda al partecipante di controllare la cartella
  della posta indesiderata. L’accettazione da parte del server SMTP non garantisce il recapito nella
  casella del destinatario.
- **Consegna manuale.** Scarichi il PDF e lo consegni al partecipante. Se la fattura è ancora nello
  stato **Approvata**, scelga **Altro → Segna come inviata**.

### Esito della consegna sconosciuto

Se openZEV si arresta durante l’invio di un’e-mail o perde la connessione prima che il server di
posta risponda, non è possibile sapere se il messaggio sia partito. Per evitare un doppio invio,
openZEV non riprova mai automaticamente in questi casi. Anche **Invia tutte** esclude questa fattura.

Nell’elenco dei periodi e in **Panoramica** compare l’avviso **Consegna e-mail incerta**. Compare
subito se si interrompe la connessione o circa mezz’ora dopo l’arresto di openZEV. Proceda come
segue.

1. Chieda al partecipante se l’e-mail è arrivata o controlli il registro del suo server di posta.
2. Apra la fattura con **Verifica invio**. Se occorre verificare anche le letture, le opzioni di
   invio compaiono sotto l’avviso di correzione.
3. Scelga **Segna come inviata** se l’e-mail è arrivata o **Invia nuovamente e-mail** in caso
   contrario.

Se l’interruzione è avvenuta prima della trasmissione al server di posta, compare **Fallito**
con la nota *Interrotta prima dell’invio. Questa e-mail non è stata inviata.* Può riprovare. Se l’attività
era ancora in coda, possono trascorrere quattro ore o più prima che compaia l’avviso.

### Problemi frequenti

| Problema | Causa probabile | Soluzione |
| --- | --- | --- |
| La consegna resta in stato `pending` | Il worker è in attesa o non ha registrato un risultato | Prima di riprovare, controlli i log del worker, del servizio di pianificazione e di SMTP. openZEV [segnala automaticamente gli invii interrotti](#esito-della-consegna-sconosciuto) |
| Nessun invio riesce | Configurazione SMTP o credenziali errate | Controlli `.env` e ricrei i container dell’applicazione e dei worker |
| Gli invii a un partecipante non riescono | Indirizzo e-mail non valido | Aggiorni l’indirizzo in [Partecipanti](03-participant-management.md) |
| Gli invii a un intero dominio non riescono | Blocco o limite di frequenza imposto dal fornitore | Contatti il fornitore e controlli i record SPF/DKIM/DMARC |

## Nuovi tentativi di invio

Se il server di posta rifiuta un’e-mail o non è raggiungibile, Celery riprova fino a tre volte a
intervalli di circa 60 secondi. Ogni tentativo viene registrato separatamente. In attesa del
tentativo successivo, sulla fattura compare **Invio in corso…**. Dopo cinque minuti la pagina smette
di controllare automaticamente lo stato. L’aggiornamento dello stato non comporta un nuovo invio. Se
anche l’ultimo tentativo fallisce, controlli l’indirizzo prima di riprovare manualmente. Se [l’esito
della consegna è sconosciuto](#esito-della-consegna-sconosciuto), non viene mai effettuato un nuovo
tentativo automatico.

Dopo un nuovo tentativo manuale lo stato si aggiorna automaticamente. Se dopo 90 secondi non è
cambiato, scelga **Verifica stato** per aggiornarlo senza inviare nuovamente il messaggio. Un
ritardo di per sé non indica che l’invio sia fallito.

## Archiviazione e conformità

La cronologia mostra per primi i tentativi più recenti. Per impostazione predefinita la procedura
giornaliera di protezione dei dati cancella i destinatari e i messaggi di errore dopo 730 giorni
(`PRIVACY_EMAIL_LOG_RETENTION_DAYS`). Se manca il destinatario, non è possibile ripetere l’invio. Si
veda [Amministrazione della piattaforma](14-admin-console.md).

## Buone pratiche

- Usi il backend di posta della console per visualizzare i messaggi in anteprima **solo in fase di
  sviluppo**.
- Usi una password specifica per l’app se il fornitore di posta lo consente.
- In **Panoramica** trova gli invii di fatture non riusciti. Controlli la cronologia dei tentativi
  in **Fatturazione → E-mail** e tenga aggiornati gli indirizzi in
  [Partecipanti](03-participant-management.md).

## Passi successivi

- [Gestione delle fatture](09-invoice-management.md#invio-delle-fatture-per-e-mail)
- [Gestione dei partecipanti](03-participant-management.md)
- [Configurazione del RCP](02-zev-setup.md)
