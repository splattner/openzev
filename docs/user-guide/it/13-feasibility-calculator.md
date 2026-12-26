# Calcolatore di fattibilità RCPv

Il calcolatore stima i costi e i risparmi di un possibile RCPv e mostra come si ripartiscono tra
produttori e consumatori. Può iniziare anche senza letture. Le simulazioni non modificano il suo
RCP.

![Calcolatore di fattibilità con dati inseriti e risultati](../screenshots/18-feasibility-calculator.png)

## Chi può usarlo e come accedervi

- Disponibile nella barra laterale di **amministratori**, **gestori** e **utenti con accesso in
  lettura**.
- Apra **Fattibilità** nella barra laterale. Il calcolatore funziona anche senza un RCP esistente.
- La funzione è **disattivata per impostazione predefinita**. Se la voce non compare, un
  amministratore può attivarla in **Piattaforma → Impostazioni → Funzioni**
  (`feasibility_calculator_enabled`).

Se la verifica della disponibilità non riesce, scelga **Riprova**. Se invece compare un messaggio
che indica che la funzione è disattivata, il calcolatore non è disponibile in questa istanza.

## Scenario di riferimento

Nello scenario di riferimento i produttori immettono in rete tutta la produzione alla tariffa di
immissione e i consumatori acquistano tutta l’energia dalla rete al prezzo al dettaglio. Il calcolo
del risparmio, del tempo di ammortamento, del rendimento dell’investimento (ROI) e del valore
attuale netto (VAN) si basa sul confronto tra il RCPv e questo scenario.

## Inserimento dello scenario

Sugli schermi grandi i campi da compilare si trovano a sinistra dei risultati. Sugli schermi
stretti i risultati compaiono sotto i campi. Inserisca i dati nelle tre sezioni seguenti. I
risultati si aggiornano man mano che digita.

### Impianto ed energia

In alto può scegliere tra **Aggregato** e **Partecipanti**.

- **Aggregato** — un totale per tutta la comunità:
  - **Produzione fotovoltaica annua** — inserisca direttamente i kWh oppure scelga **da kWp** e
    indichi la potenza installata e la resa specifica (in Svizzera circa 850–1050 kWh/kWp/anno, a
    seconda dell’orientamento e dell’ubicazione).
  - **Consumo annuo** — il totale di tutti i partecipanti.
- **Partecipanti** — aggiunga una riga con il nome per ogni produttore, consumatore o persona che
  produce e consuma energia (prosumer). Nel calcolo dei totali rientrano solo le righe con un nome.
  I risultati sono suddivisi per partecipante.
- **Tasso di autoconsumo** — quota della produzione consumata sul posto nel momento in cui viene
  prodotta. È il fattore che incide maggiormente sul risultato. I valori tipici vanno dal 30 al 70%.
  Con la precompilazione descritta sotto è possibile ricavare il tasso dalle letture effettive.

### Tariffe

Tutti i prezzi sono in CHF/kWh.

| Campo | Significato |
| --- | --- |
| **Prezzo di rete, tutto compreso** | Quanto paga il consumatore per il prelievo dalla rete (energia, utilizzazione della rete e tributi) |
| **Tariffa di immissione** | Quanto versa il gestore di rete per l’eccedenza immessa in rete |
| **Prezzo interno dell’energia** | Ciò che i consumatori pagano al produttore per l’energia locale all’interno del RCPv |

Può indicare il prezzo interno dell’energia in **CHF/kWh** o in **% del prezzo di rete** (ad esempio
il 60% del prezzo complessivo del prelievo dalla rete, inclusi i costi di utilizzazione della rete
e i tributi). Se il prezzo di rete è positivo, il cambio di modalità mantiene il prezzo effettivo,
salvo arrotondamenti. Se il prezzo di rete è pari a zero, verifichi il valore dopo il cambio.
All’interno del RCPv il prezzo dell’energia locale non comprende costi di rete separati.

### Costi e ipotesi

- **Costi operativi annui** — servizio di misurazione, amministrazione e piattaforma.
- **Costi di allestimento** — costi una tantum di misurazione e amministrazione per la costituzione
  del RCPv.
- **Orizzonte (anni)** e **Tasso di sconto (%)** — servono a calcolare il VAN.

## Precompilazione con i dati di un RCP esistente

In **Precompila con i dati di un RCP esistente** selezioni un RCP a cui ha accesso e faccia
clic su **Carica**. Prima di basarsi sui risultati, verifichi le stime seguenti.

- **Partecipanti** — per ogni membro attivo compare una riga con la stima della produzione e del
  consumo in base alle letture storiche. Se mancano le letture, il calcolatore lo segnala e usa una
  stima indicativa predefinita.
- **Tasso di autoconsumo** — il calcolatore conferma il tasso se riesce a ricavarlo dalle letture.
- **Tariffe** — il prezzo complessivo del prelievo dalla rete comprende l’energia, i costi di
  utilizzazione della rete e i tributi, anche in percentuale. Per le tariffe locali e di immissione
  espresse in percentuale, il calcolatore usa come base il prezzo di rete prima di aggiungervi
  i tributi percentuali.

Per le tariffe dinamiche il calcolatore usa la stessa media della panoramica delle tariffe,
ponderata in base alla durata degli intervalli per i quali è disponibile un prezzo. Per la quota
fissa del produttore usa il prezzo medio di oggi solo se i prezzi coprono l’intera giornata.
Verifichi se questi prezzi sono adatti alla sua stima annua.

Se non riesce a determinare il tasso di autoconsumo o un prezzo, il calcolatore mantiene il valore
già presente nel relativo campo. Se il prezzo interno resta espresso in percentuale, si adegua
al nuovo prezzo di prelievo dalla rete. Anche un prezzo pari a zero è un prezzo disponibile.

Per prezzi negativi o pari o superiori a 1’000 CHF/kWh, il calcolatore nasconde i risultati
finché non modifica la stima o la percentuale. Le tariffe e le fatture restano invariate.

## Interpretazione dei risultati

### Indicatori principali

| Indicatore | Significato |
| --- | --- |
| **Beneficio netto annuo** | Valore generato ogni anno dal RCPv al netto dei costi operativi |
| **Tempo di ammortamento** | Anni necessari per recuperare i costi di allestimento grazie al beneficio netto |
| **ROI** | Beneficio netto annuo ÷ costi di allestimento |
| **VAN** | Valore attualizzato sull’orizzonte scelto, dedotti i costi di allestimento |
| **Autoconsumato** | kWh prodotti e consumati sul posto |
| **Grado di autosufficienza** | Quota di consumo coperta da energia locale |

### Chi ne beneficia

Il beneficio annuo si ripartisce tra **consumatori** (risparmio rispetto all’acquisto dalla rete) e
**produttori** (guadagno supplementare rispetto all’immissione in rete). Ciascuno contribuisce
all’energia locale in proporzione alla propria quota di produzione e ne riceve una parte in
proporzione alla propria quota di consumo.

### Flusso energetico

In modalità **Partecipanti** un diagramma di Sankey illustra i flussi dai produttori ai consumatori.
Distingue la produzione locale totale, l’autoconsumo, l’immissione in rete e il prelievo dalla rete.

### Grafici

- **Sensibilità del tasso di autoconsumo** — mostra come varia il beneficio netto annuo se
  l’autoconsumo si discosta dalla stima. Il grafico indica lo scenario scelto e, se raggiungibile,
  il tasso necessario per coprire i costi operativi annui, esclusi i costi di allestimento.
- **Equità del prezzo interno** — mostra come varia la ripartizione del beneficio tra produttore e
  consumatori al variare del prezzo interno. Indica un intervallo consigliato e il punto di
  ripartizione in parti uguali. Una ripartizione a metà non è sempre equa. Il produttore sostiene da
  solo i costi di allestimento e la responsabilità dell’esercizio. Nell’intervallo consigliato il
  suo guadagno copre anche la sua quota dei costi operativi.
- **Flusso di cassa cumulato** — mostra il saldo sull’orizzonte scelto. Parte da un valore negativo
  pari ai costi di allestimento e raggiunge lo zero al termine dell’ammortamento.

## Informazioni utili

- Tutti i risultati sono **stime per la pianificazione**. Non sono importi fatturati e non
  modificano il RCP.
- Il prezzo interno dell’energia incide solo sulla *ripartizione* del beneficio tra produttore e
  consumatori. Il beneficio complessivo del RCPv rimane invariato.
- Il VAN presuppone un beneficio annuo costante per l’intero orizzonte. Non tiene conto del calo di
  rendimento dell’impianto fotovoltaico o dell’aumento delle tariffe.
- La precompilazione approssima la tariffa alta e bassa (HT/NT) con un unico valore rappresentativo
  e considera solo l’energia nel prezzo interno. Verifichi i valori precompilati prima di
  utilizzarli.

## Per approfondire

- [Configurazione delle tariffe](07-tariff-configuration.md) — da dove provengono le tariffe
  precompilate
- [Ripartizione dell’energia e fatturazione](08-billing-allocation-explained.md) — modello di
  autoconsumo alla base del calcolatore
- [Glossario](15-glossary.md) — RCPv, autoconsumo e grado di autosufficienza
