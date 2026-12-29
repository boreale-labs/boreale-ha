# Prise en main

Retour au [README](../../README.fr.md).

## 🎮 Appareils pris en charge

- Les consoles **Nintendo Switch** (le modèle d'origine, le modèle OLED, la
  Lite) sous Atmosphère, avec un PlayGuard qui a *Console › Accès à
  distance*. Ce que PlayGuard lui-même prend en charge est sur sa page
  [compatibilité](https://github.com/boreale-labs/PlayGuard/blob/main/docs/fr/compatibility.md) :
  testé sur les firmwares 22.0.0 à 23.0.1 (Atmosphère 1.11.x à 1.12.1) ; sur un firmware
  plus récent, il s'ouvre en lecture seule, et chaque ordre est refusé jusqu'à
  ce qu'une version de PlayGuard le prenne en charge ; avant le firmware 21.0.0,
  il n'a pas de minuteur (limites, heure du coucher, temps en plus, verrou de
  console).
- La **sysMMC et l'emuMMC** d'une console sont deux appareils : chacune a son
  propre contrôle parental et son propre identifiant de console.
- Un **pont Lantern** ([lantern-bridge](https://github.com/boreale-labs/lantern-bridge), 0.1 ou plus récent) : son état, sa version et ses compteurs, poussés par MQTT. Voir *Configuration › Un pont Lantern*.
- **Nintendo Switch 2 : expérimental.** Aucune version publiée de PlayGuard n'y
  tourne encore. Une [version expérimentale](https://github.com/boreale-labs/PlayGuard/blob/main/docs/compatibility.md)
  pour kaiHEN, à compiler depuis les sources, est reconnue ici (*Nintendo
  Switch 2*, sa version de kaiHEN et son fork) ; sa liaison avec Home Assistant
  n'est pas prouvée sur console.
- **Non pris en charge** : une console sans PlayGuard. Pour l'application et le compte
  Contrôle parental de Nintendo, voyez plutôt l'intégration *Nintendo Switch
  Parental Controls* de Home Assistant.
- **Home Assistant 2026.11 ou plus récent**, et un broker MQTT en version 5.0
  ou 3.1.1 : l'application Mosquitto, ou EMQX, HiveMQ, NanoMQ,
  VerneMQ et d'autres. La console parle 5.0 et se replie sur 3.1.1.
  L'intégration MQTT de Home Assistant passe d'elle-même à 5.0 quand le broker
  l'accepte, sinon elle signale une réparation, *Échec de la migration du
  protocole MQTT* (Home Assistant abandonne 3.1.1 avec la 2027.1).

## ✅ Prérequis

1. Un broker MQTT, et l'intégration **MQTT** de Home Assistant configurée
   dessus (*Paramètres › Appareils et services › Ajouter une intégration ›
   MQTT* ; avec l'application Mosquitto, elle est proposée d'elle-même).
2. Un utilisateur du broker pour la console (avec l'application Mosquitto, tout
   utilisateur de Home Assistant peut se connecter : créez-en un nommé `playguard`).
3. Sur la console, le lien de PlayGuard configuré sur ce broker : *Console ›
   Accès à distance › MQTT / Home Assistant* (adresse du broker, port, nom
   d'utilisateur et mot de passe, nom dans Home Assistant), puis *Lien à
   distance* activé. Son *État* affiche *En ligne*. Le
   [guide Home Assistant](https://github.com/boreale-labs/PlayGuard/blob/main/docs/home-assistant.fr.md)
   de PlayGuard donne les détails, et l'agent facultatif qui garde le lien quand
   PlayGuard est fermé.
4. Pour changer les limites, l'heure du coucher ou le temps en plus depuis Home
   Assistant : *Les ordres peuvent changer le temps de jeu* activé, dans le même
   écran. *Ordres reçus* dit si la console demande avant d'exécuter un ordre
   (par défaut), l'exécute aussitôt, ou le refuse.

## 📦 Installation

Depuis la [Marketplace](https://www.home-assistant.io/integrations/marketplace/)
de Home Assistant (*Paramètres › Marketplace*, Home Assistant 2026.11 et
suivants) :

1. *Paramètres › Marketplace › Ajouter depuis un lien* : saisissez
   `https://github.com/boreale-labs/boreale-ha`, type *Intégration* ; ou le
   premier bouton en haut de cette page (My Home Assistant ouvre le dépôt dans
   votre Marketplace, et propose de l'ajouter). Ajouter un dépôt depuis un
   lien demande de connecter un compte GitHub, une fois. Dans PlayGuard,
   *Accès à distance › Home Assistant › Installer l'intégration Home
   Assistant* affiche les deux mêmes boutons en QR codes, pour un téléphone.
2. Ouvrez **Boréale**, puis *Installer* : la Marketplace
   installe le `boreale.zip` de la dernière version (*⋮ › Installer une autre
   version* pour une autre), puis ouvre aussitôt la
   [configuration](#-configuration), sans redémarrage.

Une nouvelle version apparaît dans *Paramètres › Mises à jour*, à côté de
celles de Home Assistant, avec ses notes : la Marketplace interroge un dépôt
ajouté depuis un lien toutes les 48 heures, par le compte GitHub connecté.
*Installez-la*, puis redémarrez Home Assistant (une réparation le propose).

**Pré-versions** : ce que contient la prochaine version à ce stade, publié en
`X.Y.Z-dev.N` à chaque changement (le journal des modifications de la version
à venir dans ses notes). Pour les recevoir, activez l'interrupteur
*Pré-version* de l'appareil du dépôt Boréale dans
*Paramètres › Appareils et services › Marketplace* (désactivé par défaut :
activez-le d'abord sur la page de l'appareil) ; la mise à jour propose alors
aussi les pré-versions, et la version une fois publiée. Désactivez-le pour
rester sur les versions : la prochaine remplace la pré-version.

À la main : téléchargez `boreale.zip` depuis la
[dernière version](https://github.com/boreale-labs/boreale-ha/releases/latest),
extrayez-le dans un dossier `custom_components/boreale` de votre
configuration, et redémarrez Home Assistant. Le zip de chaque version porte une
attestation de provenance de build : `gh attestation verify boreale.zip -R boreale-labs/boreale-ha`
vérifie qu'il a été construit par la CI de ce dépôt (`SHA256SUMS.txt`, à côté,
donne sa somme de contrôle).

**Depuis l'intégration PlayGuard.** Cette intégration s'appelait *PlayGuard*
(domaine `playguard`) avant de devenir celle de Boréale (domaine `boreale`).
Une fois à jour, chaque console configurée avec elle est reprise au
démarrage suivant de Home Assistant, dès que l'état de la console est lu :
son appareil, ses entités avec leurs identifiants, noms, pièces et
historique, et ses statistiques passent de l'une à l'autre, sans rien
demander. Une réparation dit ensuite ce qui vous reste à faire :

- les actions, déclencheurs et conditions sont désormais `boreale.…`
  (`boreale.add_bonus_time`, `boreale.game_started`, `boreale.is_playing`) :
  remplacez les `playguard.…` dans vos automatisations et scripts, les
  anciens noms ne répondent plus ;
- les blueprints sont dans `blueprints/automation/boreale/` : importez-les
  de nouveau ;
- l'ancienne intégration, si elle est encore là, se désinstalle dans la
  Marketplace (ou supprimez `custom_components/playguard`), puis redémarrez
  Home Assistant.

## 🔌 Configuration

**Trouvée sur le broker.** Chaque console qui publie (PlayGuard ouvert, ou son
agent actif) apparaît dans *Paramètres › Appareils et services › Découvertes* :

1. *Ajoutez* la console, à son nom. Rien à saisir.
2. Choisissez sa pièce (celle qui porte le nom de la console est déjà
   choisie). Laissez vide pour la choisir plus tard, sur la page de l'appareil.
3. Choisissez les téléphones à prévenir quand le temps de jeu se termine
   ([alertes](features.md#les-alertes-sur-votre-téléphone)). N'en choisissez
   aucun pour passer cette étape ; elle n'apparaît pas tant qu'aucun téléphone
   n'utilise l'application Home Assistant.
4. Le dernier écran propose le
   [tableau de bord Boréale](features.md#le-tableau-de-bord-boréale), si vous
   n'en avez pas.

La pièce, les alertes et les propositions du dernier écran arrivent avec la
version 0.11.

**À la main** (une console absente des *Découvertes*, ou un préfixe autre que
`playguard`) :

1. *Paramètres › Appareils et services › Ajouter une intégration › Boréale ›
   Une Nintendo Switch*.
2. L'intégration écoute le broker quelques secondes, et liste les consoles
   dont l'état y est et qui ne sont pas encore ajoutées, par leur nom (avec
   l'identifiant quand deux portent le même ; sous un préfixe d'un ou deux
   niveaux). Choisissez-en une, puis sa pièce.
3. Aucune trouvée : elle dit quoi vérifier sur la console, avec l'adresse du
   broker à y saisir, et cherche de nouveau à votre demande. Quand MQTT n'est
   pas configuré ou ne répond pas, elle le dit, avec un lien pour y aller.
4. *Saisir l'identifiant de la console*, ou *Une autre console, par son
   identifiant* dans la liste : remplissez les champs ci-dessous, puis
   *Valider*. L'intégration attend jusqu'à 10 secondes l'état de la console
   sur le broker ; s'il n'y a rien, elle le dit et garde votre saisie, à
   corriger.

| Champ | Quoi mettre |
|---|---|
| **Identifiant de la console** | Les 8 caractères de la console (0 à 9, a à f), dans PlayGuard › *Console › Accès à distance › Identifiant de la console*. |
| **Avancé › Préfixe des topics** | `playguard`, sauf si `topic_prefix` dans le `sync.conf` de la console dit autre chose. |

Chaque console est une entrée et un appareil ; la même console ne peut pas être
ajoutée deux fois.

**Un pont Lantern.** Donnez un broker MQTT au pont (ses *Réglages › Broker
MQTT*, le même que celui de Home Assistant). Il publie alors sous
`lantern-bridge/<son identifiant>` et apparaît dans *Paramètres › Appareils et
services › Découvertes* comme une console : confirmez-le. À la main :
*Ajouter une intégration › Boréale › Un pont Lantern*, et
le préfixe de topic (`lantern-bridge` sauf réglage contraire) ; le premier pont
du broker pas encore configuré est ajouté. C'est une entrée et un appareil,
reconnu par l'identifiant du pont : si son préfixe change, il suit par la
découverte, ou *Reconfigurer* le donne.

| Entité | Ce que c'est |
|---|---|
| **État** | `ok`, `warn` ou `fail`, la santé du pont (sources joignables, scans récents, disque, index). |
| **Titres**, **Fichiers à hacher**, **Transferts**, **Erreurs**, **Sources hors service** | La bibliothèque et le trafic, poussés avec l'état (toutes les 30 secondes). |
| **Problèmes** | Le nombre de contrôles du pont qui ne sont pas bons (le pont les compte). |
| **Sources dégradées** | Combien de sources répondent, mais lentement ou mal (une lecture de plus de 15 secondes ou un échec ; trois échecs de suite la font passer à *hors service*). Attributs : l'état de chaque source (`ok`, `degraded`, `down`) et la durée de sa dernière lecture, en secondes. |
| **Dernière sauvegarde**, **Problème de sauvegarde** | Diagnostics, seulement avec la sauvegarde planifiée du pont : quand la plus récente archive a été écrite (*inconnu* tant qu'aucune n'existe), et `on` quand le contrôle « sauvegarde » du pont n'est pas bon (dernier essai échoué, aucune encore, ou la dernière est en retard). |
| **Problème d'index** | Diagnostic : `on` quand le contrôle « index » du pont n'est pas bon (fichier d'index abîmé, ou mis de côté et reconstruit par le pont). |
| **Journal** (événement) | Un événement par ligne du journal du pont, au moment où elle s'écrit (`started`, `scan`, `source_down`, `source_up`, `source_degraded`, `source_recovered`, `update`, `settings`, `paired`, `pairing_refused`, `revoked`, `restored`, `backup_done`, `backup_failed`, `index_rebuilt`, `index_corrupt`, `maintenance_planned`, `maintenance_changed`, `maintenance_started`, `maintenance_ended`, `maintenance_cancelled`), avec `subject` et `detail`. Rien n'est conservé : une automatisation réagit quand ça arrive. |
| **Messages** (événement) | `received` quand quelqu'un écrit à qui tient le pont (`account`, `device`), `sent` quand un administrateur répond à un compte (`account`) ou écrit à tous (`everyone`). Voir *Messages* plus bas. |
| **Maintenance** | Seulement avec l'adresse du pont, voir *Maintenance* plus bas : *Aucune*, *Prévue* ou *En maintenance*. Attributs : `start`, `end`, `latest_end` (la fin au plus tard, automatique ou non), `automatic_end`, et `downloads`, combien sont encore en cours. |
| **Consoles en attente** | Seulement avec l'adresse du pont : combien de consoles attendent leur tour dans la file d'attente du pont (0 tant qu'il y a de la place pour tout le monde). Attributs : `open` (une console qui arrive attendrait), `downloading` (celles qui ont leur tour) et `wait` (environ combien de secondes attendrait une nouvelle, quand le pont peut le dire). Il compte des consoles et n'en nomme aucune. |
| **Version**, **Joignable** | Diagnostic : la version du pont, et s'il est sur le broker (son dernier testament). |
| **Rescanner** (bouton) | Ordonne au pont de relire toutes ses sources maintenant. |
| **Pont Lantern** (mise à jour) | La version du pont, et `on` quand la vérification du pont lui-même (quotidienne, dernière release GitHub ; elle se désactive dans le pont) en a trouvé une plus récente, avec la page de la release (*inconnu* tant qu'aucune vérification n'a eu lieu). Rien n'est installé depuis Home Assistant. |

Les entités de sauvegarde et d'index restent indisponibles avec un pont qui ne les publie pas encore (version plus ancienne, ou sauvegarde planifiée coupée).

Tout est indisponible tant que le pont est hors du broker, sauf *Joignable*, qui
le dit.

**Messages.** Un message est privé, son texte n'arrive donc jamais dans Home
Assistant : le pont ne le publie pas, et il se lit dans la page *Messages* du
pont. L'événement dit quel compte a écrit et depuis quel appareil (le nom que
son propriétaire lui a donné), ou à quel compte on a répondu ; le nom d'un
administrateur n'y est pas. Ces noms restent hors de l'historique de Home
Assistant : seul le dernier événement les garde. Qui peut lire les topics du
pont sur le broker les voit aussi, voir
[Sécurité du broker](../broker-security.md) (en anglais).

Le pont annonce une seule fois plusieurs messages de suite, puis se tait dix
minutes ou jusqu'à une réponse : ne comptez pas les messages avec cet événement.
Il reste *inconnu* jusqu'au premier, et pour de bon avec un pont qui n'a pas
encore les messages ou dont les messages sont coupés ; les autres entités n'en
dépendent pas. [Une automatisation et un blueprint](examples.md) s'en servent.

**Maintenance** *(à partir de la version 0.11, facultatif)*. Mettez le pont en
maintenance depuis Home Assistant avant de toucher à ses disques : les consoles
sont prévenues, gardent leur bibliothèque, mettent leurs téléchargements en
attente et repartent seules ensuite. Cela passe par l'API du pont, coupée tant
que vous ne l'activez pas :

1. Dans le pont, *Réglages › API* : activez-la, puis *Créer un jeton*,
   *Personnalisé*, avec **Voir l'état du pont** et **Mettre le pont en
   maintenance**.
2. Dans Home Assistant, *Paramètres › Appareils et services › Boréale › ⚙
   (Configurer)*, sur la ligne du pont : l'adresse de ses pages, et le jeton.

L'appareil du pont a alors les capteurs *Maintenance* et *Consoles en attente*, et
[deux actions](actions-and-events.md#-actions) commencent et terminent une
maintenance. Les deux capteurs sont lus chaque minute, et *Maintenance* tout de
suite quand le pont l'annonce sur le broker. Tant que la maintenance dure, aucune réparation ne
signale une source qui ne répond pas ni un pont qui a quitté le broker. Un jeton
expiré ou révoqué en fait demander un autre (*Se réauthentifier*). Videz
l'adresse pour revenir en arrière : les deux capteurs partent avec elle. Le jeton reste
dans Home Assistant et n'est jamais dans les diagnostics ; en `http://`, il
traverse votre réseau en clair, gardez donc cela à votre réseau domestique.

Quatre **réparations** (*Paramètres › Réparations*) disent ce qui demande un
coup d'œil, et disparaissent d'elles-mêmes une fois réglé : une source du pont
ne répond pas (une réparation par source ; *Corriger* demande au pont de relire
ses sources), son disque est presque plein (un avertissement, une erreur quand
l'index ne peut plus être écrit), le pont a quitté le broker depuis dix minutes
(un redémarrage n'en vaut pas une), et le pont parle un protocole plus récent
que celui que lit cette intégration.

## 🔧 Options et reconfiguration

*Paramètres › Appareils et services › Boréale › ⚙ (Configurer)*, sur la ligne de
la console, ouvre deux choix (une console avec Pulka seul n'a que les réglages).
Sur la ligne d'un pont Lantern, il demande l'adresse et le jeton de sa *Maintenance*.

***Alertes sur votre téléphone*** *(à partir de la version 0.11)*, ce qu'elles
disent est dans [Fonctionnalités](features.md#les-alertes-sur-votre-téléphone) :

| Option | Par défaut | Ce qu'elle fait |
|---|---|---|
| **Téléphones** | aucun | Les téléphones à prévenir, parmi ceux qui ont l'application Home Assistant et ses notifications autorisées. Chaque téléphone ajouté reçoit tout de suite une première notification. Aucun : pas d'alertes. |
| **Me prévenir** | les quatre | Quand le temps est bientôt écoulé, quand le temps est écoulé, quand un jeu est en cours à l'heure du coucher, quand une console liée est hors de portée. |
| **Combien de temps avant la fin** | 10 min | Pour « bientôt écoulé » : de 5 à 60 minutes avant la limite du jour ou le coucher, le premier des deux. |
| **Temps en plus** | 15 min | Ce que donne le bouton de la notification, de 5 à 180 minutes. |

***Réglages*** :

| Option | Par défaut | Ce qu'elle fait |
|---|---|---|
| **Remplacer l'appareil Home Assistant d'origine de la console** | activée | Désactive la découverte MQTT de la console, pour que ses entités n'apparaissent pas deux fois. Désactivée : la console publie de nouveau son propre appareil (à côté de celui-ci). L'entrée se recharge quand elle change. |
| **Garder les dernières valeurs pendant la veille** | activée | Tant que la console est hors ligne (en veille, éteinte, hors de portée), ses entités gardent ce qu'elle a dit en dernier, contrôles compris : un changement fait sur l'un d'eux attend sur le broker et est exécuté quand la console sort de veille. Désactivée : toutes les entités sauf *En ligne* sont alors indisponibles. |
| **Notifier un ordre refusé plus tard** | activée | Un ordre dont la réponse arrive après la fin de son action (envoyé pendant la veille de la console, ou en attente de la confirmation de PlayGuard) et que la console refuse crée une notification, avec la raison ; le prochain ordre appliqué la retire. Un refus qui arrive pendant que l'action attend encore fait échouer l'action, quelle que soit cette option. |

*⋮ › Reconfigurer* change le **Préfixe des topics**, quand `topic_prefix` dans
le `sync.conf` de la console change. Comme pour l'ajout d'une console à la main,
la console doit répondre sous le nouveau préfixe ; l'entrée se recharge alors.

Une console revenue au préfixe `playguard` est de nouveau trouvée par la
découverte, et son entrée la suit (et se recharge) dès que la console publie un
état plus récent que le dernier lu par l'entrée ; un état resté sur le broker
sous l'ancien préfixe ne la fait pas revenir en arrière.

**L'arbre de topics de Boréale.** À partir de la release de PlayGuard qui y
passe, la console publie sous `boreale/<id>/` (sa disponibilité,
`capabilities`, le système, les icônes) et `boreale/<id>/playguard/` (le
reste), et efface ses anciens topics. Une entrée sur l'ancien arbre écoute
les deux et suit la console à son premier message sur le nouveau : rien à
faire, les entités, leur historique et les statistiques restent. Un préfixe
choisi reste le même ; seul l'arbre en dessous change.
