# Analisi dei dati di misura

In **Analisi** può individuare le abitudini di consumo e confrontare più periodi. In **Misure** può
esaminare un singolo contatore o controllare la qualità dei dati.

## Analisi

Se è amministratore, gestore o ha accesso in lettura, apra **Bilancio energetico → Analisi**.
Selezioni un partecipante per esaminarne i consumi misurati. Se partecipa alla comunità, apra
**Pannello di controllo → Analisi** per vedere le sue letture, compresa la sua quota dei contatori
comuni. È esclusa l’energia consumata direttamente dietro il contatore.

![Analisi con confronto tra periodi, immissione in rete del RCP e mappa di calore per giorno della settimana](../screenshots/02e-analysis.png)

### Confronto tra periodi

Se non ha già impostato le date, l’analisi mostra gli **ultimi 28 giorni** fino a ieri compreso. La
selezione delle date e il filtro per partecipante valgono per entrambe le schede e si azzerano
quando cambia comunità. Nel calendario può scegliere da 1 a 100 giorni.

Scelga **Mese scorso**, **Trimestre scorso** o, per la fatturazione mensile
o trimestrale, **Periodo di fatturazione precedente**. Lo stesso vale se
sceglie un mese o un trimestre concluso nel calendario. Per novembre, il
**Periodo precedente** comprende tutto ottobre. Per periodi di durata diversa,
controlli le medie giornaliere e la copertura. Ogni giorno con letture conta
anche se mancano alcune ore.

I pulsanti per **7**, **28** e **91** giorni confrontano le ore negli stessi
giorni della settimana anche quando le date coincidono con un mese o un
trimestre. Per gli altri intervalli personalizzati, l’analisi propone il
periodo precedente più vicino con gli stessi giorni della settimana, senza
sovrapposizioni. Per confrontare novembre ora per ora con il periodo dal
27 settembre al 26 ottobre scelga **5 settimane prima**. Con **52 settimane prima** confronta
gli stessi giorni della settimana di circa un anno fa.

### Quando prelevo energia dalla rete?

La vista personale mostra dapprima la giornata media. Confronti le ore in cui ha prelevato energia
dalla rete con quelle in cui si è rifornito dal RCP. Le barre tengono conto di tutte le ore
registrate nel periodo scelto, anche se mancano dati per il periodo di confronto. Per l’ora con il
prelievo medio più elevato dalla rete compare anche il numero di osservazioni.

Nella vista della comunità, **Immissione · intero RCP** ordina le ore secondo la mediana
dell’energia immessa in rete, compresi gli zeri misurati. Considera sempre l’intera comunità,
anche se seleziona un partecipante. Il riepilogo elenca a parte le ore escluse perché presentano
dati di produzione senza letture di consumo. Da questi dati non si può dedurre quale ulteriore
fabbisogno si potrebbe coprire né a quale costo.

La **Curva di durata del carico** ordina le ore registrate per potenza media.
Un valore di 3 kW alla centesima ora significa che in almeno 100 ore la
potenza media è stata di almeno 3 kW. In autunno contano entrambe le ore
delle 02:00. Sono escluse le ore mancanti o incomplete. In presenza di totali
giornalieri scelga un altro periodo o consulti l’andamento mensile. Se manca un contatore, la potenza può risultare sottostimata.
La fatturazione può usare intervalli più brevi.

### Che cosa è cambiato nei miei prelievi dalla rete?

Nel confronto orario controlli i due periodi e il numero di ore confrontabili. Per includere un’ora
basta una lettura, anche se mancano dati per altri contatori o intervalli. Le ore senza
corrispondenza sono escluse. Il calendario comprende anche date al di fuori del periodo di
partecipazione. Se sono poche le ore confrontabili, apra **Modifica** per controllare le date
disponibili.

Nella vista della comunità, il riepilogo distingue l’effetto della variazione dei consumi da
quello del cambiamento nella provenienza dell’energia. Se il consumo scende da 100 a 80 kWh e la
quota di rete resta al 60%, il prelievo dalla rete diminuisce di 12 kWh. Se la variazione della
quota di rete comporta 8 kWh di prelievo in più, il risultato netto è di **4 kWh in meno** dalla
rete.

Selezioni un’ora in **Maggiori variazioni del prelievo** per vedere le date, i due valori e la
rispettiva differenza. L’elenco mostra i **totali**. La mappa di calore mostra le **medie** per
giorno della settimana e ora. Selezioni un’ora con il mouse oppure usi **Tab**, i tasti freccia e
**Invio**. Con **Esc** torna alla selezione precedente. Sotto la mappa trova anche una tabella.

Se alle 08:00 di tre lunedì si registrano 2, 4 e 0 kWh e per il quarto lunedì manca la lettura, la
media è di **2 kWh**. Le righe tratteggiate e i trattini indicano lacune. In Svizzera, con il
passaggio all’ora legale in primavera si salta un’ora. In autunno le 02:00 ricorrono due volte. La
seconda occorrenza si può confrontare solo con un’altra seconda occorrenza.

Apra **Confrontare i profili orari** per le ore confrontabili o **Ultimi 12 mesi completi** per
l’andamento a lungo termine. Prima di interpretare un totale basso, verifichi per quanti giorni
sono disponibili letture.

## Stima del risparmio

Apra **Pannello di controllo → Risparmio** o, se gestisce anche la comunità, **Bilancio energetico
→ Risparmio**. La vista iniziale mostra il periodo di fatturazione precedente. Può anche scegliere
l’anno scorso, gli ultimi 12 mesi completi o un periodo personalizzato di al massimo 366 giorni.
Se paga separatamente, ad esempio, per un appartamento e un posteggio, scelga il **Luogo di
consumo** da confrontare. La stima include tutti i contatori personali del luogo di
consumo selezionato e la relativa quota dei contatori comuni.

![Stima del risparmio a CHF 0.32/kWh con il mix del RCP, con sole forniture di rete e con 20 punti percentuali in più di energia locale](../screenshots/02f-participant-savings.png)

1. In **Prezzo senza RCP** verifichi il prezzo e l’anno proposti oppure scelga **Prezzo
   personale**. Se non ci sono valori di riferimento per il luogo e il periodo scelti, inserisca
   direttamente il prezzo. Includa i costi variabili di rete, i tributi e l’IVA. Escluda i costi
   fissi. Per 32 centesimi al kWh inserisca **0.32**.
2. Scelga di quanti punti percentuali aumentare la quota di energia locale. Con il valore
   predefinito di **20**, una quota del 25% passa al 45% e una quota del 95% raggiunge il limite
   del 100%. La stima presuppone che l’energia locale aggiuntiva sia disponibile anche di notte.
3. Selezioni **Stima il risparmio**. Ripeta l’operazione se modifica le date o un altro campo.

Ogni riga corrisponde a un mese. Se il periodo comprende più mesi, l’ultima riga indica il totale.
Nell’esempio precedente il costo stimato con il RCP è di CHF 230.93. Acquistare la stessa quantità
di elettricità alla tariffa di rete sarebbe costato CHF 292.20. Il risparmio è quindi di **CHF
61.27**. Con più energia locale il costo stimato scende a CHF 213.50, con un ulteriore risparmio
di **CHF 17.43**. Un risparmio negativo indica un costo maggiore.

Sul telefono apra **Con più energia locale** per vedere il confronto mensile. Inserisca **0**
punti percentuali aggiuntivi per confrontare solo i costi con e senza RCP. In **Energia acquistata
in kWh** vede quanta elettricità proviene dalla rete e quanta dal RCP.

Se mancano letture, la stima elenca i mesi interessati e considera solo gli acquisti misurati.
I costi fissi, i costi della potenza, i costi una tantum e gli accrediti per l’immissione in
rete possono spiegare le differenze rispetto alla fattura.

### Scelta di un prezzo di riferimento

Apra **Prezzo senza RCP** per consultare i prezzi annui in CHF/kWh. La Commissione federale
dell’energia elettrica [ElCom](https://energy.ld.admin.ch/elcom/electricityprice) confronta i
prezzi per profili tipo di economie domestiche (H1–H8) e imprese (C1–C7). Ad esempio, **C1**
corrisponde a una microimpresa con un consumo annuo di 8’000 kWh.

Cerchi un profilo con un consumo annuo simile al suo e ne verifichi la descrizione. Ad esempio,
**H3** e **H4** prevedono entrambi un consumo annuo di 4’500 kWh. H3 presuppone un boiler
elettrico, H4 un’asciugatrice senza boiler elettrico. Anche se il consumo del profilo è superiore
o inferiore al suo, il calcolo si basa sui suoi acquisti effettivi.

Se disponibile, openZEV propone **H4**. Per usare la sua tariffa effettiva scelga **Prezzo
personale**. Compaiono solo i profili che coprono l’intero periodo. Per ogni mese vale il prezzo
dell’anno corrispondente, IVA inclusa ed esclusi i costi fissi, di misurazione e di potenza. Per
facilitarne la lettura, i prezzi visualizzati sono arrotondati.

### Confronto dei costi di un partecipante

Gli amministratori e i gestori possono aprire **Bilancio energetico → Risparmio** e selezionare un
partecipante per nome e luogo di consumo. La stima utilizza solo le letture ufficiali dei contatori.
Se partecipa anche lei al RCP, selezioni la sua voce contrassegnata **Lei** per visualizzare i dati
solari.

Se l’elenco è vuoto, apra **Partecipanti**. Se mancano prezzi, apra **Tariffe**.
Se mancano letture o non è possibile ripartire i consumi, **Qualità dei dati** si apre
con le stesse date. Solo gli amministratori e i gestori vedono questi link.

![Confronto tra l’appartamento di Ben e il profilo H4 dell’ElCom](../screenshots/02g-managed-savings.png)

### Impianto solare proprio

La stima **Senza RCP** presuppone che il suo autoconsumo solare rimanga invariato. Applica la
tariffa di rete all’elettricità che ha dovuto acquistare. Con [i suoi dati
energetici](20-energy-data.md) può stimare anche quanto ha risparmiato evitando acquisti dalla
rete grazie al consumo diretto di elettricità solare. Per periodi più lunghi, apra **Autoconsumo
solare** per verificare le date di ogni mese e la copertura dei dati disponibili. Le letture
dell’impianto solare possono coprire intervalli diversi da quelle del contatore ufficiale.
Per questo le due stime sono presentate separatamente.

Per impostazione predefinita occorre almeno il 95% degli intervalli previsti in ciascun periodo
coperto dalla fonte. Se i dati mancano o sono insufficienti, al posto del valore mensile e del
totale relativi all’energia solare compare un trattino. Può comunque confrontare gli acquisti ed
esaminare gli altri mesi.

## Bilancio di rete

Per un RCP fisico, **Bilancio energetico → Bilancio di rete** confronta il contatore del gestore di rete con
tutti i contatori interni. Una differenza persistente può indicare un contatore mancante, una direzione errata
o una data di servizio sbagliata. Il confronto non modifica le fatture e non impedisce l’approvazione. Usa
sempre le letture più recenti, anche per i periodi conclusi.

- **Totali del periodo** richiede solo i due valori della fattura del gestore di rete. Le date devono
  coincidere esattamente e tutte le letture interne devono essere complete.
- **Letture ogni 15 minuti** richiede l’importazione di un CSV e mostra in quali giorni nasce la differenza.

La differenza è **(prelievo − immissione) − (consumo − produzione)**. Con 10 kWh di consumo e 6 kWh di
produzione, un prelievo di 4 kWh dà un saldo esatto. Con 6 kWh restano 2 kWh senza spiegazione, un terzo dello
scambio con la rete. Un avviso appare solo se la differenza supera sia il 2% dello scambio con la rete sia
1 kWh. Può controllare al massimo un anno alla volta.

![Bilancio di rete con 2 kWh di differenza su 96 quarti d’ora](../screenshots/02e-grid-balance.png)

### Importare le letture di rete

Converta il file del gestore di rete, anche SDAT-CH, in queste cinque colonne:

```csv
meter_id,start,import_kwh,export_kwh,quality
CH123,2026-01-01T00:00:00+01:00,1.25,0,W
CH123,2026-01-01T00:15:00+01:00,0,0.1,E
```

Inserisca 0 per un valore nullo misurato e ometta gli intervalli con valori sconosciuti. Usi `end` al posto di
`start` se il gestore indica la fine di ogni quarto d’ora. Lo scarto UTC è necessario perché con il ritorno
all’ora solare un’ora si ripete. Un file può avere fino a 8 MiB, circa tre anni. Vale inoltre il limite di
righe dell’installazione (200 000 per impostazione predefinita).

Non aggiunga il contatore di rete anche tra i **Punti di misura**, altrimenti la sua energia viene contata due
volte. Dopo una sostituzione, importi il file del nuovo contatore, che subentra nei quarti d’ora contenuti.

Se rimuove un’importazione, resta una lacuna. I valori sostituiti in precedenza non vengono ripristinati.
Importi quindi di nuovo il file corretto. Prima di passare a un RCP virtuale, rimuova tutte le importazioni di
rete e ripristini i contatori interni.

### Contatori interni

Il confronto prevede una lettura di ogni contatore interno per ogni quarto d’ora. Inserisca le date di servizio
se un contatore è stato installato o rimosso durante il periodo. Un contatore bidirezionale richiede IN e OUT.
Scelga **Un valore con segno** solo se la fonte fornisce un unico valore netto per quarto d’ora. Queste
impostazioni valgono solo per questo confronto.

## Visualizzazione dei dati

Apra **Misure** per tracciare il consumo e la produzione per ogni punto di misura.

![Grafici dei dati di misura](../screenshots/05-metering-data.png)

### Filtri

Usi i selettori sopra il grafico:

| Selettore | Funzione | Impostazione predefinita |
| --- | --- | --- |
| **Punto di misura** | Un contatore o **Totale (tutti i contatori)** | Totale della comunità per amministratori, gestori e utenti con accesso in lettura. I partecipanti con un solo contatore vedono direttamente quel contatore. |
| **Intervallo di date** | Periodo da visualizzare | Periodo di fatturazione corrente (che corrisponde all’intervallo di fatturazione del RCP) |
| **Risoluzione** | Livello di aggregazione (**Oraria**, **Giornaliera**, **Mensile**) | Giornaliera |

Se ha un solo contatore, sotto **Punto di misura** ne vede l’ID e il tipo. Se ne ha diversi, ne
selezioni uno. Se la comunità non ha ancora contatori, gli amministratori, i gestori e gli utenti
con accesso in lettura vedono un link a **Punti di misura**. La tabella delle letture originali
compare solo per i singoli contatori.

I grafici dei singoli contatori mostrano tutte le letture salvate. Come per la fatturazione, il
totale della comunità, i pannelli di controllo e il rapporto annuale escludono le letture con
direzione errata. In caso di differenze, controlli il tipo di contatore e le direzioni registrate.

Per conservare il periodo e il contatore selezionati, compresa l’opzione del totale della
comunità, salvi l’URL del grafico nei segnalibri o lo condivida. I link usano `period_start` e
`period_end`. Anche i vecchi link con `from`/`to` funzionano ancora. Scegliendo un nuovo periodo,
l’URL si aggiorna al formato attuale.

Le date personalizzate restano selezionate quando ricarica la pagina, torna indietro nel browser o
passa da **Grafico** a **Qualità dei dati** e viceversa. Se cambia comunità, le date restano
invariate. Al termine del caricamento del nuovo elenco, la selezione del contatore si azzera se il
contatore non è disponibile.

Se il punto di misura non ha letture nel periodo scelto ma ne ha in altre date, un pulsante
permette di passare direttamente al periodo per cui sono disponibili dati.

#### Intervalli di date predefiniti

Gli intervalli predefiniti e la selezione iniziale si aggiornano a mezzanotte, ora svizzera, anche se
si trova all’estero. Le date scelte da lei o aperte da un link restano invariate.

**Periodo corrente** comprende l’intero periodo di fatturazione, inclusi i giorni futuri. **Questo
mese**, **Questo trimestre** e **Quest’anno** arrivano fino a oggi. **Mese scorso**, **Trimestre
scorso** e **Anno scorso** comprendono l’intero periodo precedente.

Scorra all’interno del selettore per raggiungere il calendario e scegliere altre date. Prema **Esc**
per chiuderlo senza modificare le date.

Scegliendo un periodo, l’URL della pagina si aggiorna. Può così condividere o salvare nei
segnalibri il link a un punto di misura e a un periodo specifici.

#### Risoluzione

Scelga **Oraria**, **Giornaliera** o **Mensile** per qualsiasi intervallo di date. Il grafico si
apre nella vista **Giornaliera** e mantiene la sua scelta quando modifica le date.

### Visualizzazione del grafico

Il grafico mostra l’energia in kWh. Se le barre diventano troppo sottili, le sostituisce con linee
che si interrompono in corrispondenza degli intervalli mancanti. Passi il puntatore sui dati o li
tocchi per vedere i valori esatti. Ingrandisca il grafico per vedere le singole letture.

- Il **verde** indica il consumo (`IN`).
- Il **giallo oro** indica l’energia in uscita (`OUT`), se presente nel periodo. Per un contatore
  di produzione la dicitura è «Produzione», per uno bidirezionale «Immissione in rete».

Il riepilogo mostra il consumo totale e l’eventuale produzione o immissione in rete. Il conteggio,
la media e il consumo massimo considerano solo le ore, i giorni o i mesi con letture.

### Zoom

Trascini il puntatore sul grafico per selezionare un intervallo. Rilasci il pulsante per
ingrandirlo o prema **Esc** per annullare. In alternativa, usi **Scegli intervallo**, regoli
**Inizio** e **Fine** con le frecce o i cursori e prema **Applica**.

Usi le lenti per ingrandire o ridurre la vista e le frecce accanto alle date per passare alle
letture precedenti o successive. **Mostra tutto** ripristina il grafico completo.

Anche con lo zoom attivo, il riepilogo e le letture originali si riferiscono all’intero periodo.
Lo zoom si azzera quando cambia contatore, periodo o risoluzione.

### Tabella delle letture originali

Selezioni un contatore per vedere **Dati grezzi per giorno**. Ogni riga indica il consumo,
l’eventuale produzione o immissione in rete e il numero di letture. Le barre confrontano ogni
totale con il valore massimo del periodo nella stessa direzione. Ogni pagina comprende al massimo
31 giorni.

Entrambi i file CSV includono tutte le pagine per il contatore e le date selezionati. I
partecipanti vedono solo le letture dei periodi in cui il contatore era assegnato a loro.

- **Scarica i totali giornalieri (CSV)** salva per ogni giorno con letture la data, il consumo,
  l’immissione in rete o la produzione e il numero di letture.
- **Scarica le letture (CSV)** salva una riga per lettura accettata, per un massimo di 3’660
  giorni alla volta. Ogni riga indica l’inizio dell’intervallo in ora svizzera con lo scarto
  rispetto all’UTC, la direzione (`in` per il consumo, `out` per l’immissione in rete o la
  produzione), i kWh, la risoluzione originale, la fonte e la condizione all’importazione. Il
  codice `56` indica una stima. Un campo vuoto indica l’assenza di segnalazioni. Le [osservazioni
  trattenute](#valori-trattenuti) sono escluse.

Se Excel inserisce tutti i valori in una sola colonna, usi **Dati → Da testo/CSV** e scelga la
virgola come separatore.

Per distinguere l’energia locale da quella di rete, usi il [CSV dei dati
analitici](21-analytics-and-grafana.md).

Due indicatori possono apparire accanto alla data di un giorno:

- **Consumo pari a zero** — quel giorno il contatore era assegnato, ma non ha registrato alcun
  consumo. Spesso la causa è un problema del contatore o dell’importazione. L’avviso è visibile
  solo agli amministratori, ai gestori e agli utenti con accesso in lettura, perché i partecipanti
  non vedono i titolari delle assegnazioni. Per i contatori di produzione non compare mai.
- **Valore negativo** — il totale giornaliero del consumo o dell’immissione in rete è inferiore a
  zero, un’anomalia per una lettura ordinaria.

I totali che si discostano molto dai valori abituali del contatore appaiono in **grassetto**. Sui
telefoni, al posto della barra, sotto il totale compare **Alto** o **Basso**. L’elenco sopra la
tabella comprende tutte le pagine. Se i giorni insoliti sono più di tre, selezioni il numero per
espandere l’elenco. Scelga una data per passare alle letture e vedere la mediana di riferimento di
ogni valore segnalato.

Il confronto avviene separatamente per il consumo e per l’immissione in rete o la produzione. Le
segnalazioni non incidono sulla fatturazione né sui file CSV. Per ogni confronto servono almeno 14
giorni con totali positivi e un numero simile di letture. I totali nulli e negativi sono esclusi.
Il solo conteggio non permette di individuare tutte le lacune. Cambiando le date possono cambiare
anche le segnalazioni, soprattutto se il periodo comprende stagioni con consumi o produzione
diversi.

Faccia clic su una data per aprire il dettaglio del giorno. Può aprire più giorni
contemporaneamente. Per ogni giorno vede un grafico dell’andamento giornaliero e una tabella con una
riga per ora. Se i dati sono rilevati ogni 15 minuti, la tabella comprende una colonna per quarto
d’ora e il totale orario (Σ). Per le letture ogni mezz’ora le colonne sono :00 e :30. Una cella
vuota indica una lettura mancante. La tabella permette di individuare singole anomalie che
potrebbero sfuggire nel grafico aggregato.

Se il contatore registra sia il consumo sia la produzione o l’immissione in rete, in alto
compaiono entrambi i totali giornalieri. Usi i due pulsanti sopra la tabella per scegliere la
direzione da visualizzare. Il dettaglio segnala anche eventuali letture negative o doppie (stessa
indicazione temporale e stessa direzione). L’avviso conta le singole letture negative, mentre
la tabella evidenzia le celle con un totale negativo.

Le letture sono raggruppate per giorno secondo l’ora svizzera, come per i periodi di fatturazione
e le tariffe. Il giorno del passaggio all’ora legale ha 92 quarti d’ora e la riga delle 02:00
resta vuota. Il giorno del ritorno all’ora solare ne ha 100. Per ciascun quarto d’ora ripetuto
dalle 02:00 alle 02:45 le due letture compaiono nella stessa cella. La apra per vedere entrambe
con il rispettivo scarto rispetto all’UTC.

### Qualità delle letture

Per ogni quarto d’ora, il dettaglio dell’intervallo indica la qualità registrata. I valori stimati
sono contrassegnati singolarmente, anche nelle ore con letture di qualità diversa.

| Simbolo | Significato |
| --- | --- |
| *(senza ≈)* | Il valore non è contrassegnato come stima. Consulti il dettaglio dell’intervallo per vedere la qualità registrata. |
| **≈** | Valore sostitutivo stimato (condizione SDAT-CH `56`), incluso nella fatturazione. |
| **·2** | La cella mostra la somma di più letture con la stessa ora locale svizzera, ad esempio tra le 02:00 e le 02:45 al ritorno all’ora solare. |

Faccia clic su una cella per aprire **Dettaglio intervallo**. Per ogni lettura vede la data e
l’ora svizzere con lo scarto rispetto all’UTC, il valore, la qualità (**Senza indicazione**,
**Stimato**, **Provvisorio** o **Condizione `<code>`** se il codice è sconosciuto) e il codice
salvato. La tabella riporta la qualità così come registrata, senza modificare i dati usati per la
fatturazione.

### Valori trattenuti

Le osservazioni SDAT-CH provvisorie (`21`) o a scopo puramente informativo non sono fatturabili.
openZEV le **trattiene** separatamente dalle letture accettate. Sotto la tabella dei dati grezzi,
scelga **Mostra valori trattenuti** per aprire l’elenco suddiviso in pagine per il contatore e il
periodo selezionati. Se non ci sono valori trattenuti, la sezione chiusa non compare.

| Colonna | Significato |
| --- | --- |
| **Inizio dell’intervallo** | Contatore, data e ora svizzere con lo scarto rispetto all’UTC per distinguere gli intervalli ripetuti in autunno |
| **Direzione** | Consumo (IN) oppure produzione o immissione in rete (OUT) |
| **Trattenuto (kWh)** | Il valore che è stato trattenuto |
| **Qualità** | La condizione memorizzata e il suo significato |
| **Lettura attualmente accettata** | Il valore corrente accettato per lo stesso intervallo, o **Nessuna lettura accettata**. Un `0.0000` accettato viene visualizzato come zero, non come mancante |
| **Scopo della consegna** | Energia per la fatturazione (`E88`) o consegna a scopo informativo (`C38`). La qualità è indicata separatamente. |
| **Fonte** | Identificativi della consegna e del documento, se disponibili, e data di creazione della consegna |
| **Registrato** | Data della prima registrazione del valore trattenuto in openZEV, mantenuta anche in caso di aggiornamenti successivi |

I valori trattenuti sono esclusi dai totali di consumo e di immissione e dalla fatturazione. Non
sostituiscono le letture accettate per lo stesso intervallo. Se esistono entrambi i valori, li
vede entrambi. Consegne successive possono sostituire i valori trattenuti o renderli fatturabili.
Il protocollo dell’importazione riporta solo quelli ancora trattenuti di quell’importazione,
insieme ai conteggi originali. Consulti [Valori trattenuti (non
fatturabili)](05-metering-import.md#valori-trattenuti-non-fatturabili).

## Vista Qualità dei dati

Nella scheda **Qualità dei dati** può verificare la completezza e la coerenza dei dati di misura.
Qui, a differenza della scheda **Grafico**, la scelta del punto di misura è facoltativa. Lasci
vuoto il campo per vedere tutti i punti a cui ha accesso.

### Schede di riepilogo

Se i contatori rientrano in più gruppi, la pagina mostra una scheda per ogni gruppo
che comprende almeno un contatore.

| Scheda | Quota di giorni completi |
| --- | --- |
| Completo | 100% |
| Parziale | Almeno il 50% ma meno del 100% |
| Gravi lacune | Meno del 50%, compresi i contatori senza letture |

La percentuale si riferisce ai **giorni completi**. Se un contatore invia ogni giorno solo 95
delle 96 letture previste, la quota di giorni completi è pari allo 0%. In **Lacune** ogni giorno
risulta parziale.

Scelga una scheda per vedere solo i contatori del gruppo. Per togliere il filtro selezioni
di nuovo la scheda attiva, anche se nel frattempo il gruppo è vuoto. Il colore del numero
indica la gravità. Un bordo identifica il filtro attivo. Con la tastiera usi **Tab** per raggiungere una
scheda e **Invio** o **Spazio** per attivarla.

Se la selezione non comprende punti di misura, segua il link **Punti di misura** per verificarli.
I gestori possono aggiungerli direttamente. Chi ha accesso in lettura può chiedere a un gestore di
farlo. Un punto senza letture compare sotto **Gravi lacune**.

### Tabella degli stati

Se la tabella contiene almeno due righe, faccia clic su un’intestazione per ordinarle. **Stato**
mostra prima i casi più gravi. **Lacune** ordina per numero complessivo di giorni mancanti e
parziali, in ordine decrescente. Se applicando un filtro rimane una sola riga, i comandi di
ordinamento scompaiono. Quando toglie il filtro, l’ordine resta invariato.

| Colonna | Contenuto |
| --- | --- |
| **ID contatore** | Identificativo del contatore. Faccia clic per aprire la scheda **Grafico** del contatore per lo stesso periodo. |
| **Partecipante** | Ultimo titolare nel periodo selezionato o **Nessuna assegnazione** se il punto non era assegnato a nessuno nel periodo. |
| **Giorni completi** | Percentuale dei giorni con un numero sufficiente di letture, arrotondata per difetto all’intero. |
| **Stato** | Completo, Parziale, Gravi lacune |
| **Lacune** | Faccia clic sui conteggi per vedere quali giorni sono mancanti o parziali. Un trattino indica che tutti i giorni sono completi. |

La finestra indica il contatore e il titolare per il periodo scelto e mostra i primi tre
intervalli con lacune. Scelga **N altre lacune** per vedere gli altri. **Vai alle importazioni**
apre **Cronologia delle importazioni** mantenendo il periodo e i filtri. I gestori possono
importare un file con i dati delle date interessate per più contatori alla volta. Gli utenti con
accesso in lettura possono consultare la cronologia e chiedere a un gestore di importare i dati.

Sotto **Stato** possono comparire avvisi anche con letture complete. Se ha diritti di scrittura,
selezioni un avviso per cercare l’ID in **Punti di misura**. Se trova più risultati, verifichi
l’ID completo.

- **Finestre di assegnazione sovrapposte** — due assegnazioni coincidono in parte o del tutto. Per
  una fatturazione attendibile, corregga prima le assegnazioni del contatore.
- **Letture senza assegnazione** — alcune letture risalgono a giorni in cui il contatore non era
  assegnato a nessuno. Queste letture non sono fatturate. Consulti [Ripercussioni della qualità
  dei dati sulla fatturazione](#ripercussioni-della-qualità-dei-dati-sulla-fatturazione).

### Rilevamento delle lacune

Il controllo considera ogni giorno del periodo secondo l’ora svizzera, anche in assenza di
assegnazioni. Un **giorno mancante** non ha letture accettate. Un **giorno parziale** ha troppo
poche letture o intervalli di durata diversa. Uno zero misurato conta come lettura. Il calcolo si
basa sul numero di letture. Una lettura in più a un’ora imprevista può nascondere un intervallo
mancante.

| Intervallo registrato | Giorno normale | Passaggio all’ora legale | Ritorno all’ora solare |
| --- | ---: | ---: | ---: |
| 15 minuti | 96 | 92 | 100 |
| 30 minuti | 48 | 46 | 50 |
| 1 ora | 24 | 23 | 25 |
| 1 giorno | 1 | 1 | 1 |

Se un contatore con intervalli di 15 minuti invia 48 letture il 6 gennaio e nessuna il 7 gennaio e
tutti gli altri giorni sono completi, per gennaio vede **93%** (29 giorni su 31). Apra **Lacune**
per vedere il 6 gennaio come giorno parziale e il 7 come giorno mancante.

Un contatore bidirezionale può registrare un solo valore per intervallo, cambiando direzione
quando si inverte il flusso. Se nello stesso giorno si registrano letture simultanee in entrambe
le direzioni, occorre il numero completo di letture per ciascuna direzione. Se per tutta la
giornata compare una sola direzione, openZEV non può stabilire se fosse previsto anche l’altro
flusso. Se si aspetta entrambi i flussi, controlli il file originale.

I **dati orari importati da CSV** e salvati con intervalli di 15 minuti danno luogo a giorni
parziali (24 letture su 96 in un giorno normale). Selezioni il contatore, scelga [Scarica le
letture (CSV)](#tabella-delle-letture-originali) e confronti la colonna `resolution` con il file
originale. Se l’intervallo è errato, consulti [Correzione delle vecchie importazioni
orarie](05-metering-import.md#correzione-delle-vecchie-importazioni-orarie).

### Avvisi per i gestori

Ogni giorno alle 08:00, ora svizzera, openZEV cerca i giorni interi senza letture e segnala le
nuove lacune nella [campanella](22-notifications.md#giorni-senza-letture). Può importare i dati
ogni giorno, ogni settimana o ogni mese.

- **Mancano le letture di un contatore.** Se per quel giorno o per un giorno successivo sono già
  disponibili letture di altri contatori del RCP, openZEV segnala la lacuna. Prima di farlo lascia
  trascorrere almeno due giorni interi per consentire il caricamento dei dati.
- **Non sono arrivate nuove letture per l’intero RCP.** openZEV presume che l’importazione debba
  ancora avvenire. Segnala il ritardo dopo 45 giorni.

Il controllo copre circa due mesi e considera solo i giorni in cui il punto di misura era
assegnato a un partecipante soggetto a fatturazione. La tabella può quindi mostrare più lacune.
Mostra anche i giorni parziali, che non generano avvisi. Per evitare un avviso basta una sola
lettura nella giornata. Prima di fatturare, controlli quindi anche i giorni parziali in
**Qualità dei dati**.

Un unico avviso per comunità riunisce tutti i punti interessati. Se la stessa lacuna si
prolunga, openZEV non la segnala di nuovo. Il controllo non modifica né le letture né le fatture.

Per ricevere gli avvisi anche per e-mail, selezioni **Avvisami per e-mail in caso di nuove
lacune in questa comunità** sotto la tabella in **Qualità dei dati**. La scelta vale solo per il
suo account nella comunità selezionata e ha effetto dalla prossima nuova lacuna. Se cambia
l’indirizzo e-mail dell’account, riattivi gli avvisi. Le e-mail sono nella lingua di fatturazione
della comunità e richiedono la [configurazione dell’invio](10-email-configuration.md#avvisi-sulle-letture-mancanti).

## Problemi di qualità dei dati

### Lacune importanti per molti contatori

**Cause:**
- I dati di misura non sono ancora stati importati.
- Per il contatore non sono mai state ricevute letture, ad esempio perché è stato appena creato e
  non è ancora incluso in un’importazione.
- L’intervallo delle letture salvate è errato.

**Correzioni**

1. In **Punti di misura** verifichi che il punto sia configurato e attivo.
2. Controlli lo [stato dell’importazione](05-metering-import.md) per verificare che le letture
   siano state importate.
3. Confronti l’intervallo delle letture originali con quello del file di origine.

### Copertura parziale con lacune

**Cause:**
- Malfunzionamento del contatore o interruzione di corrente
- Caricamento file incompleto
- Date e ore interpretate con un formato errato durante l’importazione

**Correzioni**

1. Chieda ai partecipanti di controllare il contatore.
2. Cerchi eventuali errori di lettura del file nel protocollo di importazione.
3. Importi nuovamente le letture interessate indicando il formato corretto di data e ora.

### Picchi o cali improvvisi

Apra la data nella [tabella delle letture originali](#tabella-delle-letture-originali) e confronti
gli intervalli con quelli dei giorni vicini. Un totale segnalato può rispecchiare un cambiamento
reale, ad esempio la ricarica di un’auto o una giornata di sole. Un breve picco può anche passare
inosservato nel totale giornaliero. Prima di correggere i dati, confronti le letture inattese con
i dati originali del contatore.

## Ripercussioni della qualità dei dati sulla fatturazione

Se mancano letture, compare un avviso ma può ancora generare le fatture. **Intervalli diversi
bloccano la fatturazione**. Tutte le letture di consumo e di produzione usate per il periodo
devono avere lo stesso intervallo. I controlli preliminari e la tabella delle fatture cercano
lacune solo nei giorni con un’assegnazione. **Qualità dei dati** verifica l’intero periodo.

Prima dell’approvazione controlli le lacune. Se mancano letture di consumo, l’importo fatturato a
un partecipante può risultare troppo basso. Se mancano dati di produzione, la quota di energia
locale può risultare troppo bassa per tutti. Se importa correzioni, verifichi le fatture
interessate.

## Passi successivi

- [Importazione dei dati di misura](05-metering-import.md)
- [Punti di misura](04-metering-points.md)
- [Configurazione delle tariffe](07-tariff-configuration.md)
- [Gestione delle fatture](09-invoice-management.md)
