# Features in detail

Back to the [README](../README.md).

## ✨ Features

The console works with Home Assistant **without** this integration: it
publishes Home Assistant's MQTT discovery itself. The integration adds:

- **Found by itself**: every console that publishes on the broker is offered
  for set-up, no id to type.
- **The same entities** as the console's own MQTT device (names, units,
  options), replacing it (no duplicates; turn it back on in the options),
  plus **Online**, **Agent running**, **Last seen**, **Play time last 7 days**,
  **Play ends**, **Activity**, **Homebrews**, **Forwarders** and **Homebrew
  notifications**, the **Play sessions** calendar, the **Current app icon**, the **Console** media player and a **PlayGuard** update
  entity (the console's version against PlayGuard's latest release).
- **Game names** on *Now playing*, and each game's time today and over the last 7 days as
  attributes; every game on *Games installed* (`games`), with its play time:
  one entity for the games, not one per game.
- **Each account's play time** (each child's): a sensor for today and one
  for the last 7 days per account, named after the account on the console, and
  both as attributes of the console's play time.
- **Long-term statistics**: every finished day's total, each game's and each
  account's, imported into the recorder (`playguard:<console id>_play_time`,
  `playguard:<console id>_game_<application id>`,
  `playguard:<console id>_account_<account id>`), for months of history in a
  *Statistics graph* card.
- **Orders while the console sleeps**: its entities keep their last values
  (*Online* says it is gone), and a change made to a control or an action
  waits on the broker and is carried out when the console wakes up.
  An order that adds or presses (extra time, no more play today, lock now,
  sync now, export a report) says when it was sent: if it waited longer than
  the agent's delay (30 minutes by default, `order_ttl_min` in its
  `sync.conf`), the agent drops it and the integration says so (*the order
  waited too long and was dropped*; or, when the console's clock is unset or
  behind the time the order was sent, *the console does not know the time yet* or
  *its clock is behind*: check its date and time). Settings (limits, bedtime, switches,
  profile) and unlocking stay retained as long as they stand.
- **Actions**: `set_limits`, `update_daily_restrictions`, `add_bonus_time`, `apply_profile`, `stop_today`,
  `lock_now`, `sync_now`, `request_report`, `get_play_time`.
- An **event entity** for every order handled (applied, refused with the
  reason, waiting for PlayGuard's confirmation), for automations.
- **Triggers and conditions** of its own in the automation editor: a game
  started or stopped, time running out, games blocked, an order refused; a
  game played, the limit reached, parental controls on. With Pulka: a
  download finished or failed, the queue emptied.
- **Assist and AI assistants**: today's play time, extra time, no more play
  today, by voice or chat; `get_play_time` returns the day's or the week's
  play time to a script.
- An order the console would refuse (read-only mode, orders off, timer writes
  not allowed) is refused here, with the reason.
- **The console's answer**: an order the console refuses makes its action
  fail, with the console's reason. A notification and a repair follow an order
  from the moment it is sent: waiting, applied, refused or expired
  ([details](actions-and-events.md#what-becomes-of-an-order)).
- **In 14 languages**: English, French, German, Spanish (Spain and Latin
  America), Italian, Japanese, Korean, Dutch, Portuguese (Portugal and Brazil),
  Russian, Chinese (Simplified and Traditional), with the console's own labels.
- **Repairs** when you need to act (a setting on the console that refuses
  the orders included; each one links to its [explanation](https://ha.boreale.dev/repairs/), in Home Assistant's language; they belong to their console's entry, so a reload does not make them disappear and come back, an ignored one stays ignored until the problem is gone, and they are hidden while the entry is disabled and removed with it), **diagnostics** with the console's last state and its
  last diagnostic report, Pulka's state when it is announced, names left out (on the entry and on the device), and
  the console's events and Pulka's in the **logbook**.
- **[Alerts](#alerts-on-your-phone)** on the parents' phones when play time runs
  out, with a button for extra time.
- **Blueprints**, ready-made automations: time is up or almost up with extra
  time from the notification, extra time when a helper turns on, a bedtime
  reminder, still playing after bedtime, an evening and a weekly summary.

## Alerts on your phone

*From version 0.11.* Choose the phones when you add the console, or later in
*Settings › Devices & services › Boréale › ⚙ (Configure) › Alerts on your phone*:
no automation to write, and the messages are in Home Assistant's language. The phones
need the Home Assistant app, with its notifications allowed.

- **Time is almost up**: 10 minutes (or what you set) before the day's limit or bedtime,
  whichever comes first, with the game and the time play ends.
- **Time is up**: the day's limit blocks the game being played.
- **Bedtime**: it blocks the game being played, or a game is still on two minutes later (when
  the console only warns, or its play timer is off).
- **A linked console is out of reach**: a console linked to this one in PlayGuard left the
  network or sleeps, so its offline buffer is set aside and the household's count may be off
  until it is back (see [Common play time](entities.md)). It has its own notification, one
  per lost console, which goes away when the console is back. Offered with the other alerts;
  an entry whose alerts were chosen before does not have it until you tick it.

When the day's limit is what ends play, the notification has a **button for extra time**
(+15 min, or what you set). The phone asks to be unlocked first, and the answer takes the
notification's place: the new time play ends, or why the console refused. The button is not
there when the console does not take extra time from Home Assistant (*Orders may change the
play timer* is off, for example); the alerts' screen says so. It gives time once, and for an
hour.

Each console has one notification on a phone: a new one replaces the last, and it goes
away when it is no longer true (time given from the console, a game back in the morning).
Nothing is sent when nobody plays. Tapping it opens the Boréale dashboard, if you have one.

## A child asks for more time

*From version 0.11, with a PlayGuard that has time requests (not released yet).*

**First, on the console:** a parent turns *Time requests* on in PlayGuard, behind the PIN.
It is off by default, and nothing works without it. Extra time also needs *Orders may
change the play timer*.

The child then asks from PlayGuard's child view. Home Assistant gets the `time_requested`
event and trigger, and a *Time request* sensor (waiting, granted, declined, expired). Answer
with the `boreale.answer_time_request` action, or import the
[blueprint](examples.md#-blueprints) that sends a notification with a button to give the
time and one to decline. One request waits at a time, for 30 minutes.

The answer applies without a confirmation on the console, even under *Ask on the console*.
One exception: with a public broker without TLS, the console still asks. Under *Off*, every
order is refused.

## The Boréale dashboard

*From version 0.11.* *Settings › Dashboards › Add dashboard › Boréale*: nothing to
install, nothing to write. It shows every console you added, and each new one by itself.

- **Today**, for a console with PlayGuard: the time left, the game being played, the day's
  games on the clock, when play ends and bedtime. The light stands as high as the time
  left and sets when play ends.
- **More time** (+15 min, +30 min, +1 h) and **Done for today**: a first press shows what it
  changes, a second one sends it. A console that sleeps gets it when it wakes up: extra time
  waits as long as [the agent keeps it](#-features).
- **Week**, for a console with PlayGuard: the last seven days, each one's limit as a dotted
  line and what went over it in amber. A day pressed shows its games; a name, that account's
  play time. PlayGuard keeps no older limits: past days are drawn against today's settings.
- **Rules**: the limit of each day of the week. Press a day, choose a limit in steps of 15
  minutes or *No limit*, check what changes, then send it. Until the console has it, the
  day stays dotted with the value it will take, also after a restart of Home Assistant
  and for an order sent from elsewhere; a value that would stop today's play says so first.
  Bedtime and the profile open the entity that sets them.
- **Pulka**: the downloads coming home, the game on its way, the space left, *Pause* and *Resume*, then the
  last four games that came in the last seven days (those of today wait as parcels at the door). A game
  that could not be downloaded is named, with the reason. An older Pulka gives neither the game on its
  way nor the reason, and its paused downloads are resumed on the console. Beside PlayGuard's
  day, its card shows while Pulka is open. The games from before a restart of Home Assistant come
  from its history of *Pulka events*.
- **The Pulka view**, when a console has Pulka: one card per console, there while Pulka is closed too, with up to
  twelve games of the last seven days and how many came in all. In a dashboard of your own, `full: true` on
  `custom:boreale-pulka` gives the same card.

- **Household**, when consoles are linked in PlayGuard and share their play-time settings and each day's limit
  ([Common play time](entities.md)): one card for each group of linked consoles. The common time
  left, what the household played of the common limit, and each console's part of it: its house on
  the shore, lit while the console is there, its minutes today, the game on and, under **Who played**,
  each person's time on all the consoles together, today or over seven days, in the consoles' colours, from
  the accounts matched in PlayGuard ([Each person's time](entities.md)). Accounts not matched yet are shown
  apart, each on its console. A console out of reach is named, with the
  minutes the others keep for it; settings in conflict and a limit a console has not written yet
  are said as well. **Extra time for everyone** (+15, +30 or +1 h: a first press shows it, a second
  gives it) and the **offline buffer** are set from the card, for the whole group: the order goes to
  one console and the others follow. When that console asks before carrying orders out, the card says on
  which console each change is to be confirmed, then whether it was accepted, refused or expired. The day's limit is each console's rules': change it in the
  *Rules* view of any of them, and it applies to all. Nothing is worked out in Home Assistant: the card says what the console of the
  card tells, or another one of its group while that one sleeps. The day of a linked console also
  says what the household played.

![The Household card: 45 minutes of common time left, two houses on the shore, who played (Léa's time on both consoles, Tom's two accounts not matched yet), each console's part of the day, the common limit and the offline buffer](../.github/readme/dashboard-household-dark.webp)

It is drawn as a landscape, light or dark as your theme. *Edit dashboard* offers **Theme
colours** instead, for a theme of your own.

**The holidays** dress the landscape on their days, those of your language, as on
[boreale.dev](https://boreale.dev): snow and a lit tree in December, eggs and trees in flower at
Easter, carps on their pole for Children's Day in Japanese. Nothing is loaded from outside, and the
time and the games stay where they are. To keep the landscape the same all year, choose so in *Edit
dashboard*. `?day=2027-10-31` at the end of the dashboard's address shows it as on that day.

Who presses: anybody whose Home Assistant account may control the console's entities. A
child with an account can give themselves more time: keep the dashboard for administrators
(*Administrators only*, in its settings), or give that account read-only rights, and the
buttons go. [The actions](actions-and-events.md#-actions) refuse such an account too.

![The Week and Rules cards: seven days of play with the limits and two games, and the limit of each day of the week](../.github/readme/dashboard-views-dark.webp)

The cards also go in a dashboard of yours. `device_id` is the console's (without it, the
first one), `look: theme` and `feasts: false` (no holidays) are optional:

```yaml
type: custom:boreale-today      # or custom:boreale-week, custom:boreale-rules, custom:boreale-pulka, custom:boreale-household
device_id: 0123456789abcdef0123456789abcdef
```

The card picker lists them with a preview. A whole section, with the cards that suit the
console, goes in a view of type *Sections*:

```yaml
strategy:
  type: custom:boreale-console
  device_id: 0123456789abcdef0123456789abcdef
```

They read the console's documents, not its entities: renaming or disabling an entity does
not change them. The exceptions are the bedtime and profile buttons of *Rules*, which open their
entities, and Pulka's: *Pause downloads* presses its button, and the
card beside PlayGuard's day follows *Download progress*. Your existing dashboards and
automations stay as they are.
