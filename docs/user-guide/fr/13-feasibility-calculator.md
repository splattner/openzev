# Calculateur de rentabilité du RCPv

Estimez les coûts et les économies d’un projet de RCPv et voyez comment ils se répartissent entre
producteurs et consommateurs. Vous pouvez commencer sans relevés de compteurs. Le calculateur ne modifie aucune
donnée de votre RCP.

![Calculateur de rentabilité avec paramètres et résultats](../screenshots/18-feasibility-calculator.png)

## Accès et navigation

- Le calculateur est accessible aux **administrateurs**, aux **gestionnaires** et aux **utilisateurs en lecture
  seule**.
- Dans la barre latérale, ouvrez **Rentabilité**. Vous pouvez utiliser le calculateur même si vous n’avez pas
  encore créé de RCP.
- Le calculateur est **désactivé par défaut**. Si la rubrique ne figure pas dans la barre latérale, demandez à
  un administrateur de l’activer sous **Plateforme → Paramètres → Fonctionnalités**
  (`feasibility_calculator_enabled`).

Si openZEV ne peut pas vérifier la disponibilité du calculateur, choisissez **Réessayer**. Si le message
indique que le calculateur est désactivé, demandez à un administrateur de l’activer sur cette instance.

## Scénario de référence

Dans le scénario de référence, les producteurs injectent toute leur production dans le réseau et sont
rémunérés au tarif indiqué sous **Rétribution de l’injection**. Les consommateurs achètent toute leur
électricité au prix du réseau, frais et taxes compris. Le calculateur compare votre projet de RCPv à ce
scénario pour déterminer les économies, le délai d’amortissement, le rendement de l’investissement (ROI)
et la valeur actuelle nette (VAN).

## Saisir un scénario

Sur grand écran, les champs de saisie se trouvent à gauche des résultats. Sur petit écran, les résultats
s’affichent en dessous. Renseignez les trois sections ci-après. Le calculateur actualise les résultats à mesure
que vous saisissez les données.

### Installation et énergie

En haut de la page, choisissez le mode **Totaux** ou **Par participant**.

- **Totaux** — un total pour toute la communauté :
  - **Production PV annuelle** — saisissez la production en kWh ou choisissez **à partir des kWc**, puis
    indiquez la puissance installée et le rendement spécifique (en Suisse, environ 850 à 1050 kWh/kWc/an selon
    l’orientation et le site).
  - **Consommation annuelle, tous participants (kWh)** — saisissez le total de la communauté.
- **Par participant** — ajoutez une ligne pour chaque participant à inclure et indiquez son nom. Il peut s’agir
  d’un producteur, d’un consommateur ou d’un prosommateur (à la fois producteur et consommateur). Seules les
  lignes avec un nom entrent dans le calcul des totaux. Les résultats indiquent aussi la répartition par membre.
- **Taux d’autoconsommation** — part de la production consommée sur place au moment où elle est produite. C’est
  le paramètre qui influence le plus le résultat. Le taux se situe généralement entre 30 et 70 %. Le
  préremplissage permet de le calculer à partir de relevés réels (voir ci-dessous).

### Tarifs

Tous les prix sont en CHF/kWh.

| Champ | Signification |
| --- | --- |
| **Prix d’achat de l’électricité du réseau, tout compris (CHF/kWh)** | Ce que le consommateur paie pour l’électricité du réseau, frais de réseau et taxes compris |
| **Rétribution de l’injection** | Ce que le gestionnaire de réseau verse pour le surplus injecté |
| **Prix interne de l’énergie** | Ce que les consommateurs paient au producteur pour l’énergie locale dans le RCPv |

Pour saisir le prix interne, choisissez **CHF/kWh** ou **% du prix d’achat**. Dans le second cas, vous
pouvez par exemple fixer le prix local à 60 % du prix du réseau. Le passage
d’un mode à l’autre laisse le prix effectif inchangé. Dans un RCPv, seule l’énergie est facturée pour les
échanges locaux, sans frais de réseau internes distincts.

### Coûts et hypothèses

- **Coûts d’exploitation annuels** — comptage, administration et plateforme.
- **Coûts de mise en place** — dépenses initiales de comptage et d’administration pour constituer le RCPv.
- **Horizon (années)** et **Taux d’actualisation (%)** — utilisés pour calculer la VAN.

## Reprendre les données d’un RCP existant

Sous **Préremplir à partir d’un RCP existant**, sélectionnez un RCP que vous pouvez consulter, puis cliquez
sur **Charger**. Vérifiez ces estimations avant de vous fier aux résultats.

- **Participants** — une ligne par membre actif. Le calculateur extrapole la production et la consommation à
  partir de l’historique des relevés. Pour les membres sans relevés, il indique qu’il utilise une estimation
  par défaut.
- **Taux d’autoconsommation** — lorsque les relevés le permettent, le calculateur indique le taux
  d’autoconsommation qu’il en a déduit.
- **Tarifs** — le prix d’achat de l’électricité du réseau comprend les frais de réseau et les taxes.
  Pour estimer le prix interne et la rétribution de l’injection, le calculateur tient aussi compte des
  prix de l’énergie définis en pourcentage du prix du réseau.

Pour les tarifs dynamiques, le calculateur reprend la moyenne de l’aperçu des tarifs. Seuls les intervalles
dont le prix est connu entrent dans la moyenne, pondérée selon leur durée. Si la part du producteur est
fixe, le calculateur n’utilise la moyenne du jour que si les prix couvrent la journée entière.
Vérifiez que ces prix conviennent à votre estimation annuelle.

Si un prix manque, le calculateur conserve votre saisie. Si le prix interne manque et que vous aviez
saisi un pourcentage, le calculateur applique ce pourcentage au nouveau prix d’achat de l’électricité du
réseau. Si le prix interne est connu, même s’il est nul, le calculateur le reprend en CHF/kWh.

Le calculateur masque les résultats si un prix est négatif ou supérieur ou égal à 1 000 CHF/kWh.
Corrigez le prix ou le pourcentage pour les afficher à nouveau. Vos tarifs et vos factures restent inchangés.

## Interpréter les résultats

### Indicateurs clés

| Indicateur | Signification |
| --- | --- |
| **Bénéfice net annuel** | Gain annuel du RCPv après déduction des coûts d’exploitation |
| **Délai d’amortissement** | Nombre d’années nécessaires pour amortir les coûts de mise en place grâce au bénéfice net |
| **Rendement annuel (ROI)** | Bénéfice net annuel divisé par les coûts de mise en place du RCPv, exprimé en pour cent |
| **VAN** | Somme des bénéfices nets annuels actualisés sur la période choisie, déduction faite des coûts de mise en place du RCPv |
| **Énergie autoconsommée** | Électricité produite et consommée sur place, en kWh |
| **Taux d’autarcie** | Part de la consommation couverte par l’énergie locale |

### Répartition des gains

Le calculateur répartit le gain annuel entre **consommateurs** (économies réalisées par rapport à l’achat sur
le réseau) et **producteurs** (revenu supplémentaire par rapport à l’injection dans le réseau). La part
d’énergie locale fournie par chaque membre est proportionnelle à sa part dans la production du RCPv.
La quantité d’énergie locale qu’il reçoit est proportionnelle à sa part dans la consommation du RCPv.

### Flux d’énergie

En mode **Par participant**, un diagramme de Sankey montre quelle part de la production locale est consommée
sur place et quelle part est injectée dans le réseau. Il indique aussi comment l’électricité du réseau
couvre le reste des besoins.

### Graphiques

- **Sensibilité au taux d’autoconsommation** — voyez comment le bénéfice net annuel change lorsque
  l’autoconsommation diffère de votre estimation. Le graphique indique votre scénario. Si le seuil de
  rentabilité est atteignable, il indique aussi le taux d’autoconsommation nécessaire pour couvrir les coûts
  d’exploitation annuels, hors coûts de mise en place du RCPv.
- **Équité du prix interne** — observez comment les gains des producteurs et des consommateurs varient selon le
  prix interne. Le graphique indique une plage recommandée et le point où les gains sont égaux. Un partage égal
  n’est pas forcément équitable, car le producteur assume à lui seul les coûts de mise en place et la
  responsabilité de l’exploitation. Dans la plage recommandée, son gain couvre aussi sa part des coûts
  d’exploitation.
- **Flux de trésorerie cumulé** — le solde initial est négatif en raison des coûts de mise en place.
  Le délai d’amortissement correspond au temps nécessaire pour que le solde atteigne zéro.

## À savoir

- Ces **estimations** servent à la planification. Elles ne modifient ni votre RCP ni les montants facturés.
- Le prix interne de l’énergie détermine uniquement la *répartition* des gains entre producteurs et
  consommateurs. Le bénéfice total du RCPv reste identique.
- Le calcul de la VAN suppose un bénéfice annuel constant sur la période choisie. Il ne tient compte ni de
  la baisse de production liée au vieillissement des panneaux photovoltaïques ni de la hausse des tarifs.
- Pour estimer le prix en cas de double tarif, le calculateur utilise un prix représentatif des heures
  pleines et des heures creuses (HP/HC). Lors du préremplissage, il suppose que le prix interne ne couvre
  que l’énergie. Vérifiez donc les valeurs proposées.

## Sujets connexes

- [Configuration des tarifs](07-tariff-configuration.md) — origine des tarifs proposés lors du préremplissage
- [Répartition de l’énergie et facturation](08-billing-allocation-explained.md) — modèle d’autoconsommation
  utilisé par le calculateur
- [Glossaire](15-glossary.md) — termes tels que RCPv, autoconsommation et autarcie
