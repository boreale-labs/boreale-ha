# Fonctionnalités en détail

Retour au [README](../../README.fr.md).

## ✨ Fonctionnalités

La console fonctionne avec Home Assistant **sans** cette intégration : elle
publie elle-même la découverte MQTT de Home Assistant. L'intégration ajoute :

- **Trouvée toute seule** : chaque console qui publie sur le broker est
  proposée à la configuration, sans identifiant à saisir.
- **Les mêmes entités** que l'appareil MQTT d'origine de la console (noms,
  unités, options), à sa place (pas de doublons ; réactivez-le dans les
  options), plus **En ligne**, **Agent actif**, **Vu pour la dernière fois**,
  **Temps de jeu sur 7 jours**, **Fin de partie prévue**, **Activité**,
  **Homebrews**, **Forwarders** et **Notifications des homebrews**, le
  calendrier **Parties**, l'**Icône de l'app
  en cours**, le lecteur multimédia **Console** et une entité de mise à jour **PlayGuard** (la version de la
  console face à la dernière release de PlayGuard).
- **Les noms des jeux** sur *Jeu en cours*, et le temps de chaque jeu
  aujourd'hui et sur 7 jours en attributs ; tous les jeux sur *Jeux
  installés* (`games`), avec leur temps de jeu : une entité pour les jeux,
  pas une par jeu.
- **Le temps de jeu de chaque compte** (de chaque enfant) : un capteur pour
  aujourd'hui et un pour les 7 derniers jours par compte, au nom du compte sur la
  console, et les deux en attributs du temps de jeu de la console.
- **Des statistiques à long terme** : le total de chaque journée terminée,
  celui de chaque jeu et celui de chaque compte, importés dans l'enregistreur
  (`playguard:<console id>_play_time`,
  `playguard:<console id>_game_<application id>`,
  `playguard:<console id>_account_<account id>`), pour des mois d'historique
  dans une carte *Graphique des statistiques*.
- **Des ordres pendant que la console est en veille** : ses entités gardent
  leurs dernières valeurs (*En ligne* dit qu'elle est partie), et un
  changement fait sur un contrôle ou par une action attend sur le broker et
  est exécuté quand la console sort de veille.
  Un ordre qui ajoute ou appuie (temps en plus, plus de jeu aujourd'hui,
  verrouiller, synchroniser, exporter un rapport) dit quand il a été envoyé :
  s'il a attendu plus longtemps que le délai de l'agent (30 minutes par
  défaut, `order_ttl_min` de son `sync.conf`), l'agent l'abandonne et
  l'intégration le dit (*l'ordre a attendu trop longtemps et a été
  abandonné* ; ou, quand l'horloge de la console n'est pas réglée ou retarde sur
  l'heure d'envoi, *la console ne connaît pas encore l'heure* ou *son horloge
  retarde* : vérifiez sa date et son heure). Les réglages (limites, coucher, interrupteurs, profil) et le
  déverrouillage restent retenus tant qu'ils valent.
- **Des actions** : `set_limits`, `update_daily_restrictions`, `add_bonus_time`, `apply_profile`,
  `stop_today`, `lock_now`, `sync_now`, `request_report`, `get_play_time`.
- Une **entité d'événement** pour chaque ordre traité (exécuté, refusé avec la
  raison, en attente de la confirmation de PlayGuard), pour les automatisations.
- Des **déclencheurs et conditions** propres dans l'éditeur d'automatisations :
  jeu lancé ou arrêté, temps bientôt écoulé, jeux bloqués, ordre refusé ; jeu
  en cours, limite atteinte, contrôle parental activé. Avec Pulka : un
  téléchargement terminé ou échoué, la file vidée.
- **Assist et assistants IA** : le temps de jeu du jour, du temps en plus,
  plus de jeu aujourd'hui, à la voix ou par écrit ; `get_play_time` renvoie le
  temps de jeu du jour ou de la semaine à un script.
- Un ordre que la console refuserait (mode lecture seule, ordres refusés,
  écriture du minuteur non autorisée) est refusé ici, avec la raison.
- **La réponse de la console** : un ordre que la console refuse fait échouer
  son action, avec la raison de la console. Une notification et une réparation
  suivent un ordre dès son envoi : en attente, appliqué, refusé ou expiré
  ([détails](actions-and-events.md#ce-que-devient-un-ordre)).
- **En 14 langues** : français, anglais, allemand, espagnol (Espagne et
  Amérique latine), italien, japonais, coréen, néerlandais, portugais (Portugal
  et Brésil), russe, chinois (simplifié et traditionnel), avec les libellés de
  la console.
- Des **réparations** quand vous devez agir (un réglage de la console qui
  refuse les ordres compris ; chacune renvoie à son [explication](https://ha.boreale.dev/fr/repairs/), dans la langue de Home Assistant ; elles appartiennent à l'entrée de leur console : un rechargement ne les fait pas disparaître puis revenir, une réparation ignorée le reste jusqu'à ce que le problème soit réglé, et elles sont masquées quand l'entrée est désactivée et supprimées avec elle), des **diagnostics** avec le dernier état de la
  console et son dernier rapport de diagnostic, l'état de Pulka quand il est annoncé, sans les noms (sur l'entrée et
  sur l'appareil), et les événements de la console et de Pulka dans le **journal**.
- Des **[alertes](#les-alertes-sur-votre-téléphone)** sur le téléphone des parents
  quand le temps de jeu se termine, avec un bouton pour donner du temps en plus.
- Des **blueprints**, des automatisations toutes prêtes : temps écoulé ou
  bientôt écoulé avec du temps en plus depuis la notification, du temps en plus
  quand une entrée s'active, un rappel du coucher, une partie encore en cours
  après le coucher, un résumé du soir et un de la semaine.

## Les alertes sur votre téléphone

*À partir de la version 0.11.* Choisissez les téléphones en ajoutant la console, ou plus
tard dans *Paramètres › Appareils et services › Boréale › ⚙ (Configurer) › Alertes sur
votre téléphone* : aucune automatisation à écrire, et les messages sont dans la langue de
Home Assistant. Les téléphones ont besoin de l'application Home Assistant, avec ses
notifications autorisées.

- **Temps bientôt écoulé** : 10 minutes (ou ce que vous réglez) avant la limite du jour ou
  le coucher, le premier des deux, avec le jeu et l'heure de fin.
- **Temps écoulé** : la limite du jour bloque le jeu en cours.
- **Coucher** : il bloque le jeu en cours, ou un jeu tourne encore deux minutes après (quand
  la console avertit seulement, ou que son minuteur est désactivé).
- **Une console liée est hors de portée** : une console liée à celle-ci dans PlayGuard est
  sortie du réseau ou en veille, son tampon hors ligne est donc mis de côté et le compte du
  foyer peut être faux jusqu'à son retour (voir [Temps commun](entities.md)). Elle a sa propre
  notification, une par console perdue, qui disparaît au retour de la console. Proposée avec
  les autres alertes ; une entrée dont les alertes ont été choisies avant ne l'a pas tant que
  vous ne la cochez pas.

Quand c'est la limite du jour qui arrête le jeu, la notification a un **bouton pour donner
du temps en plus** (+15 min, ou ce que vous réglez). Le téléphone demande d'abord à être
déverrouillé, et la réponse prend la place de la notification : la nouvelle heure de fin, ou
la raison du refus de la console. Le bouton n'est pas là quand la console n'accepte pas de
temps en plus depuis Home Assistant (*Les ordres peuvent changer le temps de jeu* est désactivé,
par exemple) ; l'écran des alertes le dit. Il donne du temps une seule fois, et pendant une
heure.

Chaque console a une seule notification sur un téléphone : une nouvelle remplace la
précédente, et elle disparaît quand elle n'est plus vraie (du temps donné depuis la console,
le matin venu). Rien n'est envoyé quand personne ne joue. La toucher ouvre le tableau de
bord Boréale, si vous en avez un.

## Un enfant demande plus de temps

*À partir de la version 0.11, avec un PlayGuard qui a les demandes de temps (pas encore publié).*

**D'abord, sur la console :** un parent active *Demandes de temps* dans PlayGuard, derrière
le code PIN. C'est éteint par défaut, et rien ne fonctionne sans cela. Le temps en plus
demande aussi *Les ordres peuvent changer le temps de jeu*.

L'enfant demande ensuite depuis la vue enfant de PlayGuard. Home Assistant reçoit
l'événement et le déclencheur `time_requested`, et un capteur *Demande de temps* (en attente,
accordée, refusée, expirée). Répondez avec l'action `boreale.answer_time_request`, ou importez
le [blueprint](examples.md#-blueprints) qui envoie une notification avec un bouton pour
accorder le temps et un pour refuser. Une seule demande attend à la fois, pendant 30 minutes.

La réponse s'applique sans confirmation sur la console, même avec *Demander sur la console*.
Une exception : avec un broker public sans TLS, la console demande quand même. Avec *Désactivé*,
tout ordre est refusé.

## Le tableau de bord Boréale

*À partir de la version 0.11.* *Paramètres › Tableaux de bord › Ajouter un tableau de bord ›
Boréale* : rien à installer, rien à écrire. Il montre chaque console ajoutée, et les
suivantes d'elles-mêmes.

- **Aujourd'hui**, pour une console avec PlayGuard : le temps qui reste, le jeu en cours, les
  jeux de la journée à leur heure, la fin du jeu et le coucher. La lumière est aussi haute que
  le temps qui reste, et se couche quand le jeu s'arrête.
- **Du temps en plus** (+15 min, +30 min, +1 h) et **Fini pour aujourd'hui** : un premier appui
  montre ce que cela change, un second l'envoie. Une console endormie le reçoit à son réveil :
  le temps en plus attend aussi longtemps que [l'agent le garde](#-fonctionnalités).
- **Semaine**, pour une console avec PlayGuard : les sept derniers jours, la limite de chacun en
  pointillés et ce qui l'a dépassée en ambre. Un appui sur un jour montre ses jeux ; sur un nom,
  le temps de jeu de ce compte. PlayGuard ne garde pas les anciennes limites : les jours passés
  sont dessinés avec les réglages d'aujourd'hui.
- **Règles** : la limite de chaque jour de la semaine. Appuyez sur un jour, choisissez une limite
  par pas de 15 minutes ou *Sans limite*, vérifiez ce qui change, puis envoyez. Tant que la console
  ne l'a pas reçue, le jour reste en pointillés avec la valeur à venir, y compris après un
  redémarrage de Home Assistant et pour un ordre envoyé d'ailleurs ; une valeur qui arrêterait le
  jeu aujourd'hui le dit avant. Le coucher et le profil ouvrent l'entité qui les règle.
- **Pulka** : les téléchargements qui arrivent, le jeu en cours, l'espace libre, *Mettre en pause* et
  *Reprendre*, puis les quatre derniers jeux arrivés en sept jours (ceux du jour attendent en paquets
  devant la porte). Un jeu qui n'a pas pu être téléchargé est nommé, avec la raison. Un Pulka plus ancien
  ne donne ni le jeu en cours ni la raison, et ses téléchargements en pause se reprennent sur la
  console. À côté de la journée de PlayGuard, sa carte s'affiche quand Pulka est ouvert. Les jeux
  d'avant un redémarrage de Home Assistant viennent de son historique des *Événements Pulka*.
- **La vue Pulka**, quand une console a Pulka : une carte par console, affichée aussi quand Pulka est fermé, avec
  jusqu'à douze jeux des sept derniers jours et leur nombre total. Dans un tableau de bord à vous, `full: true` sur
  `custom:boreale-pulka` donne la même carte.

- **Foyer**, quand des consoles sont liées dans PlayGuard et partagent leurs réglages et la limite de
  chaque jour ([Temps commun](entities.md)) : une carte par groupe de consoles liées. Le temps commun
  qui reste, ce que le foyer a joué de la limite, et la part de chaque console : sa maison
  sur la rive, éclairée tant que la console est là, ses minutes du jour et le jeu en cours, et, sous **Qui
  a joué**, le temps de chaque personne sur toutes les consoles, aujourd'hui ou sur sept jours, aux
  couleurs des consoles, d'après les comptes appariés dans PlayGuard ([Le temps de chaque
  personne](entities.md)). Les comptes pas encore appariés sont montrés à part, chacun sur sa console. Une console hors de portée
  est nommée, avec les minutes que les autres lui gardent ; des réglages en conflit et une limite
  qu'une console n'a pas encore écrite sont dits aussi. **Du temps en plus pour tous** (+15, +30 ou
  +1 h : un premier appui le montre, le second le donne) et le **tampon hors ligne** se règlent depuis
  la carte, pour tout le groupe : l'ordre va à une console et les autres suivent. Quand cette console
  demande avant d'exécuter les ordres, la carte dit sur quelle console confirmer chaque changement, puis
  s'il a été accepté, refusé ou s'il a expiré. La limite du jour
  est celle des règles de chaque console : changez-la dans la vue *Règles* de l'une d'elles, elle vaut
  pour toutes. Home Assistant ne calcule rien : la carte dit ce qu'annonce la console de la carte, ou
  une autre de son groupe pendant qu'elle dort. La journée d'une console liée dit aussi ce que le
  foyer a joué.

![La carte Foyer : 45 minutes de temps commun restant, deux maisons sur la rive, qui a joué (le temps de Léa sur les deux consoles, les deux comptes de Tom pas encore appariés), la part de chaque console dans la journée, la limite commune et le tampon hors ligne](../../.github/readme/dashboard-household-fr-dark.webp)

Il est dessiné comme un paysage, clair ou sombre comme votre thème. *Modifier le tableau de
bord* propose à la place les **couleurs du thème**, pour un thème à vous.

**Les fêtes** décorent le paysage à leurs dates, celles de votre langue, comme sur
[boreale.dev](https://boreale.dev) : la neige et un sapin illuminé en décembre, la galette des rois à
l'Épiphanie, les œufs et les arbres en fleurs à Pâques. Rien n'est chargé de l'extérieur, et le temps
et les jeux restent à leur place. Pour garder le même paysage toute l'année, choisissez-le dans
*Modifier le tableau de bord*. `?day=2027-10-31` à la fin de l'adresse du tableau de bord le montre
comme ce jour-là.

Qui peut appuyer : toute personne dont le compte Home Assistant peut commander les entités de
la console. Un enfant qui a un compte peut donc se donner du temps : réservez le tableau de
bord aux administrateurs (*Administrateur uniquement*, dans ses réglages), ou donnez à ce compte
des droits en lecture seule, et les boutons disparaissent. [Les actions](actions-and-events.md#-actions)
refusent aussi ce compte.

![Les cartes Semaine et Règles : sept jours de jeu avec les limites et deux jeux, et la limite de chaque jour de la semaine](../../.github/readme/dashboard-views-fr-dark.webp)

Les cartes vont aussi dans un tableau de bord à vous. `device_id` est celui de la console (sans
lui, la première), `look: theme` et `feasts: false` (sans les fêtes) sont facultatifs :

```yaml
type: custom:boreale-today      # ou custom:boreale-week, custom:boreale-rules, custom:boreale-pulka, custom:boreale-household
device_id: 0123456789abcdef0123456789abcdef
```

Le sélecteur de cartes les propose avec un aperçu. Une section entière, avec les cartes qui vont à
la console, se place dans une vue de type *Sections* :

```yaml
strategy:
  type: custom:boreale-console
  device_id: 0123456789abcdef0123456789abcdef
```

Elles lisent les documents de la console, pas ses entités : renommer ou désactiver une entité ne
les change pas. Les exceptions : les boutons du coucher et du profil de *Règles*, qui ouvrent leurs
entités, et ceux de Pulka : *Mettre en pause* appuie sur son bouton, et la
carte à côté de la journée de PlayGuard suit la progression des téléchargements. Vos tableaux de
bord et vos automatisations restent comme ils sont.
