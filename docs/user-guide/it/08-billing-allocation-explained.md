# Ripartizione dell’energia e fatturazione

## Il principio della ripartizione equa

openZEV condivide l’energia solare disponibile in proporzione al consumo di ciascun partecipante
nello stesso intervallo di lettura. La rete fornisce il resto. Un intervallo può essere di 15
minuti, 30 minuti, un’ora o un giorno.

![Bilancio energetico con le quote di energia solare e di rete dei partecipanti](../screenshots/02c-energy-balance.png)

## Dati necessari per una fattura

Per ogni intervallo del periodo di fatturazione openZEV somma i consumi (`IN`) e la produzione
(`OUT`) di tutti i contatori pertinenti della comunità, compresi quelli senza assegnazione in
quell’intervallo.

Per un contatore personale fa stato la **data della lettura secondo l’ora svizzera**. Il primo e
l’ultimo giorno dell’assegnazione sono inclusi. In assenza di un’assegnazione valida per quel giorno
la lettura non è fatturata a nessuno. Il [consumo delle parti
comuni](#punti-di-misura-delle-parti-comuni) viene ripartito. openZEV applica le tariffe della
comunità valide nel periodo di fatturazione.

## Ripartizione per intervallo di misura

Per ogni intervallo $t$ (ad esempio un’ora), openZEV procede come segue.

### 1) Energia locale disponibile

L’energia locale disponibile corrisponde al minore tra due valori, la produzione e il consumo nello
stesso intervallo.

$$L(t) = \min(P_z(t), C_z(t))$$

Dove:
- $P_z(t)$ = produzione totale del RCP nell’intervallo $t$
- $C_z(t)$ = consumo totale del RCP nell’intervallo $t$
- $L(t)$ = energia locale disponibile

### 2) Quota di energia locale del partecipante

Un partecipante che utilizza il 20% dell’elettricità della comunità in un intervallo riceve il 20%
dell’energia locale disponibile, limitata al proprio consumo.

$$E_{local,p}(t) = \begin{cases}
\min\left(C_p(t),\; L(t) \cdot \frac{C_p(t)}{C_z(t)}\right) & \text{se } C_z(t) > 0 \\
0 & \text{se } C_z(t) = 0
\end{cases}$$

Dove:
- $C_p(t)$ = consumo del partecipante nell’intervallo $t$
- $C_z(t)$ = consumo totale del RCP nell’intervallo $t$
- $E_{local,p}(t)$ = energia locale attribuita al partecipante

### 3) Energia di rete del partecipante

La rete fornisce il resto del consumo di ciascun partecipante.

$$E_{grid,p}(t) = C_p(t) - E_{local,p}(t)$$

La produzione confluisce nella disponibilità comune. Anche chi produce più di quanto consuma può
dover pagare una quota di energia di rete se in quell’intervallo la comunità nel suo insieme ha
bisogno di prelevare energia dalla rete.

## Totali del periodo

Per ottenere i totali del periodo di fatturazione (ad esempio un mese civile), si sommano i valori
di tutti gli intervalli.

- **Energia locale:** somma di $E_{local,p}(t)$
- **Energia di rete:** somma di $E_{grid,p}(t)$
- **Energia immessa in rete:** somma delle quote di eccedenza immesse in rete attribuite al
  partecipante

Esempio per gennaio (744 ore)
- Alice: 168 kWh di energia locale + 98 kWh di energia di rete = 266 kWh in totale
- Bob: 240 kWh di energia locale + 147 kWh di energia di rete = 387 kWh in totale

## Applicazione delle tariffe

Una volta ripartita l’energia, vengono applicate le tariffe per tipo di energia:

| Tipo di energia | Tariffa applicata | Prezzo |
| --- | --- | --- |
| Energia locale | Tariffa locale, ad esempio HT/NT o quota fissa del produttore | Ad esempio, 0.10–0.12 CHF/kWh |
| Prelievo dalla rete | Tariffa di rete (HT/NT secondo l’orario) | Ad esempio, 0.18–0.28 CHF/kWh |
| Energia immessa in rete | Tariffa di immissione o [percentuale del prezzo di rete](07-tariff-configuration.md#percentuale-delle-tariffe-energetiche) | Ad esempio, 0.08 CHF/kWh |

Con una [quota fissa del produttore](07-tariff-configuration.md#quota-fissa-del-produttore), al
prezzo di immissione (supplementi compresi se previsti dalla tariffa) si aggiunge la quota della
differenza rispetto al prezzo di rete che spetta al produttore. Se la tariffa prevede un tetto,
il prezzo locale non può superarlo. In ogni intervallo chi acquista paga lo stesso prezzo che
riceve chi produce. In fattura figura la media ponderata in base ai kWh del singolo partecipante.
Le medie possono quindi variare da un partecipante all’altro.

**Riprendiamo l’esempio di gennaio.**

Ad Alice si applicano le seguenti tariffe di esempio.
- Energia locale: 168 kWh × 0.11 CHF/kWh (media HT/NT) = **CHF 18.48**
- Energia di rete: 98 kWh × 0.23 CHF/kWh (media HT/NT) = **CHF 22.54**
- Accredito per l’immissione in rete (se presente): 5 kWh × 0.08 CHF/kWh = **CHF −0.40**
- Canone fisso: CHF 50/mese = **CHF 50.00**

**Subtotale della fattura:** 18.48 + 22.54 − 0.40 + 50.00 = **CHF 90.62**

Se il RCP è soggetto all’IVA dell’8.1%, l’accredito di CHF 0.40 per l’immissione in rete riduce
l’importo che Alice deve pagare. La base imponibile comprende l’energia consumata e il canone.

- **Base IVA** = 18.48 + 22.54 + 50.00 = **CHF 91.02**
- **IVA** = 91.02 × 0.081 = **CHF 7.37** (arrotondata)
- **Totale fattura** = 90.62 + 7.37 = **CHF 97.99** prima dell’eventuale arrotondamento ai 5 centesimi

## Calcolo dei canoni fissi

Per i [canoni fissi](07-tariff-configuration.md#canone-fisso) condivisi o individuali si conteggia
il mese intero anche se l’adesione, il periodo di fatturazione e la validità della versione
tariffaria si sovrappongono per un solo giorno. I canoni condivisi sono ripartiti tra i partecipanti
interessati. Per i canoni annui si calcola un dodicesimo del prezzo annuo al mese. Gli importi
negativi figurano come accrediti.

| A chi o a cosa si applica il canone | Tariffa mensile | Tariffa annua |
| --- | --- | --- |
| Ogni partecipante | `monthly_fee` | `yearly_fee` |
| Ogni punto di misura assegnato | `per_metering_point_monthly_fee` | `per_metering_point_yearly_fee` |
| Intera comunità, in parti uguali o secondo i pesi | `shared_monthly_fee` | `shared_yearly_fee` |

Per i punti di misura si sommano le mensilità di tutti i contatori assegnati. Due contatori
assegnati in gennaio e febbraio danno quindi **4 mensilità**. Se l’assegnazione cambia durante
il mese, conta l’ultima valida nel periodo fatturato. Disattivare un contatore non pone fine
all’assegnazione.

**Esempio:** RCP con 3 partecipanti, ciascuno con 1 contatore

Gennaio, per partecipante:
- Canone amministrativo mensile di CHF 50 → **CHF 50 ciascuno**
- Canone di CHF 5 per contatore (un contatore a testa) → **CHF 5 ciascuno**
- Spese comuni di custodia dello stabile, CHF 90 per la comunità → **CHF 30 ciascuno**

Ogni fattura di gennaio comprende quindi CHF 85 di costi fissi. Il RCP incassa 3 × 50 + 3 × 5 + 90 =
**CHF 255**.

Un **canone mensile** di CHF 50 si applica *a ogni partecipante* (CHF 150 complessivi). Un **canone
condiviso** di CHF 90 costa invece CHF 90 a tutta la comunità, indipendentemente dal numero di
partecipanti.

### Canoni condivisi e variazioni dei partecipanti

openZEV ricalcola la ripartizione **ogni mese** per ogni versione tariffaria. Se in un dato mese
nessuno soddisfa i requisiti, il canone non viene addebitato.

**Esempio con un canone condiviso di CHF 60 al mese, fatturato da gennaio a marzo**

|  | genn. | febbr. | mar. | Totale |
|---|---|---|---|---|
| Alice (intero periodo) | 20.00 | 20.00 | 20.00 | 60.00 |
| Bob (intero periodo) | 20.00 | 20.00 | 20.00 | 60.00 |
| Carol (aderisce il 1° febbraio) | — | 20.00 | 20.00 | 40.00 |
| Dave (esce il 31 gennaio) | 20.00 | — | — | 20.00 |
| **Totale incassato** | 60.00 | 60.00 | 60.00 | **180.00** |

Come tutti coloro che sono stati attivi anche solo per una parte del periodo, Dave riceve una
fattura. Paga solo per gennaio, quando il canone si divideva tra lui, Alice e Bob. A febbraio e a
marzo Carol prende il suo posto e il canone si divide sempre per tre.

Gli importi si arrotondano al centesimo su ogni fattura. Se la divisione non dà un risultato esatto,
la comunità può incassare qualche centesimo in più o in meno. Per CHF 100 divisi tra 3 partecipanti
si fatturano CHF 33.33 a testa, per un totale di CHF 99.99. Con 6 partecipanti si fatturano CHF
16.67 a testa, per un totale di CHF 100.02. Si veda [Arrotondamento e IVA](#arrotondamento-e-iva).

Il canone condiviso può anche essere ripartito in base al **peso di ripartizione** anziché in parti
uguali (si veda [Chiave di
ripartizione](07-tariff-configuration.md#ripartizione-di-un-canone-condiviso)). Il calcolo mensile
rimane lo stesso, ma per determinare ciascuna quota si usa il rapporto tra il peso individuale e la somma dei pesi.

## Punti di misura delle parti comuni

Un contatore comune misura ad esempio il consumo di elettricità per l’illuminazione delle scale,
l’ascensore, la lavanderia o la pompa di calore condominiale.

Per un’[assegnazione alla comunità](04-metering-points.md#punti-di-misura-comuni-parti-comuni),
openZEV distingue tra consumo di energia locale e consumo di energia di rete. Ripartisce ciascuna
parte tra gli aventi diritto secondo il [peso di
ripartizione](03-participant-management.md#peso-di-ripartizione) e applica le consuete tariffe alla
quota di ciascuno. Anche il titolare del contatore paga la sua quota.

**Esempio con un prelievo giornaliero di 12 kWh e quattro partecipanti**

| Partecipante | Peso | Quota | Energia fatturata |
| --- | --- | --- | --- |
| Alice | 1 | 12.5 % | 1.5 kWh |
| Bob | 1 | 12.5 % | 1.5 kWh |
| Carol | 2 | 25.0 % | 3.0 kWh |
| Dave | 4 | 50.0 % | 6.0 kWh |
| **Totale** | **8** | **100 %** | **12 kWh** |

Questi kWh si aggiungono ai totali `total_local_kwh` e `total_grid_kwh` di ciascun partecipante. In
fattura la dicitura **Quota comunitaria** (*Gemeinschaftsanteil*) distingue le relative voci dal
consumo personale.

### Verifica giornaliera dei partecipanti aventi diritto

Per l’energia delle parti comuni fa stato la **data della lettura**. Chi aderisce il 16 febbraio non
paga per l’energia misurata il 15 febbraio. Chi lascia la comunità partecipa alla ripartizione fino
alla data di uscita inclusa.

> **I canoni si calcolano per mese, l’energia per giorno.** Il canone per punto di misura di un
> contatore comune è mensile. Lo condividono tutti coloro che hanno fatto parte della comunità anche
> solo per una parte del mese. L’energia viene ripartita giorno per giorno. La stessa distinzione
> vale per i canoni e i consumi personali.

### Ripartizione simmetrica della produzione

Se il contatore comune è di produzione o bidirezionale, l’energia in uscita è accreditata agli
stessi partecipanti e con gli stessi pesi usati per ripartire il consumo.

### Cambio di assegnazione durante il periodo

Per ogni lettura conta l’assegnazione valida quel giorno. Se la ripartizione è **Personale** a
gennaio e **Comunitaria** da febbraio, a gennaio si addebita l’intero consumo al titolare e a
febbraio lo si ripartisce. Ogni lettura è fatturata una sola volta.

## Arrotondamento e IVA

**Precisione:**
- Quantità di energia a quattro decimali (0.0001 kWh), con arrotondamento commerciale.
  Ad esempio, 1.23445 kWh diventa 1.2345 kWh.
- Prezzi unitari: 5 decimali (ad esempio, 0.12345 CHF/kWh)
- Totale di ogni posizione arrotondato a 2 decimali (CHF 0.01)
- Subtotale della fattura arrotondato a 2 decimali

L’**IVA** dipende dal [trattamento IVA](02-zev-setup.md#configurazione-delliva) scelto per il RCP.

- **Soggetto a IVA** — openZEV aggiunge l’IVA sulle forniture del RCP al partecipante. La base
  imponibile comprende consumi, canoni e oneri imponibili, dedotti gli sconti su queste forniture.
  Sono esclusi la remunerazione del produttore e gli [importi di
  transito](07-tariff-configuration.md#iva).
- **Non soggetto — includere l’IVA nei prezzi** — l’aliquota si applica direttamente ai prezzi
  dell’energia di rete, dell’utilizzazione della rete, dei tributi e della misurazione. L’IVA non
  figura come voce separata.
- **Non soggetto a IVA** — non si applica l’IVA.
- Fa stato l’aliquota in vigore l’ultimo giorno del periodo di fatturazione, indicata in
  [Piattaforma → Impostazioni → IVA](14-admin-console.md#impostazioni-iva).
- In assenza di un’aliquota attiva si applica lo 0%.

L’immissione in rete, personale o condivisa, resta esclusa dalla base imponibile del partecipante
anche se un prezzo di immissione negativo dà luogo a un addebito. Verifichi con il suo consulente
fiscale il contratto con il gestore di rete e gli obblighi IVA del produttore.

**Totale finale**

$$\text{Totale fattura} = \text{Subtotale} + \text{IVA} + \text{Arrotondamento}$$

## Schema della fatturazione

```mermaid
flowchart TD
  A[Avvio della fatturazione] --> B[Letture IN/OUT del partecipante nel periodo]
  B --> C[Totali IN/OUT del RCP per intervallo]
  C --> D[Tariffe e fasce tariffarie attive]
  D --> E[Per ogni lettura IN del partecipante]
  E --> F[Energia locale disponibile = minimo tra produzione e consumo del RCP]
  F --> G[Ripartizione proporzionale dell’energia locale]
  G --> H[Calcolo del fabbisogno residuo di energia di rete]
  H --> I[Applicazione delle tariffe locali e di rete per l’intervallo]
  I --> J[Accredito delle vendite locali e calcolo della remunerazione per l’immissione]
  J --> K[Calcolo dei canoni fissi per mese o per punto di misura]
  K --> L[Arrotondamento delle singole voci e del subtotale]
  L --> M[Applicazione del trattamento IVA del RCP]
  M --> N[Creazione della fattura con le singole voci]
  N --> O[Fine]
```

Il calcolo è implementato in `backend/invoices/engine.py` (`generate_invoice`).

## Verifica da parte dei partecipanti

Controlli il periodo di fatturazione, poi confronti le letture e le tariffe con la fattura.

1. La somma di energia locale ed energia di rete corrisponde al consumo. Verifichi separatamente le
   immissioni in rete.
2. I prezzi corrispondono alle tariffe applicabili. Un prezzo di immissione positivo dà un credito e
   un prezzo negativo dà un addebito.
3. Gli importi delle singole voci e l’IVA sono arrotondati al centesimo. La somma del subtotale,
   dell’eventuale IVA esposta separatamente e dell’arrotondamento corrisponde al totale della
   fattura.

## Perché ripartire l’energia per intervallo?

Due economie domestiche con lo stesso consumo mensile possono pagare importi diversi. Con letture
orarie, ogni mezz’ora o ogni quarto d’ora, l’energia solare prodotta a mezzogiorno copre il consumo
degli apparecchi in funzione in quel momento. Non può coprire il consumo dopo il tramonto. Con
letture giornaliere si considerano tutti i consumi della giornata insieme, quindi anche a quelli
serali può essere attribuita una quota della produzione di mezzogiorno.

## Casi particolari

### Consumo nullo della comunità

Se non vi è consumo, l’energia locale disponibile è pari a zero. Tutta la produzione è immessa in
rete e remunerata secondo la tariffa di immissione.

### Misure parziali

Se per un periodo mancano letture del contatore di un partecipante, tenga conto dei punti
seguenti.
- openZEV non effettua stime. Per gli intervalli mancanti considera il consumo pari a zero.
- In **Panoramica** la verifica del periodo segnala le lacune prima della generazione della fattura.
- Importi i dati mancanti, poi rigeneri la bozza della fattura.

### Sostituzione del contatore

Il primo e l’ultimo giorno dell’assegnazione sono inclusi. Se il nuovo contatore entra in servizio
il 1° febbraio, imposti **Valido al** sul 31 gennaio per la vecchia assegnazione e **Valido dal**
sul 1° febbraio per la nuova.

## Esempio di calcolo con due intervalli di un’ora

| Intervallo | Produzione | Consumo | Energia locale disponibile | Alice (locale + rete) | Bob (locale + rete) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mattina | 10 kWh | 20 kWh | 10 kWh | 4 + 4 kWh | 6 + 6 kWh |
| Pomeriggio | 30 kWh | 12 kWh | 12 kWh | 6 + 0 kWh | 6 + 0 kWh |
| **Totale** | **40 kWh** | **32 kWh** | **22 kWh** | **10 + 4 kWh** | **12 + 6 kWh** |

Nel pomeriggio, la comunità esporta i restanti 18 kWh. I partecipanti pagano solo per i 12 kWh che
consumano.

A CHF 0.10/kWh per l’energia locale e CHF 0.30/kWh per l’elettricità dalla rete, Alice paga 10 ×
0.10 + 4 × 0.30 = **CHF 2.20** per l’energia.
