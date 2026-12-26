# Guide utilisateur openZEV

Ce guide s’adresse aux participants et aux gestionnaires d’un regroupement dans le cadre de la consommation propre (RCP) ainsi qu’aux administrateurs de la plateforme. Il couvre aussi les RCP virtuels (RCPv). Les captures d’écran montrent l’interface en allemand. Les instructions reprennent les libellés de l’interface en français.

## Premiers pas

- **[Premiers pas avec openZEV](01-getting-started.md)** — Installez la démo ou mettez openZEV en production avec Docker Compose ou Kubernetes. Créez le premier compte administrateur ou essayez les comptes de démo.
- **[Rôles et autorisations](11-roles-and-permissions.md)** — Distinguez le rôle sur la plateforme des droits d’accès propres à chaque communauté.
- **[Notifications](22-notifications.md)** — Découvrez les événements signalés par la cloche et la durée de conservation des notifications.

## Planification

- **[Calculateur de rentabilité du RCPv](13-feasibility-calculator.md)** — Avant de créer un RCP, estimez les économies, le délai d’amortissement, le rendement et la répartition des gains entre producteur et consommateurs.

## Mise en place du RCP

- **[Configurer le RCP](02-zev-setup.md)** — Créez et configurez votre premier RCP.
- **[Gestion des participants](03-participant-management.md)** — Ajoutez des participants et tenez leurs données à jour.
- **[Points de mesure](04-metering-points.md)** — Choisissez le type de compteur, configurez les points de mesure et vérifiez les affectations.

## Exploitation et gestion des données

- **[Importation des données de mesure](05-metering-import.md)** — Importez des fichiers CSV, Excel ou SDAT-CH.
- **[Analyse des données de mesure](06-metering-analysis.md)** — Consultez les graphiques, filtrez les relevés et contrôlez la qualité des données.
- **[Configuration des tarifs](07-tariff-configuration.md)** — Définissez les tarifs, les périodes tarifaires et les prix ou importez-les auprès de votre gestionnaire de réseau.

## Facturation

- **[Répartition de l’énergie et facturation](08-billing-allocation-explained.md)** — Suivez le calcul de la facture à partir de chaque relevé.
- **[Gestion des factures](09-invoice-management.md)** — Générez les PDF, suivez les factures, gérez les liens d’accès des participants et établissez les décomptes annuels et les aperçus fiscaux.
- **[Configuration des e-mails](10-email-configuration.md)** — Adaptez les modèles, envoyez les e-mails et relancez les envois.

## Administration

- **[Administration de la plateforme](14-admin-console.md)** — Gérez les communautés, les comptes, les paramètres régionaux, la TVA, les modèles et les fonctions disponibles.
- **[Exportation et importation d’un RCP](17-zev-transfer.md)** — Transférez une communauté entière d’une instance à l’autre au moyen d’une archive.
- **[Sauvegardes](18-backups.md)** — Créez des sauvegardes chiffrées et vérifiables de l’instance ou d’une seule communauté, en local ou sur S3.

## Automatisation

- **[Clés API](16-api-keys.md)** — Utilisez une clé de longue durée pour appeler l’API depuis un script.
- **[Vos données énergétiques](20-energy-data.md)** — Connectez Solar Manager ou transmettez les données de votre installation photovoltaïque derrière le compteur pour connaître votre taux d’autarcie réel.
- **[Analyses et Grafana](21-analytics-and-grafana.md)** (bêta) — Consultez les mesures auxquelles vous avez accès (énergie locale, prélèvement sur le réseau, injection) depuis Grafana, un tableur ou un script.
- **[Flux des prix de l’électricité](23-price-feed.md)** — Utilisez les prix du kWh de la communauté dans evcc, Home Assistant ou sur un autre appareil.
- **[Assistants IA (MCP)](19-ai-assistants.md)** — Interrogez vos données openZEV depuis Claude Code, Codex, n8n ou un autre client compatible MCP.

## Référence

- **[Dépannage](12-troubleshooting.md)** — Trouvez une solution aux problèmes courants.
- **[Glossaire](15-glossary.md)** — Retrouvez les termes et les notions utilisés dans openZEV.

## Se repérer dans l’interface

Vos droits peuvent varier d’une communauté à l’autre. Consultez le chapitre [Rôles et autorisations](11-roles-and-permissions.md).

- Les **administrateurs** gèrent les comptes, les paramètres de la plateforme et toutes les communautés.
- Les **gestionnaires** (**Gestion**) s’occupent des participants, des relevés, des tarifs et de la facturation de leurs communautés.
- L’accès **Consultation (lecture seule)** permet de consulter les données de la communauté sans les modifier.
- Les **participants** peuvent consulter leurs propres relevés et télécharger les factures reçues sous **Mes documents**.
