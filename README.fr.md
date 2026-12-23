<div align="center">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/banner-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/banner-dark.webp" alt="Boréale pour Home Assistant" width="100%">
</picture>

### Boréale pour Home Assistant — Vos homebrews Switch, à la maison

Le temps de jeu de votre Switch, dans Home Assistant.<br>Sans compte Nintendo, sur votre réseau.

<!-- ha-marketplace:exclude-start -->
[![latest release](https://img.shields.io/github/v/release/boreale-labs/boreale-ha)](https://github.com/boreale-labs/boreale-ha/releases/latest)
[![status: early preview](https://img.shields.io/badge/status-early%20preview-orange.svg)](https://boreale.dev/?utm_source=github&utm_medium=readme)
[![license: GPLv3](https://img.shields.io/badge/license-GPLv3-blue.svg)](https://github.com/boreale-labs/boreale-ha/blob/main/LICENSE)

[English](https://github.com/boreale-labs/boreale-ha/blob/main/README.md) · **Français**

[![Ouvrez votre instance Home Assistant et ouvrez un dépôt dans la Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=boreale-labs&repository=boreale-ha&category=integration)
[![Ouvrez votre instance Home Assistant et commencez à configurer une nouvelle intégration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=boreale)
<!-- ha-marketplace:exclude-end -->

[**Installer**](#trois-étapes) ·
[**Automatisations&nbsp;prêtes**](docs/fr/examples.md) ·
[**Documentation**](#documentation) ·
[**ha.boreale.dev**](https://ha.boreale.dev/fr/?utm_source=github&utm_medium=readme)

</div>

> [!NOTE]
> **Aperçu (*early preview*).** Il faut une Nintendo Switch avec Atmosphère et [PlayGuard](https://github.com/boreale-labs/PlayGuard), Home Assistant 2026.10 ou plus récent, et un broker MQTT. La Switch 2 n'est pas prise en charge. Des noms, des actions et des options peuvent encore changer ; le [journal des versions](https://github.com/boreale-labs/boreale-ha/blob/main/CHANGELOG.md) (en anglais) dit quand.

## Quinze minutes de plus, depuis votre téléphone

Voyez à quoi ils jouent et combien de temps il reste. Un appui ajoute du temps à la limite du jour ; l'heure du coucher ne bouge pas.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/dashboard-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/dashboard-dark.webp" alt="Un tableau de bord Home Assistant avec deux consoles, au salon et dans la chambre des enfants : le jeu en cours, le temps de jeu du jour, le temps restant sur une jauge, des boutons pour donner du temps, et l'heure du coucher" width="100%">
</picture>

<sub>Des cartes de Home Assistant, sur un tableau de bord que vous composez, avec des prénoms et des jeux inventés.</sub>

## La console dort, votre ordre attend

<table>
<tr>
<td width="50%">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/rules-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/rules-dark.webp" alt="Les règles d'une console endormie dans Home Assistant : la limite du jour, le profil, le coucher, le réveil et le blocage de tous les jeux restent modifiables" width="100%">
</picture>

</td>
<td width="50%">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/history-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/fr/history-dark.webp" alt="Un graphique de Home Assistant : le temps de jeu moyen de deux enfants, semaine par semaine, sur six mois" width="100%">
</picture>

</td>
</tr>
</table>

- **Les règles, quand vous y pensez.** Changez la limite du jour, le coucher ou le profil. Votre broker garde l'ordre jusqu'au réveil de la console.
- **Quatorze jours sur la console, des années ici.** Home Assistant garde chaque jour terminé, pour chaque jeu et chaque utilisateur de la console.
- **Des automatisations sans rien écrire.** Temps presque écoulé, encore en jeu après le coucher, résumé du soir : [importez un blueprint](docs/fr/examples.md), puis choisissez la console et le téléphone. Leurs messages sont en anglais, à vous de les changer.
- **Ses propres déclencheurs et conditions.** Un jeu commence, le temps est écoulé, un ordre est refusé : choisissez-les dans l'éditeur. [Actions et événements](docs/fr/actions-and-events.md)
- **À la voix ou au clavier.** Demandez à Assist combien de temps ils ont joué aujourd'hui, ou faites-lui donner du temps.
- **Votre réseau seulement.** La console parle à votre broker, sans cloud entre les deux. [Sécuriser le broker](docs/broker-security.md) (en anglais)

## Trois étapes

1. **Installez-la.** <!-- ha-marketplace:exclude-start -->Le premier bouton en haut de cette page l'ouvre dans la [Marketplace](https://www.home-assistant.io/integrations/marketplace/) de votre Home Assistant (2026.11 ou plus récent), qui demande une fois un compte GitHub. Avant cette version, ou à la main : [Prise en main](docs/fr/getting-started.md).<!-- ha-marketplace:exclude-end -->
2. **Reliez la console.** Dans PlayGuard, *Console › Accès à distance*, entrez le même broker que celui de Home Assistant. Pour que les ordres s'appliquent sans personne devant la console, réglez *Ordres reçus* sur *Les exécuter aussitôt* et installez l'*agent Boréale*.
3. **Ajoutez-la.** La console apparaît dans *Paramètres › Appareils et services › Découvertes*. Il n'y a rien à taper.

Pas de console sous la main ? `scripts/dev.sh up` lance dans Docker un Home Assistant, un broker et des consoles simulées : voir [CONTRIBUTING.md](https://github.com/boreale-labs/boreale-ha/blob/main/CONTRIBUTING.md) (en anglais).

## Documentation

- [Prise en main](docs/fr/getting-started.md) : appareils, ce qu'il faut, installation, configuration, options.
- [Fonctionnalités en détail](docs/fr/features.md) · [Entités](docs/fr/entities.md) · [Actions, événements et automatisations](docs/fr/actions-and-events.md).
- [Exemples et blueprints](docs/fr/examples.md) · [Limites, dépannage et désinstallation](docs/fr/troubleshooting.md).
- Sur [ha.boreale.dev](https://ha.boreale.dev/fr/?utm_source=github&utm_medium=readme) : la même prise en main en quinze langues. L'intégration, elle, en parle quatorze, avec les libellés de la console.

## Contribuer

<!-- ha-marketplace:exclude-start -->
[![validate](https://github.com/boreale-labs/boreale-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/boreale-labs/boreale-ha/actions/workflows/validate.yml)
[![quality scale: platinum](https://img.shields.io/badge/quality%20scale-platinum-a8b5c5.svg)](https://github.com/boreale-labs/boreale-ha/blob/main/custom_components/boreale/quality_scale.yaml)
<!-- ha-marketplace:exclude-end -->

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
