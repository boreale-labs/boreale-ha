<div align="center">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/banner-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/banner-dark.webp" alt="Boréale for Home Assistant: Nintendo Switch homebrews over MQTT" width="760">
</picture>

</div>

# Boréale for Home Assistant

A Home Assistant integration for [PlayGuard](https://github.com/boreale-labs/PlayGuard), the homebrew that manages a Nintendo Switch's parental controls. Each console becomes a device: play time, time left, limits, bedtime, extra time, block and unlock. It talks to the console through your own MQTT broker (`local_push`), with no cloud and no Nintendo account.

<!-- ha-marketplace:exclude-start -->
[![latest release](https://img.shields.io/github/v/release/boreale-labs/boreale-ha)](https://github.com/boreale-labs/boreale-ha/releases/latest)
[![status: early preview](https://img.shields.io/badge/status-early%20preview-orange.svg)](https://boreale.dev/?utm_source=github&utm_medium=readme)
[![validate](https://github.com/boreale-labs/boreale-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/boreale-labs/boreale-ha/actions/workflows/validate.yml)
[![quality scale: platinum](https://img.shields.io/badge/quality%20scale-platinum-a8b5c5.svg)](https://github.com/boreale-labs/boreale-ha/blob/main/custom_components/boreale/quality_scale.yaml)
[![license: GPLv3](https://img.shields.io/badge/license-GPLv3-blue.svg)](https://github.com/boreale-labs/boreale-ha/blob/main/LICENSE)

**English** · [Français](https://github.com/boreale-labs/boreale-ha/blob/main/README.fr.md)
<!-- ha-marketplace:exclude-end -->

[Getting started](docs/getting-started.md) · [Entities](docs/entities.md) · [Actions and events](docs/actions-and-events.md) · [ha.boreale.dev](https://ha.boreale.dev/?utm_source=github&utm_medium=readme)

> [!NOTE]
> **Early preview.** Entity names, actions and options can still change between versions; the [changelog](https://github.com/boreale-labs/boreale-ha/blob/main/CHANGELOG.md) says when.

## Requirements

- A Nintendo Switch running Atmosphère, with PlayGuard. On a Switch 2 (kaiHEN), only an experimental PlayGuard build exists.
- Home Assistant 2026.11 or newer, with its MQTT integration.
- An MQTT broker, 5.0 or 3.1.1, that both can reach (the Mosquitto app, for example).

PlayGuard also publishes Home Assistant's MQTT discovery by itself, so the console works without this integration. It replaces that device and adds what follows.

<!-- ha-marketplace:exclude-start -->
## Install

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=boreale-labs&repository=boreale-ha&category=integration)
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=boreale)

1. Open the repository with the first button, in the [Marketplace](https://www.home-assistant.io/integrations/marketplace/), and install it. Manual install: [Getting started](docs/getting-started.md).
2. In PlayGuard, *Console › Remote access*, enter the address of the same broker. For orders to apply with nobody at the console, set *Orders received* to *Carry them out at once*; the optional *Boréale agent* keeps the link up while PlayGuard is closed.
3. Add the console from *Settings › Devices & services › Discovered*.
<!-- ha-marketplace:exclude-end -->

## What it adds

- **Entities**: play time (console and each account), time left, game being played with its icon, limits, bedtime, profile, installed games, play sessions as a calendar, PlayGuard's updates. [List](docs/entities.md)
- **Long-term statistics**: every finished day, per game and per account, in the recorder. The console itself keeps 14 days.
- **Dashboard** *(from 0.11)*: a card per console with the time left, the day's games on a timeline and extra time buttons, the last seven days per account, each day's limit, a Pulka view and a household view for consoles linked in PlayGuard, with each person's time across them, generated from the consoles you added. The cards are also in the card picker. [Dashboard](docs/features.md#the-boréale-dashboard)
- **Actions**: `set_limits`, `add_bonus_time`, `apply_profile`, `stop_today`, `lock_now`, `get_play_time`… An order the console refuses fails with its reason. [Actions](docs/actions-and-events.md)
- **Queued orders**: while the console sleeps, the last values stay and an order waits on the broker until it wakes up.
- **Triggers, conditions and events**: game started or stopped, time running out, limit reached, order refused; Pulka's downloads *(from 0.11)*.
- **Assist**: intents for today's play time, extra time and Pulka's downloads.
- **Alerts** *(from 0.11)*: a notification on the phones you choose when time is almost up, when it is up and at bedtime, with a button for extra time. [Alerts](docs/features.md#alerts-on-your-phone)
- **Blueprints**: extra time when a chore is done, another limit on days off, evening and weekly summaries… [Examples](docs/examples.md)
- **Repairs, diagnostics and logbook**, with names left out of the diagnostics.
- 14 languages, with the console's own labels.

## Screenshots

The dashboard the integration adds, from version 0.11. Its cards also run in the browser, with made-up data, on [ha.boreale.dev](https://ha.boreale.dev/?utm_source=github&utm_medium=readme#live):

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-phone-light.webp">
  <source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-phone-dark.webp">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-tablet-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-tablet-dark.webp" alt="The Boréale dashboard with three consoles: 55 minutes left today in the living room with the day's games on a timeline and extra time buttons, a sleeping console, and Pulka's downloads" width="100%">
</picture>

Its *Week* and *Rules* views:

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-views-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/dashboard-views-dark.webp" alt="The Week card: seven days of play against the limits and the games played; the Rules card: the limit of each day of the week, bedtime and profile" width="100%">
</picture>

The entities on Home Assistant's standard cards:

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/dashboard-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/dashboard-dark.webp" alt="A dashboard with two consoles: game being played, play time, time left on a gauge, extra time buttons, bedtime" width="100%">
</picture>

<table>
<tr>
<td width="50%">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/rules-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/rules-dark.webp" alt="A sleeping console: today's limit, profile, bedtime, wake-up time and block all games stay editable" width="100%">
</picture>

</td>
<td width="50%">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/history-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/history-dark.webp" alt="Statistics graph: average play time of two accounts per week, over six months" width="100%">
</picture>

</td>
</tr>
</table>

<sub>Real captures. Names and games are made up.</sub>

## How it works

The console publishes retained JSON documents and events on the broker, and reads retained orders from it. The integration subscribes, builds the entities and publishes the orders. An access list that lets only Home Assistant send orders is in [Securing the broker](docs/broker-security.md).

## Development

`scripts/dev.sh up` starts Home Assistant, a Mosquitto broker and simulated consoles in Docker, with the integration mounted from the working tree. Setup and tests: [CONTRIBUTING.md](https://github.com/boreale-labs/boreale-ha/blob/main/CONTRIBUTING.md).

## Documentation

[Getting started](docs/getting-started.md) · [Features](docs/features.md) · [Entities](docs/entities.md) · [Actions, events and automations](docs/actions-and-events.md) · [Examples and blueprints](docs/examples.md) · [Limits, troubleshooting and removal](docs/troubleshooting.md) · [Securing the broker](docs/broker-security.md)

## Contributing

- A problem: [Getting help](https://github.com/boreale-labs/boreale-ha/blob/main/.github/SUPPORT.md); a bug report wants the console's diagnostics.
- [CONTRIBUTING.md](https://github.com/boreale-labs/boreale-ha/blob/main/CONTRIBUTING.md) · [CHANGELOG.md](https://github.com/boreale-labs/boreale-ha/blob/main/CHANGELOG.md) · [CODE_OF_CONDUCT.md](https://github.com/boreale-labs/boreale-ha/blob/main/CODE_OF_CONDUCT.md) · [SECURITY.md](https://github.com/boreale-labs/boreale-ha/blob/main/SECURITY.md) (a security problem goes there, privately, never in a public issue).
- Support PlayGuard: [GitHub Sponsors](https://github.com/sponsors/JigSawFr) or [Ko-fi](https://ko-fi.com/jigsawfr).

## How it's made

[![Human-led, AI-assisted](https://raw.githubusercontent.com/boreale-labs/boreale/main/branding/badge-ai.svg)](https://boreale.dev/how/?utm_source=github&utm_medium=readme)

Boréale for Home Assistant is built by [JigSawFr](https://github.com/JigSawFr), a full-stack
engineer who has shipped production software for years, with AI coding
assistants as part of the toolbox.

- **I decide**: architecture, scope, what ships and what doesn't.
- **AI helps write**: first drafts of code and tests, docs, and the translations.
- **I review everything**: every change is read, tested and signed before it reaches
  `main`.

The integration calls no AI service itself. If you expose a console's entities to Home Assistant's assistant, it offers its actions as tools to the assistant you chose. More on [boreale.dev](https://boreale.dev/how/?utm_source=github&utm_medium=readme).

## License and credits

**GPLv3** (see [`LICENSE`](https://github.com/boreale-labs/boreale-ha/blob/main/LICENSE)), as PlayGuard. Maintained by [JigSawFr](https://github.com/JigSawFr).

<sub>Not affiliated with or endorsed by Nintendo or the Home Assistant project. Nintendo Switch is a trademark of Nintendo.</sub>
