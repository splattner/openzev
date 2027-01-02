# Connecter un assistant IA (MCP)

Demandez à un assistant IA si la facturation peut commencer, pourquoi une facture a changé ou quelles erreurs
sont survenues à l’importation. Grâce au [Model Context Protocol](https://modelcontextprotocol.io) (MCP), des
clients tels que Claude Code, Claude Desktop, Codex, Cursor et n8n peuvent interroger openZEV en lecture seule.
Les outils respectent vos droits d’accès à chaque communauté. openZEV consigne chaque appel dans le journal
d’audit.

## Confidentialité

Votre assistant peut transmettre les noms des participants, leur consommation, les montants facturés et
l’historique du journal d’audit au fournisseur du modèle, éventuellement hors de Suisse. Avant d’activer MCP ou de
communiquer une clé, vérifiez où le fournisseur traite les données et si votre communauté accepte cet usage.

## Activer la fonction

Cette fonction est désactivée par défaut. Pour l’activer, un administrateur doit procéder comme suit.

1. Ouvrez **Plateforme → Paramètres → Fonctionnalités**.
2. Activez `mcp_server_enabled`.

Tant que la fonction est désactivée, le point de terminaison MCP se comporte comme s’il n’existait pas (réponse
`404`, que vous soyez connecté ou non).

## Créer une clé pour l’assistant

1. Ouvrez **Compte → Jetons et clés → Nouvelle clé API**.
2. Donnez un nom explicite à la clé, par exemple `claude-code-mcp`, puis choisissez sa durée de validité sous **Expire**.
3. Cochez **Clé en lecture seule**. Vous pouvez ainsi utiliser tous les outils MCP tout en limitant les droits
   de la clé pour le reste de l’API.
4. Choisissez **Créer la clé** et copiez la valeur. openZEV ne l’affiche qu’une seule fois.

Seuls les administrateurs et les comptes qui gèrent ou consultent une communauté peuvent utiliser le point de
terminaison MCP. Si le compte associé à la clé a uniquement le rôle de participant, openZEV renvoie le code `403`.

## Connecter le client

Le point de terminaison `https://<your-openzev-host>/api/v1/mcp/` utilise le transport MCP *Streamable HTTP*.
Transmettez la clé sous forme de jeton Bearer.

### Claude Code

```bash
claude mcp add --transport http openzev \
  https://your-openzev.example.com/api/v1/mcp/ \
  --header "Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
```

### Configuration générale d’un client MCP

La plupart des clients de bureau (Claude Desktop avec une passerelle locale HTTP vers stdio, Cursor, etc.)
acceptent un bloc JSON qui définit le serveur :

```json
{
  "mcpServers": {
    "openzev": {
      "url": "https://your-openzev.example.com/api/v1/mcp/",
      "headers": {
        "Authorization": "Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
      }
    }
  }
}
```

### n8n

Les libellés peuvent varier selon la version de n8n.

1. Ajoutez un nœud **MCP Client**.
2. Sous **Server Transport**, sélectionnez le transport HTTP en continu (*Streamable HTTP*).
3. Dans **MCP Endpoint URL**, saisissez `https://your-openzev.example.com/api/v1/mcp/`.
4. Sous **Authentication**, choisissez l’authentification par en-tête et indiquez
   `Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ...`.

## Exemples de questions

Posez votre question comme vous le feriez à un collègue. L’assistant peut utiliser ces outils.

| Outil | Exemples de questions |
| --- | --- |
| `list_zevs` | À quels RCP ai-je accès ? Utilisez d’abord cet outil pour obtenir l’identifiant du RCP. |
| `list_participants` | Qui participe à ce RCP, depuis quand et quels points de mesure sont attribués à chaque personne ? L’outil indique les noms, les dates, les identifiants des participants, les affectations, les identifiants et types de compteurs, l’existence d’un compte et l’état d’intégration. Il ne transmet ni adresse e-mail ni adresse postale, ni numéro de téléphone ni IBAN. |
| `period_readiness` | Puis-je facturer cette période ? Que reste-t-il à faire ? |
| `find_invoices` | Quelles factures correspondent à ce participant, à cette période ou à ce statut ? |
| `explain_invoice` | Que signifie chaque ligne de cette facture ? Qu’est-ce qui a changé par rapport à la facture précédente du participant ? |
| `import_triage` | Comment se sont déroulées les dernières importations de données de mesure ? Quelles erreurs se sont produites ? |
| `consumption_summary` | Sur cette période, combien d’énergie le RCP a-t-il consommée, produite et autoconsommée par mois, par jour ou par heure ? Les résultats horaires couvrent une semaine au maximum. Pour tout le RCP, l’outil indique aussi la consommation de chaque participant et la part couverte par le RCP. |
| `consumption_profile` | Quelle quantité d’énergie ce participant consomme-t-il en moyenne à chaque heure de la journée et quelle part provient de la production solaire du RCP ? |
| `data_gaps` | Pour quels points de mesure et quels intervalles manque-t-il des relevés ? |
| `live_energy` | Quelle puissance le RCP produit-il et consomme-t-il en ce moment ? Quel est le surplus ? Quels points de mesure transmettent des données ? Quand le pic de production est-il prévu ? Ces valeurs ne sont disponibles que si les données en direct sont activées. Elles sont fournies à titre indicatif et ne servent jamais à la facturation. |
| `audit_query` | Qui a fait quoi, et quand ? |

Essayez par exemple « Peut-on facturer le deuxième trimestre du RCP Sonnenhof ? », « Pourquoi la facture
OZV-00013 a-t-elle augmenté par rapport au trimestre précédent ? » ou « Pour quels compteurs manque-t-il des
relevés ces 30 derniers jours ? »

## Limites

- **Lecture seule.** L’assistant ne peut ni modifier les données, ni approuver des factures, ni les envoyer.
- **Consommation agrégée.** Les outils regroupent les relevés par mois, jour ou heure. Les résultats horaires
  couvrent une semaine au maximum. Les relevés bruts par quart d’heure ne sont pas disponibles.
- **Clé API obligatoire.** Les clients doivent accepter une clé API dans l’en-tête `Authorization` (`Bearer` ou
  `Api-Key`). Les clients qui prennent uniquement en charge OAuth ne peuvent pas se connecter.
- **Nombre de résultats limité.** Si la liste est tronquée, réduisez la période ou précisez le participant.

## Révoquer l’accès

Choisissez **Compte → Jetons et clés → Révoquer**. L’assistant perd l’accès à sa prochaine requête.
[Un administrateur peut également révoquer la clé](16-api-keys.md#un-administrateur-peut-révoquer-votre-clé).

## Journal d’audit

openZEV enregistre l’outil, les arguments, le préfixe de clé et, le cas échéant, la communauté. Dans le journal
d’audit de la plateforme, recherchez l’événement **Requête de l’assistant IA** dont la source est **Assistant IA**.
Les administrateurs peuvent filtrer par `mcp.tool.call` sous **Filtres techniques**. Vous pouvez également demander à l’assistant
de vérifier le journal avec `audit_query`.

## Dépannage

| Symptôme | Cause probable ou marche à suivre |
| --- | --- |
| `404` au point de terminaison | Demandez à un administrateur de vérifier `mcp_server_enabled`. |
| `401` | Clé manquante, erronée, révoquée ou expirée. Voir aussi la rubrique [Dépannage](16-api-keys.md#dépannage) du chapitre Clés API. |
| `403` | Le compte associé à la clé n’a aucun droit de gestion ou de consultation d’une communauté (par exemple un simple compte de participant), ou son accès a été retiré. Seuls les administrateurs, les gestionnaires et les utilisateurs en lecture seule peuvent utiliser MCP. |
| L’assistant signale par exemple « Accès refusé » (*Permission denied*) ou « Introuvable » (*not found*) lors de l’appel d’un outil | Vérifiez l’identifiant de la communauté ou de la facture ainsi que vos droits d’accès à cette communauté. |
| Les réponses semblent ne plus être à jour | Demandez à l’assistant d’appeler à nouveau l’outil. Les appels MCP lisent toujours les données actuelles, sans cache intermédiaire propre à MCP. |
