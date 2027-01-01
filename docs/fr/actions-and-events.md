# Actions, événements et automatisations

Retour au [README](../../README.fr.md).

## ⚡ Actions

Chaque action prend une **cible** : des consoles (appareils), leurs entités, ou
une zone, un étage ou une étiquette qui en contient (`device_id`, `entity_id`,
`area_id`, `floor_id`, `label_id`). Elle atteint toutes les consoles désignées,
donc « 15 minutes pour toutes les consoles » tient en un appel ; une cible qui
n'en désigne aucune est refusée. Une console qui refuse n'empêche pas d'atteindre
les autres, et `apply_profile` vérifie le profil sur toutes avant d'en changer
une. Chaque action envoie un
ordre retenu : quand la console est en veille, il attend sur le broker et est
exécuté quand elle sort de veille ; un ordre ponctuel (temps en plus, appui, verrouillage)
est effacé par le broker au bout d'un jour si aucune console ne l'a pris. Un ordre que la console refuserait est refusé
aussitôt, avec la raison (mode lecture seule, ordres refusés, écriture du
minuteur désactivée, profil inconnu, appareil qui n'est pas une console
PlayGuard chargée). Un compte qui ne peut pas commander les entités de la console
(droits en lecture seule) est refusé aussi ; une automatisation qui part d'elle-même
n'est pas concernée.

Une automatisation qui boucle ne peut pas inonder le broker ni la console : la
même valeur renvoyée dans la seconde est ignorée (sauf le temps bonus, qui
s'additionne), et un réglage reçoit au plus 5 ordres en 10 secondes, les
suivants échouant avec « Ce réglage vient de changer : attendez une seconde… »
(et un avertissement dans le journal).

Tant que la console est en ligne, l'action (et un changement fait sur une
entité) attend sa réponse jusqu'à 10 secondes. Refusé, elle échoue avec la
raison de la console (*Salon a refusé cet ordre : l'alarme du coucher est
désactivée.*), affichée sous le contrôle, et une automatisation voit l'erreur.
Exécuté, en attente de la confirmation de PlayGuard, ou sans réponse à temps :
elle se termine.

### Ce que devient un ordre

* **Une notification** par console suit ses ordres dès leur envoi : en attente
  de la console, à accepter sur la console, appliqué, refusé (avec la raison) ou
  expiré. Elle disparaît cinq minutes après l'application d'un ordre, une heure
  après un refus ou une expiration (option *Notifier le sort de chaque ordre*,
  activée par défaut).
* **Une réparation** reste dans *Paramètres › Réparations* tant qu'un ordre est
  sans réponse depuis 15 secondes, et dit pourquoi : console absente, PlayGuard
  qui demande sur la console, ou aucune réponse. Elle disparaît seule.
* **Le tableau de bord** dit sous la carte du jour ce qui est envoyé et pas
  encore pris.
* **Expiration** : le temps en plus, *Fin du jeu pour aujourd'hui* et
  *Verrouiller maintenant* sont refusés par une console qui les reçoit plus de
  30 minutes après (son délai par défaut, plus 5 minutes d'écart entre les
  horloges). Home Assistant ne connaît pas le délai réglé sur la console. Les
  réglages n'expirent pas.
* **Appuyer deux fois** : console absente, le broker garde un ordre par
  commande, le renvoyer ne l'additionne donc pas. Console présente, le même
  temps en plus renvoyé dans la minute, avant toute réponse, est refusé : *Déjà
  envoyé*.

| Action | Champs | Ce qu'elle fait |
|---|---|---|
| `boreale.set_limits` | `minutes` (0 à 1440 ; 1440 = pas de limite), `day` (`all`, par défaut, `today`, ou `sun` … `sat`), ou `week` (sept limites, dimanche d'abord, à la place de `minutes` et `day`) | Règle la limite d'un jour, de tous les jours, d'aujourd'hui seulement, ou de toute la semaine. |
| `boreale.update_daily_restrictions` | `day_of_week` (`monday` … `sunday`), `max_play_time` (0 à 1440 ; 1440 = pas de limite), `bedtime_start` et `bedtime_end` (les deux, ou aucun) | Les champs de l'action `nintendo_parental_controls.update_daily_restrictions` de Home Assistant : une automatisation écrite pour l'une tourne sur l'autre en changeant l'appareil. Différences : un champ omis reste inchangé (l'action native le désactive), et le coucher est celui de la console, le même chaque jour. |
| `boreale.add_bonus_time` | `minutes` (5 à 180, 30 par défaut) | Des minutes en plus aujourd'hui ; la limite habituelle revient demain. |
| `boreale.add_group_bonus_time` | `minutes` (5 à 180, 30 par défaut) | Des minutes en plus aujourd'hui pour toutes les [consoles liées](entities.md), comptées une fois. Un ordre par groupe. |
| `boreale.set_group_offline_buffer` | `minutes` (0 à 1440, 15 par défaut) | Ce qu'une console liée qui a perdu les autres peut encore jouer. Un ordre par groupe. |
| `boreale.answer_time_request` | `minutes` (0 refuse, 5 à 180 accorde ce temps en plus), `request_id` (facultatif : la demande en attente par défaut) | Répond à la [demande de temps](features.md#un-enfant-demande-plus-de-temps) d'un enfant. |
| `boreale.apply_profile` | `profile` (son nom dans PlayGuard) | Applique les limites d'un profil enregistré. |
| `boreale.stop_today` | | 0 minute aujourd'hui ; la limite habituelle revient demain. |
| `boreale.lock_now` | | Réactive le contrôle parental après un déverrouillage temporaire. |
| `boreale.sync_now` | | La console republie tout. |
| `boreale.request_report` | | La console enregistre un rapport de diagnostic sur sa carte SD, et le publie quand *Accès à distance* le permet (il est alors dans les diagnostics de l'appareil). |
| `boreale.get_play_time` | `period` (`today`, par défaut, ou `week`) | Renvoie le temps de jeu comme réponse de l'action (*Variable de réponse* dans un script) : celui du jour (`date`, `minutes`, `games` avec pour chacun `app_id`, `name`, `minutes`, `accounts`, `now_playing`, `limit_minutes`, `remaining_minutes`, `extra_minutes`, `blocked`, `blocked_by`, `bedtime`, `parental_controls`, `homebrew_minutes`, `activity`), ou celui des sept derniers jours (`days`, `minutes`, `homebrew_minutes`, `games` avec pour chacun `per_day`, `accounts`) ; les jeux viennent du plus joué au moins joué. N'envoie rien à la console. |

```yaml
actions:
  - action: boreale.add_bonus_time
    target:
      label_id: consoles_enfants
    data:
      minutes: 15
  - action: boreale.get_play_time
    target:
      device_id: 0123456789abcdef0123456789abcdef
    data:
      period: week
    response_variable: week
  - action: notify.notify
    data:
      message: "{{ week.minutes }} minutes cette semaine, {{ week.games[0].name }} en tête."
```

`set_limits`, `update_daily_restrictions`, `add_bonus_time`, `add_group_bonus_time`, `set_group_offline_buffer`, `apply_profile`, `stop_today` et `answer_time_request` demandent
*Les ordres peuvent changer le temps de jeu*.

Deux autres sont pour un [pont Lantern](getting-started.md) dont vous avez donné
l'adresse (*Maintenance*). Elles ne prennent pas de cible : `device_id` dit quel
pont, et ne sert à rien quand il n'y en a qu'un.

| Action | Champs | Ce qu'elle fait |
|---|---|---|
| `boreale.start_maintenance` | `start` (maintenant par défaut), `duration` (sept jours au plus ; sans elle, jusqu'à ce que vous la terminiez, un jour au plus), `message` (quelques mots affichés sur les consoles), `automatic_end` (oui par défaut), `finish_downloads` (le temps laissé aux téléchargements en cours) | Met le pont en maintenance, ou la prévoit. S'il y en a une prévue ou en cours, la modifie. |
| `boreale.end_maintenance` | | Termine la maintenance, ou annule celle qui est prévue. |

## 🔔 Événements

L'entité *Événements* se déclenche une fois par ordre traité par la console,
et une fois par chose que la console fait d'elle-même (envoyée par son agent,
dans un PlayGuard qui les a), avec l'un de ces types d'événements :

| Type d'événement | Quand |
|---|---|
| `command_applied` | L'ordre a été exécuté. |
| `command_rejected` | L'ordre a été refusé ; `reason` dit pourquoi (`policy_off`, `timer_writes_disabled`, `read_only`, `not_confirmed`, `out_of_range`, `no_such_profile`…, voir le [protocole](https://github.com/boreale-labs/PlayGuard/blob/main/docs/sync-protocol.md) de PlayGuard, en anglais). |
| `command_waiting` | L'ordre attend PlayGuard (l'agent le garde jusqu'à ce que PlayGuard le confirme, avec *Demander sur la console*). |
| `play_started` | Un jeu est lancé (`game`, `app_id`). |
| `play_stopped` | Le jeu s'arrête : fermé, suspendu, ou un autre lancé (`play_stopped` vient d'abord). |
| `time_warning` | 10 minutes ou moins restantes sur la limite du jour pendant une partie (`minutes_left`) ; une fois, puis de nouveau quand du temps en plus la fait repasser au-dessus de 10. |
| `play_blocked` | Les jeux sont bloqués : `blocked_by` vaut `limit` (la limite du jour, ou *Fin du jeu pour aujourd'hui*) ou `bedtime` (le coucher). |
| `time_requested` | Un enfant a demandé plus de temps (`request_id`, `minutes`) ; seulement une fois *Demandes de temps* activé dans PlayGuard. Répondez avec `boreale.answer_time_request`. |
| `time_added` | Du temps en plus a été accordé pour aujourd'hui (`minutes`, les minutes qui viennent d'être ajoutées ; `extended_today_min`, le total du jour). Déduit ici de l'état de la console, qui ne publie pas d'événement pour cela. |

Attributs : `entity` (l'entité de l'ordre), `payload` (sa valeur), `reason`,
`rc` (le code de résultat de la console, `0x…`, quand elle a répondu), `source`
(`app` ou `agent`), `ts` (quand, en temps POSIX) ; et pour ce que la console a
fait d'elle-même, `app_id`, `game` (son nom), `minutes_left`, `blocked_by`. La
console construit son état toutes les 30 secondes pendant une partie : ils
arrivent dans ce délai. Les événements ne sont pas
retenus : un événement envoyé pendant que Home Assistant était absent n'est pas
vu ; *Dernier ordre* garde le dernier résultat.

Chaque événement est aussi émis sur le bus d'événements de Home Assistant sous
le nom `playguard_event` (`device_id`, `console_id`, `event_type` et les
attributs ci-dessus), que le **journal** affiche sur l'appareil de la console :
*Salon a lancé Comet Kart Racers*, *Salon a refusé Limite lundi : 5000 :
valeur hors limites*.

Les événements de Pulka (entité *Événements Pulka* : `download_finished`,
`download_failed`, `queue_empty`) sont émis de la même façon sous le nom
`pulka_event` (`device_id`, `console_id`, `event_type`, `title`, `reason`,
`cause`, `pending`), et le journal les affiche aussi : *Salon a téléchargé
Comet Kart Racers*, *Salon n'a pas pu télécharger Comet Kart Racers : espace
libre insuffisant*.

## 🎯 Déclencheurs et conditions

Dans l'éditeur d'automatisations, *Ajouter un déclencheur* et *Ajouter une
condition* proposent ceux de la console, sous PlayGuard ; leur cible est
l'appareil de la console (ou sa pièce, ou l'entité elle-même).

| Déclencheur | Quand |
|---|---|
| `boreale.game_started` | Un jeu démarre. |
| `boreale.game_stopped` | Le jeu s'arrête : fermé, suspendu, ou un autre lancé. |
| `boreale.time_running_out` | Il reste 10 minutes ou moins de la limite du jour pendant qu'un jeu est lancé. |
| `boreale.time_added` | Du temps en plus a été accordé pour aujourd'hui. |
| `boreale.time_requested` | Un enfant demande plus de temps. |
| `boreale.games_blocked` | Les jeux sont bloqués ; `blocked_by` : `limit` (la limite du jour, ou *Fin du jeu pour aujourd'hui*), `bedtime`, ou les deux (par défaut). |
| `boreale.order_refused` | La console refuse un ordre. |
| `boreale.download_finished` | Pulka termine un téléchargement. |
| `boreale.download_failed` | Un téléchargement de Pulka échoue. |
| `boreale.queue_emptied` | Un téléchargement terminé ou échoué laisse la file de Pulka vide. |

Le `trigger.to_state` du déclencheur est l'état de l'entité *Événements*, avec
les attributs de l'événement (`game`, `minutes_left`, `reason`…, voir
[événements](#-événements)).
Les trois déclencheurs de Pulka transmettent l'état de l'entité *Événements
Pulka* (`title`, `reason`, `cause`, `pending`) ; Pulka doit être ouvert sur la
console.

| Condition | Remplie quand |
|---|---|
| `boreale.is_playing` | Un jeu est lancé (*Jeu en cours* en nomme un). |
| `boreale.limit_reached` | Les jeux sont bloqués (*Jeu bloqué* est activé) : la limite du jour est atteinte, ou c'est l'heure du coucher. |
| `boreale.parental_controls_on` | Le contrôle parental est activé, pas déverrouillé pour le moment. |

```yaml
triggers:
  - trigger: boreale.time_running_out
    target:
      device_id: 0123456789abcdef0123456789abcdef
conditions:
  - condition: boreale.is_playing
    target:
      device_id: 0123456789abcdef0123456789abcdef
    options:
      behavior: any
```

## 💬 Assist et assistants IA

Quatre intents : `PlayGuardPlayTime` (le temps de jeu du jour, le jeu en cours,
ce qu'il reste de la limite), `PlayGuardAddTime` (`minutes`, 5 à 180 : du
temps en plus aujourd'hui), `PlayGuardStopToday` (plus de jeu aujourd'hui) et
`PulkaDownloads` (ce que Pulka télécharge et où il en est, et combien de
téléchargements attendent, sont en pause ou en échec ; seulement quand Pulka
est ouvert) ; chacun prend le `name` de la console quand il y en a plusieurs. Un assistant
qui utilise l'API LLM de Home Assistant (*Assist* dans ses réglages) les
reçoit comme outils dès qu'une entité de la console lui est exposée
(*Paramètres › Assistants vocaux › Exposer*) : « combien de temps ont-ils joué
aujourd'hui ? », « donne-leur 30 minutes de plus ». Ils répondent dans la
langue de Home Assistant. Les ordres passent par les mêmes vérifications que
les actions, et un refus est dit.

L'Assist de Home Assistant (sans LLM) a besoin des phrases, dans
`custom_sentences/fr/playguard.yaml` du dossier de configuration :

```yaml
language: fr
intents:
  PlayGuardPlayTime:
    data:
      - sentences:
          - "combien de temps [ont-ils|a-t-il|a-t-elle] joué [à la Switch] [aujourd'hui]"
          - "combien de temps reste-t-il [sur la Switch]"
  PlayGuardAddTime:
    data:
      - sentences:
          - "(donne|ajoute) {minutes} minutes [de plus] [sur la Switch]"
  PlayGuardStopToday:
    data:
      - sentences:
          - "plus de [jeux|Switch] aujourd'hui"
  PulkaDownloads:
    data:
      - sentences:
          - "qu'est-ce que [la Switch] télécharge"
          - "où en sont les téléchargements [sur la Switch]"
lists:
  minutes:
    range:
      from: 5
      to: 180
      step: 5
```

## 🔄 Mise à jour des données

Rien n'est interrogé : une console pousse par MQTT, et Home Assistant ne fait
qu'écouter. (Un pont Lantern pousse son état de la même façon, toutes les 30 secondes ;
seule sa maintenance, si vous avez donné son adresse, est lue en HTTP, chaque
minute.)
Un document trop gros (plus de 256 Kio, 1 Mio pour la liste des jeux) ou trop imbriqué est ignoré, le dernier bon reste ; voir [Securing the broker](https://github.com/boreale-labs/boreale-ha/blob/main/docs/broker-security.md).

- La console lit son état toutes les `poll_s` secondes (30 par défaut, de 10
  à 300, dans son `sync.conf`) et le publie quand il change (horodatage mis à
  part), sinon toutes les 5 minutes pour un horodatage frais. Un silence de
  quelques minutes ne veut donc pas dire que la console est partie : c'est sa
  disponibilité qui le dit.
- Tout sauf les événements est **retenu** sur le broker : après un redémarrage
  de Home Assistant, les derniers documents arrivent aussitôt, même d'une
  console en veille.
- La **disponibilité** est le message de testament de la console : une console
  qui se met en veille ou quitte le réseau est marquée hors ligne en
  45 secondes environ (keep-alive de 30 s). L'intégration le journalise une
  fois quand elle part, une fois quand elle revient.
- Le **journal de jeu** du jour (`activity`) arrive avec l'état ; une journée
  terminée (`activity/<date>`) au premier cycle après minuit, la console
  gardant les 14 dernières. Les **noms des jeux** et le tableau de la **semaine**
  arrivent quand PlayGuard lui-même tourne (pas l'agent) ; *Temps de jeu cette
  semaine* avance sans lui, jour après jour, avec le journal de jeu et les
  journées terminées (le temps de chaque compte aussi, avec un agent qui le
  lit).
- **Vu pour la dernière fois** est l'heure du dernier document publié par la
  console pendant que Home Assistant écoutait (un état arrive dès que quelque
  chose change, et au moins toutes les 5 minutes tant qu'elle est réveillée), sinon, après un redémarrage,
  l'heure de son dernier état.
- **Ce qui est publié** (le `link.publishes` de l'état) : les entités de ce que
  PlayGuard cesse de publier partent aussitôt ; celles de ce qu'il publie de
  nouveau reviennent avec un rechargement de l'entrée.
- **Statistiques** : les journées terminées sont importées 5 secondes après
  l'arrivée de la dernière (elles arrivent en rafale) ; importer de nouveau une
  journée la remplace.
- Les **ordres** sont retenus jusqu'à ce que la console les traite ; elle les
  efface alors, publie un événement et son nouvel état.
- **La version de l'intégration** : à chaque configuration de l'entrée d'une
  console (donc à chaque démarrage de Home Assistant) et chaque fois que
  l'agent revient (ou qu'un broker qui a perdu ses messages retenus l'entend se
  dire en ligne), l'intégration publie sa version et celle de Home Assistant, retenues, sur
  `playguard/<id>/integration`. PlayGuard l'affiche dans *Accès à distance ›
  Home Assistant* et, quand il cherche les mises à jour, signale dans ses
  notifications qu'une nouvelle version de l'intégration est sortie, avec ce
  qui change et le QR code qui l'ouvre dans la Marketplace.
