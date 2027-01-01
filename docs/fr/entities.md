# Entités

Retour au [README](../../README.fr.md).

## 🧩 Entités

Un appareil par console, au nom de la console (*Nom dans Home Assistant* dans
PlayGuard) : la console telle que Nintendo la nomme, son modèle et son numéro
de modèle (*Nintendo Switch – OLED Model*, HEG-001) et le système qu'elle fait
tourner comme logiciel (*23.0.1 · Atmosphère 1.12.1*). Les entités de
*configuration* et de *diagnostic* sont dans leurs propres sections de la page
de l'appareil et hors des tableaux de bord par défaut. Tant que la console est
hors ligne, ses entités gardent leurs dernières valeurs (*En ligne* dit
qu'elle est hors ligne) ; avec l'option *Garder les dernières valeurs pendant
la veille* désactivée, toutes sauf *En ligne* sont indisponibles.
Quand Home Assistant lui-même perd le broker, *En ligne* est indisponible :
on ne sait pas si la console est là.

Ce dont peu de tableaux de bord ont besoin est **désactivé par défaut** (indiqué ci-dessous) : activez-en un
depuis la page de l'appareil (*… entités non affichées*), et l'entrée se
recharge avec lui.

¹ *Sur une nouvelle console* : à partir de la 0.11, une
console ajoutée à Home Assistant a une page d'appareil plus courte, avec le temps
de jeu et ses commandes d'abord. Une console ajoutée avant garde ses entités
telles quelles : actives, dans la même section, sous les mêmes identifiants.
Seuls certains noms affichés ont changé.

**Capteurs binaires**

| Entité | Ce qu'elle indique | Remarques |
|---|---|---|
| Contrôle parental configuré | Le contrôle parental est configuré sur la console. | désactivé sur une nouvelle console¹ |
| Application mobile liée | L'application mobile de Nintendo est liée à la console. | désactivé sur une nouvelle console¹ |
| Minuteur de jeu | La limite quotidienne de temps de jeu est activée. | désactivé sur une nouvelle console¹ |
| Jeu bloqué | Le minuteur bloque les jeux : la limite du jour est atteinte, ou c'est l'heure du coucher. | son `reason` : `limit` ou `bedtime` |
| Code PIN défini | Un code PIN est défini. | diagnostic |
| Horloge réseau exacte | L'horloge de la console est réglée depuis le réseau. | diagnostic, désactivé par défaut |
| En ligne | La console est sur le broker en ce moment (sinon : en veille, éteinte, hors de portée). | diagnostic, propre à cette intégration |
| Agent actif | L'agent de PlayGuard garde le lien (éteint tant que la console est hors ligne : il dort avec elle). | diagnostic, désactivé par défaut, propre à cette intégration |

**Verrou** : *Contrôle parental*, verrouillé tant qu'il s'applique.
Déverrouillez-le pour le suspendre avec le code PIN que PlayGuard garde (il
faut *Les ordres peuvent changer le temps de jeu*) ; verrouillez-le pour le
réactiver, toujours permis.

**Capteurs** (minutes ; la semaine et le total depuis toujours sont affichés
en heures)

| Entité | Ce qu'elle indique | Remarques |
|---|---|---|
| Temps de jeu aujourd'hui | Le temps de jeu du jour d'après le journal de jeu (chaque jeu, avec ou sans limite), avec les minutes de chaque jeu (`games`) et de chaque compte (`accounts`). | total quotidien, remis à 0 à minuit ; `accounts` est vide tant que PlayGuard ou son agent n'a pas lu le temps par compte |
| Temps de jeu aujourd'hui (minuteur) | Le temps de jeu du jour, tel que le minuteur le compte (seulement avec une limite) ; celui du journal de jeu quand le minuteur est éteint. | total quotidien, désactivé par défaut |
| Temps de jeu restant | Ce qui reste de la limite du jour. | *Sans objet* sans limite aujourd'hui, *Non activé* minuteur éteint (*En pause (déverrouillé)* pendant un déverrouillage temporaire) |
| Temps en plus aujourd'hui | Le temps en plus accordé aujourd'hui. | *Sans objet* sans limite aujourd'hui, *Non activé* minuteur éteint (*En pause (déverrouillé)* pendant un déverrouillage temporaire), désactivé sur une nouvelle console¹ |
| Temps de jeu sur 7 jours | Les 7 derniers jours, avec les minutes de chaque jour (`days`), de chaque jeu (`games`) et de chaque compte (`accounts`). | propre à cette intégration ; dès que PlayGuard ou son agent a publié du temps de jeu |
| Fin de partie prévue | Pendant une partie, l'heure où le jeu doit s'arrêter : la fin de la limite du jour ou le coucher, le premier des deux (attribut `ends_by` : `limit` ou `bedtime`). Pour un compte à rebours sur un tableau de bord, une montre ou une Live Activity. | propre à cette intégration ; *Non activé* avec le minuteur de jeu désactivé, *Non applicable* quand personne ne joue, quand les jeux sont déjà bloqués, ou sans limite ni coucher |
| Demande de temps | La demande de temps d'un enfant : en attente, accordée, refusée ou expirée (attributs `request_id`, `minutes`, `granted_minutes`, `expires`). Créé à la première demande ; voir [Un enfant demande plus de temps](features.md#un-enfant-demande-plus-de-temps). | propre à cette intégration |
| Temps de jeu de *Compte* aujourd'hui, Temps de jeu de *Compte* sur 7 jours | Une paire par compte utilisateur, créée dès que la console en parle (son nom, ou son temps de jeu). En minutes, celui de la semaine affiché en heures. | propres à cette intégration ; inconnus tant que le temps des comptes n'a pas été lu. Le temps d'un homebrew attribué au compte dans PlayGuard (*Activité › Qui joue aux homebrews*) y est compté ; attribué à quelqu'un d'autre, il fait baisser le temps du jour, et les statistiques de Home Assistant suivent |
| Prochaine pause | Quand la prochaine pause yeux est due : la console en demande une après l'*Intervalle de pause* de jeu continu (demande l'agent Boréale, avec les pauses réglées dans PlayGuard). | *Non activé* sans pauses (intervalle 0) ; *Non applicable* quand aucune pause n'est armée (personne ne joue) |
| Limite de la semaine : joué, Limite de la semaine : reste | Ce que la limite de la semaine a compté depuis le début de la semaine, et ce qu'il en reste, en minutes (la semaine commence le jour réglé dans PlayGuard). | *Non activé* sans limite de la semaine (budget 0) ; inconnu tant que l'agent n'a pas lu la semaine |
| Vu pour la dernière fois | Quand la console a parlé pour la dernière fois (un état arrive dès que quelque chose change, et au moins toutes les 5 minutes tant qu'elle est réveillée). | diagnostic, propre à cette intégration |
| Jeu en cours | Le jeu en cours, par son nom (attributs `app_id`, `since`). Les jeux seulement : un homebrew ou un programme système est *App en cours*. | inconnu tant que PlayGuard est ouvert, ou si aucun jeu n'est lancé |
| App en cours | L'app au premier plan, de tout type, par son nom ; attribut `type` : `game`, `homebrew`, `system` (un programme système, par son identifiant si son nom est inconnu) ou `applet` (l'applet de Boréale, nommée *Boréale*), plus `app_id` et `since`. L'agent donne le genre (un agent plus ancien ne donne que les jeux). | propre à cette intégration ; inconnue si aucune app n'est au premier plan (menu HOME), désactivé sur une nouvelle console¹ |
| Activité | Ce que fait la console : *Joue à un jeu*, *Dans un homebrew*, *Sur PlayGuard*, *Menu HOME* (ou une applet système par-dessus), *Jeu suspendu* (HOME appuyé dans un jeu, sans le fermer), *En veille ou éteinte* (absente du broker) ; attributs `title` et `app_id` du jeu ou du homebrew. Depuis le `activity_today.now` de PlayGuard 1.5, sous 30 s ; un PlayGuard plus ancien ne donne que jeu, PlayGuard et menu HOME. | propre à cette intégration ; affichée aussi pendant la veille |
| Âge de classification | L'âge de classification du niveau de restriction. | diagnostic, désactivé par défaut |
| Firmware, Atmosphère | Les versions de la console (les infos de l'appareil les montrent aussi). | diagnostic, désactivé par défaut |
| Dernier ordre | Le dernier ordre traité, et comment. | diagnostic, désactivé par défaut |
| Temps passé (1952) | Le décompte brut du minuteur. | diagnostic, désactivé par défaut |

Un capteur vide pour une raison que la console indique la montre (*Sans objet*, *Non activé*) à la place de *inconnu*, puis reprend son nombre. Il est alors un capteur à énumération : ni unité ni statistiques.

Les cinq capteurs d'une fonction que la console a désactivée (minuteur de jeu, limite de la semaine, pauses yeux) n'ont rien à afficher : l'intégration les désactive, une fois. Quand la fonction est de nouveau active, une réparation propose de les activer ou de les laisser désactivés. Ce que vous avez désactivé vous-même, ou réactivé, reste comme vous l'avez choisi.

**Nombres** (configuration, minutes, 0 à 1440 ; 1440 signifie pas de limite) :
*Limite tous les jours* (inconnue quand les jours diffèrent), *Limite
aujourd'hui* (aujourd'hui seulement ; la limite habituelle revient demain),
*Limite dimanche* … *Limite samedi* (désactivées par défaut).

Aussi des nombres (configuration, minutes) : *Intervalle de pause* (0 à 240 ; 0 veut dire sans pauses : le jeu continu au bout duquel une pause est demandée) et *Durée de pause* (1 à 60 : combien de temps le jeu doit s'arrêter pour compter comme une pause). Ils passent par l'agent Boréale.

Et *Limite de la semaine* (configuration, 0 à 10080 minutes ; 0 veut dire sans limite de la semaine) : le plus que la semaine peut totaliser, en plus de la limite de chaque jour. Elle passe par l'agent Boréale, qui abaisse les limites du jour à mesure que la semaine se consomme.

**Heure** (configuration) : *Coucher* (quand l'alarme sonne), *Lever* (quand le
jeu est de nouveau permis).

**Interrupteurs** : *Bloquer tous les jeux* (plus de jeu du tout) ;
configuration : *Alarme du coucher*, *Alarme de fin de temps*, *Mode VR
restreint*, *Publication sur les réseaux sociaux restreinte*, *Communication
restreinte*.

**Sélecteurs** (configuration) : *Niveau de restriction* (sans restriction,
jeune enfant, enfant, adolescent, personnalisé), *Profil* (applique l'un des
profils enregistrés dans PlayGuard, et affiche celui qui s'applique : le profil
enregistré dont les limites sont celles de la console ; inconnu sinon).

**Boutons** : *Temps en plus +15 min*, *+30 min*, *+1 h*, *Fin du jeu pour
aujourd'hui*, *Retirer la limite* ; diagnostic : *Synchroniser maintenant* (la
console republie tout), *Exporter un rapport de diagnostic* (désactivé par
défaut).

**Événement** : *Événements*, voir [événements](actions-and-events.md#-événements).

**Calendrier** : *Parties*, chaque jeu joué et quand : un événement par
période où le jeu était au premier plan pendant que la console était en ligne,
au nom du jeu (le même jeu repris dans les cinq minutes, après un redémarrage de
Home Assistant par exemple, est la même partie) ; celui en cours met le calendrier à *activé*. Tiré de
l'historique de *Jeu en cours* et *En ligne* dans l'enregistreur, il remonte
donc aussi loin que l'enregistreur les garde (10 jours par défaut) ; vide sans
l'enregistreur ou avec *Jeu en cours* désactivé. Propre à cette intégration.

**Calendrier** : *Limites et coucher*, ce que la console autorise, jour par jour : un événement sur la journée avec la limite de chaque jour (aucun un jour sans limite) et l'heure du coucher qui commence chaque soir, jusqu'au matin. Lu dans l'état de la console (les limites de la semaine et les heures du coucher), il regarde donc aussi loin qu'on le lui demande ; le coucher en cours, sinon le prochain, met le calendrier à *activé*. Vide tant que le minuteur est désactivé : rien ne bloque alors. Propre à cette intégration.

**Lecteur multimédia** : *Console*, en lecture seule : *en lecture* tant qu'un jeu tourne (son nom en titre, son icône en image, son identifiant en contenu), *inactif* quand une autre app est au premier plan ou aucune, *éteint* quand la console n'est plus sur le broker. Pour la carte média, la vue d'ensemble et l'exposition vocale ou HomeKit. Rien ne se commande : la console ne s'arrête pas depuis Home Assistant. *Jeu en cours*, *App en cours* et l'image de l'icône restent.

**Image** : *Icône de l'app en cours*, l'icône de l'app au premier plan, de
tout type (un homebrew aussi), depuis un PlayGuard qui publie les icônes des
jeux (*Accès à distance › Publier les icônes des jeux* : celles de tous les
jeux installés ou joués, et l'agent celle de l'app au premier plan quand
PlayGuard est fermé) : pour une carte image ou l'image d'une notification.
Celle de Boréale quand son applet est au premier plan. Inconnue tant qu'aucune
app n'est au premier plan, pour un programme système (il n'en a pas), ou avant
que son icône n'arrive (un jeu installé depuis la dernière ouverture de
PlayGuard : dès que PlayGuard s'ouvre).

**Mise à jour** : *PlayGuard*, configuration : la version installée sur la
console face à la dernière release sur GitHub, avec ses notes de version,
aussi dans *Paramètres › Mises à jour*. PlayGuard l'installe sur la console
(il la propose quand il cherche des mises à jour) ; rien ne s'installe depuis
Home Assistant. La release est lue à l'ajout de l'entité, puis de nouveau avec
les documents de la console une fois six heures passées, ou quinze minutes quand GitHub n'a pas répondu (`api.github.com`, la
seule requête de l'intégration hors du broker). Tant que la release n'a pas
été lue (GitHub injoignable), l'entité affiche *inconnu*, pas *à jour*. Le
build de la console n'est pas une version (`1.4.0+abc1234` est la release
1.4.0) et un build de développement (`1.4.0-dev.7`) compte comme en retard sur
la release 1.4.0.

**Mise à jour** : *Pulka*, configuration, sur une console avec Pulka : la
version installée face à la dernière version publiée sur GitHub, avec ses
notes de version, comme pour *PlayGuard*. Elle reste quand Pulka est fermé (la
version installée ne change pas alors), ni indisponible ni masquée. Pulka se
met à jour sur la console ; rien n'est installé depuis Home Assistant. **Pulka
n'a pas encore de version publiée** : la dernière reste inconnue et aucune mise
à jour n'est annoncée. Un Pulka qui ne donne qu'un numéro nu (`1.0.0`, d'avant
qu'il dise son build complet) n'affiche aucune version installée : le mettre à
jour sur la console.

**Mises à jour des contrôles de l'agent** : *Micrologiciel système*,
*Atmosphère*, *hekate* et *Intégration Boréale*, diagnostic : la version
installée (celle de la console, ou de cette intégration) face à la plus
récente trouvée par l'agent (`latest` du document système : les pages de
release et la table des micrologiciels de switchbrew, aucune requête depuis
Home Assistant). Rien ne s'installe depuis Home Assistant. Sans *Contrôler les
versions* dans l'agent (désactivé par défaut), la plus récente est inconnue et
l'entité affiche *inconnu*, pas *à jour*.

**La console elle-même** (`playguard/<id>/system`, tenu à jour par l'agent
quand PlayGuard est fermé) :

| Entité | Ce qu'elle indique | Notes |
|---|---|---|
| Batterie, En charge, Sur le dock | Sa charge, si un chargeur l'alimente, si elle est sur le dock. | Batterie et En charge en diagnostic, Sur le dock désactivé sur une nouvelle console¹ |
| Espace libre de la carte SD, Espace libre du stockage interne | L'espace restant sur la carte SD et sur le stockage utilisateur du système (celui de l'emuMMC sur un emuMMC), affiché en Gio. | lus toutes les 5 minutes ; leurs tailles sont de diagnostic, désactivées par défaut, sur une nouvelle console¹, celui de la carte SD est en diagnostic, celui du stockage interne désactivé |
| Modèle | Switch (2017), Switch (2019), Switch Lite, Switch OLED, Unité de développement. | diagnostic, désactivé par défaut |
| Surnom de la console, Région, Système, hekate | Le surnom des Paramètres de la console, la région, sysMMC ou emuMMC, hekate sur la carte SD. | diagnostic, désactivés par défaut |
| kaiHEN, Fork de kaiHEN | **Switch 2 seulement**, à la place d'Atmosphère et d'hekate (voir [les appareils pris en charge](getting-started.md)) : la version de kaiHEN sur la carte SD, et son fork : Sean, okaihen, Original (ouncebrew), ou Inconnu quand la version seule ne permet pas de le dire. Le logiciel de l'appareil montre les deux (*23.0.1 · kaiHEN 20261219.1 (Sean)*). | diagnostic |
| PRODINFO masqué | Atmosphère cache l'identité de la console. | diagnostic, désactivé par défaut |
| Température, Connexion, Adresse IP, Signal Wi-Fi | Le capteur interne, Wi-Fi ou ethernet, l'adresse de la console, 0 à 3 barres. | diagnostic, désactivés par défaut |
| Dernier démarrage | Quand la console a démarré (pas quand elle est sortie de veille). | diagnostic, désactivé par défaut |
| Mémoire utilisée par l'agent | Ce que l'agent occupe de son tas fixe (octets, affichés en Kio), d'après le bloc `agent` de son document système ; le budget à surveiller quand on ajoute un module. | diagnostic, désactivé par défaut |
| Dernier lancement de PlayGuard, Dernière fermeture de PlayGuard | Quand l'agent a vu PlayGuard s'ouvrir et se fermer pour la dernière fois, d'après le bloc `console` du document d'état (affichés aussi quand PlayGuard est fermé ; inconnus tant que l'agent n'a vu aucune session). | diagnostic, désactivé sur une nouvelle console¹ |
| Durée de fonctionnement de l'agent | Depuis combien de temps l'agent tourne (secondes, affichées en heures). | diagnostic, désactivé par défaut |
| Écart de l'horloge réseau, Écart de l'horloge utilisateur | De combien les horloges de la console avancent sur celle d'un serveur de temps, en secondes (négatif : en retard) : l'horloge réseau (celle du minuteur de jeu) et celle réglée par l'utilisateur. Du bloc `clock` du document système. | diagnostic ; celle de l'utilisateur est désactivée par défaut ; seulement avec *Contrôler les horloges* dans l'agent (désactivé par défaut). Une horloge que l'agent n'a pas pu lire affiche *Échec*, avec le code d'erreur de l'agent dans l'attribut `error_code` (l'autre horloge garde son écart) ; la vérification désactivée, *Non activé*, celui de l'horloge réseau est désactivé sur une nouvelle console¹ |
| Numéro de série | Le vrai numéro de série de la console (tiré de la sauvegarde d'Atmosphère quand le PRODINFO est masqué). | diagnostic, désactivé par défaut ; seulement avec *Publier le numéro de série* sur la console |
| Réseau Wi-Fi | Le nom du réseau. | diagnostic, désactivé par défaut |

**Jeux** (`playguard/<id>/games`, que PlayGuard publie après chaque lecture
du journal de jeu) : *Jeux installés*, avec chaque jeu que la console liste
dans `games` (le dernier joué en premier : `app_id`, `name`, `minutes`,
`installed`, `last_played` ; non enregistré), *Temps de jeu (depuis toujours)*
(tous les jeux, tous les comptes), *Comptes utilisateurs* (diagnostic,
désactivé par défaut), et depuis PlayGuard 1.5 *Homebrews* (les fichiers
`.nro` de la carte SD) et *Forwarders* (installés) : PlayGuard ne liste que
les jeux, les homebrews en nombre ; leur temps de jeu est dans l'attribut
`homebrew` de *Temps de jeu aujourd'hui* et de *Temps de jeu sur 7 jours*,
et dans les jours de la semaine (le minuteur de la console le compte).
(Sur une nouvelle console¹, *Temps de jeu (depuis toujours)*, *Homebrews* et
*Forwarders* sont désactivés, *Jeux installés* et *Notifications des homebrews*
sont en diagnostic.)
*Notifications des homebrews* compte ce qui vous attend ou a échoué dans les
homebrews Boréale de la console (PlayGuard, Pulka…), d'après leur cloche
partagée (`boreale/<id>/notices`) : ses attributs donnent `to_do`, `failed`
et les notifications de chaque homebrew (`title`, `detail`, `level`,
`progress`) ; indisponible sur l'arbre des topics d'avant Boréale.

Il n'y a **pas de capteur par jeu** : le temps d'un jeu aujourd'hui est dans
l'attribut `games` du journal de jeu, celui de la semaine dans celui de *Temps
de jeu sur 7 jours*, celui depuis sa première partie dans celui de *Jeux
installés*, et son historique dans sa statistique à long terme (plus haut). La
0.3 avait un capteur par jeu ; la mise à jour les supprime (avec leur option),
et les statistiques restent. Pour une automatisation sur un jeu, un template
lit l'attribut :

```jinja
{{ (state_attr('sensor.living_room_play_time_today', 'games') or {})
   .get('Comet Kart Racers', 0) > 60 }}
```

Les entités qui changent le minuteur (limites, heure du coucher, temps en plus,
blocage de tous les jeux, profils) demandent *Les ordres peuvent changer le
temps de jeu* activé sur la console ; sans lui, elles sont refusées ici avec la
raison, tout comme le déverrouillage du verrou. Le verrouiller de nouveau et
les restrictions n'en ont pas besoin.

**Ce que PlayGuard publie** : son *Accès à distance › Ce qui est publié*
désactive le temps de jeu, les jeux, l'état de la console, le réseau, les
versions et le matériel, le numéro de série ou les rapports. Leurs entités
quittent alors Home Assistant (et ne sont pas recréées au prochain démarrage) ;
réactivé, l'entrée se recharge et elles reviennent. Le contrôle parental est
toujours publié.

**Une console sans PlayGuard.** L'agent peut tourner seul, PlayGuard n'étant
pas installé ou son lien distant pas autorisé : la console le dit dans
`capabilities` et ne publie que ses propres documents. Elle est trouvée par son
document système, sous son surnom ; le contrôle parental, le temps de jeu, les
jeux et la mise à jour de PlayGuard ne sont pas créés. Quand PlayGuard est
fermé et que l'agent reste, ces entités restent en place, *indisponibles* (vos
tableaux de bord et automatisations les gardent), et retrouvent leurs valeurs à
l'ouverture de PlayGuard ; celles de la console fonctionnent toujours (matériel,
alimentation, réseau, stockage, notifications, *Dernière activité*, *En ligne*).

**Pulka** (demande l'agent PlayGuard et un Pulka qui s'annonce) : tant
que Pulka est ouvert, l'agent publie son état et la console l'annonce comme
module ; ces entités apparaissent alors sur l'appareil de la console, avec le
premier état de Pulka (une console sans Pulka ne les a jamais). Quand Pulka se
ferme, elles deviennent indisponibles et sont masquées : les tableaux de bord que
Home Assistant fait tout seul ne les montrent plus, jusqu'à ce que Pulka se
rouvre (la page de l'appareil les liste encore, avec la mention *Cachée*). Elles ne sont pas supprimées : leur historique
reste, et un tableau de bord ou une automatisation qui en nomme une la garde. Pour
en voir une tout le temps, activez *Visible* dans ses paramètres pendant qu'elle
est masquée : elle ne l'est plus ensuite. *Téléchargements Pulka
restants* (le nombre non terminés), *Progression du téléchargement Pulka*
(celui en cours, en %), *Téléchargement en cours Pulka* (son titre),
*Téléchargements en pause Pulka* (leur nombre), *Dernière installation Pulka* (le dernier jeu terminé
de sa file), *Espace libre de la carte SD (Pulka)*
(désactivé sur une nouvelle console¹), *Pulka télécharge* et
*Problème de téléchargement Pulka* (actif quand un téléchargement tourne, ou
qu'un a échoué), et les boutons *Mettre en pause les téléchargements Pulka* et
*Reprendre les téléchargements Pulka*, qui mettent la file en pause et la font
reprendre tant que Pulka est ouvert (pressés quand il est fermé, ils ne font
rien). *Reprendre les téléchargements Pulka* demande un Pulka qui accepte cet
ordre : avec un plus ancien, le bouton n'est pas créé et la reprise se fait depuis
la console.

*Événements Pulka* dit ce que Pulka fait au moment où il le fait :
*Téléchargement terminé*, *Téléchargement en échec* et *File vide*, avec le titre du
jeu (`title`), la raison d'un échec (`reason`, technique et en anglais ; `cause`,
l'un de `network`, `server`, `auth`, `gone`, `certificate`, `no_space`, `corrupt`,
`unsigned`, `server_gone` ou `other`, vide avec un Pulka plus ancien) et les téléchargements restants
(`pending`) en attributs. Un événement dit pendant que Home Assistant était éteint
n'est pas redit ensuite. Il demande un Pulka qui les publie ; avec un plus
ancien, l'entité reste sans valeur. Le blueprint *Pulka : un téléchargement
terminé* s'en sert.

**Temps commun** *(à partir de la version 0.11 ; demande des consoles liées dans PlayGuard, et un agent
qui partage leur temps)* : des consoles liées entre elles dans PlayGuard gardent **les mêmes réglages de
temps de jeu** (la limite de chaque jour, la limite hebdomadaire, les pauses, l'heure du coucher) et
partagent la limite de chaque jour. Un réglage modifié sur l'une d'elles, dans PlayGuard ou avec une des
[entités et actions de limite](actions-and-events.md) d'ici, vaut pour toutes. L'agent de chaque console
compte ce que les autres ont joué, abaisse la limite de sa console et dit ce qu'il a calculé ; Home
Assistant ne calcule rien. Les entités sont sur l'appareil de chaque console. Elles apparaissent la première
fois qu'une console annonce un temps commun (une console non liée ne les a jamais), et sont masquées tant
qu'elle n'a pas de groupe, comme celles de Pulka.

| Entité | Ce qu'elle est |
|---|---|
| *Temps de jeu aujourd'hui (foyer)* | Ce que toutes les consoles liées ont joué aujourd'hui. |
| *Temps de jeu restant (foyer)* | Ce que cette console peut encore jouer du temps partagé. |
| *Temps supplémentaire (foyer)* | Le temps supplémentaire donné à tout le groupe aujourd'hui. |
| *Temps commun* | Où en est le compte : *Pas de limite aujourd'hui*, *À jour*, *En attente des autres consoles*, *Une console manque* ou *Cette console a été coupée du groupe* (elle a perdu le broker : elle le dit à son retour). Ses attributs donnent la limite du foyer aujourd'hui, le tampon hors ligne, ce qui est réservé à une console jamais en ligne, ce qui a été joué ici et ce qui est compté pour les autres, si la limite est appliquée sur cette console, si les réglages sont en conflit, et chaque console liée (son nom quand elle est installée dans Home Assistant, sinon son identifiant ; en ligne ou non ; comment elle compte ; ses minutes). |
| *Tampon hors ligne (foyer)* | Ce qu'une console liée qui a perdu les autres peut encore jouer (15 minutes sauf réglage). |
| *Temps en plus pour le foyer +15 min*, *+30 min*, *+1 h* | Des boutons : du temps en plus aujourd'hui pour toutes les consoles liées, compté une seule fois quelle que soit la console qui le joue. |
| *Console liée hors de portée* | Activé tant qu'une console liée est sortie du réseau ou en veille. |

**Les ordres pour le groupe.** Le tampon et le temps supplémentaire vont à **une** console, et les autres
suivent : celle que vous utilisez quand elle est sur le broker, sinon une console liée qui y est (installée
dans Home Assistant), sinon l'ordre attend la vôtre. Les actions `boreale.add_group_bonus_time` et
`boreale.set_group_offline_buffer` envoient un ordre par groupe, quelle que soit la cible. Comme tout ordre
qui change le temps de jeu, ils demandent le pilotage du minuteur à distance. Le temps supplémentaire
demande une limite ce jour-là. Celui donné à une seule console liée (*Temps en plus +15 min*,
`boreale.add_bonus_time`) vaut aussi pour le groupe.

**Quand la console demande d'abord.** Avec *Demander sur la console*, un ordre pour le groupe attend
(événement `command_waiting`) que PlayGuard soit à l'écran sur la console qui l'a reçu ; le parent l'y
confirme avec le code parental, une fois pour toutes les consoles liées. La carte *Foyer* dit de quelle
console il s'agit, puis si l'ordre a été accepté, refusé ou s'il a expiré. L'ordre attend tant que
PlayGuard reste fermé, et un ordre envoyé depuis trop longtemps est abandonné (expiré) à l'ouverture de
PlayGuard. Il faut un PlayGuard et un agent capables de demander pour le groupe : avec des versions plus
anciennes, Home Assistant refuse l'ordre tout de suite, puisque rien ne serait jamais demandé.

*Console liée hors de portée* s'active deux minutes après le dernier signe de la console (les agents ne
distinguent pas veille et absence). Jusqu'à son retour, les autres consoles comptent ce qu'elle avait joué
**plus son tampon hors ligne** : c'est le temps qu'elle peut encore jouer seule, le foyer ne dépasse donc
jamais sa limite, et le compte peut être faux d'ici là. Ses attributs nomment les consoles hors de portée et
les minutes mises de côté. Utilisez-le dans une automatisation, ou laissez les
[alertes](features.md#les-alertes-sur-votre-téléphone) prévenir votre téléphone.

Deux réparations veillent sur le groupe : l'une tant que des consoles liées ont des réglages différents,
modifiés sur les deux en même temps (les plus stricts s'appliquent jusqu'à une nouvelle modification),
l'autre quand une console n'a pas repris les réglages de temps du groupe au bout de cinq minutes alors que
les deux sont sur le broker (vu pour les consoles installées dans Home Assistant).
[Le tableau de bord Boréale](features.md#le-tableau-de-bord-boréale) a une vue *Foyer* qui montre
tout cela sur une carte pour le groupe.

**Le temps de chaque personne.** Un compte n'existe que sur sa console : pour additionner ce qu'une
personne a joué sur toutes, dites dans PlayGuard quels comptes sont la même personne (*Consoles liées*,
*Qui joue*). Il faut un PlayGuard qui a cet écran ; sans cette table, chaque compte garde ses capteurs sur
sa console.

| Entité | Ce qu'elle est |
|---|---|
| Temps de jeu de *personne* aujourd'hui (foyer) | Ce que cette personne a joué aujourd'hui sur toutes les consoles liées. |
| Temps de jeu de *personne* sur 7 jours (foyer) | La même chose sur les sept derniers jours. |

Une personne qui a des comptes sur deux consoles reçoit cette paire sur l'appareil de chaque console où
elle a un compte : c'est le même total sur les deux, prenez-en un, jamais leur somme. L'attribut `consoles`
donne les minutes sur chaque console, `not_counted` les consoles dont le temps n'est pas dans le total (pas
installées dans Home Assistant, ou temps par compte non publié). Chaque compte compte une fois, et un compte
non apparié n'est jamais ajouté à un autre. Une personne séparée dans PlayGuard garde ses capteurs, masqués,
avec leur historique.

Pulka s'appelait PlayShelf pendant son développement. Une console qui a encore
une version PlayShelf remplit les mêmes entités, et une entité créée avant le
nouveau nom garde son identifiant, son historique et vos automatisations : seul
son nom affiché change. Une fois Pulka lancé sur la console, l'intégration vide
ce que PlayShelf avait laissé sur le broker.

La 0.5 remplace *Déverrouillé*, *Réactiver le contrôle parental* et
*Déverrouillé temporairement* par le verrou : la mise à jour les supprime,
vérifiez donc les automatisations qui les utilisaient.

Home Assistant construit lui-même les identifiants d'entités, à partir des noms
de l'appareil et des entités, lors de leur premier enregistrement, et vous
pouvez les changer : ils peuvent différer de ceux de l'appareil MQTT d'origine
de la console, vérifiez donc les automatisations qui utilisaient ceux-là.

Les noms ont changé avec la 0.11 (*Temps d'écran restant* est devenu *Temps de
jeu restant*, *Temps d'écran max aujourd'hui* est devenu *Limite
aujourd'hui*…) : une console ajoutée depuis a des identifiants comme
`sensor.living_room_play_time_left`, une plus ancienne garde
`sensor.living_room_screen_time_remaining`. Les exemples d'ici prennent les
nouveaux.

Le capteur d'un compte créé avant que la console ait donné le nom de ce compte
a un code dans son identifiant (`sensor.salon_temps_de_jeu_aujourd_hui_de_a1b2c3d4`).
Une réparation propose d'y mettre le nom : l'historique et les statistiques
suivent, les automatisations, scripts et tableaux de bord qui utilisent l'ancien
identifiant sont à corriger à la main. Ignorez la réparation pour garder les
identifiants.
