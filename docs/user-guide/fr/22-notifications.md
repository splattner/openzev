# Notifications

La cloche en haut à droite indique le nombre de notifications non lues. Sélectionnez-la pour consulter les dernières notifications. Celles qui concernent une facture n’en indiquent jamais le montant. Pour les documents, le titre saisi par l’expéditeur peut apparaître.

![Liste des notifications sous la cloche](../screenshots/19-notifications.png)

## Événements signalés

La cloche signale des événements. Pour repérer les problèmes en cours, par exemple des prix ou des relevés manquants, consultez la vue d’ensemble de la **Facturation** et la page **Qualité des données**.

| Votre rôle | Vous recevez une notification dans les cas suivants |
|---|---|
| Participant | Une facture vous est envoyée ou un document (décompte annuel, avis, contrat…) est mis à votre disposition. Une de vos factures est payée ou de nouveaux relevés sont disponibles pour l’un de vos points de mesure. |
| Gestionnaire | Une importation se termine ou échoue, sauf si vous l’avez lancée vous-même. La génération des factures d’une période réussit ou échoue. Le contrôle quotidien détecte de nouvelles journées sans relevé pour un point de mesure affecté à un participant à facturer. |

Vous recevez les notifications destinées aux participants dès que votre participation est liée à votre compte, même avant sa date de début. Les notifications relatives aux factures et aux documents ouvrent **Mes documents**. Si plusieurs importations concernent le même compteur le même jour, les notifications non lues sont regroupées et indiquent toute la période couverte.

## Journées sans relevé

Sélectionnez l’alerte pour ouvrir la page **Qualité des données** du RCP aux dates concernées. Si deux
points de mesure n’ont aucun relevé le même jour, openZEV compte deux journées sans relevé. L’alerte
décrit la situation au moment du contrôle. Une importation ultérieure a peut-être déjà comblé la lacune.

La section [Alertes pour les gestionnaires](06-metering-analysis.md#alertes-pour-les-gestionnaires)
explique le contrôle et la marche à suivre pour recevoir ces alertes par e-mail.

## Utiliser la cloche

- Lorsque vous sélectionnez une notification non lue, openZEV la marque comme lue et ouvre le lien associé, s’il existe.
- **Tout marquer comme lu** remet le compteur à zéro. Le bouton n’apparaît que si vous avez des notifications non lues.
- Si la liste concerne plusieurs communautés, chaque ligne indique la communauté concernée. Les alertes de relevés manquants l’indiquent toujours.
- Si le chargement échoue, sélectionnez **Réessayer**. Les notifications déjà chargées restent visibles si l’actualisation échoue.
- Tant que la page reste ouverte, le compteur s’actualise environ une fois par minute.

Les notifications disparaissent lorsque votre participation ou vos droits de gestion prennent fin, ou si la communauté est désactivée. Si vous retrouvez votre accès, les notifications encore conservées réapparaissent. Après votre départ, vous pouvez encore consulter sous **Mes documents** les documents reçus qui n’ont pas été retirés.

## Durée de conservation

Par défaut, openZEV supprime les notifications lues 30 jours après leur lecture et les notifications non lues après 180 jours. Pour modifier ces délais, consultez le chapitre [Administration de la plateforme](14-admin-console.md).
