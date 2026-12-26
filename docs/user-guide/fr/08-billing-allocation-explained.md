# Répartition de l’énergie et facturation

## Principe de la répartition proportionnelle

openZEV répartit l’énergie produite localement, par exemple l’électricité solaire, au prorata de la
consommation pendant chaque intervalle. Le réseau fournit le solde. Un intervalle peut durer 15 minutes,
une heure ou un jour.

![Bilan énergétique avec les parts d’énergie solaire et d’énergie du réseau fournies aux participants](../screenshots/02c-energy-balance.png)

## Données nécessaires pour une facture

Pour chaque intervalle de la période de facturation, openZEV additionne la consommation (`IN`) et la production
(`OUT`) de tous les compteurs concernés, même ceux qui ne sont affectés à personne pendant cet intervalle.

La **date du relevé en heure suisse** détermine à quel participant sont attribuées la consommation ou la
production du compteur personnel. Le premier et le dernier jour de l’affectation sont compris. Si aucune
affectation ne couvre cette date, le relevé n’est facturé à personne. La
[consommation des parties communes](#compteurs-des-parties-communes) est répartie entre les
participants. openZEV applique les tarifs du RCP en vigueur pendant la période.

## Répartition par intervalle de mesure

Pour chaque intervalle $t$ (par exemple une heure), openZEV effectue les calculs ci-dessous.

### 1) Énergie locale à répartir

Pour chaque intervalle, comparez la production totale du RCP à sa consommation totale. La plus faible des
deux valeurs donne l’énergie locale à répartir.

$$L(t) = \min(P_z(t), C_z(t))$$

Les symboles ont la signification suivante.

- $P_z(t)$ représente la production totale du RCP pendant l’intervalle $t$
- $C_z(t)$ représente la consommation totale du RCP pendant l’intervalle $t$
- $L(t)$ représente l’énergie locale à répartir

### 2) Part d’énergie locale du participant

Si la consommation d’un participant représente 20 % de la consommation totale du RCP pendant un intervalle,
il reçoit 20 % de l’énergie locale à répartir, au maximum sa propre consommation.

$$E_{local,p}(t) = \begin{cases}
\min\left(C_p(t),\; L(t) \cdot \frac{C_p(t)}{C_z(t)}\right) & \text{si } C_z(t) > 0 \\
0 & \text{si } C_z(t) = 0
\end{cases}$$

Les symboles ont la signification suivante.

- $C_p(t)$ représente la consommation du participant pendant l’intervalle $t$
- $C_z(t)$ représente la consommation totale du RCP pendant l’intervalle $t$
- $E_{local,p}(t)$ représente la part d’énergie locale du participant

### 3) Énergie du réseau consommée par le participant

Le réseau fournit le reste de la consommation de chaque participant.

$$E_{grid,p}(t) = C_p(t) - E_{local,p}(t)$$

Toute la production entre dans le calcul commun. Même si un participant produit davantage qu’il ne consomme, il
peut devoir payer de l’énergie du réseau si, pendant cet intervalle, la production ne suffit pas à couvrir la
consommation du RCP.

## Totaux sur la période de facturation

Pour une période de facturation complète, par exemple un mois civil, openZEV additionne les valeurs de tous les
intervalles.

- **Énergie locale** — somme des $E_{local,p}(t)$
- **Énergie du réseau** — somme des $E_{grid,p}(t)$
- **Injection** — somme des parts du participant au surplus injecté dans le réseau

Prenons l’exemple du mois de janvier (744 heures).

- Alice a consommé 168 kWh d’énergie locale et 98 kWh du réseau, soit 266 kWh au total.
- Bob a consommé 240 kWh d’énergie locale et 147 kWh du réseau, soit 387 kWh au total.

## Application des tarifs

openZEV applique les tarifs en vigueur pour chaque type d’énergie et chaque intervalle.

| Type d’énergie | Tarif appliqué | Exemple de prix |
| --- | --- | --- |
| Énergie locale | Tarif local, par exemple HP/HC ou part fixe du producteur | 0.10–0.12 CHF/kWh |
| Énergie du réseau | Tarif du réseau (HP/HC selon l’heure) | 0.18–0.28 CHF/kWh |
| Surplus injecté | Tarif d’injection ou [pourcentage du prix du réseau](07-tariff-configuration.md#pourcentage-du-prix-total-de-lélectricité-du-réseau) | 0.08 CHF/kWh |

Avec une [part fixe du producteur](07-tariff-configuration.md#part-fixe-du-producteur), openZEV calcule
d’abord l’écart entre le prix du réseau et le prix d’injection de référence. Il multiplie cet écart par
la part du producteur et ajoute le résultat au prix d’injection de référence. Ce prix de référence
comprend les suppléments si vous avez activé cette option.
openZEV applique ensuite le plancher éventuel à zéro, puis le plafond éventuel pour chaque intervalle.
Pour ce tarif, avant les frais distincts, les acheteurs paient le même prix par kWh que celui que reçoivent
les producteurs à chaque intervalle. Comme chaque ligne de facture indique une moyenne pondérée par ses
propres kWh, deux participants peuvent voir des moyennes différentes.

**Suite de l’exemple**

Voici un résumé de la facture de janvier d’Alice. Les prix HP et HC sont regroupés ici en moyennes
pondérées par les kWh. Supposons qu’Alice ait aussi injecté 5 kWh.

- Énergie locale : 168 kWh × 0.11 CHF/kWh (moyenne HP/HC) = **CHF 18.48**
- Énergie du réseau : 98 kWh × 0.23 CHF/kWh (moyenne HP/HC) = **CHF 22.54**
- Rétribution de l’injection : 5 kWh × 0.08 CHF/kWh = **CHF −0.40**
- Frais fixes : CHF 50/mois = **CHF 50.00**

**Sous-total de la facture** = 18.48 + 22.54 − 0.40 + 50.00 = **CHF 90.62**

Supposons que le RCP soit assujetti à la TVA au taux de 8,1 %. Le crédit de CHF 0.40 pour l’injection réduit le
montant qu’Alice paie. La base de calcul de la TVA comprend l’énergie consommée et les frais fixes.

- **Base de calcul de la TVA** = 18.48 + 22.54 + 50.00 = **CHF 91.02**
- **TVA** = 91.02 × 0.081 = **CHF 7.37** (arrondi)
- **Total de la facture** = 90.62 + 7.37 = **CHF 97.99** avant un éventuel arrondi à 5 centimes

## Calcul des frais fixes

Pour les [frais fixes](07-tariff-configuration.md#tarif-à-frais-fixes) par participant et les frais communs, un
seul jour de chevauchement entre la participation, la période de facturation et la version du tarif suffit pour
que le mois entier soit dû. Les participants concernés se partagent les frais communs. Un tarif annuel est
facturé à raison d’un douzième par mois. Un prix négatif donne lieu à un crédit.

| Les frais concernent | Tarif mensuel | Tarif annuel |
| --- | --- | --- |
| Chaque participant | `monthly_fee` | `yearly_fee` |
| Chaque point de mesure affecté pendant la partie facturable du mois | `per_metering_point_monthly_fee` | `per_metering_point_yearly_fee` |
| L’ensemble de la communauté, à parts égales ou selon la pondération | `shared_monthly_fee` | `shared_yearly_fee` |

**Exemple d’un RCP de 3 participants disposant chacun d’un compteur**

En janvier, chaque participant paie les montants suivants.

- Frais d’administration mensuels : CHF 50 → **CHF 50 chacun**
- Frais par point de mesure (un point par participant) : CHF 5 → **CHF 5 chacun**
- Conciergerie, CHF 90 répartis à parts égales → **CHF 30 chacun**

Chaque facture de janvier comprend donc CHF 85 de frais fixes. Le RCP facture au total
3 × 50 + 3 × 5 + 90 = **CHF 255**.

Les **frais mensuels** de CHF 50 sont dus *par participant* (CHF 150 au total). Les **frais communs** de CHF 90
restent identiques quel que soit le nombre de participants.

### Frais communs en cas d’arrivée ou de départ

openZEV recalcule la répartition **chaque mois** pour chaque version du tarif. S’il n’y a aucun participant
concerné, personne ne paie les frais du mois.

**Exemple de frais communs de CHF 60 par mois, répartis à parts égales de janvier à mars**

| | janv. | févr. | mars | Total |
|---|---|---|---|---|
| Alice (toute la période) | 20.00 | 20.00 | 20.00 | 60.00 |
| Bob (toute la période) | 20.00 | 20.00 | 20.00 | 60.00 |
| Carol (arrivée le 1er février) | — | 20.00 | 20.00 | 40.00 |
| Dave (départ le 31 janvier) | 20.00 | — | — | 20.00 |
| **Total facturé** | 60.00 | 60.00 | 60.00 | **180.00** |

Dave reçoit une facture pour janvier, son seul mois de participation, même s’il a quitté le RCP avant la
fin du trimestre. Cet exemple suppose que sa participation n’a pas été archivée. Les frais sont répartis
entre trois personnes en janvier avec Dave, puis en février et en mars avec Carol à sa place.

Les participations archivées comptent toujours pour la répartition historique, mais openZEV ne génère
plus de facture pour ces participants lors d’une génération groupée.

Pour chaque participant, openZEV additionne les parts mensuelles de la même version du tarif avant
d’arrondir le montant au centime. Le total facturé peut donc varier de quelques centimes. Pour CHF 100
répartis entre 3 personnes, chacune paie CHF 33.33, soit CHF 99.99 au total. À 6, chacune paie CHF 16.67,
soit CHF 100.02. Voir [Arrondi et TVA](#arrondi-et-tva).

Vous pouvez aussi répartir les frais communs selon la **pondération** de chaque participant. Pour chaque
mois, multipliez le montant à répartir par la pondération du participant, puis divisez le résultat par la
somme des pondérations des participants concernés ce mois-là. Voir
[Clé de répartition](07-tariff-configuration.md#répartition-des-frais-communs).

## Compteurs des parties communes

Un compteur communautaire mesure par exemple la consommation de l’éclairage de la cage d’escalier, de
l’ascenseur, de la buanderie ou d’une pompe à chaleur commune.

Pour une
[affectation communautaire](04-metering-points.md#points-de-mesure-des-parties-communes),
openZEV distingue l’énergie locale de celle du réseau. Il répartit chaque quantité entre les participants
concernés selon leur [pondération](03-participant-management.md#pondération) et applique les tarifs habituels à
chaque part. Le titulaire du compteur paie sa part comme les autres.

**Exemple de consommation des parties communes de 12 kWh en un jour, avec quatre participants**

| Participant | Pondération | Part | Quantité facturée |
| --- | --- | --- | --- |
| Alice | 1 | 12,5 % | 1.5 kWh |
| Bob | 1 | 12,5 % | 1.5 kWh |
| Carol | 2 | 25 % | 3.0 kWh |
| Dave | 4 | 50 % | 6.0 kWh |
| **Total** | **8** | **100 %** | **12 kWh** |

Ces quantités s’ajoutent aux totaux personnels `total_local_kwh` et `total_grid_kwh`. La mention **Part
communautaire** (*Gemeinschaftsanteil*) sur les lignes de facture permet de distinguer cette part de la
consommation personnelle.

### Participants pris en compte chaque jour

Pour l’énergie des parties communes, la **date** du relevé est déterminante. Une personne qui rejoint le RCP le
16 février ne paie rien pour le 15. En cas de départ, la répartition s’applique jusqu’au jour du départ inclus.

> **Les frais par point de mesure se calculent par mois.** Le statut actuel du point de mesure n’intervient
> pas. Si plusieurs affectations se succèdent pendant le mois, celle qui commence en dernier parmi les
> affectations de la partie facturable du mois détermine à qui les frais du mois sont facturés et si ces
> frais sont répartis. Pour l’énergie, openZEV détermine les participants concernés d’après la date suisse
> du relevé, puis répartit les kWh de chaque intervalle.

Par exemple, pour deux points de mesure facturés pendant trois mois complets, la facture indique
6 unités « point de mesure × mois ».

### Répartition de la production selon le même principe

Si le compteur communautaire est un compteur de production ou un compteur bidirectionnel, openZEV crédite la
production aux participants selon les mêmes pondérations et les mêmes dates que pour la consommation.

### Changement de mode en cours de période

openZEV détermine la répartition pour chaque relevé. Si vous passez d’une répartition **Personnelle** en
janvier à une répartition **Communautaire** dès le 1er février, le titulaire paie seul la consommation de
janvier. Les participants se partagent celle de février. Aucun relevé n’est omis ni facturé deux fois.

## Arrondi et TVA

**Précision**

- Quantités d’énergie — 4 décimales (0.0001 kWh). Si la quantité tombe exactement à mi-chemin entre deux
  valeurs, openZEV retient la valeur la plus éloignée de zéro.
- Prix unitaires — 5 décimales (par exemple 0.12345 CHF/kWh).
- Chaque montant de ligne est exprimé au centime. Pour un même tarif et une même nature de prestation,
  openZEV arrondit le montant global puis répartit les éventuels écarts de centimes entre les périodes
  tarifaires. Le sous-total correspond à la somme des lignes.

La **TVA** dépend du [régime de TVA du RCP](02-zev-setup.md#configuration-de-la-tva).

- **Assujetti à la TVA** — openZEV ajoute la TVA sur les prestations du RCP au participant. La base imposable
  comprend l’électricité consommée, les frais fixes et les frais supplémentaires imposables, après déduction
  des rabais correspondants. La rétribution des producteurs et les [débours](07-tariff-configuration.md#tva)
  en sont exclus.
- **Non assujetti — intégrer la TVA dans les prix** — openZEV répercute la TVA en amont sur les montants
  positifs des lignes concernées (énergie du réseau, utilisation du réseau, taxes et mesure). La facture ne
  comporte pas de ligne de TVA distincte.
- **Non assujetti à la TVA** — aucune TVA n’est ajoutée.
- Pour l’ensemble de la facture, openZEV utilise le taux configuré pour le dernier jour de la période dans
  [Plateforme → Paramètres → TVA](14-admin-console.md#paramètres-de-tva).
- En l’absence de taux actif, openZEV applique 0 %.

L’injection personnelle ou communautaire reste exclue de la base imposable du participant, même lorsqu’un prix
d’injection négatif entraîne des frais. Vérifiez votre contrat avec le gestionnaire de réseau et les
éventuelles obligations des producteurs en matière de TVA avec votre fiduciaire.

**Total de la facture**

$$\text{Total de la facture} = \text{Sous-total} + \text{TVA} + \text{Écart d’arrondi}$$

## Schéma de facturation

```mermaid
flowchart TD
  A[Lancer la facturation] --> B[Charger les relevés IN/OUT du participant pour la période]
  B --> C[Charger les totaux IN/OUT du RCP par intervalle]
  C --> D[Charger les tarifs et les périodes tarifaires en vigueur]
  D --> E[Pour chaque intervalle de consommation ou de production]
  E --> F[Calculer le minimum entre production et consommation du RCP]
  F --> G[Attribuer au participant sa part proportionnelle]
  G --> H[Calculer la part du réseau]
  H --> I[Appliquer les tarifs de l’énergie locale et du réseau pour cet intervalle]
  I --> J[Créditer les ventes locales et valoriser le surplus au tarif d’injection]
  J --> K[Appliquer les frais fixes par mois ou par point de mesure]
  K --> P[Répartir les frais supplémentaires selon leur date]
  P --> L[Arrondir les montants et répartir les écarts entre les lignes]
  L --> M[Appliquer le régime de TVA du RCP]
  M --> Q[Appliquer l’éventuel arrondi final]
  Q --> N[Créer la facture et ses lignes]
  N --> O[Fin]
```

Fonction de calcul : `backend/invoices/engine.py` (`generate_invoice`).

## Vérifier la facture

Vérifiez la période de facturation, puis comparez les relevés et les tarifs avec la facture.

1. La somme de l’énergie locale et de l’énergie du réseau correspond à la consommation. Vérifiez l’injection
   séparément.
2. Les prix correspondent aux tarifs en vigueur. Un prix d’injection positif donne lieu à un crédit, un prix
   négatif à des frais.
3. Les montants des lignes et la TVA sont arrondis au centime. Le sous-total, la TVA éventuellement indiquée
   séparément et l’écart d’arrondi donnent le total de la facture.

## Pourquoi répartir l’énergie par intervalle ?

Deux ménages peuvent consommer autant d’électricité sur le mois et payer des montants différents. Avec des
relevés horaires ou au quart d’heure, la production de midi ne peut être attribuée qu’à la consommation du
même intervalle. Avec des relevés journaliers, la consommation du soir peut aussi bénéficier d’une part
de cette production.

## Cas particuliers

### Aucune consommation dans la communauté

Si personne ne consomme d’électricité pendant un intervalle, il n’y a aucune énergie locale à répartir.
Le RCP injecte toute sa production dans le réseau. Le tarif d’injection s’applique.

### Relevés incomplets

Si un compteur ne fournit aucun relevé pour un intervalle, openZEV n’estime pas sa consommation ou sa
production. Ce compteur contribue alors pour zéro aux totaux de l’intervalle.

- Consultez la **Vue d’ensemble**. Le contrôle de la période signale la lacune avant la génération des
  factures.
- Importez les données manquantes et régénérez le brouillon.

### Remplacement d’un compteur

Si seul le compteur physique change et que l’identifiant du point de mesure reste le même, conservez
l’affectation existante.

Si le point de mesure change, le premier et le dernier jour de chaque affectation comptent. Par exemple,
si le nouveau point entre en service le 1er février,
saisissez le 31 janvier sous **Fin de validité** dans l’affectation de l’ancien point de mesure. Dans celle
du nouveau point, saisissez le 1er février sous **Début de validité**.

## Exemple de calcul sur deux intervalles d’une heure

| Intervalle | Production | Consommation | Énergie locale à répartir | Alice (énergie locale + énergie du réseau) | Bob (énergie locale + énergie du réseau) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Matin | 10 kWh | 20 kWh | 10 kWh | 4 + 4 kWh | 6 + 6 kWh |
| Après-midi | 30 kWh | 12 kWh | 12 kWh | 6 + 0 kWh | 6 + 0 kWh |
| **Total** | **40 kWh** | **32 kWh** | **22 kWh** | **10 + 4 kWh** | **12 + 6 kWh** |

L’après-midi, le RCP injecte les 18 kWh restants dans le réseau. Les participants ne paient que les 12 kWh
qu’ils consomment.

À CHF 0.10/kWh pour l’énergie locale et CHF 0.30/kWh pour l’énergie du réseau, Alice paie 10 × 0.10 + 4 × 0.30
= **CHF 2.20** pour l’énergie.
