# Sauvegardes

Sauvegardez l’instance entière, ou une seule communauté, dans un répertoire local ou dans un stockage
compatible S3. Les administrateurs gèrent les sauvegardes sous **Plateforme → Paramètres → Sauvegarde**
(`/admin/system-settings?tab=backup`).

> [Restaurez une communauté](#restaurer-une-communauté) depuis l’onglet Sauvegarde ou [une instance entière](#restaurer-une-instance) en ligne de commande sur le serveur. [Planifiez des sauvegardes régulières](#planifier-et-conserver-les-sauvegardes) et [vérifiez vos archives](#vérifier-une-sauvegarde).

**État du système** indique l’état actuel. **Activité du système** ouvre le journal d’audit de la plateforme en
affichant uniquement les événements système, dont les sauvegardes et les restaurations. Si une section ne se
charge pas, choisissez **Réessayer** dans cette section. Si l’actualisation échoue, le dernier état connu reste
affiché avec un avertissement.

[Triez les lignes](01-getting-started.md#tri-des-tableaux) par **Statut** pour afficher les échecs en premier.
Dans **Sauvegardes**, vous pouvez aussi les trier par **Intégrité**. Dans **Restaurations**, la colonne
**Sauvegarde du** affiche d’abord les sauvegardes les plus récentes et place les archives sans date en fin de
liste. Chaque tableau affiche jusqu’à 100 lignes par page.

## Contenu d’une sauvegarde

Une sauvegarde complète comprend les données de chaque communauté et les données communes à toute la
plateforme.

| Données de la plateforme | Données de chaque communauté |
|---|---|
| Comptes, clés API, clés d’accès et dispositifs d’authentification à deux facteurs | Paramètres, droits d’accès, parties, rôles, participants et liens d’invitation |
| Paramètres régionaux, activation des fonctionnalités, taux de TVA, fournisseurs OAuth | Bâtiments, points de mesure, pans de toit et affectations |
| Modèles de PDF et d’e-mails | Tarifs, périodes tarifaires et frais supplémentaires ponctuels |
| Séries de prix dynamiques et sources | Relevés de compteur, valeurs retenues non facturables et historique des importations |
| Événements d’audit sans lien avec une communauté | Sources et relevés complémentaires, jetons d’analyse |
| Contrats émis dont la communauté a été supprimée | Factures, paiements, avoirs, PDF, liens d’accès et historique des e-mails |
| | Contrats émis, documents remis et journal d’audit de la communauté |

openZEV copie les PDF des factures et des avoirs ainsi que les fichiers remis aux participants dans l’archive.
Une simple sauvegarde avec `pg_dump` omet les fichiers du volume des médias.

Les sauvegardes excluent les sessions, les jetons de connexion et de vérification de courte durée, les
fichiers d’exportation temporaires, les notifications, les destinations de sauvegarde, les calendriers
et les clés de chiffrement. Conservez les clés séparément pour pouvoir restaurer l’archive.
Après une restauration, les gestionnaires doivent réactiver les
[alertes par e-mail en cas de relevés manquants](06-metering-analysis.md#alertes-pour-les-gestionnaires).

Les relevés importés et leur historique sont sauvegardés. En revanche, les fichiers, reçus, canaux,
mandats et justificatifs de la [réception SDAT](05-metering-import.md#réception-sdat) sont exclus.
Avant toute restauration, demandez à l’exploitant de vérifier les livraisons en attente et de conserver
les originaux nécessaires pour récupérer les relevés.

## Chiffrer les sauvegardes

**La sauvegarde est le fichier le plus sensible qu’openZEV puisse produire.** Sans chiffrement, elle contient
en clair les empreintes des mots de passe, les noms, adresses et profils de consommation des participants,
toutes les factures et le secret du client OAuth.

> **Mise à niveau.** En production (`DEBUG=False`), le chiffrement est désormais **obligatoire** par défaut. Sans clé, aucune nouvelle sauvegarde n’est créée. Les archives existantes restent inchangées. Une restauration qui nécessite une nouvelle sauvegarde de sécurité exige elle aussi une clé. En développement (`DEBUG=True`), le chiffrement reste facultatif, sauf configuration contraire.
>
> 1. Générez une clé de sauvegarde avec la commande ci-dessous. Si des clés sont déjà configurées, conservez-les. Vous n’avez pas besoin de les remplacer pour appliquer cette règle.
> 2. Gardez une copie protégée hors du serveur, par exemple dans le gestionnaire de mots de passe de l’exploitant. Les instructions de récupération doivent rester accessibles en cas de perte du serveur.
> 3. Configurez la même liste de clés, dans le même ordre, et appliquez la même règle dans les environnements du backend, du worker, de beat et de l’interface d’administration en ligne de commande. Recréez ou redémarrez les processus concernés selon la procédure de déploiement habituelle. Modifier le fichier d’environnement ne suffit pas pour les processus en cours. Mettez à jour toutes les définitions de ces environnements (fichiers Compose, valeurs Helm) pour que les modifications persistent au prochain déploiement.
> 4. Faites une sauvegarde, contrôlez la valeur enregistrée pour `encrypted` et vérifiez l’archive. [Exercez-vous à restaurer une sauvegarde](#sexercer-à-restaurer-une-sauvegarde) sur une instance temporaire avant de compter sur cette sauvegarde.
> 5. Conservez les anciennes sauvegardes jusqu’à ce que vous ayez vérifié celle qui les remplace. Le changement de paramètre ne chiffre pas les fichiers existants.
>
> Pour autoriser explicitement les sauvegardes en clair, définissez `BACKUP_REQUIRE_ENCRYPTION=False`. Pour une seule sauvegarde en clair sans modifier les paramètres du serveur web ni du worker, limitez ce réglage à la commande suivante. L’exploitant doit avoir sécurisé le répertoire.
>
> ```bash
> BACKUP_REQUIRE_ENCRYPTION=False python manage.py openzev_backup --path /secure/backups
> ```
>
> Ce réglage autorise aussi les sauvegardes de sécurité en clair dans tout processus qui l’utilise. Si des clés valides sont configurées, le chiffrement reste actif. Une clé refusée provoque toujours un échec.

Pour activer le chiffrement, définissez `BACKUP_ENCRYPTION_KEYS` sur le serveur. Générez une clé avec la
commande suivante.

```bash
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

- Si les sauvegardes en clair sont autorisées, la page le signale sous l’éventuel avertissement urgent
  indiquant que la dernière sauvegarde est trop ancienne. Une clé obligatoire manquante ou une clé inutilisable
  bloque toujours la sauvegarde. Chaque sauvegarde indique si elle est chiffrée.
- Les sauvegardes sont chiffrées avec AES-256-GCM. Vous pouvez indiquer plusieurs clés séparées par des
  virgules. La première sert à chiffrer, toutes peuvent servir à déchiffrer. Pour renouveler les clés, placez
  la nouvelle **en tête de liste** et effectuez de nouvelles sauvegardes. Ne retirez l’ancienne que lorsque
  plus aucune sauvegarde conservée ni aucun secret de destination enregistré n’en dépendent. Les nouvelles
  sauvegardes ne chiffrent pas à nouveau les identifiants enregistrés.
- **Conservez une copie de la clé hors du serveur.** Sans cette clé, personne, y compris l’équipe d’openZEV, ne
  peut ouvrir une sauvegarde chiffrée. Cette clé est distincte de `MFA_ENCRYPTION_KEYS` et de `SECRET_KEY`.
  Elle ne figure pas dans la sauvegarde.
- Conservez aussi les valeurs d’origine de `MFA_ENCRYPTION_KEYS` pour les applications d’authentification et de
  `INTEGRATION_ENCRYPTION_KEYS` pour les identifiants enregistrés des sources de données énergétiques. Une
  [restauration de l’instance](#restaurer-une-instance) peut aboutir sans ces clés, mais openZEV ne peut alors
  plus lire les secrets d’authentification ou les identifiants concernés.

### Mise à niveau et retour à la version précédente

Les nouvelles sauvegardes chiffrées, y compris les sauvegardes de sécurité, utilisent **OZBK2**. Chaque
sauvegarde obtient sa propre clé de chiffrement dérivée de votre clé de sauvegarde existante. Le nom de fichier
se termine toujours par `.zip.enc`. openZEV peut également vérifier et restaurer les anciennes sauvegardes
**OZBK1** avec leurs clés d’origine. Vous pouvez conserver votre liste de clés et vos identifiants S3 stockés
inchangés.

1. **Avant la mise à niveau**, effectuez et vérifiez une sauvegarde avec l’ancienne version. Conservez une
   copie protégée à l’abri du nettoyage automatique et gardez sa clé séparément jusqu’à ce que vous
   n’ayez plus besoin de revenir en arrière. Les versions qui lisent uniquement OZBK1 ne peuvent pas vérifier
   ou restaurer les fichiers OZBK2.
2. Mettez à niveau en même temps le backend, les workers et toute installation distincte utilisée en ligne de commande ou
   pour la reprise après sinistre. Évitez qu’un ancien worker vérifie ou restaure les sauvegardes créées avec
   la nouvelle version.
3. **Après la mise à niveau**, créez une sauvegarde, [vérifiez-la](#vérifier-une-sauvegarde) et testez la
   restauration. Gardez la nouvelle version à disposition pour restaurer les sauvegardes récentes. Si vous
   restaurez la copie antérieure à la mise à niveau, vous perdez les modifications intervenues depuis.

## Destinations

Utilisez le crayon pour modifier une destination, **Tester** pour la vérifier ou l’icône de la corbeille pour
la supprimer.

Une destination indique où openZEV enregistre les sauvegardes une fois terminées. Cliquez sur **Ajouter une
destination** pour en créer une.

**Répertoire local** — Indiquez un chemin absolu sur le serveur, en dehors du répertoire des médias. Les
archives contiennent des données privées et le contenu du répertoire des médias est accessible depuis les
navigateurs. Si le répertoire choisi n’existe pas, openZEV le crée. Seul le compte qui exécute le service peut
lire les fichiers. Dans un conteneur, montez un volume pour conserver les sauvegardes à la suppression du
conteneur. Le worker écrit l’archive et la relit lors d’une restauration. Le processus web la met à disposition
pour le téléchargement. Il faut donc **un même volume de stockage partagé par le worker et le processus web**.
Deux répertoires distincts portant le même nom dans les deux conteneurs ne suffisent pas. Si la restauration
échoue avec le message *The backup file is no longer available.* (fichier de sauvegarde indisponible),
vérifiez d’abord ce point.

**Stockage compatible S3** — Amazon S3, MinIO, Garage, Wasabi, Backblaze B2 ou service similaire. Indiquez le
nom du compartiment S3 (champ **Compartiment**) et, si nécessaire, un préfixe de clé et une région.
Pour tout service autre qu’Amazon S3, indiquez aussi l’URL du point de terminaison.

openZEV utilise les premiers identifiants S3 disponibles dans l’ordre suivant.

1. **Environnement du serveur** — Les variables `BACKUP_S3_ACCESS_KEY_ID` et `BACKUP_S3_SECRET_ACCESS_KEY` ont
   la priorité sur les autres réglages. Le secret n’est alors jamais stocké dans la base de données.
2. **Identifiants enregistrés pour la destination** — Le secret est chiffré avec `BACKUP_ENCRYPTION_KEYS` et
   n’est plus affiché après l’enregistrement. Vous devez d’abord configurer une clé de chiffrement.
3. **Rôle d’instance** — Laissez les deux champs d’identification vides, par exemple si vous utilisez des rôles
   IAM pour les comptes de service sur Kubernetes.

Choisissez **Tester** pour vérifier qu’openZEV peut écrire puis supprimer un petit objet sur la destination. La
suppression d’une destination ne supprime jamais les archives qui y sont déjà enregistrées.

## Créer une sauvegarde

Sous **Sauvegardes**, cliquez sur **Sauvegarder maintenant**. Choisissez *Toute l’instance* ou *Une
communauté*, indiquez la destination et confirmez. La sauvegarde s’exécute en arrière-plan. La liste se met à
jour automatiquement. **Détails** indique le contenu de chaque sauvegarde terminée et signale les PDF de
factures référencés qui manquaient dans l’espace de stockage. Pour les archives locales, choisissez
**Télécharger**. Pour S3, récupérez l’archive dans le compartiment.

**En ligne de commande**, la sauvegarde ne nécessite aucun worker. Vous pouvez donc aussi la lancer avec cron.

```bash
python manage.py openzev_backup --destination nightly
python manage.py openzev_backup --path /var/backups/openzev
python manage.py openzev_backup --destination nightly --zev "Sonnenhof"
```

Si l’archive n’est pas chiffrée, la commande émet un avertissement sur la sortie d’erreur standard. Elle
affiche l’emplacement de l’archive, sa taille et son empreinte SHA-256. En cas d’échec, elle renvoie un code de
sortie non nul.

La sauvegarde utilise un instantané cohérent de la base de données. Réservez suffisamment d’espace pour une
archive dans le répertoire temporaire du serveur ou définissez `BACKUP_WORK_DIR` pour utiliser un autre
répertoire.

## Vérifier une sauvegarde

Vérifiez l’archive après l’avoir copiée sur le support à partir duquel vous comptez restaurer les données.

**Depuis l’application**, cliquez sur **Vérifier** à côté d’une sauvegarde. openZEV relit le fichier local ou
le télécharge depuis S3, puis enregistre le résultat de la vérification avec la sauvegarde (*Intacte* avec la
date ou *Vérification échouée* avec la raison). Il compare d’abord le fichier à la somme de contrôle d’origine
pour détecter toute altération, même si le déchiffrement est impossible. Il déchiffre ensuite l’archive et
vérifie chaque partie, l’absence d’ajouts ou de suppressions et la présence de toutes les sections requises.
Cette opération ne modifie pas les données.

**En ligne de commande**, utilisez la commande suivante pour vérifier une copie du fichier.

```bash
python manage.py openzev_backup_verify /var/backups/openzev/openzev-backup-….zip.enc
```

Pour détecter les erreurs de transfert et les problèmes de stockage, vérifiez une copie obtenue comme en cas
d’urgence, par exemple en téléchargeant l’archive depuis le compartiment S3 ou en la copiant depuis le serveur.

## Planifier et conserver les sauvegardes

### Planification

Sous **Sauvegarde → Calendrier**, activez les sauvegardes automatiques quotidiennes ou hebdomadaires et
choisissez l’heure dans le fuseau horaire du serveur indiqué à côté du champ. Chaque exécution sauvegarde
**toute l’instance vers chaque destination activée**. Si la sauvegarde précédente est toujours en cours sur une
destination, celle-ci est ignorée pour cette exécution. Aucune tâche supplémentaire n’est mise en attente.

La page rappelle les deux conditions de fonctionnement.

- **Le planificateur (beat) doit fonctionner** en parallèle avec le worker. Sinon, le calendrier est enregistré
  mais aucune sauvegarde planifiée ne démarre. Si le planificateur s’arrête, la page de sauvegarde et l’onglet *État du
  système* affichent une alerte rouge (voir ci-dessous).
- **Configurez d’abord `BACKUP_ENCRYPTION_KEYS`.** Sans clé, les sauvegardes planifiées échouent avec un
  message d’erreur si le chiffrement est obligatoire. Elles sont enregistrées en clair si la configuration le
  permet. La page indique la situation lorsque la planification est activée. La commande
  `python manage.py check --database default` signale le problème sous le code `backups.W001`.

Les modifications prennent effet sans redémarrage.

### Nombre de sauvegardes à conserver

Chaque destination possède un champ **Nombre de sauvegardes à conserver**. Si vous indiquez `7`, openZEV conserve les
sept sauvegardes les plus récentes de chaque type une fois la nouvelle sauvegarde terminée. Le décompte est
distinct pour l’instance complète et pour chaque communauté. Les fichiers plus anciens sont supprimés.

- **Par défaut, la valeur `0` conserve tout.** Aucun fichier n’est supprimé si vous n’activez pas cette
  fonction.
- La suppression intervient *après* la création de la nouvelle sauvegarde. Même si vous choisissez de ne
  conserver qu’une sauvegarde sur une destination, il en reste donc toujours une.
- openZEV ne supprime jamais la dernière sauvegarde de chaque type ni une sauvegarde en cours de restauration
  ou de vérification.
- La mention « Fichier supprimé : au-delà de la rétention » indique que le nombre de sauvegardes à conserver
  a été dépassé. La sauvegarde **reste dans la liste**, mais vous ne pouvez plus la restaurer, la télécharger
  ni la vérifier.
- Vous gérez vous-même les sauvegardes créées avec `--path` sans destination enregistrée. openZEV ne connaît
  pas les limites de ce répertoire et n’y supprime jamais de fichiers.

Pour savoir quels fichiers seraient supprimés avec ce réglage, simulez le nettoyage.

```bash
python manage.py openzev_backup_sweep --dry-run
```

Le même nettoyage s’exécute automatiquement toutes les heures ainsi qu’au début et à la fin de chaque
sauvegarde. Si vous n’utilisez pas de planificateur, lancez `openzev_backup_sweep` avec cron.

Les **sauvegardes de sécurité** créées juste avant la restauration d’une communauté sont exclues du décompte
des sauvegardes ordinaires. Elles **expirent après 30 jours**.
Pour les conserver, réglez `BACKUP_SAFETY_RETENTION_DAYS` sur `0`. Une sauvegarde de sécurité permet de
récupérer les données de la communauté. Elle ne rétablit pas les identifiants de compte, les clés API, les
jetons de flux de prix ni les sessions révoqués pendant la restauration.

### Supprimer un fichier manuellement

**Supprimer le fichier** efface le fichier de sa destination après confirmation et conserve l’entrée dans la
liste. La suppression est impossible pendant une restauration ou une vérification qui utilise cette sauvegarde.
Pour supprimer une destination, supprimez d’abord les fichiers de sauvegarde qu’elle contient. Vous pouvez
aussi simplement la désactiver.

### Repérer les sauvegardes trop anciennes

La page des sauvegardes et **Vue d’ensemble → État du système** indiquent si l’instance est protégée. Si une
planification est active, les sauvegardes sont **en retard** dès que le temps écoulé depuis la dernière
sauvegarde réussie dépasse **deux fois l’intervalle prévu**, ou si aucune sauvegarde n’a jamais abouti. Une
exécution manquée est donc tolérée.

La carte de l’état du système est également rouge si un échec est survenu après la dernière réussite ou si une
destination est activée sans qu’aucune sauvegarde ait jamais abouti. Elle est grise (« non configurée ») si
aucune destination n’est activée. Lorsqu’une destination est activée, la carte distingue les cas où la création
de sauvegardes est bloquée de ceux où les sauvegardes peuvent être enregistrées en clair si la configuration le permet.

Seules les sauvegardes complètes de l’instance sont prises en compte. Une sauvegarde de communauté ou de
sécurité ne protège qu’une seule communauté.

## Restaurer une instance

La restauration d’une instance rétablit tout le contenu de la sauvegarde avec les identifiants d’origine. Elle
comprend les comptes, les paramètres, les modèles, les séries de prix et toutes les communautés avec leurs
relevés, leurs factures **et les PDF correspondants**, leurs contrats émis et leur journal d’audit. Utilisez
cette fonction pour **configurer une nouvelle installation à partir d’une sauvegarde** ou pour **rétablir un
état antérieur**.

La restauration remplace tous les comptes, y compris celui de l’administrateur qui la lance. C’est pourquoi
elle se fait en ligne de commande sur le serveur.

### Sur une nouvelle installation

1. **Installez openZEV et créez une base de données vide.** Si possible, utilisez la version d’openZEV qui a
   servi à créer la sauvegarde. La restauration exige le même schéma de base de données qu’au moment de la
   sauvegarde. `openzev_backup_verify` affiche la version concernée. Si les schémas diffèrent, la commande de
   restauration indique la marche à suivre.
2. **Configurez les clés nécessaires à la restauration** dans l’environnement de la nouvelle installation.
   - `BACKUP_ENCRYPTION_KEYS` — la clé avec laquelle la sauvegarde était chiffrée, si elle l’était.
   - `MFA_ENCRYPTION_KEYS` — les clés d’origine des applications d’authentification des membres. Si vous avez
     renouvelé les clés, il se peut qu’une ancienne sauvegarde nécessite encore une clé antérieure.
   - `INTEGRATION_ENCRYPTION_KEYS` — les clés d’origine des sources de données énergétiques connectées. Sans
     ces clés, les utilisateurs doivent saisir à nouveau leurs clés API pour reprendre la synchronisation.
3. **Créez uniquement la structure de la base de données.**

   ```bash
   python manage.py migrate
   ```

   Ne créez ni utilisateurs ni communautés. Si vous avez déjà créé un superutilisateur pendant l’installation,
   les comptes de la sauvegarde le remplaceront.
4. **Mettez l’archive à disposition sur le serveur.** Copiez le fichier ou lisez-le directement depuis le
   stockage compatible S3 (étape 6).

   Si vous utilisez le chart Helm, copiez le fichier dans le pod du backend, le seul qui dispose des clés
   d’authentification. Conservez un seul pod du backend jusqu’à la fin de la restauration. Un redémarrage du
   pod supprime la copie. La commande suivante suppose que la release Helm et l’espace de noms Kubernetes
   s’appellent tous deux `openzev`.

   ```bash
   kubectl -n openzev exec -i deploy/openzev-backend -- \
       sh -c 'cat > /tmp/backup.zip.enc' < openzev-backup-….zip.enc
   ```
5. **Simulez la restauration avec `--dry-run`.** La commande effectue les contrôles sans écrire de données.

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc --dry-run
   ```

   La commande vérifie l’archive et sa compatibilité avec l’installation, lit chaque enregistrement et dresse
   la liste des données qui seraient restaurées. Si elle rencontre un problème, elle s’arrête et en indique la
   cause. Sur Kubernetes, exécutez-la dans le pod du backend.

   ```bash
   kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py openzev_restore \
       --mode instance --from /tmp/backup.zip.enc --dry-run
   ```

   Un avertissement indique le nombre de secrets d’authentification illisibles. La restauration peut tout de
   même se poursuivre. Pour récupérer ces secrets, ajoutez les clés d’origine à `MFA_ENCRYPTION_KEYS` et
   redémarrez le backend avant ou après la restauration. Si les clés ont été perdues, les utilisateurs
   concernés doivent utiliser un code de récupération ou demander à un administrateur de réinitialiser leur
   authentification à deux facteurs.
6. **Restaurez les données.** Arrêtez d’abord le processus web et les workers, puis exécutez la même commande
   sans `--dry-run`.

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc
   ```

   Sur Kubernetes, laissez le pod du backend en service pour exécuter la commande. Bloquez le trafic externe et
   ramenez le nombre de réplicas de `openzev-beat` à zéro. Une fois les tâches terminées, faites de même pour
   `openzev-worker`.

   Pour une restauration depuis un stockage compatible S3, indiquez l’adresse de l’objet. Les identifiants
   proviennent de `BACKUP_S3_ACCESS_KEY_ID` et `BACKUP_S3_SECRET_ACCESS_KEY` ou du rôle du serveur.

   ```bash
   python manage.py openzev_restore --mode instance \
       --from s3://my-bucket/openzev/openzev-backup-….zip.enc \
       --region eu-central-1 [--endpoint-url https://s3.example.com]
   ```
7. **Redémarrez le processus web et les workers**, puis connectez-vous avec un compte de la sauvegarde. Sur
   Kubernetes, redémarrez le backend, rétablissez le nombre initial de réplicas puis autorisez à nouveau le
   trafic externe.

La restauration s’effectue en une seule transaction. En cas d’échec, la base de données reste inchangée et les
PDF de factures déjà écrits au cours de la restauration sont supprimés. En cas de réussite, la commande affiche
le nombre d’enregistrements restaurés par type et consigne la restauration de l’instance dans le journal
d’audit.

### Déroulement de la restauration

- **Vous retrouvez l’état de l’instance au moment de la sauvegarde**, avec tout l’historique du journal
  d’audit. La sauvegarde ne contient aucune donnée créée après cette date.
- **Les PDF des factures retrouvent leur nom d’origine.** Si des PDF manquaient déjà au moment de la
  sauvegarde, la commande indique combien n’ont pas pu être restaurés. Générez à nouveau les PDF manquants.
- **Vous pouvez créer de nouvelles données dès la fin de la restauration.** Les séquences de la base de données
  sont ajustées pour que le prochain utilisateur ou tarif créé ne reçoive pas un identifiant déjà utilisé.
- **Les [jetons de flux de prix](23-price-feed.md) sont exclus.** Créez de nouveaux jetons après la
  restauration de l’instance.
- **La restauration complète vide la boîte de réception SDAT et supprime les canaux de réception.**
  Faites le point sur les livraisons avec l’exploitant avant de reconfigurer les canaux.
- **Les destinations et les planifications ne sont pas restaurées.** Ces paramètres propres à l’instance
  peuvent contenir des identifiants de l’ancien environnement. Configurez-les à nouveau sous **Sauvegarde**.

### Remplacer une installation contenant déjà des données

Par défaut, la commande refuse de restaurer une installation qui contient déjà des comptes ou des communautés.
Une restauration complète remplace **toutes les données**. Vérifiez que vous êtes sur le bon serveur. Pour
confirmer le remplacement, ajoutez `--force`. Utilisez d’abord `--dry-run --force` pour connaître le nombre
d’enregistrements qui seraient supprimés.

Si vous risquez d’avoir besoin des données actuelles, sauvegardez-les avant de poursuivre.

### En cas de refus de la commande

| Extrait du message en anglais | Ce que cela signifie | Que faire ? |
|---|---|---|
| *not a backup* | Il s’agit d’une archive de transfert de communauté. | Dans **Plateforme → Vue d’ensemble → RCP**, cliquez sur [**Importer un RCP**](17-zev-transfer.md#importer). |
| *single community* | La sauvegarde ne contient qu’une communauté. | Une restauration complète exige une sauvegarde de l’instance. Utilisez **Sauvegarde → Restaurer une communauté**. |
| *newer version of openZEV* | La sauvegarde provient d’une version plus récente. | Mettez openZEV à niveau, puis relancez la restauration. |
| *has not applied migrations* | La structure de la base est antérieure à celle de la sauvegarde. | Exécutez `python manage.py migrate`. |
| *predates migrations required by SDAT reception* | Revenir au schéma de la sauvegarde supprimerait la boîte de réception SDAT et ses canaux. | Restaurez la sauvegarde sur une installation distincte avec la version d’openZEV qui a créé la sauvegarde, puis mettez cette installation à niveau. |
| *schema is newer than the backup* | La structure de la base est postérieure à celle de la sauvegarde. | Suivez les instructions du message. |
| *already has data* | L’installation contient déjà des données. | Restaurez la sauvegarde dans une installation vide ou ajoutez `--force` si vous souhaitez remplacer les données. |
| *encrypted under a key this instance does not have* | La clé manque dans `BACKUP_ENCRYPTION_KEYS`. | Ajoutez la clé dont l’empreinte figure dans le message. |
| *failed verification* | Le fichier est endommagé ou incomplet. | Consultez la liste des problèmes et utilisez une autre copie. |

### S’exercer à restaurer une sauvegarde

Exercez-vous à restaurer une sauvegarde récente sur une installation temporaire. Notez le temps nécessaire, les
clés requises et l’endroit où les retrouver si le serveur d’origine est indisponible.

## Restaurer une communauté

Vous pouvez restaurer une communauté après une erreur d’importation, une modification groupée ou une
suppression. L’historique du journal d’audit est conservé et les données des autres communautés restent
intactes. Avant de restaurer une communauté ayant un émetteur ou un représentant, consultez la section
[Traitement des comptes](#traitement-des-comptes).

La restauration vide la boîte de réception SDAT de la communauté et révoque ses mandats SDAT. Les autres
communautés conservent les leurs. Demandez à l’exploitant de renouveler les mandats et de réclamer à
nouveau les livraisons dont les relevés manquent après la restauration.

Ouvrez **Plateforme → Paramètres → Sauvegarde → Restaurer une communauté** ou utilisez la ligne de commande
(voir ci-dessous). Choisissez une sauvegarde terminée qui contient la communauté. Une sauvegarde de l’instance
contient toutes les communautés, une sauvegarde individuelle uniquement la communauté concernée.

### Procédure pas à pas

1. Choisissez la **sauvegarde** et la **communauté**, puis cliquez sur **Aperçu de la restauration**. Aucune
   donnée n’est modifiée. L’aperçu compare, pour chaque type de données, le nombre d’enregistrements de la
   sauvegarde à celui des données actuelles. openZEV complète le journal d’audit sans restaurer son contenu.
2. **Examinez les problèmes signalés.** Certains exigent votre confirmation. D’autres bloquent la restauration.
   - **Confirmation.** La restauration supprimerait une **facture envoyée ou payée** ou modifierait
     son statut, ou elle supprimerait un **contrat émis** ou un **document remis**. Ne confirmez que si vous
     acceptez ces pertes.
   - **Blocage.** Un **identifiant de compteur** de la sauvegarde appartient désormais
     à une autre communauté, un **paiement bancaire** serait utilisé deux fois sur un compte commun, une source
     de prix référencée n’existe plus, ou une **exportation ou une autre
     restauration** est en cours pour cette communauté. Résolvez le problème puis relancez l’aperçu.
3. **Choisissez une destination pour la sauvegarde de sécurité.** Avant toute modification, openZEV y
   sauvegarde la communauté *dans son état actuel*. Si cette sauvegarde échoue, la restauration n’a pas lieu.
   Si les paramètres de chiffrement bloquent la création de sauvegardes, le bouton de restauration reste
   désactivé jusqu’à ce que la configuration du serveur soit corrigée. L’aperçu et la recréation d’une
   communauté supprimée ne nécessitent aucune sauvegarde de sécurité. Celle-ci permet de récupérer les données
   de la communauté, mais les modifications de sécurité des comptes décrites ci-dessous persistent.
4. **Saisissez le nom de la communauté** et cliquez sur **Restaurer maintenant**. La restauration est appliquée
   en une seule opération. En cas d’échec, la communauté reste inchangée.

### Traitement des comptes

openZEV recherche un compte existant pour chaque personne d’après l’adresse e-mail, puis d’après le nom
d’utilisateur si aucune adresse ne correspond. Vérifiez les correspondances manquantes ou ambiguës dans
l’aperçu. Les liens facultatifs restent vides. Si un compte requis manque, par exemple le compte de la
personne qui a créé un jeton d’analyse, la restauration peut échouer même après un aperçu réussi.
La restauration d’une communauté ne crée ni ne supprime de comptes.

Les autorisations d’accès existantes et les offres d’accès des équipes encore en attente sont conservées. Si
l’aperçu indique qu’une organisation est liée à une équipe, dissociez-la sous **Configuration → Paramètres →
Personnes et accès** avant la restauration. Si nécessaire, désignez d’abord un autre gestionnaire. Après
la restauration, vérifiez les rôles et rétablissez les liens avec les organisations. La restauration complète
d’une instance rétablit les équipes, leurs membres, les offres et les liens avec les organisations.

Une communauté recréée n’a au départ aucune autorisation d’accès explicite. Un rôle d’**émetteur** ou de
**représentant** rétabli peut donner des droits de gestion au compte associé. Vérifiez les accès sous
**Configuration → Paramètres → Personnes et accès**.

Pour obtenir des droits de gestion, le compte doit disposer d’un moyen de connexion indépendant ou d’une
invitation en attente. Si l’aperçu signale qu’il manque un moyen de connexion, réglez le problème avant de poursuivre.
Lorsqu’openZEV protège un compte de gestion pour la première fois, il conserve les moyens de connexion
indépendants et supprime les identifiants configurés à l’aide des liens de participant, y compris les mots de
passe et les dispositifs d’authentification à deux facteurs. Il ferme les sessions et révoque les clés API, les
[jetons de flux de prix](23-price-feed.md) et les liens de connexion des participants dans toutes les
communautés du compte.

### Autres points à connaître

- **Vérifiez les liens et les jetons restaurés.** La sauvegarde contient l’état de révocation des jetons
  d’analyse, des liens d’invitation et des liens d’accès aux factures. Révoquez ceux qui ont été réactivés par
  la restauration.
- **Une communauté supprimée est recréée** avec toutes les données contenues dans la sauvegarde. Ses anciens
  événements d’audit restent inchangés dans le journal.
- **Les PDF des factures** retrouvent leur nom d’origine. Les fichiers des factures qui n’existent plus sont
  conservés.
- **Ne lancez pas la restauration pendant la génération groupée des factures** de cette communauté. openZEV ne
  détecte pas cette opération. Vérifiez vous-même qu’elle est terminée. En revanche, une exportation annuelle
  en cours est détectée et bloque la restauration.
- La restauration apparaît dans **Restaurations** sur cette même page et dans le journal d’audit
  (`restore.created`, `restore.started`, `zev.restored` ou `restore.failed`). Un aperçu est enregistré sous le
  nom `restore.previewed`.

### En ligne de commande

```bash
# Simuler la restauration (code de sortie non nul en cas de refus)
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --dry-run

# Restaurer et enregistrer la sauvegarde de sécurité dans le répertoire indiqué
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --path /var/backups/openzev/safety
```

L’option `--zev` accepte le nom ou l’identifiant de la communauté. Pour une communauté **supprimée**, utilisez
son identifiant. La commande `openzev_backup_verify` liste les identifiants présents dans la sauvegarde. Pour
une destination enregistrée, remplacez `--path` par `--destination NAME`. L’option `--force` permet de
poursuivre malgré les avertissements qui nécessitent votre confirmation. Comme pour la
[restauration d’une instance](#restaurer-une-instance), vous pouvez aussi indiquer une adresse `s3://` avec
`--from`.

### En cas de refus de la restauration

| Message | Signification | Marche à suivre |
|---|---|---|
| *does not contain that community* | La sauvegarde ne contient que d’autres communautés. | Choisissez une autre sauvegarde. |
| *would delete or roll back N issued record(s)* | Des factures envoyées ou payées, des contrats émis ou des documents remis seraient supprimés ou reviendraient à un état antérieur. | Examinez les documents signalés dans l’aperçu. Ne poursuivez que si vous acceptez ces pertes. |
| *cannot be overridden* | Voir l’étape 2 ci-dessus. | Résolvez le problème et relancez l’aperçu. |
| *safety backup failed* | Impossible d’enregistrer la sauvegarde de sécurité. | Vérifiez la destination avec **Tester** sous **Destinations**. Aucune donnée n’a été restaurée. |
| *Backups require encryption* / *BACKUP_ENCRYPTION_KEYS entry is shorter* | La configuration des clés ne permet pas de créer la sauvegarde de sécurité. | Définissez une valeur valide pour `BACKUP_ENCRYPTION_KEYS` et redémarrez le backend et les workers. Aucune donnée n’a été restaurée. |
| *newer version* / *migrations* | La sauvegarde provient d’une autre version. | Suivez les instructions pour la [restauration d’une instance](#en-cas-de-refus-de-la-commande). |

## Limites des sauvegardes

- **Pour tous les enregistrements remplacés, les modifications effectuées après la sauvegarde sont perdues.**
  Des sauvegardes plus fréquentes réduisent cet intervalle. Pour restaurer la base de données à un instant
  précis, prévoyez aussi l’archivage des journaux WAL, par exemple avec pgBackRest ou wal-g.
- **Assurez-vous que vous pouvez restaurer vos données.** Le résultat *Intacte* confirme l’intégrité de
  l’archive. Seul un [essai de restauration](#sexercer-à-restaurer-une-sauvegarde) permet de vérifier que vous
  pourrez récupérer vos données.
- **Rétablissez la planification des sauvegardes.** Après la restauration de toute l’instance, ajoutez les
  destinations et réactivez la planification et les règles de conservation.

## Tableau des paramètres

| Paramétrage | Objet |
|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Liste de clés séparées par des virgules, d’au moins 32 caractères chacune. La première sert au chiffrement. Toutes peuvent servir au déchiffrement. En production, openZEV refuse par défaut de créer une sauvegarde sans clé, sauf si vous avez explicitement désactivé cette exigence (voir plus haut). |
| `BACKUP_REQUIRE_ENCRYPTION` | Si ce paramètre est activé, openZEV refuse de créer une sauvegarde lorsqu’aucune clé utilisable n’est configurée. La valeur par défaut est `True` en production (`DEBUG=False`) et `False` en développement. Une valeur définie explicitement est prioritaire dans les deux cas. |
| `BACKUP_S3_ACCESS_KEY_ID`, `BACKUP_S3_SECRET_ACCESS_KEY` | Les identifiants S3 définis dans l’environnement ont priorité sur ceux enregistrés pour la destination. |
| `BACKUP_WORK_DIR` | Répertoire temporaire de préparation des archives. Prévoyez suffisamment d’espace pour une archive complète. |
| `BACKUP_RUNNER_TIMEOUT_S` | Durée prévue pour une sauvegarde, en secondes. La valeur par défaut est de 10 800 secondes (3 heures). Si une tâche reste à l’état `running` bien au-delà de ce délai, le contrôle périodique la signale comme ayant échoué. |
| `BACKUP_SAFETY_RETENTION_DAYS` | Durée de conservation d’une sauvegarde de sécurité (prise avant la restauration d’une communauté). La durée par défaut est de 30 jours. Avec la valeur `0`, les sauvegardes de sécurité sont conservées jusqu’à leur suppression. |
