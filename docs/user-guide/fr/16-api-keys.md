# Clés API

Utilisez une clé API pour appeler openZEV à partir d’un script sans stocker votre mot de passe ni renouveler un
jeton de session. Chaque clé a son propre nom dans le journal d’audit et peut être révoquée indépendamment.

![Clés API sous Compte → Jetons et clés](../screenshots/16c-account-api-keys.png)

!!! note "Jetons et clés"
    Sous **Compte → Jetons et clés**, vous trouverez les clés API, les
    [jetons de flux de prix](23-price-feed.md), les
    [jetons d’analyse](21-analytics-and-grafana.md#jetons-danalyse) et les
    [jetons de données énergétiques](20-energy-data.md#envoyer-vos-données-par-requête-ou-par-fichier). Vous
    pouvez consulter les droits, la dernière utilisation et la date d’expiration de chaque clé ou jeton et
    révoquer la clé ou le jeton. Sélectionnez un type pour filtrer la liste. Sélectionnez **Tous** ou
    **Effacer le filtre** pour rétablir la liste complète.

## Créer une clé

1. Ouvrez **Compte → Jetons et clés**.
2. Choisissez **Nouvelle clé API**.
3. Dans **Nom**, indiquez l’usage de la clé, par exemple `export nocturne de la consommation`.
4. Sous **Expire**, choisissez **Dans 30 jours**, **Dans 90 jours**, **Dans 1 an** (par défaut) ou **Jamais**.
5. Cochez **Clé en lecture seule** si le script se limite à consulter des données. Par défaut, la case est
   décochée et la clé autorise aussi les modifications permises par votre compte.
6. Choisissez **Créer la clé**.

La clé est affichée **une fois** :

```text
ozv_3f9a1c04b7e2_kR8vN2pQ...
```

Copiez-la maintenant. openZEV ne conserve qu’une empreinte et ne peut donc plus afficher la clé par la suite.
Si vous la perdez, révoquez-la et créez-en une nouvelle.

## Utiliser une clé

Transmettez la clé dans l’en-tête `Authorization` avec le schéma `Api-Key`.

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
     https://your-openzev.example.com/api/v1/zev/zevs/
```

L’exemple suivant nécessite un compte ayant accès aux factures du premier RCP de la liste. Les participants
reçoivent les copies de leurs factures dans leur boîte de réception.

```bash
#!/usr/bin/env bash
set -euo pipefail

OPENZEV_URL="https://your-openzev.example.com"
OPENZEV_KEY="ozv_3f9a1c04b7e2_kR8vN2pQ..."

api() {
  curl -sS -H "Authorization: Api-Key ${OPENZEV_KEY}" "${OPENZEV_URL}/api/v1/$1"
}

# À quels RCP cette clé donne-t-elle accès ?
api "zev/zevs/" | jq -r '.results[] | "\(.id)  \(.name)"'

# Factures d’un seul RCP
ZEV_ID=$(api "zev/zevs/" | jq -r '.results[0].id')
api "invoices/invoices/" \
  | jq -r --arg zev "$ZEV_ID" \
      '.results[] | select(.zev == $zev) | "\(.invoice_number)  \(.status)  CHF \(.total_chf)"'
```

L’exemple affiche la première page des RCP accessibles, puis filtre localement la première page des factures
avec `jq`. Pour demander au serveur les factures du premier RCP, utilisez `api "invoices/invoices/?zev_id=$ZEV_ID"`.

Les réponses sont paginées par groupes de 50 éléments (`count`, `next`, `previous`, `results`). Suivez `next`
jusqu’à ce que sa valeur soit `null` pour obtenir toutes les pages.

Un assistant IA utilise également une clé API pour lire vos données openZEV. Voir
[Assistants IA (MCP)](19-ai-assistants.md) pour poser des questions sur un RCP à Claude, Cursor ou n8n sans
appeler directement l’API.

Pour créer des graphiques, consultez [Analyses et Grafana](21-analytics-and-grafana.md). Le point de
terminaison en lecture seule et les jetons d’analyse aux droits limités conviennent mieux à un tableau de bord
qu’une clé donnant accès à tout votre compte.

## Trouver les points de terminaison

Le schéma OpenAPI de votre instance (`/api/schema/`) répertorie les points de terminaison et les champs des
requêtes et des réponses. Ce schéma généré à partir du code omet certains filtres et corps de réponse. Vous
pouvez le consulter sans clé. Pour le télécharger au format JSON, utilisez la commande suivante. Sans
`?format=json`, vous obtenez un fichier YAML.

```bash
curl -fsS -o openzev-schema.json \
     "https://your-openzev.example.com/api/schema/?format=json"

# Lister tous les points de terminaison
jq -r '.paths | to_entries[] | .key as $path | .value | keys[]
       | ascii_upcase + " " + $path' openzev-schema.json
```

Sur votre ordinateur, importez le fichier dans un client d’API
compatible avec OpenAPI 3.0. Indiquez l’adresse de votre instance comme URL de base, par exemple
`https://your-openzev.example.com`. Le fichier ne précise aucun serveur et les chemins incluent déjà
`/api/v1/`. Ne collez jamais votre clé dans un site de visualisation de schémas ni dans l’interface Swagger si
l’exploitant l’a activée. Des scripts tiers pourraient s’en servir.

## Autorisations et limites des clés

Une clé API donne accès au maximum aux données et aux opérations autorisées pour votre compte. Certaines opérations restent réservées aux sessions interactives.

### Clés en lecture seule

L’API REST refuse les méthodes `POST`, `PUT`, `PATCH` et `DELETE` avec une clé en lecture seule
(`403 This API key is read-only.`). Le [point de terminaison MCP](19-ai-assistants.md) accepte `POST` avec une
telle clé, car tous ses outils se limitent à la consultation de données.

Même en lecture seule, une clé peut donner accès aux noms, adresses postales et électroniques et profils de
consommation des participants visibles depuis votre compte. Protégez-la aussi soigneusement qu’une exportation
de ces données.

### Points de terminaison inaccessibles aux clés

Certains points de terminaison refusent l’authentification par clé, quel que soit votre rôle. Ils renvoient
le code `403` et le message `This endpoint cannot be used with an API key. Sign in instead.`

| Point de terminaison | Pourquoi |
| --- | --- |
| `auth/token/refresh/` | Une clé ne doit pas permettre de créer une session dans le navigateur. |
| `auth/me/change-password/`, `auth/me/set-initial-password/`, `auth/me/reset-password/` | Une personne qui aurait obtenu la clé pourrait sinon bloquer l’accès du titulaire du compte. |
| `auth/me/` (PATCH), `auth/me/email-change/` | Modifier l’adresse e-mail du compte redirigerait aussi les liens de réinitialisation du mot de passe. |
| `auth/me/sessions/revoke/`, `auth/users/<id>/revoke-sessions/` | Une clé ne doit pas permettre de déconnecter le titulaire du compte. |
| Opérations d’écriture sur `auth/users/`, `auth/users/<id>/impersonate/` | Même une clé d’administrateur ne doit pas permettre de prendre l’identité d’une autre personne. |
| `auth/me/api-keys/` | Si une clé permettait d’en créer d’autres, révoquer la clé divulguée ne suffirait plus. |

Une clé ne peut donc modifier ni les identifiants ni les sessions. En cas de divulgation, vous pouvez révoquer
la clé sans qu’elle ait permis à un tiers de prendre durablement le contrôle du compte.

Certains accès en lecture restent possibles. Toute clé valide permet d’appeler `GET auth/me/`. Seules les
clés d’administrateur donnent accès à la liste des utilisateurs de toute l’instance avec `GET auth/users/`. Les
autres sont refusées.

## Limites de fréquence

La limite par défaut est de **600 requêtes par heure et par clé**. Votre administrateur peut la modifier
avec `API_KEY_THROTTLE_RATE`. Si vous dépassez cette limite, le serveur renvoie le code HTTP 429, accompagné
de `"code": "throttled"` et d’un message explicatif dans `detail`.

La limite générale s’applique séparément à chaque clé. La consultation du journal d’audit et son exportation
JSON partagent une autre limite, fixée par défaut à 60 requêtes par minute et par compte, toutes clés et
sessions de navigateur confondues (`AUDIT_LIST_THROTTLE_RATE`). La limite générale par clé ne s’applique pas
aux sessions du navigateur. Les points de terminaison de connexion, d’inscription, de renouvellement des jetons, de
vérification ainsi que de connexion et d’échange OAuth ont leurs propres limites par adresse IP (voir les
paramètres `AUTH_*_THROTTLE_RATE`).

Lorsque le serveur peut estimer le délai, l’en-tête `Retry-After` et `params.wait_seconds` indiquent la même
durée en secondes. Attendez que ce délai soit écoulé avant de réessayer. Si les deux indications manquent,
utilisez le délai habituel de votre script.

## Date d’expiration

La liste indique la date d’expiration ou la mention *sans expiration*. Pour une clé à durée limitée, la mention **Expire bientôt** apparaît pendant les 14 derniers jours. Une clé expirée renvoie le code `401`, comme une clé révoquée.

Le renouvellement n’est pas automatique. Pour éviter toute interruption, créez une nouvelle clé, configurez
votre script pour qu’il l’utilise, puis révoquez l’ancienne.

## Révoquer une clé

Avant de révoquer une clé, consultez la date de sa dernière utilisation ou la mention *aucune utilisation* dans la liste. Choisissez **Révoquer** à côté de la clé, puis confirmez.

Révoquez une clé dans les cas suivants.

- Le script qui l’utilisait n’est plus en service.
- La clé a pu être divulguée, par exemple dans un dépôt Git, un ticket ou un message instantané.
- Une personne qui y avait accès quitte l’organisation.

La révocation est irréversible. Tout script qui utilise encore la clé reçoit une erreur `401` dès sa prochaine requête.

### Un administrateur peut révoquer votre clé

Sous **Plateforme → Comptes → Jetons et clés** (`/admin/accounts/tokens`), les administrateurs peuvent
consulter le nom du titulaire, le préfixe, la portée, la date de dernière utilisation et l’échéance de chaque
clé et la révoquer. Le journal d’audit indique quelle clé a été révoquée et par quel administrateur. Vous seul
pouvez créer une clé pour votre compte sous **Compte → Jetons et clés**. Une clé peut durer plus longtemps
qu’une session de connexion. Les requêtes effectuées avec cette clé sont attribuées à votre compte.

### Vos clés restent valables après un changement de mot de passe

Un changement de mot de passe ferme vos autres sessions de navigateur. Vos clés API restent valables, ce qui
évite d’interrompre vos automatisations lors d’un changement de mot de passe courant. Si vous changez de mot de
passe **parce que vous soupçonnez que votre compte a été compromis**, révoquez aussi vos clés. Sans cette
précaution, un tiers qui en possède une pourra continuer à l’utiliser.

## Journal d’audit

Les entrées du journal indiquent la source **Clé API** et le nom de la clé. Après révocation, les entrées
du journal restent consultables.

## Dépannage

| Symptôme | Cause |
| --- | --- |
| `401 Invalid or expired API key.` | Clé erronée, révoquée, expirée ou tronquée ; ou le compte auquel la clé est associée a été désactivé. Le message est délibérément identique dans chaque cas. |
| `403 This API key is read-only.` | Avec une clé en lecture seule, seules les méthodes `GET`, `HEAD` et `OPTIONS` sont autorisées sur l’API REST. Si votre script doit aussi modifier des données et que votre compte y est autorisé, créez une nouvelle clé en laissant **Clé en lecture seule** décochée. |
| `403 This endpoint cannot be used with an API key.` | Voir [Points de terminaison inaccessibles aux clés](#points-de-terminaison-inaccessibles-aux-clés). |
| `429 Request was throttled.` | Une limite de fréquence a été atteinte. Respectez le délai indiqué par `Retry-After` ou `params.wait_seconds`. Si aucun délai n’est indiqué, appliquez le délai habituel de votre script. |
| `401` sur une clé qui a fonctionné hier | Vérifiez l’expiration dans la liste des clés ; une clé expirée est refusée exactement comme une clé révoquée. |

## Conseils de sécurité

- **Protégez chaque clé comme un mot de passe.** Conservez-la dans une variable d’environnement ou dans un
  gestionnaire de secrets. Ne l’enregistrez jamais dans un fichier versionné. Le préfixe `ozv_` permet aux
  outils de détection de secrets de repérer une clé divulguée.
- **Créez une clé par usage.** Vous pourrez révoquer une clé compromise sans interrompre les autres services et
  identifier les actions de chaque script dans le journal d’audit.
- **Privilégiez la lecture seule** si le script se limite à consulter les données.
- **Fixez une date d’expiration** pour que les clés inutilisées cessent automatiquement de fonctionner.
