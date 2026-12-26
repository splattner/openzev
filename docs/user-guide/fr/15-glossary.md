# Glossaire

## A

**Administrateur**
Le rôle d’administrateur donne accès à tous les RCP, aux paramètres de la plateforme et à tous les comptes. Voir [Rôles et autorisations](11-roles-and-permissions.md).

**Autoconsommation et autarcie**
Le **taux d’autoconsommation** indique la part de la production consommée sur place. Le **taux d’autarcie** indique la part de la consommation couverte par cette production. Si la communauté utilise 60 des 80 kWh qu’elle produit et consomme 100 kWh en tout, son taux d’autoconsommation est de 75 % et son taux d’autarcie de 60 %.

## C

**camt.054**
Avis détaillé des paiements reçus, fourni par la banque sous forme de fichier XML dans l’e-banking. Voir [Importer les paiements de la banque](09-invoice-management.md#importer-les-paiements-de-la-banque).

**Clé de répartition**
Pour les frais communs, vous pouvez répartir le montant à parts égales entre les participants (par défaut) ou selon leur pondération. Voir [Répartition des frais communs](07-tariff-configuration.md#répartition-des-frais-communs).

**Communauté**
Dans openZEV, ce terme désigne un RCP ou un RCPv.

**Communauté électrique locale (CEL)** (*Lokale Elektrizitätsgemeinschaft*, LEG)
Les membres d’une CEL échangent de l’électricité locale via le réseau public. openZEV facture les RCP et les RCPv. L’[importation SDAT-CH](05-metering-import.md#format-sdat-ch) exclut les données de décompte des CEL.

**Compteur bidirectionnel**
Un compteur bidirectionnel mesure séparément l’électricité prélevée et l’électricité injectée au point de mesure. Si les panneaux solaires se trouvent derrière le compteur, seule la production excédentaire y est enregistrée comme injection.

**Compteur de production**
Voir **Point de mesure**, type *Production*.

**Comptage du surplus** (*Überschussmessung*, comptage net)
Lorsque l’installation de production se trouve derrière un compteur bidirectionnel, ce dernier enregistre uniquement le surplus injecté et le prélèvement résiduel sur le réseau. L’électricité consommée directement dans le bâtiment ne passe pas par le compteur. Pour mesurer la production brute, il faut un compteur distinct qui enregistre toute la production. En cas de comptage du surplus, openZEV masque le taux d’autarcie calculé à partir des compteurs. [Vos données énergétiques](20-energy-data.md) peuvent fournir les valeurs manquantes. Voir [Production derrière le compteur](04-metering-points.md#production-derrière-le-compteur).

**Consommation**
Énergie fournie par le réseau ou par la production du RCP, mesurée par un compteur de consommation ou un compteur bidirectionnel.

**Consultation (lecture seule)**
Personne qui peut consulter les données de gestion d’une communauté sans les modifier. Voir [Rôles et autorisations](11-roles-and-permissions.md).

**Couverture**
Pourcentage de jours complets pour un point de mesure, arrondi à l’entier inférieur. Le nombre de relevés attendus dépend de l’intervalle enregistré et de la durée du jour civil en Suisse. Voir [Détection des lacunes](06-metering-analysis.md#détection-des-lacunes).

## E

**Électricité des parties communes** (*Allgemeinstrom*)
Électricité utilisée pour l’éclairage de la cage d’escalier, l’ascenseur, la buanderie ou une pompe à chaleur commune. Pour la facturer, choisissez la répartition **Communautaire** dans l’affectation du compteur. Voir [Points de mesure des parties communes](04-metering-points.md#points-de-mesure-des-parties-communes).

**Émetteur** (*Rechnungssteller*)
Personne ou organisation qui émet les factures, les contrats et les décomptes annuels du RCP. Son nom et son adresse figurent en tête de chaque document. L’émetteur est le bénéficiaire du paiement indiqué sur la QR-facture. Chaque document conserve le nom de l’émetteur en fonction à la date déterminante. La date déterminante est le dernier jour de la période pour une facture, le 31 décembre pour un décompte annuel et la date d’émission pour un contrat. Le compte de l’émetteur permet de gérer le RCP dans openZEV. Voir [Personnes et accès](02-zev-setup.md#onglet-personnes-et-accès).

**Énergie du réseau**
Part de la consommation que la production du RCP ne couvre pas et qui provient du réseau public. Elle coûte généralement plus cher que l’énergie locale. Voir [Facturation](08-billing-allocation-explained.md).

**Énergie exportée** (*Export*, `ExportedEnergy`)
Part de la production que la communauté ne consomme pas pendant le même intervalle et qu’elle injecte dans le réseau.

**Énergie locale**
Énergie produite au sein du RCP et consommée par un participant. Elle est en général moins chère que l’énergie du réseau. Voir [Facturation](08-billing-allocation-explained.md).

**Énergie locale à répartir**
Pour chaque intervalle, openZEV retient la plus faible des deux valeurs mesurées dans le RCP, soit `min(production, consommation)`. Voir [Facturation](08-billing-allocation-explained.md).

## F

**Facture**
Document établi pour un participant et une période de facturation. Il indique les coûts de l’énergie et les frais fixes. Voir [Gestion des factures](09-invoice-management.md).

**Facture à l’état de brouillon**
Facture qui n’a pas encore été approuvée. Vous pouvez supprimer ou régénérer le brouillon, mais vous ne pouvez pas le modifier directement. Pour le corriger, modifiez les données à la source, puis régénérez-le. Voir [Gestion des factures](09-invoice-management.md).

**Facture envoyée**
Facture envoyée par e-mail ou marquée comme envoyée après remise par un autre moyen. Voir [Gestion des factures](09-invoice-management.md).

**Frais communs**
Frais fixes dont le montant configuré s’applique à **l’ensemble de la communauté**. Pour chaque mois facturé, les participants actifs se partagent par exemple le coût d’une assurance ou d’un contrat de conciergerie.

**Frais fixes**
Montant mensuel ou annuel indépendant des kWh consommés, par exemple les frais de gestion ou d’entretien des compteurs. Il peut s’appliquer à chaque participant, à chaque point de mesure ou à l’ensemble des participants. Voir **Frais communs** et [Configuration des tarifs](07-tariff-configuration.md).

**Frais supplémentaires**
Frais ponctuels, par exemple les frais de port ou de réparation. Ils figurent sous *Autres frais* sur les factures concernées et subsistent si vous régénérez les factures. Voir [Frais supplémentaires](07-tariff-configuration.md#frais-supplémentaires).

**Fréquence de facturation**
Les factures sont établies chaque mois, trimestre, semestre ou année. Vous choisissez cette fréquence dans les [paramètres du RCP](02-zev-setup.md#fréquence-de-facturation).

**Fuseau horaire**
Le fuseau horaire permet d’interpréter la date et l’heure d’un relevé. openZEV enregistre chaque relevé à un instant précis. Les jours, les périodes de facturation, les horaires tarifaires et les graphiques suivent l’heure suisse (CET/CEST). À l’importation, openZEV interprète les horodatages sans décalage horaire en heure suisse, sauf si vous indiquez *UTC*. Voir [Traitement des horodatages](05-metering-import.md#traitement-des-horodatages).

## G

**Gestionnaire**
Personne qui gère les paramètres, la facturation et les accès du RCP. L’émetteur et le représentant disposent de ce droit pendant leur mandat. Les autres gestionnaires le reçoivent sous **Personnes et accès**. Voir [Rôles et autorisations](11-roles-and-permissions.md).

## H

**Heures creuses (HC, NT en allemand)**
Heures où le prix du kWh est plus bas, par exemple de 22 h à 6 h. Voir **Heures pleines**.

**Heures pleines (HP, HT en allemand)**
Heures où le prix du kWh est plus élevé, par exemple de 6 h à 22 h. Voir **Heures creuses**.

**Horodatage**
Date et heure d’un relevé, par exemple `2026-01-15 14:00:00`.

## I

**Importation**
Chargement des données de mesure dans openZEV à partir de fichiers CSV, Excel ou SDAT-CH. Voir [Importation des données de mesure](05-metering-import.md).

**Injection**
Énergie produite par un participant, par exemple au moyen de panneaux solaires, et fournie à la communauté ou au réseau. L’injection sur le réseau est en général rétribuée à un prix inférieur au tarif de l’énergie locale. Voir [Configuration des tarifs](07-tariff-configuration.md).

## L

**Lacune**
Un ou plusieurs jours consécutifs sans relevés ou avec des relevés incomplets. La page [Qualité des données](06-metering-analysis.md#détection-des-lacunes) distingue ces deux cas.

## M

**Mode de répartition**
Ce réglage de l’affectation détermine qui paie. Avec la répartition **Personnelle** (par défaut), seul le participant auquel le compteur est affecté paie. Avec la répartition **Communautaire**, tous les participants concernés paient selon leur pondération. Voir [Points de mesure des parties communes](04-metering-points.md#points-de-mesure-des-parties-communes).

**MSID**
Identifiant utilisé pour rattacher les relevés importés au [point de mesure](#p) correspondant.

## P

**Part communautaire** (*Gemeinschaftsanteil*)
Mention sur une ligne de facture qui distingue la part pondérée du participant aux coûts d’un compteur communautaire de sa consommation personnelle.

**Participant**
Membre d’un RCP qui consomme ou produit de l’énergie à un ou plusieurs points de mesure. Voir [Gestion des participants](03-participant-management.md).

**Participant actif**
Un participant est actif si la date de début est atteinte et que la date de fin est encore à venir, correspond à aujourd’hui ou n’est pas renseignée. Les deux dates sont incluses. Voir [Gestion des participants](03-participant-management.md).

**Partie** (*Partei*)
Personne ou organisation en relation avec la communauté en tant que participant, émetteur, représentant, propriétaire foncier ou autre contact. Une partie peut détenir plusieurs rôles et avoir plusieurs participations, par exemple après un déménagement au sein du RCP. Voir [Personnes et accès](02-zev-setup.md#onglet-personnes-et-accès).

**Périmètre du RCP**
Les données des RCP sont séparées. Les gestionnaires et les utilisateurs disposant d’un accès en lecture seule ne voient que les communautés qui leur sont accessibles. Les participants consultent leurs propres données et, si le seuil de confidentialité est atteint, les totaux de la communauté.

**Période**
Intervalle retenu pour la facturation ou l’analyse (jour, semaine, mois, trimestre ou année).

**Période de facturation**
Période couverte par une facture, par exemple du 1er au 31 janvier ou de janvier à mars pour le premier trimestre.

**Période de validité**
Intervalle pendant lequel une participation ou une affectation de compteur est active. Le premier et le dernier jour en font partie.

**Période tarifaire**
Prix au kWh et heures, jours de la semaine et mois auxquels il s’applique. Il peut s’agir d’un tarif unique, d’heures pleines ou creuses ou d’une plage horaire nommée. Voir [Périodes tarifaires](07-tariff-configuration.md#périodes-tarifaires).

**Point de mesure** (*Messpunkt*)
Lieu où l’on mesure la consommation, la production ou les deux. On l’affecte à un participant pour une période donnée. L’identifiant fourni par la source de données permet de rattacher les relevés importés au bon point de mesure. Cet identifiant peut être le numéro de série de l’appareil, même si le point de mesure et le compteur physique restent deux objets distincts. Voir [Points de mesure](04-metering-points.md).

**Point de mesure communautaire**
Point de mesure dont l’affectation utilise la répartition **Communautaire**. L’énergie et les frais par point de mesure sont répartis selon la pondération entre les participants concernés. Le titulaire enregistré reste le même. Voir [Points de mesure des parties communes](04-metering-points.md#points-de-mesure-des-parties-communes).

**Pondération**
Coefficient utilisé pour répartir l’énergie et les frais des points de mesure communautaires entre les participants concernés. Il s’applique aussi aux frais communs si vous choisissez la répartition **Selon la pondération**. Si tous les participants conservent la valeur par défaut de `1`, les parts sont égales. Cette valeur ne représente ni un pourcentage ni une quote-part de propriété. Voir [Pondération](03-participant-management.md#pondération).

**Production**
Énergie qu’un participant produit, par exemple avec des panneaux solaires, et fournit à la communauté ou au réseau. Elle est enregistrée par un compteur de production ou un compteur bidirectionnel.

**Propriétaire foncier** (*Grundeigentümer*)
Propriétaire d’une parcelle ou d’un bâtiment du RCP. Un RCP peut en compter plusieurs, comme c’est souvent le cas dans un RCPv. Ce rôle ne confère à lui seul aucun accès à openZEV. Voir [Personnes et accès](02-zev-setup.md#onglet-personnes-et-accès).

## Q

**Qualité des données**
Indication de l’état et de l’exhaustivité des relevés. Le vert signale des données complètes, le jaune quelques lacunes et le rouge des lacunes importantes. Voir [Analyse des données de mesure](06-metering-analysis.md).

**Quote-part de propriété** (*Wertquote*)
Dans une propriété par étages (PPE), la quote-part indique la part de la valeur de l’immeuble attribuée à chaque lot (art. 712e du code civil suisse, CC). La communauté peut reprendre ces quotes-parts comme pondérations dans openZEV. Le logiciel n’impose aucune correspondance entre les deux.

## R

**RCP et RCPv** (*ZEV* et *vZEV* en allemand)
Les membres d’un regroupement dans le cadre de la consommation propre (RCP) partagent l’électricité produite sur place et disposent d’un raccordement commun au réseau. Dans un RCP virtuel (RCPv), ils conservent leurs propres raccordements. Voir [Configurer le RCP](02-zev-setup.md).

**Relevé**
Quantité d’énergie consommée ou produite, exprimée en kWh et associée à un point de mesure et à un horodatage.

**Répartition**
Attribution de l’énergie consommée sur place au prorata de la consommation de chaque participant pendant le même intervalle. Voir [Répartition de l’énergie et facturation](08-billing-allocation-explained.md).

**Représentant** (*Vertretung*)
Personne ou organisation qui représente la communauté auprès du gestionnaire de réseau, par exemple une régie immobilière. Pendant la durée du mandat, son compte lui permet de gérer le RCP dans openZEV. Voir [Personnes et accès](02-zev-setup.md#onglet-personnes-et-accès).

**Résolution**
Niveau de regroupement des mesures dans un graphique, par heure, par jour ou par mois. Les relevés eux-mêmes couvrent généralement un quart d’heure ou une heure. Voir [Analyse des données de mesure](06-metering-analysis.md).

## S

**SDAT-CH**
SDAT-CH est la norme suisse d’échange de données du marché de l’électricité. Pour la facturation des RCP et des RCPv, vous pouvez importer manuellement des fichiers E66 `ValidatedMeteredData` au format XML, sans compression (`.xml`) ou compressés avec gzip (`.xml.gz`, `.gz`). openZEV ne prend pas en charge tous les échanges prévus par la norme pour l’ensemble des acteurs du marché. Voir [Importation des données de mesure](05-metering-import.md).

## T

**Tarif**
Règle de calcul du prix de l’énergie ou des frais fixes. Ces derniers peuvent être mensuels, annuels, par point de mesure ou communs. Voir [Configuration des tarifs](07-tariff-configuration.md).

**Tarif d’injection**
Montant crédité au participant pour chaque kWh injecté.

**Tarif de l’énergie**
Prix au kWh facturé pour la consommation locale ou le prélèvement sur le réseau, ou crédité pour la production. Voir [Configuration des tarifs](07-tariff-configuration.md).

**Tarif de l’énergie du réseau**
Prix facturé par kWh prélevé sur le réseau.

**Tarif de l’énergie locale**
Prix facturé par kWh d’énergie locale consommée.

**Tarif unique**
Prix au kWh qui reste constant pendant la journée ou la période, sans distinction entre heures pleines et heures creuses.

**TVA**
Taxe sur la valeur ajoutée. Le taux normal suisse est de 8,1 % depuis 2024. Le calcul dépend du régime de TVA du RCP. Voir [Configuration de la TVA](02-zev-setup.md#configuration-de-la-tva).

---

## Notions connexes

### Modèle de facturation

Pour chaque intervalle, openZEV répartit la consommation entre énergie locale et énergie du réseau, puis applique les tarifs en vigueur à ce moment-là. Il additionne les montants de la période de facturation et y ajoute les frais fixes. Voir [Répartition de l’énergie et facturation](08-billing-allocation-explained.md).

### Protection des données

Les participants consultent leurs propres données et, si le seuil de confidentialité est atteint, les totaux de la communauté. Les gestionnaires et les utilisateurs disposant d’un accès en lecture seule voient les communautés auxquelles ils ont accès. Les administrateurs ont accès à toutes les données. Voir [Rôles et autorisations](11-roles-and-permissions.md).

### Journal d’audit

Le journal consigne les actions, les dates et les modifications. Les administrateurs voient tous les événements. Les gestionnaires et les utilisateurs disposant d’un accès en lecture seule voient ceux de leurs communautés. Voir [Rôles et autorisations](11-roles-and-permissions.md).

## Fonctions accessibles selon le rôle

Consultez le [tableau des droits d’accès](11-roles-and-permissions.md#tableau-des-droits-daccès). Chaque compte a le rôle d’administrateur ou d’utilisateur. Les droits d’un utilisateur dépendent de son accès à chaque communauté à titre de gestionnaire, d’utilisateur en lecture seule ou de participant.
