# Configuration des e-mails

## Vue d’ensemble des e-mails

openZEV envoie les factures par e-mail en arrière-plan. Chaque communauté peut personnaliser l’objet et le
corps du message. openZEV consigne chaque tentative d’envoi. Si le serveur est inaccessible ou refuse le
message, openZEV réessaie jusqu’à trois fois. Si la [remise est incertaine](#remise-incertaine), vérifiez
si le participant a reçu la facture avant de la renvoyer.

![Envois par e-mail et historique des tentatives](../screenshots/08e-billing-emails.png)

## Configuration SMTP par variables d’environnement

Vous configurez l’envoi des e-mails uniquement à l’aide de variables d’environnement, dans le fichier `.env` ou
dans l’environnement Docker. Les paramètres SMTP ne sont pas accessibles dans l’interface d’administration.

### Variables de configuration SMTP

| Variable | Objet | Exemple |
| --- | --- | --- |
| `EMAIL_BACKEND` | Classe Django pour l’envoi d’e-mails | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST` | Nom d’hôte du serveur SMTP | `smtp.gmail.com` |
| `EMAIL_PORT` | Port du serveur SMTP | `587` |
| `EMAIL_USE_TLS` | Activer le chiffrement de la connexion SMTP avec STARTTLS | `True` |
| `EMAIL_HOST_USER` | Nom d’utilisateur d’authentification SMTP | `your-email@gmail.com` |
| `EMAIL_HOST_PASSWORD` | Mot de passe d’authentification SMTP ou jeton d’application | `app-specific-password` |
| `DEFAULT_FROM_EMAIL` | Adresse de l’expéditeur pour tous les e-mails sortants | `openzev@example.com` |
| `EMAIL_TIMEOUT` | Délai d’attente de la réponse du serveur SMTP, en secondes (facultatif) | `20` |

### Développement et production

| Environnement | Valeur `EMAIL_BACKEND` | Effet |
| --- | --- | --- |
| Développement | `django.core.mail.backends.console.EmailBackend` | Affiche les e-mails dans la console ou dans les journaux sans les envoyer. |
| Production | `django.core.mail.backends.smtp.EmailBackend` | Envoie des e-mails via un serveur SMTP configuré |

Exemple `.env` pour la production :

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=openzev@example.com
```

Lorsque `DEBUG=False`, `manage.py check` refuse le backend qui affiche les e-mails dans la console ainsi que
toute configuration SMTP sans `EMAIL_HOST` ou `DEFAULT_FROM_EMAIL`. Le modèle de configuration de production
inclut ces variables pour éviter que les e-mails aboutissent à votre insu dans les journaux des conteneurs.

Après avoir modifié les paramètres de messagerie, recréez les services chargés des envois. Si vous utilisez une
version publiée, exécutez la commande dans le répertoire du fichier Compose téléchargé. Si vous compilez à
partir des sources, exécutez-la à la racine du dépôt.

| Installation | Fichier d’environnement | Commande |
| --- | --- | --- |
| Version publiée | `.env` | `docker compose up -d app worker` |
| Image regroupant le frontend et le backend, construite à partir des sources | `backend/.env` | `docker compose -f docker-compose.fullstack.yml up -d app worker` |
| Frontend et backend séparés | `backend/.env` | `docker compose up -d backend worker` |

L’environnement de développement affiche les messages dans la console. Pour les lire dans les journaux du
backend et du worker, exécutez `docker compose -f docker-compose.dev.yml logs backend worker`. Ne saisissez pas
vos identifiants SMTP dans le fichier d’exemple versionné.

### Alertes destinées à l’exploitant

Sur chaque worker, définissez `JOB_FAILURE_ALERT_EMAIL=operations@example.org` en indiquant une boîte aux
lettres accessible uniquement aux personnes qui exploitent l’instance. Laissez la variable vide pour désactiver
les [alertes relatives aux tâches critiques](14-admin-console.md#alertes-relatives-aux-tâches-critiques)
(réglage par défaut). Après toute modification, recréez tous les workers. Au démarrage, vérifiez dans leurs
journaux si un avertissement signale une adresse non valide ou plusieurs adresses. Pour éviter les doublons,
utilisez la même base de cache Valkey et le même préfixe de clé sur tous les workers. Les alertes utilisent la
configuration de messagerie ci-dessus et un texte fixe indépendant des modèles des communautés.

## Modèles d’e-mails

Les gestionnaires personnalisent les e-mails de facturation sous **Paramètres du RCP → Documents et e-mails**.

![Paramètres de document et d’e-mail](../screenshots/06c-zev-documents-settings.png)

Les administrateurs définissent les modèles par défaut sous **Plateforme → Modèles → Modèles d’e-mails**. Six
autres modèles communs à la plateforme couvrent la création de comptes, la vérification de l’adresse e-mail,
les liens de connexion demandés depuis le code QR de la facture, les invitations à rejoindre une communauté, les avis d’accès et la remise
de documents. Leurs variables sont décrites sous [Modèles d’e-mails](14-admin-console.md#modèles-de-mails).

### Champs du modèle

| Champ | Objet | Par défaut |
| --- | --- | --- |
| **Objet** | Objet de l’e-mail | `Facture {invoice_number} – {zev_name}` (en allemand, `Rechnung {invoice_number} – {zev_name}`). Le texte dépend de la langue de facturation de la communauté, voir ci-dessous. |
| **Message** | Corps du message électronique | Voir le modèle par défaut ci-dessous |

Réglez séparément l’objet et le corps du message. **Personnaliser** reprend le texte de la plateforme comme
point de départ. **Utiliser le standard de la plateforme** supprime la personnalisation à l’enregistrement.

Un texte personnalisé enregistré reste prioritaire, même s’il est identique au texte par défaut actuel. Les
modifications ultérieures des modèles de la plateforme ne touchent que les champs hérités. Cliquez sur
**Abandonner** pour retrouver le texte enregistré ou l’aperçu du texte hérité de la plateforme.

### Variables du modèle

Utilisez des variables pour personnaliser les e-mails :

| Variable | Valeur insérée | Exemple |
| --- | --- | --- |
| `{invoice_number}` | Numéro de facture | `INV-2026-001` |
| `{zev_name}` | Nom du RCP | `Solar Cooperative` |
| `{participant_name}` | Nom complet du participant | `Alice Mueller` |
| `{period_start}` | Date de début de la période de facturation selon les paramètres régionaux | `01.01.2026` |
| `{period_end}` | Date de fin de la période de facturation selon les paramètres régionaux | `31.01.2026` |
| `{due_date}` | Date d’échéance selon les paramètres régionaux, vide si aucune date n’est définie | `14.02.2026` |
| `{total_chf}` | Total de la facture en CHF | `123.45` |
| `{amount_due_chf}` | Montant restant à payer en CHF après déduction des avoirs imputés | `98.45` |
| `{inbox_url}` | Lien vers la page **Mes documents** du participant ; vide lorsque le participant n’a pas de compte | `https://app.example.com/me/documents` |

### Modèle par défaut

Le texte intégré suit la **langue de facturation** de la communauté (onglet Facturation et paiement), soit
l’allemand, le français, l’italien ou l’anglais. **Utiliser le standard de la plateforme** affiche le texte
dans cette langue. Un texte personnalisé par vous ou par l’administrateur est repris tel quel dans toutes les
langues, sans traduction automatique. Voici la version française du modèle intégré.

**Objet :**
```
Facture {invoice_number} – {zev_name}
```

**Message :**
```
Bonjour {participant_name},

Vous trouverez en pièce jointe votre facture d’électricité pour la période du {period_start} au {period_end}.

Montant à payer : CHF {amount_due_chf}

Cordialement,
{zev_name}
```

Si un modèle contient une variable non valide (faute de frappe ou variable non prise en charge), openZEV
consigne un avertissement et utilise le texte intégré dans la langue de facturation du RCP pour le champ concerné.

Utilisez des variables simples. Les expressions qui accèdent à un attribut ou à un élément sont refusées. Les
modèles peuvent compter jusqu’à 20 000 caractères. Pour la largeur et la précision, chaque valeur doit
comporter au plus quatre chiffres et ne pas dépasser 1 000. Au-delà, openZEV utilise aussi le modèle par
défaut. Ce contrôle s’applique séparément à l’objet et au corps du message. Ces limites ne s’appliquent pas
à la longueur totale du texte obtenu après substitution. La répétition d’une variable peut donc produire un message très long.

## Alertes sur les relevés manquants

Démarrez le planificateur et le processus de traitement des tâches, configurez SMTP et indiquez l’adresse
publique de l’application dans `FRONTEND_URL` pour que les liens ouvrent la page **Qualité des données**.
Chaque gestionnaire actif peut [activer l’envoi par e-mail](06-metering-analysis.md#alertes-pour-les-gestionnaires)
pour son compte, séparément pour chaque RCP. L’alerte concerne les journées entières sans relevé. Le texte
est fixe et rédigé dans la langue de facturation du RCP. openZEV envoie le message uniquement à l’adresse
e-mail du compte du gestionnaire.
En cas d’échec, openZEV ne réessaie pas. La notification reste visible sous la cloche.

## Envoyer les factures

Lorsque vous [envoyez une facture approuvée](09-invoice-management.md#envoyer-les-factures-par-e-mail), openZEV
crée une entrée à l’état **En attente** (`pending`) dans le journal des e-mails, puis place la facture et le destinataire dans
la file d’attente d’un worker Celery.

### Déroulement de l’envoi

1. Le worker génère le PDF si nécessaire. Pour chaque champ, il utilise en priorité le texte personnalisé par
   la communauté, à défaut celui de la plateforme, puis le texte intégré.
2. Il joint `invoice_<number>.pdf` et envoie le message via SMTP.
3. Si le serveur accepte le message, openZEV enregistre l’heure d’envoi et fait passer la facture approuvée à
   l’état **Envoyée**. Si le serveur refuse le message ou si openZEV ne parvient pas à joindre le serveur,
   openZEV consigne l’erreur et [réessaie automatiquement](#nouvelles-tentatives-denvoi). Si la réponse du
   serveur se perd en cours de transmission, la [remise est incertaine](#remise-incertaine).

## Statuts de remise des e-mails

| Statut | Signification | Que faire ? |
| --- | --- | --- |
| **En attente** (`pending`) | Le message est en attente ou en cours d’envoi. | Attendez la mise à jour du statut. |
| **Envoyé** (`sent`) | Le serveur SMTP a accepté le message. | Si le destinataire ne l’a pas reçu, vérifiez les filtres de courrier indésirable. |
| **Échec** (`failed`) | Le serveur a refusé le message, le serveur est inaccessible ou l’envoi n’a pas démarré. | Vérifiez l’erreur, réessayez ou corrigez l’adresse du destinataire. |
| **Remise incertaine** (`unknown`) | L’envoi a été interrompu, mais le destinataire a peut-être reçu le message. | [Vérifiez la remise](#remise-incertaine). |

### Historique des e-mails

Choisissez **Voir l’historique** sous **Facturation → E-mails** ou **Voir l’historique des e-mails** sur la
[ligne de la facture](09-invoice-management.md#historique-des-e-mails). Pour chaque tentative, vous voyez le
destinataire, l’objet, l’heure, le statut et l’éventuelle erreur.

Dans **Facturation → E-mails → Voir l’historique**, les gestionnaires et les administrateurs disposant de
droits d’écriture peuvent relancer le dernier envoi s’il a échoué et que la facture est approuvée, envoyée ou
payée. Dans l’historique, **Renvoyer** réutilise l’adresse enregistrée lors de la tentative initiale.
Cette action est indisponible si l’adresse a été supprimée ou si les données du participant ont été anonymisées.

## Résoudre les problèmes d’envoi

### Échec de l’envoi ou e-mail non reçu

Ouvrez **Facturation → E-mails → Voir l’historique** et vérifiez la dernière tentative. Comparez son
destinataire avec l’adresse dans [Participants](03-participant-management.md).

- **Échec, adresse correcte.** Attendez la fin des
  [nouvelles tentatives automatiques](#nouvelles-tentatives-denvoi), puis choisissez **Renvoyer** pour
  utiliser la même adresse. Cette action reste possible pour une facture payée si la tentative qui a échoué
  indique encore un destinataire.
- **Adresse erronée ou manquante.** Vérifiez l’adresse e-mail du participant et corrigez-la si nécessaire. Les
  envois en attente, les tentatives automatiques et le bouton **Renvoyer** de l’historique utilisent toujours
  l’adresse d’origine. Si la facture est partie à la mauvaise adresse et comporte un code QR d’accès,
  [révoquez le lien](09-invoice-management.md#révoquer-un-lien) et régénérez le PDF avant de le renvoyer.
  Pour envoyer la facture à l’adresse corrigée, choisissez **Envoyer l’e-mail** pour une facture approuvée
  ou **Plus → Renvoyer l’e-mail** pour une facture envoyée. Pour une facture payée, envoyez le PDF manuellement.
- **Message envoyé mais non reçu.** Demandez au participant de vérifier son dossier de courrier indésirable.
  L’acceptation du message par le serveur SMTP ne garantit pas son arrivée dans la boîte de réception.
- **Remise manuelle.** Téléchargez le PDF et remettez-le au participant. Si la facture porte encore la mention
  **Approuvée**, choisissez **Plus → Marquer comme envoyée**.

### Remise incertaine

Si openZEV s’arrête en cours d’envoi ou perd la connexion avant que le serveur de messagerie réponde, il ne
peut pas déterminer si le message est parti. Pour éviter que le participant reçoive deux fois la facture,
openZEV ne répète jamais automatiquement cet envoi. **Tout envoyer** ignore aussi cette facture.

La mention **Remise de l’e-mail incertaine** apparaît dans la liste de la période et sous **Vue d’ensemble**,
immédiatement après une perte de connexion ou environ une demi-heure après l’arrêt d’openZEV. Procédez comme
suit.

1. Demandez au participant si l’e-mail est arrivé, ou vérifiez le journal de votre serveur de messagerie.
2. Ouvrez la facture avec **Vérifier l’envoi**. Si les relevés doivent aussi être vérifiés, les options
   d’envoi figurent sous l’avis de correction.
3. Si le destinataire a reçu le message, choisissez **Marquer comme envoyée**. Sinon, choisissez **Renvoyer
   l’e-mail**.

Si l’envoi a été interrompu avant la transmission au serveur de messagerie, le statut **Échec** apparaît avec
la mention *Interrompu avant l’envoi*. Le message n’est pas parti. Vous pouvez réessayer. Si la tâche était
encore en attente dans la file, il peut s’écouler quatre heures ou plus avant que le statut change.

### Problèmes courants

| Problème | Cause probable | Solution |
| --- | --- | --- |
| L’envoi reste à l’état **En attente** (`pending`) | Le worker est en attente ou n’a pas enregistré de résultat | Vérifiez les journaux du worker, du planificateur et du serveur SMTP avant de relancer l’envoi. openZEV [signale automatiquement les envois interrompus](#remise-incertaine). |
| Tous les envois échouent | Configuration SMTP incorrecte ou identifiants erronés | Vérifiez `.env` et recréez les conteneurs de l’application et du worker. |
| L’envoi échoue pour un seul participant | Adresse e-mail non valide | Corrigez l’adresse e-mail sous [Participants](03-participant-management.md). |
| Les envois échouent pour tout un domaine | Blocage ou limitation de la fréquence d’envoi par le fournisseur | Contactez le fournisseur et vérifiez les enregistrements SPF, DKIM et DMARC. |

## Nouvelles tentatives d’envoi

Si le serveur de messagerie refuse le message ou ne peut pas être joint, Celery réessaie jusqu’à trois fois, à
environ 60 secondes d’intervalle. Chaque tentative est consignée dans le journal. La facture indique **Envoi en
cours...** jusqu’à la prochaine tentative. Après cinq minutes, la page de facturation cesse de vérifier
automatiquement l’état de l’envoi. Actualiser le statut ne déclenche aucun nouvel envoi. Si la dernière
tentative échoue, vérifiez l’adresse avant de réessayer manuellement. Si la
[remise est incertaine](#remise-incertaine), openZEV ne renvoie jamais le message automatiquement.

Après un nouvel essai manuel, le statut se met à jour automatiquement. S’il n’a pas changé après 90 secondes,
choisissez **Vérifier le statut** pour actualiser sans envoyer à nouveau. Un retard ne suffit pas à conclure
que l’envoi a échoué.

## Archivage et conformité

L’historique des envois présente les tentatives les plus récentes en premier. Par défaut, le nettoyage
quotidien des données personnelles efface les destinataires et les messages d’erreur après 730 jours
(`PRIVACY_EMAIL_LOG_RETENTION_DAYS`). Si l’adresse du destinataire a été effacée du journal, vous ne pouvez
plus relancer cette tentative depuis l’historique. Voir [Administration de la plateforme](14-admin-console.md).

## Bonnes pratiques

- Réservez l’affichage des e-mails dans la console à l’environnement de développement.
- Si votre fournisseur le permet, utilisez un mot de passe d’application.
- Les échecs d’envoi de factures apparaissent dans la **Vue d’ensemble**. Consultez l’historique sous
  **Facturation → E-mails** et tenez les adresses à jour sous [Participants](03-participant-management.md).

## Étapes suivantes

- **Envoyer les factures :** [Gestion des factures](09-invoice-management.md#envoyer-les-factures-par-e-mail)
- **Gérer les participants :** [Gestion des participants](03-participant-management.md)
- **Configuration du RCP :** [Configurer le RCP](02-zev-setup.md)
