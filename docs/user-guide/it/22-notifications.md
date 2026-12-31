# Notifiche

La campanella in alto a destra indica il numero di notifiche non lette. La selezioni per vedere
le notifiche recenti. Le notifiche relative alle fatture non indicano gli importi. Quelle relative
ai documenti possono mostrare il titolo inserito dal mittente.

![Campanella con l’elenco delle notifiche aperto](../screenshots/19-notifications.png)

## Eventi notificati

La campanella segnala gli eventi. Per verificare se mancano prezzi o letture, consulti la
panoramica della **Fatturazione** e la pagina **Qualità dei dati**.

| Ruolo | Quando riceve una notifica |
|---|---|
| Partecipante | Riceve una fattura o un documento (ad esempio un conteggio annuale, un avviso o il contratto), una sua fattura passa allo stato **Pagata** o arrivano nuovi dati per uno dei suoi punti di misura. |
| Gestore | Un’importazione avviata da un’altra persona si conclude con successo o con un errore. Lo stesso vale per la generazione delle fatture di un periodo, anche se l’ha avviata lei. Il controllo giornaliero rileva una nuova lacuna nelle letture dei punti di misura assegnati. |

Un pagamento parziale genera una notifica solo se salda la fattura. Riceve la notifica anche
quando il gestore segna come pagata una fattura interamente coperta da un accredito.

Riceve le notifiche come partecipante non appena la partecipazione viene collegata al suo account,
anche prima della data di inizio. Le notifiche relative a fatture e documenti aprono **I miei
documenti**. Se nello stesso giorno vengono importati più dati per lo stesso contatore, le
notifiche non lette sono raggruppate e indicano l’intero periodo coperto.

## Giorni senza letture

Selezioni l’avviso per aprire **Qualità dei dati** per la comunità e le date interessate.
Due punti di misura senza letture nello stesso giorno contano come due giorni mancanti.
L’avviso descrive la situazione al momento del controllo. Un’importazione successiva potrebbe
aver già colmato la lacuna.

In [Avvisi per i gestori](06-metering-analysis.md#avvisi-per-i-gestori) trova i criteri del
controllo e le istruzioni per ricevere gli avvisi anche per e-mail.

## Uso della campanella

- Selezioni una notifica per aprire la voce corrispondente. La notifica viene contrassegnata come letta.
- **Solo non lette** appare quando ci sono più di 20 notifiche. Riaprendo la campanella si azzera il filtro.
- Le notifiche di importazione e di generazione delle fatture aprono la comunità interessata senza cambiare la preferenza salvata.
- **Segna tutte come lette** azzera il contatore.
- Finché la pagina è aperta, il contatore si aggiorna circa una volta al minuto.

Le notifiche scompaiono quando termina la partecipazione, viene revocato l’accesso di gestione o
la comunità viene disattivata. Se l’accesso viene ripristinato, le notifiche ancora conservate
tornano visibili. Dopo l’uscita da una comunità trova i documenti già ricevuti e non ritirati
in **I miei documenti**.

## Durata di conservazione

Per impostazione predefinita openZEV elimina le notifiche lette 30 giorni dopo la lettura e quelle
non lette dopo 180 giorni. Per cambiare questi termini consulti
[Amministrazione della piattaforma](14-admin-console.md).
