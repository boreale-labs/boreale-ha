# The website

<https://ha.boreale.dev/>: what Boréale for Home Assistant does, how to
install it and what each of its repairs means, in the consoles' fifteen
languages, as Boréale's other sites: English at the root, each other
one in its folder (`/fr/`, `/fr-ca/`, `/de/` … `/zh-hant/`).

What Boréale's sites share is `library/boreale-site`, a submodule
(`boreale-labs/boreale-site`, its README): the languages, the brand's colours and
fonts (`boreale.css`), the landscape (`landscape.css` and
`boreale_site/landscape.py`: the night and the dawn over the lake, one for each
theme, the header with the menu of Boréale's sites, this site under
*Integrations*, and the language menu, the buttons, the sections and their
pieces, the footer; its rules are in `docs/design.md`), the marks, the rules for links out (no referrer; `utm_source=ha` on the links to
our other sites only), the Content-Security-Policy's checks and the audience
count (Umami Cloud, without cookie, from `ha.boreale.dev` only: `umami.js`, which
sends each page seen and what is done on it by name: [boreale-site's reference](https://github.com/boreale-labs/boreale-site/blob/main/docs/reference.md#what-a-visitor-does)).
A change to one of them is made there; Dependabot then moves the submodule
here. After a clone: `git submodule update --init`.

## How it is made

`python3 tools/build_site.py <out-dir>` (Python 3, nothing to install):

- `template.html`: the page around the content; its sky, header and footer are
  written by boreale-site's `landscape` (`header()` and `footer()` in
  `build_site.py` give them this site's links): the site's wordmark, *Boréale
  for HA*, opening the menu of Boréale's sites, the home page's sections,
  GitHub, the languages and *Add*.
  `hero.html`: the home page's first screen, over this site's place, a house cut
  open on the shore, a console lit in two of its rooms and a line from each to
  Home Assistant under the roof (`tools/site_place.py`, its colours in
  `site.css`).
  `home.html`: what it needs, then a promise and its proof each time: more time
  from the phone (the dashboard, on a computer and on a phone), the integration's
  own cards to try (below), the order that
  waits (the rules of a console that sleeps), the years kept (the history), the
  evening's automations (each one's import, by My Home Assistant); what else it
  does, the questions (those that decide, answered in plain sight: `ANSWERS` in
  `build_site.py`), then the three steps of the install, by night. Under nine
  screens of a phone in each language: what is added has to make room.
  `inner.html`: the title of the other pages.
  `repairs.html`: `repairs/`, one section per repair the integration raises,
  written by the build from the integration's own translations
  (`custom_components/boreale/translations/`, placeholders given example
  values), so the page and Home Assistant say the same; each repair's
  `learn_more_url` (`docs.py`) leads to `repairs/#<its translation key>`, in
  Home Assistant's language. A new repair needs its `learn_more_url`
  (`tests/test_docs.py` checks);
  `legal.html`: `legal/`, the privacy and legal notice, written in French
  (each other language says it is a translation); `lost.html`: `404.html`.
- `i18n/<language>.json`: each `{{key}}`'s text, English in `en-US.json`.
  The texts every site has (the menu of Boréale's sites, the language
  button) are boreale-site's, never repeated here: the build stops if one
  is.
- `assets/live.js` and `assets/live-data.js`: the dashboard's cards, live. The build
  copies them from `custom_components/boreale/www/` into `assets/cards/`; `live.js`
  gives them the few calls of Home Assistant they make, `live-data.js` a console of
  invented data, where it is always the afternoon and an order changes the evening.
  They are fetched when a visitor comes near them, send nothing, and hold to the page's
  Content-Security-Policy (`browser/test_site.py`, `tests/js/live.test.mjs`).
- What the latest release does not have yet is said to be *in the next
  version*: `BRIDGE_SINCE` in `build_site.py` is the version that brings the
  Lantern bridge, and the page changes by itself once it is out. The oldest
  Home Assistant it takes is read in the latest release's `hacs.json`.
- The integration's latest release, under the hero's buttons (its version and
  date, leading to its notes) and in the menu, comes from GitHub's API; the other projects' from boreale.dev's
  `versions.json`. `SITE_OFFLINE=1` builds without them; `GITHUB_TOKEN`
  lifts the API's anonymous limit; `SITE_URL` is the site's address.
- `assets/`: this site's own, `site.css` (the house, the evening's
  automations, the reading pages), `shots/` (below), the icons (`favicon.svg`, the mark; the PNGs and `favicon.ico`), from Boréale's brand kit (`branding/ha/` in
  boreale-labs/boreale, copied by its `tools/sync_branding.py`), and
  `social/`, the picture of a shared link in each language: `python3
  library/boreale-site/tools/share_images.py build site/assets/social`
  (Playwright for Python, and the package `fonts-noto-cjk`) draws them from the
  built home pages, again when the house or the title changes. boreale-site's assets (`landscape.css` and `chrome.js` among them) are copied
  beside them at the build; one of them here too stops it.
- `assets/shots/<language>/`: a real Home Assistant with this integration, in
  each language and both themes, on a computer and on a phone.
  `python3 tools/capture_home_assistant.py site/assets/shots` takes them again:
  it starts Mosquitto and Home Assistant, plays two consoles
  (`tools/fake_agent.py`, invented names and games) and photographs three
  dashboards. What it needs is at its top. Take them again when an entity they
  show changes name or look; their sizes are in `build_site.py`.
- No contact address: the contact is the repository's issues, a security
  flaw its private advisories (`.well-known/security.txt`).

## Checks

- `python3 tools/check_site.py <site>`: boreale-site's checks
  (`boreale_site.check`: no `{{key}}` left, every link and anchor leads
  somewhere, the links out follow the rules, nothing the
  Content-Security-Policy blocks, the tracker on every page, no e-mail
  address) and its catalogs' (the same keys as `en-US.json`, none empty),
  then this site's own (`sitemap.xml`, the manifest's icons).
- `library/boreale-site/tools/site_layout.py <site>` (Playwright for
  Python): every page on phones, a tablet and a desktop, and axe-core against
  WCAG 2.2 AA (`SITE_AXE=<axe.min.js>`).

## Publishing

`.github/workflows/site.yml` builds and checks the site for each pull request
and for main, publishes main's on GitHub Pages, and builds again once a day
(published only when it differs from the site served, by `build.sha256`).

Once, in the repository's settings: *Pages › Build and deployment › Source:
GitHub Actions*, then *Custom domain: ha.boreale.dev* and *Enforce HTTPS*.
The `ha` record at the registrar is a `CNAME` to `jigsawfr.github.io`.
