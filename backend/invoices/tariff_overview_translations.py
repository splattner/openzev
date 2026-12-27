"""Tariff overview PDF translations — pure data, no logic.

Category labels (Energie / Netzgebühren / Abgaben / Messtarif) are
deliberately *not* duplicated here — the context builder reads them from
``INVOICE_TRANSLATIONS`` so the overview and the invoice cannot describe the
same category with two different words.
"""

TARIFF_OVERVIEW_TRANSLATIONS: dict[str, dict] = {
    "de": {
        "fixed_share_vat": "Beim festen Produzentenanteil enthält der Netzpreis im Tagesmittel bereits die anfallende Vorsteuer. Die Netzkomponenten sind netto ausgewiesen.",
        "document_label": "Tarifübersicht",
        "all_versions": "Alle Versionen",
        "vat_label": "MWST",
        "vat_not_registered": "Nicht MWST-pflichtig",
        "vat_registered": "MWST-pflichtig",
        "vat_inclusive": "MWST inklusive",
        "vat_note_registered": "Alle Preise verstehen sich exklusive MWST.",
        "vat_note_inclusive": (
            "Die Preise sind netto ausgewiesen. Auf der Rechnung wird die MWST "
            "aufgeschlagen, da sie in den bezogenen Vorleistungen bereits enthalten ist."
        ),
        "valid_open": "ab {date}",
        "illustrative_grid_price": "Beispielpreis mit Netztarifen vom {date}",
        "grid_reference_date": "Stichtag für Netztarife {date}",
        "valid_span": "{start} – {end}",
        "no_tariffs": "Für dieses Datum sind keine Tarife konfiguriert.",
        "unit_rp": "Rp./kWh",
        "unit_chf_month": "CHF/Mt.",
        "unit_chf_year": "CHF/Jahr",
        "unit_percent": "%",
        "dynamic_average_label": "Zeitgewichteter dynamischer Durchschnitt",
        "dynamic_partial_label": "Unvollständiger dynamischer Durchschnitt",
        "dynamic_unavailable_label": "Dynamischer Preis nicht verfügbar",
        "dynamic_reference_dates": " ({start} – {end})",
        "dynamic_minimum": ", mindestens {price} {unit}",
        "premium_reference_dates": " ({quarter}: {start} – {end})",
        "premium_formula": ", Marktpreis + max(0, {price} {unit} − Referenzmarktpreis des Quartals)",
        "quarter": "Q{number} {year}",
        "fee_per_metering_point": "pro Messpunkt",
        "fee_shared_equal": "Gemeinschaftskosten, zu gleichen Teilen aufgeteilt",
        "fee_shared_weight": "Gemeinschaftskosten, nach Gewichtung aufgeteilt",
        "footnote_multiband_base": (
            "Der gezeigte Basispreis gilt ausserhalb der eingeschränkten Tarifzeiten. "
            "Der effektive Preis richtet sich nach der Tarifperiode zum Verbrauchszeitpunkt."
        ),
        "footnote_dynamic_average": (
            "Dieser Tarif wird über einen dynamischen Preis abgerechnet. Der "
            "gezeigte Preis ist der nach Intervalldauer gewichtete Durchschnitt "
            "aus bis zu 30 Tagen innerhalb der Tarifgültigkeit, kein fester Tarif."
        ),
        "footnote_dynamic_partial": (
            "Die dynamische Preisreihe ist im gezeigten Zeitraum unvollständig. "
            "Der Durchschnitt berücksichtigt nur die vorhandenen Intervalle."
        ),
        "footnote_dynamic_unavailable": (
            "Für den gezeigten Zeitraum wurde kein dynamischer Preis abgerufen. "
            "Deshalb wird kein Ersatzpreis angezeigt."
        ),
        "footnote_premium_average": (
            "Zeitgewichteter Durchschnitt über die gezeigten Tage, einschliesslich der "
            "Prämie des Quartals."
        ),
        "footnote_premium_partial": (
            "Durchschnitt der vorhandenen Intervalle der gezeigten Tage, einschliesslich "
            "der Prämie des Quartals. Einige Marktpreise fehlen."
        ),
        "footnote_premium_unavailable": (
            "Für diesen Tarif fehlen Marktpreise oder der Referenzmarktpreis des Quartals."
        ),
        "billing_modes": {
            "energy": "Nach Energie",
            "fixed_share": "Lokale Energie",
            "percentage_of_energy": "Prozentsatz der Energietarife",
            "monthly_fee": "Monatliche Gebühr",
            "yearly_fee": "Jahresgebühr",
            "per_metering_point_monthly_fee": "Monatliche Gebühr pro Messpunkt",
            "per_metering_point_yearly_fee": "Jahresgebühr pro Messpunkt",
            "shared_monthly_fee": "Geteilte Monatsgebühr",
            "shared_yearly_fee": "Geteilte Jahresgebühr",
        },
    },
    "fr": {
        "fixed_share_vat": "Pour la part fixe du producteur, le prix du réseau utilisé dans la moyenne journalière inclut déjà la TVA en amont applicable. Les composantes du réseau sont indiquées hors TVA.",
        "document_label": "Aperçu des tarifs",
        "all_versions": "Toutes les versions",
        "vat_label": "TVA",
        "vat_not_registered": "Non assujetti à la TVA",
        "vat_registered": "Assujetti à la TVA",
        "vat_inclusive": "TVA incluse",
        "vat_note_registered": "Tous les prix s'entendent hors TVA.",
        "vat_note_inclusive": (
            "Les prix indiqués sont nets. La TVA est ajoutée sur la facture, "
            "car elle est déjà comprise dans les prestations en amont."
        ),
        "valid_open": "dès le {date}",
        "illustrative_grid_price": "Prix indicatif selon les tarifs du réseau au {date}",
        "grid_reference_date": "Date de référence des tarifs du réseau {date}",
        "valid_span": "{start} – {end}",
        "no_tariffs": "Aucun tarif n'est configuré pour cette date.",
        "unit_rp": "cts/kWh",
        "unit_chf_month": "CHF/mois",
        "unit_chf_year": "CHF/an",
        "unit_percent": "%",
        "dynamic_average_label": "Moyenne dynamique pondérée dans le temps",
        "dynamic_partial_label": "Moyenne dynamique incomplète",
        "dynamic_unavailable_label": "Prix dynamique indisponible",
        "dynamic_reference_dates": " ({start} – {end})",
        "dynamic_minimum": ", au minimum {price} {unit}",
        "premium_reference_dates": " ({quarter} : {start} – {end})",
        "premium_formula": (
            ", prix du marché + max(0, {price} {unit} − prix de marché de référence du trimestre)"
        ),
        "quarter": "T{number} {year}",
        "fee_per_metering_point": "par point de mesure",
        "fee_shared_equal": "Frais communs, répartis à parts égales",
        "fee_shared_weight": "Frais communs, répartis selon la pondération",
        "footnote_multiband_base": (
            "Le prix de base indiqué est le tarif en dehors des plages horaires. "
            "Le prix effectif suit la plage en vigueur au moment de la consommation."
        ),
        "footnote_dynamic_average": (
            "Ce tarif est facturé sur la base d'un prix dynamique. Le prix "
            "indiqué est la moyenne pondérée par la durée des intervalles sur "
            "30 jours au plus pendant la validité du tarif, et non un tarif fixe."
        ),
        "footnote_dynamic_partial": (
            "La série de prix dynamique est incomplète pour la période indiquée. "
            "La moyenne ne tient compte que des intervalles disponibles."
        ),
        "footnote_dynamic_unavailable": (
            "Aucun prix dynamique n'a été récupéré pour la période indiquée. "
            "Aucun prix de remplacement n'est donc affiché."
        ),
        "footnote_premium_average": (
            "Moyenne pondérée dans le temps sur les dates indiquées, prime du "
            "trimestre comprise."
        ),
        "footnote_premium_partial": (
            "Moyenne des intervalles disponibles sur les dates indiquées, prime du "
            "trimestre comprise. Certains prix du marché manquent."
        ),
        "footnote_premium_unavailable": (
            "Les prix du marché ou le prix de marché de référence du trimestre "
            "manquent pour ce tarif."
        ),
        "billing_modes": {
            "energy": "Selon l'énergie",
            "fixed_share": "Énergie locale",
            "percentage_of_energy": "Pourcentage des tarifs d'énergie",
            "monthly_fee": "Redevance mensuelle",
            "yearly_fee": "Redevance annuelle",
            "per_metering_point_monthly_fee": "Redevance mensuelle par point de mesure",
            "per_metering_point_yearly_fee": "Redevance annuelle par point de mesure",
            "shared_monthly_fee": "Redevance mensuelle partagée",
            "shared_yearly_fee": "Redevance annuelle partagée",
        },
    },
    "it": {
        "fixed_share_vat": "Per la quota fissa del produttore, il prezzo di rete usato nella media giornaliera include già l’imposta precedente applicabile. Le componenti di rete sono indicate al netto dell’IVA.",
        "document_label": "Panoramica tariffe",
        "all_versions": "Tutte le versioni",
        "vat_label": "IVA",
        "vat_not_registered": "Non soggetto a IVA",
        "vat_registered": "Soggetto a IVA",
        "vat_inclusive": "IVA inclusa",
        "vat_note_registered": "Tutti i prezzi si intendono IVA esclusa.",
        "vat_note_inclusive": (
            "I prezzi indicati sono netti. L'IVA viene aggiunta sulla fattura, "
            "poiché è già inclusa nelle prestazioni a monte."
        ),
        "valid_open": "dal {date}",
        "illustrative_grid_price": "Prezzo indicativo basato sulle tariffe di rete del {date}",
        "grid_reference_date": "Data di riferimento delle tariffe di rete {date}",
        "valid_span": "{start} – {end}",
        "no_tariffs": "Per questa data non sono configurate tariffe.",
        "unit_rp": "ct/kWh",
        "unit_chf_month": "CHF/mese",
        "unit_chf_year": "CHF/anno",
        "unit_percent": "%",
        "dynamic_average_label": "Media dinamica ponderata nel tempo",
        "dynamic_partial_label": "Media dinamica incompleta",
        "dynamic_unavailable_label": "Prezzo dinamico non disponibile",
        "dynamic_reference_dates": " ({start} – {end})",
        "dynamic_minimum": ", almeno {price} {unit}",
        "premium_reference_dates": " ({quarter}: {start} – {end})",
        "premium_formula": (
            ", prezzo di mercato + max(0, {price} {unit} − prezzo di mercato di riferimento del trimestre)"
        ),
        "quarter": "T{number} {year}",
        "fee_per_metering_point": "per punto di misura",
        "fee_shared_equal": "Costi comuni, ripartiti in parti uguali",
        "fee_shared_weight": "Costi comuni, ripartiti secondo la ponderazione",
        "footnote_multiband_base": (
            "Il prezzo di base indicato è la tariffa al di fuori delle fasce "
            "orarie. Il prezzo effettivo segue la fascia in vigore al momento "
            "del consumo."
        ),
        "footnote_dynamic_average": (
            "Questa tariffa viene fatturata in base a un prezzo dinamico. Il prezzo indicato "
            "è la media dei prezzi ponderata in base alla durata degli intervalli, calcolata su "
            "un massimo di 30 giorni nel periodo di validità della tariffa. Non è una tariffa fissa."
        ),
        "footnote_dynamic_partial": (
            "La serie dei prezzi dinamici è incompleta per il periodo indicato. "
            "La media considera soltanto gli intervalli disponibili."
        ),
        "footnote_dynamic_unavailable": (
            "Non è stato recuperato alcun prezzo dinamico per il periodo indicato. "
            "Non viene quindi mostrato un prezzo sostitutivo."
        ),
        "footnote_premium_average": (
            "Media ponderata nel tempo sulle date indicate, premio del trimestre incluso."
        ),
        "footnote_premium_partial": (
            "Media degli intervalli disponibili sulle date indicate, premio del "
            "trimestre incluso. Mancano alcuni prezzi di mercato."
        ),
        "footnote_premium_unavailable": (
            "Per questa tariffa mancano i prezzi di mercato o il prezzo di mercato di "
            "riferimento del trimestre."
        ),
        "billing_modes": {
            "energy": "Per energia",
            "fixed_share": "Quota fissa del produttore",
            "percentage_of_energy": "Percentuale delle tariffe energetiche",
            "monthly_fee": "Canone mensile",
            "yearly_fee": "Canone annuale ripartito per mese",
            "per_metering_point_monthly_fee": "Canone mensile per punto di misura",
            "per_metering_point_yearly_fee": "Canone annuale per punto di misura ripartito per mese",
            "shared_monthly_fee": "Canone mensile ripartito tra i partecipanti",
            "shared_yearly_fee": "Canone annuale ripartito tra i partecipanti, per mese",
        },
    },
    "en": {
        "fixed_share_vat": "Fixed-share daily means already include applicable input VAT in the grid price. Grid components are shown net.",
        "document_label": "Tariff overview",
        "all_versions": "All versions",
        "vat_label": "VAT",
        "vat_not_registered": "Not VAT-registered",
        "vat_registered": "VAT-registered",
        "vat_inclusive": "VAT inclusive",
        "vat_note_registered": "All prices are exclusive of VAT.",
        "vat_note_inclusive": (
            "Prices shown are net. VAT is added on the invoice, because it is "
            "already included in the upstream services purchased."
        ),
        "valid_open": "from {date}",
        "illustrative_grid_price": "Illustrative price using grid rates on {date}",
        "grid_reference_date": "Grid rate reference date {date}",
        "valid_span": "{start} – {end}",
        "no_tariffs": "No tariffs are configured for this date.",
        "unit_rp": "Rp./kWh",
        "unit_chf_month": "CHF/mo.",
        "unit_chf_year": "CHF/yr.",
        "unit_percent": "%",
        "dynamic_average_label": "Time-weighted dynamic average",
        "dynamic_partial_label": "Incomplete dynamic average",
        "dynamic_unavailable_label": "Dynamic price unavailable",
        "dynamic_reference_dates": " ({start} – {end})",
        "dynamic_minimum": ", at least {price} {unit}",
        "premium_reference_dates": " ({quarter}: {start} – {end})",
        "premium_formula": ", market price + max(0, {price} {unit} − reference market price of the quarter)",
        "quarter": "Q{number} {year}",
        "fee_per_metering_point": "per metering point",
        "fee_shared_equal": "Community costs, split equally",
        "fee_shared_weight": "Community costs, split by weight",
        "footnote_multiband_base": (
            "The base price shown is the tariff outside its time-band "
            "restrictions. The effective price follows whichever band applies "
            "at the time of consumption."
        ),
        "footnote_dynamic_average": (
            "This tariff is billed from a dynamic price. The price shown is "
            "weighted by interval duration over up to 30 days within the tariff's "
            "validity; it is not a fixed rate."
        ),
        "footnote_dynamic_partial": (
            "The dynamic price series is incomplete for the period shown. The "
            "average uses only the intervals that are available."
        ),
        "footnote_dynamic_unavailable": (
            "No dynamic price was fetched for the period shown, so no substitute "
            "price is displayed."
        ),
        "footnote_premium_average": (
            "Time-weighted average for the dates shown, including the quarter's premium."
        ),
        "footnote_premium_partial": (
            "Average of the available intervals for the dates shown, including the "
            "quarter's premium. Some market prices are missing."
        ),
        "footnote_premium_unavailable": (
            "Market prices or the quarter's reference market price are missing for "
            "this tariff."
        ),
        "billing_modes": {
            "energy": "By energy",
            "fixed_share": "Local energy",
            "percentage_of_energy": "Percentage of energy tariffs",
            "monthly_fee": "Monthly fee",
            "yearly_fee": "Yearly fee",
            "per_metering_point_monthly_fee": "Monthly fee per metering point",
            "per_metering_point_yearly_fee": "Yearly fee per metering point",
            "shared_monthly_fee": "Shared monthly fee",
            "shared_yearly_fee": "Shared yearly fee",
        },
    },
    "rm": {
        "fixed_share_vat": (
            "En cas d'ina part fixa dal producent cumpiglia il pretsch mesaun dal di per l'energia da la rait "
            "gia la taglia preliminara applitgabla. Las cumponentas da la rait èn inditgadas net."
        ),
        "document_label": "Survista da las tariffas",
        "all_versions": "Tut las versiuns",
        "vat_label": "TPV",
        "vat_not_registered": "Betg inscrit en il register da la TPV",
        "vat_registered": "Inscrit en il register da la TPV",
        "vat_inclusive": "TPV inclusa",
        "vat_note_registered": "Tut ils pretschs èn inditgads senza TPV.",
        "vat_note_inclusive": (
            "Ils pretschs èn inditgads net. La TPV vegn agiuntada al quint, perquai ch'ella è gia cumpigliada en "
            "las prestaziuns preliminaras retratgas."
        ),
        "valid_open": "a partir dals {date}",
        "illustrative_grid_price": "Pretsch d'exempel cun las tariffas da la rait dals {date}",
        "grid_reference_date": "Di da referenza per las tariffas da rait {date}",
        "valid_span": "{start} – {end}",
        "no_tariffs": "Per questa data n'èn naginas tariffas configuradas.",
        "unit_rp": "Rp./kWh",
        "unit_chf_month": "CHF/mais",
        "unit_chf_year": "CHF/onn",
        "unit_percent": "%",
        "dynamic_average_label": "Media dinamica ponderada tenor la durada",
        "dynamic_partial_label": "Media dinamica incumpletta",
        "dynamic_unavailable_label": "Pretsch dinamic betg disponibel",
        "dynamic_reference_dates": " ({start} – {end})",
        "dynamic_minimum": ", almain {price} {unit}",
        "premium_reference_dates": " ({quarter}: {start} – {end})",
        "premium_formula": ", pretsch da martgà + max(0, {price} {unit} − pretsch da martgà da referenza dal quartal)",
        "quarter": "Q{number} {year}",
        "fee_per_metering_point": "per punct da mesiraziun",
        "fee_shared_equal": "Custs cuminaivels, repartids en parts egualas",
        "fee_shared_weight": "Custs cuminaivels, repartids tenor il pais",
        "footnote_multiband_base": (
            "Il pretsch da basa inditgà vala ordaifer las faschas oraras cun tariffas specificas. Il pretsch "
            "effectiv dependa da la perioda da tariffa che vala il mument dal consum."
        ),
        "footnote_dynamic_average": (
            "Questa tariffa vegn facturada cun in pretsch dinamic. Il pretsch inditgà è la media da maximalmain "
            "30 dis entaifer la durada da validitad da la tariffa, ponderada tenor la durada dals intervals. La "
            "tariffa n'è betg fixa."
        ),
        "footnote_dynamic_partial": (
            "La seria da pretschs dinamics è incumpletta per la perioda inditgada. La media resguarda mo ils "
            "intervals avant maun."
        ),
        "footnote_dynamic_unavailable": (
            "Per la perioda inditgada n'è vegnì consultà nagin pretsch dinamic. Perquai na vegn mussà nagin "
            "pretsch da substituziun."
        ),
        "footnote_premium_average": "Media ponderada tenor la durada per ils dis inditgads, inclus la premia dal quartal.",
        "footnote_premium_partial": (
            "Media dals intervals avant maun per ils dis inditgads, inclus la premia dal quartal. I mancan "
            "singuls pretschs da martgà."
        ),
        "footnote_premium_unavailable": "Per questa tariffa mancan ils pretschs da martgà u il pretsch da martgà da referenza dal quartal.",
        "billing_modes": {
            "energy": "Tenor l'energia",
            "fixed_share": "Energia locala",
            "percentage_of_energy": "Procentuala da las tariffas d'energia",
            "monthly_fee": "Taxa mensila",
            "yearly_fee": "Taxa annuala",
            "per_metering_point_monthly_fee": "Taxa mensila per punct da mesiraziun",
            "per_metering_point_yearly_fee": "Taxa annuala per punct da mesiraziun",
            "shared_monthly_fee": "Taxa mensila repartida",
            "shared_yearly_fee": "Taxa annuala repartida",
        },
    },
}
