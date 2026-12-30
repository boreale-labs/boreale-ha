<div align="center">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/banner-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/banner-dark.webp" alt="Boréale pour Home Assistant: homebrews Nintendo Switch dans Home Assistant, par MQTT" width="760">
</picture>

</div>

# Boréale pour Home Assistant

Une intégration Home Assistant pour [PlayGuard](https://github.com/boreale-labs/PlayGuard), le homebrew qui gère le contrôle parental d'une Nintendo Switch. Chaque console devient un appareil : temps de jeu, temps restant, limites, coucher, temps en plus, blocage et déverrouillage. Elle dialogue avec la console par votre propre broker MQTT (`local_push`), sans cloud ni compte Nintendo.

<!-- ha-marketplace:exclude-start -->
[![latest release](https://img.shields.io/github/v/release/boreale-labs/boreale-ha)](https://github.com/boreale-labs/boreale-ha/releases/latest)
[![status: early preview](https://img.shields.io/badge/status-early%20preview-orange.svg)](https://boreale.dev/?utm_source=github&utm_medium=readme)
[![validate](https://github.com/boreale-labs/boreale-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/boreale-labs/boreale-ha/actions/workflows/validate.yml)
[![quality scale: platinum](https://img.shields.io/badge/quality%20scale-platinum-a8b5c5.svg)](https://github.com/boreale-labs/boreale-ha/blob/main/custom_components/boreale/quality_scale.yaml)
[![license: GPLv3](https://img.shields.io/badge/license-GPLv3-blue.svg)](https://github.com/boreale-labs/boreale-ha/blob/main/LICENSE)

[English](https://github.com/boreale-labs/boreale-ha/blob/main/README.md) · **Français**
<!-- ha-marketplace:exclude-end -->

[Prise en main](docs/fr/getting-started.md) · [Entités](docs/fr/entities.md) · [Actions et événements](docs/fr/actions-and-events.md) · [ha.boreale.dev](https://ha.boreale.dev/fr/?utm_source=github&utm_medium=readme)

> [!NOTE]
> **Aperçu (*early preview*).** Des noms d'entités, des actions et des options peuvent encore changer d'une version à l'autre ; le [journal des versions](https://github.com/boreale-labs/boreale-ha/blob/main/CHANGELOG.md) (en anglais) dit quand.

## Prérequis

- Une Nintendo Switch sous Atmosphère, avec PlayGuard. Sur Switch 2 (kaiHEN), seule une version expérimentale de PlayGuard existe.
- Home Assistant 2026.11 ou plus récent, avec son intégration MQTT.
- Un broker MQTT, 5.0 ou 3.1.1, joignable par les deux (l'application Mosquitto, par exemple).

PlayGuard publie aussi lui-même la découverte MQTT de Home Assistant : la console fonctionne donc sans cette intégration. Celle-ci remplace cet appareil et ajoute ce qui suit.

<!-- ha-marketplace:exclude-start -->
## Installer

[![Ouvrez votre instance Home Assistant et ouvrez un dépôt dans la Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=boreale-labs&repository=boreale-ha&category=integration)
[![Ouvrez votre instance Home Assistant et commencez à configurer une nouvelle intégration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=boreale)

1. Ouvrez le dépôt avec le premier bouton, dans la [Marketplace](https://www.home-assistant.io/integrations/marketplace/), et installez-le. Installation à la main : [Prise en main](docs/fr/getting-started.md).
2. Dans PlayGuard, *Console › Accès à distance*, entrez l'adresse du même broker. Pour que les ordres s'appliquent sans personne devant la console, réglez *Ordres reçus* sur *Les exécuter aussitôt* ; l'*agent Boréale*, facultatif, garde le lien quand PlayGuard est fermé.
3. Ajoutez la console depuis *Paramètres › Appareils et services › Découvertes*.
<!-- ha-marketplace:exclude-end -->

## Ce qu'elle ajoute

- **Entités** : temps de jeu (console et chaque compte), temps restant, jeu en cours et son icône, limites, coucher, profil, jeux installés, parties dans un calendrier, mises à jour de PlayGuard. [Liste](docs/fr/entities.md)
- **Statistiques à long terme** : chaque jour terminé, par jeu et par compte, dans l'enregistreur. La console, elle, garde 14 jours.
- **Tableau de bord** *(à partir de la 0.11)* : une carte par console avec le temps restant, les jeux de la journée sur une frise et des boutons de temps en plus, les sept derniers jours par compte, la limite de chaque jour, une vue Pulka et une vue du foyer pour les consoles liées dans PlayGuard, avec le temps de chaque personne sur toutes, générée depuis les consoles ajoutées. Les cartes sont aussi dans le sélecteur de cartes. [Tableau de bord](docs/fr/features.md#le-tableau-de-bord-boréale)
- **Actions** : `set_limits`, `add_bonus_time`, `apply_profile`, `stop_today`, `lock_now`, `get_play_time`… Un ordre refusé par la console échoue avec sa raison. [Actions](docs/fr/actions-and-events.md)
- **Ordres en attente** : quand la console dort, les dernières valeurs restent et un ordre attend son réveil sur le broker.
- **Déclencheurs, conditions et événements** : jeu lancé ou arrêté, temps bientôt écoulé, limite atteinte, ordre refusé ; les téléchargements de Pulka *(à partir de la 0.11)*.
- **Assist** : des intentions pour le temps de jeu du jour et le temps en plus.
- **Alertes** *(à partir de la 0.11)* : une notification sur les téléphones choisis quand le temps est bientôt écoulé, quand il est écoulé et au coucher, avec un bouton pour donner du temps en plus. [Alertes](docs/fr/features.md#les-alertes-sur-votre-téléphone)
- **Blueprints** : du temps en plus quand une corvée est faite, une autre limite les jours de repos, résumés du soir et de la semaine… [Exemples](docs/fr/examples.md)
- **Réparations, diagnostics et journal**, sans les noms dans les diagnostics.
- 14 langues, avec les libellés de la console.

## Captures

Le tableau de bord que l'intégration ajoute, à partir de la version 0.11. Ses cartes tournent aussi dans le navigateur, avec des données inventées, sur [ha.boreale.dev](https://ha.boreale.dev/fr/?utm_source=github&utm_medium=readme#live) :

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-phone-fr-light.webp">
  <source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-phone-fr-dark.webp">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-tablet-fr-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-tablet-fr-dark.webp" alt="Le tableau de bord Boréale avec trois consoles : 55 minutes restantes aujourd'hui au salon avec les jeux de la journée sur une frise et des boutons de temps en plus, une console endormie, et les téléchargements de Pulka" width="100%">
</picture>

Ses vues *Semaine* et *Règles* :

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-views-fr-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-views-fr-dark.webp" alt="La carte Semaine : sept jours de jeu face aux limites et les jeux joués ; la carte Règles : la limite de chaque jour de la semaine, le coucher et le profil" width="100%">
</picture>

Les entités sur les cartes standard de Home Assistant :

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/dashboard-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/dashboard-dark.webp" alt="Un tableau de bord avec deux consoles : jeu en cours, temps de jeu, temps restant sur une jauge, boutons de temps en plus, coucher" width="100%">
</picture>

<table>
<tr>
<td width="50%">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/rules-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/rules-dark.webp" alt="Une console endormie : la limite du jour, le profil, le coucher, le réveil et le blocage des jeux restent modifiables" width="100%">
</picture>

</td>
<td width="50%">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/history-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/history-dark.webp" alt="Graphique de statistiques : temps de jeu moyen de deux comptes par semaine, sur six mois" width="100%">
</picture>

</td>
</tr>
</table>

<sub>Des captures réelles. Les prénoms et les jeux sont inventés.</sub>

## Fonctionnement

La console publie des documents JSON retenus et des événements sur le broker, et y lit des ordres retenus. L'intégration s'y abonne, construit les entités et publie les ordres. Une liste d'accès qui ne laisse que Home Assistant envoyer des ordres est dans [Sécuriser le broker](docs/broker-security.md) (en anglais).

## Développement

`scripts/dev.sh up` lance dans Docker un Home Assistant, un broker Mosquitto et des consoles simulées, avec l'intégration montée depuis la copie de travail. Mise en place et tests : [CONTRIBUTING.md](https://github.com/boreale-labs/boreale-ha/blob/main/CONTRIBUTING.md) (en anglais).

## Documentation

[Prise en main](docs/fr/getting-started.md) · [Fonctionnalités](docs/fr/features.md) · [Entités](docs/fr/entities.md) · [Actions, événements et automatisations](docs/fr/actions-and-events.md) · [Exemples et blueprints](docs/fr/examples.md) · [Limites, dépannage et désinstallation](docs/fr/troubleshooting.md) · [Sécuriser le broker](docs/broker-security.md) (en anglais)

## Contribuer

- Un problème : [Obtenir de l'aide](https://github.com/boreale-labs/boreale-ha/blob/main/.github/SUPPORT.md) (en anglais) ; un rapport de bug demande les diagnostics de la console.
- [CONTRIBUTING.md](https://github.com/boreale-labs/boreale-ha/blob/main/CONTRIBUTING.md) · [CHANGELOG.md](https://github.com/boreale-labs/boreale-ha/blob/main/CHANGELOG.md) · [CODE_OF_CONDUCT.md](https://github.com/boreale-labs/boreale-ha/blob/main/CODE_OF_CONDUCT.md) · [SECURITY.md](https://github.com/boreale-labs/boreale-ha/blob/main/SECURITY.md) (une faille s'y signale en privé, jamais dans un ticket public), tous en anglais.
- Soutenir PlayGuard : [GitHub Sponsors](https://github.com/sponsors/JigSawFr) ou [Ko-fi](https://ko-fi.com/jigsawfr).

## Comment c'est fait

[![Human-led, AI-assisted](https://raw.githubusercontent.com/boreale-labs/boreale/main/branding/badge-ai.svg)](https://boreale.dev/fr/how/?utm_source=github&utm_medium=readme)

Boréale pour Home Assistant est fait par [JigSawFr](https://github.com/JigSawFr),
ingénieur full stack qui fait tourner du logiciel en production depuis des
années, avec des assistants de code IA parmi ses outils.

- **Je décide** : l'architecture, le périmètre, ce qui sort et ce qui ne sort pas.
- **L'IA aide à écrire** : des premiers jets de code et de tests, la doc, les traductions.
- **Je relis tout** : chaque changement est lu, testé et signé avant d'arriver
  sur `main`.

L'intégration n'appelle elle-même aucun service d'IA. Si vous exposez les
entités d'une console à l'assistant de Home Assistant, elle lui propose ses
actions comme outils, avec l'assistant que vous avez choisi. Plus de détails
sur [boreale.dev](https://boreale.dev/fr/how/?utm_source=github&utm_medium=readme).

## Licence et crédits

**GPLv3** (voir [`LICENSE`](https://github.com/boreale-labs/boreale-ha/blob/main/LICENSE)), comme PlayGuard. Maintenu par [JigSawFr](https://github.com/JigSawFr).

<sub>Ni affilié à Nintendo ni au projet Home Assistant, ni approuvé par eux. Nintendo Switch est une marque de Nintendo.</sub>
