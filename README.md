<div align="center">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/banner-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/.github/readme/banner-dark.webp" alt="Boréale for Home Assistant: your Switch joins the house" width="100%">
</picture>

### Boréale for Home Assistant — Your Switch homebrews, at home

Your Switch's play time, in Home Assistant.<br>No Nintendo account, on your own network.

<!-- ha-marketplace:exclude-start -->
[![latest release](https://img.shields.io/github/v/release/boreale-labs/boreale-ha)](https://github.com/boreale-labs/boreale-ha/releases/latest)
[![status: early preview](https://img.shields.io/badge/status-early%20preview-orange.svg)](https://boreale.dev/?utm_source=github&utm_medium=readme)
[![license: GPLv3](https://img.shields.io/badge/license-GPLv3-blue.svg)](https://github.com/boreale-labs/boreale-ha/blob/main/LICENSE)

**English** · [Français](https://github.com/boreale-labs/boreale-ha/blob/main/README.fr.md)

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=boreale-labs&repository=boreale-ha&category=integration)
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=boreale)
<!-- ha-marketplace:exclude-end -->

[**Install**](#three-steps) ·
[**Ready-made&nbsp;automations**](docs/examples.md) ·
[**Documentation**](#documentation) ·
[**ha.boreale.dev**](https://ha.boreale.dev/?utm_source=github&utm_medium=readme)

</div>

> [!NOTE]
> **Early preview.** It needs a Nintendo Switch with Atmosphère and [PlayGuard](https://github.com/boreale-labs/PlayGuard), Home Assistant 2026.10 or newer, and an MQTT broker. The Switch 2 is not supported. Names, actions and options can still change; the [changelog](https://github.com/boreale-labs/boreale-ha/blob/main/CHANGELOG.md) says when.

## Fifteen more minutes, from your phone

See what they play and how long is left. One tap adds time to today's limit; bedtime does not move.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/dashboard-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/dashboard-dark.webp" alt="A Home Assistant dashboard with two consoles, in the living room and the children's bedroom: the game being played, today's play time, the time left on a gauge, buttons for more time, and bedtime" width="100%">
</picture>

<sub>Home Assistant's own cards, on a dashboard you make, with invented names and games.</sub>

## The console sleeps, your order waits

<table>
<tr>
<td width="50%">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/rules-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/rules-dark.webp" alt="A sleeping console's rules in Home Assistant: today's limit, the profile, bedtime, wake-up time and the switch that blocks all games can still be changed" width="100%">
</picture>

</td>
<td width="50%">

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/history-light.webp">
  <img src="https://raw.githubusercontent.com/boreale-labs/boreale-ha/main/site/assets/shots/en-us/history-dark.webp" alt="A Home Assistant chart of two children's average play time, week by week over six months" width="100%">
</picture>

</td>
</tr>
</table>

- **Rules, whenever you think of them.** Change today's limit, bedtime or the profile. Your broker keeps the order until the console wakes up.
- **Fourteen days on the console, years here.** Home Assistant keeps every finished day, for each game and each user of the console.
- **Automations with nothing to write.** Time is almost up, still playing after bedtime, the evening's summary: [import a blueprint](docs/examples.md), then choose the console and the phone.
- **Its own triggers and conditions.** A game starts, time runs out, an order is refused: pick them in the editor. [Actions and events](docs/actions-and-events.md)
- **By voice or chat.** Ask Assist how long they played today, or have it give more time.
- **Your network only.** The console talks to your broker, with no cloud in between. [Securing the broker](docs/broker-security.md)

## Three steps

1. **Install it.** <!-- ha-marketplace:exclude-start -->The first button at the top of this page opens it in your Home Assistant's [Marketplace](https://www.home-assistant.io/integrations/marketplace/) (Home Assistant 2026.11 or newer), which asks once for a GitHub account. Before that version, or by hand: [Getting started](docs/getting-started.md).<!-- ha-marketplace:exclude-end -->
2. **Connect the console.** In PlayGuard, *Console › Remote access*, enter the same broker as Home Assistant's. For orders to apply with nobody at the console, set *Orders received* to *Carry them out at once* and install the *Boréale agent*.
3. **Add it.** The console shows up in *Settings › Devices & services › Discovered*. There is nothing to type.

No console at hand? `scripts/dev.sh up` starts a Home Assistant, a broker and simulated consoles in Docker: see [CONTRIBUTING.md](https://github.com/boreale-labs/boreale-ha/blob/main/CONTRIBUTING.md).

## Documentation

- [Getting started](docs/getting-started.md): devices, what it needs, installation, set-up, options.
- [Features in detail](docs/features.md) · [Entities](docs/entities.md) · [Actions, events and automations](docs/actions-and-events.md).
- [Examples and blueprints](docs/examples.md) · [Limits, troubleshooting and removal](docs/troubleshooting.md).
- On [ha.boreale.dev](https://ha.boreale.dev/?utm_source=github&utm_medium=readme): the same start in fifteen languages. The integration itself speaks fourteen, with the console's own labels.

## Contributing

<!-- ha-marketplace:exclude-start -->
[![validate](https://github.com/boreale-labs/boreale-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/boreale-labs/boreale-ha/actions/workflows/validate.yml)
[![quality scale: platinum](https://img.shields.io/badge/quality%20scale-platinum-a8b5c5.svg)](https://github.com/boreale-labs/boreale-ha/blob/main/custom_components/boreale/quality_scale.yaml)
<!-- ha-marketplace:exclude-end -->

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
