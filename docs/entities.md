# Entities

Back to the [README](../README.md).

## 🧩 Entities

One device per console, named after the console (*Name in Home Assistant*
in PlayGuard): the console as Nintendo names it, its model and model number
(*Nintendo Switch – OLED Model*, HEG-001) and the system it runs as its
software (*23.0.1 · Atmosphère 1.12.1*). *Config* and
*diagnostic* entities are in their own sections of the device page and out of
the default dashboards. While the console is offline, its entities keep their
last values (*Online* says it is offline); with the option *Keep the last
values while the console sleeps* off, all but *Online* are unavailable.
When Home Assistant itself loses the broker, *Online* is unavailable: whether
the console is there is not known.

What few dashboards need is **disabled by default** (marked so below): turn one on from the device page (*… entities
not shown*), and the entry reloads with it.

¹ *On a new console*: from 0.11, a console added to Home
Assistant gets a shorter device page, with the play time and its controls first.
A console added before keeps its entities as they were: on, in the same
section, under the same ids. Only some displayed names changed.

**Binary sensors**

| Entity | What it says | Notes |
|---|---|---|
| Parental controls set up | Parental controls are set on the console. | off on a new console¹ |
| Companion app linked | Nintendo's phone app is linked to the console. | off on a new console¹ |
| Play timer | The daily play-time limit is on. | off on a new console¹ |
| Playing blocked | The play timer blocks games: today's limit is reached, or it is bedtime. | its `reason`: `limit` or `bedtime` |
| PIN set | A PIN is set. | diagnostic |
| Network clock accurate | The console's clock is set from the network. | diagnostic, disabled by default |
| Online | The console is on the broker now (off: asleep, off, out of reach). | diagnostic, this integration's |
| Agent running | PlayGuard's agent keeps the link up (off while the console is offline: it sleeps with it). | diagnostic, disabled by default, this integration's |

**Lock**: *Parental controls*, locked while they are in effect. Unlock it to
unlock them for now with the PIN PlayGuard keeps (it needs *Orders may change
the play timer*); lock it to turn them back on, always allowed.

**Sensors** (minutes; the week and all time are shown in hours)

| Entity | What it says | Notes |
|---|---|---|
| Play time today | Today's play time from the play log (every game, with or without a limit), with each game's minutes (`games`) and each account's (`accounts`). | daily total, back to 0 at midnight; `accounts` is none until PlayGuard or its agent has read the time per account |
| Play time today (play timer) | Today's play time, as the play timer counts it (only while a limit is set); the play log's while the timer is off. | daily total, disabled by default |
| Play time left | What is left of today's limit. | *Not applicable* with no limit today, *Not activated* with the play timer off (*Paused (unlocked)* during a temporary unlock) |
| Extra time today | Extra time granted today. | *Not applicable* with no limit today, *Not activated* with the play timer off (*Paused (unlocked)* during a temporary unlock), off on a new console¹ |
| Play time last 7 days | The last 7 days, with each day's (`days`), each game's (`games`) and each account's (`accounts`) minutes. | this integration's; once PlayGuard or its agent has published play time |
| Play ends | While a game is played, when play has to stop: the end of today's limit or bedtime, whichever comes first (attribute `ends_by`: `limit` or `bedtime`). For a countdown on a dashboard, a watch or a Live Activity. | this integration's; *Not activated* with the play timer off, *Not applicable* when no game is played, when games are already blocked, or with neither a limit nor bedtime |
| Time request | A child's request for more time: waiting, granted, declined or expired (attributes `request_id`, `minutes`, `granted_minutes`, `expires`). Created at the first request; see [A child asks for more time](features.md#a-child-asks-for-more-time). | this integration's |
| *Account*'s play time today, *Account*'s play time last 7 days | One pair per user account, created as the console speaks of it (its name, or its play time), under its name; an account whose name has not come after a minute gets the start of its id instead. Minutes, the week's shown in hours. | this integration's; unknown when nobody's time was read. With a homebrew given to the account in PlayGuard (*Activity › Who plays the homebrews*), its time is in; given to someone else, today's time goes down and Home Assistant's statistics follow |
| Next break | When the next eye-care break is due: the console asks for one after the *Break interval* of continuous play (needs the Boréale agent, with breaks set up in PlayGuard). | *Not activated* without breaks (interval 0); *Not applicable* when no break is armed (nobody is playing) |
| Weekly limit: played, Weekly limit: left | What the week's limit has counted since the week began, and what is left of it, in minutes (the week begins on the day set in PlayGuard). | *Not activated* without a weekly limit (budget 0); unknown while the agent has not yet read the week |
| Last seen | When the console last said something (a state comes when something changes, and at least every 5 minutes while it is awake). | diagnostic, this integration's |
| Now playing | The game being played, by name (attributes `app_id`, `since`). Games only: a homebrew or a system program is *Current app*. | unknown while PlayGuard is open, or when no game is played |
| Current app | The app in front, of any type, by name; attribute `type`: `game`, `homebrew`, `system` (a system program, by its id when its name is unknown) or `applet` (Boréale's own applet, named *Boréale*), plus `app_id` and `since`. The agent gives the kind (an older one gives games only). | this integration's; unknown when no app is in front (the HOME menu), off on a new console¹ |
| Activity | What the console is doing: *Playing a game*, *In a homebrew*, *In PlayGuard*, *HOME menu* (or a system applet over it), *Game suspended* (HOME pressed in a game, not closed), *Asleep or off* (off the broker); attributes `title` and `app_id` of the game or homebrew. From PlayGuard 1.5's `activity_today.now`, within 30 s; an older PlayGuard gives only game, PlayGuard and HOME menu. | this integration's; shown while the console sleeps too |
| Age rating | The age rating of the restriction level. | diagnostic, disabled by default |
| Firmware, Atmosphère | The console's versions (the device's info shows them too). | diagnostic, disabled by default |
| Last order | The last order handled, and how. | diagnostic, disabled by default |
| Time spent (1952) | The play timer's raw count. | diagnostic, disabled by default |

A sensor that is empty for a reason the console states shows that reason (*Not applicable*, *Not activated*) in place of *unknown*, then its number again. While it does, it is an enum sensor: no unit, no statistics.

The five sensors of a function the console has off (the play timer, the week's limit, the eye-care breaks) have nothing to show, so the integration disables them, once. When the function is back on, a repair offers to enable them or to leave them disabled. What you disabled yourself, or enabled again, stays as you chose.

**Numbers** (config, minutes, 0 to 1440; 1440 means no limit): *Limit every
day* (unknown when the days differ), *Limit today* (today only; the
usual limit comes back tomorrow), *Limit Sunday* … *Limit Saturday*
(disabled by default).

Also numbers (config, minutes): *Break interval* (0 to 240; 0 means no breaks: the continuous play after which a break is asked) and *Break length* (1 to 60: how long play must stop for it to count as one). They are written through the Boréale agent.

And *Weekly limit* (config, 0 to 10080 minutes; 0 means no weekly limit): the most the week may add up to, on top of each day's limit. Written through the Boréale agent, which lowers the day's limits as the week is used.

**Time** (config): *Bedtime* (when the alarm sounds), *Wake-up time* (when
play is allowed again).

**Switches**: *Block all games* (no play at all); config: *Bedtime alarm*,
*Time's up alarm*, *VR mode restricted*, *Posting to social media
restricted*, *Communication restricted*.

**Selects** (config): *Restriction level* (unrestricted, young child, child,
teen, custom), *Profile* (applies one of the profiles saved in PlayGuard, and
shows the one in effect: the saved profile whose limits are the console's;
unknown when none is).

**Buttons**: *Extra time +15 min*, *+30 min*, *+1 h*, *No more play today*,
*Remove the limit*; diagnostic: *Sync now* (the console publishes everything
again), *Export a diagnostic report* (disabled by default).

**Event**: *Events*, see [events](actions-and-events.md#-events).

**Calendar**: *Play sessions*, each game played and when: one event per
stretch the game was in front while the console was online, named after the
game (the same game back within five minutes, after a restart of Home Assistant
for instance, is the same session); the one going on makes the calendar *on*. Built from the recorder's
history of *Now playing* and *Online*, so it goes back as far as the recorder
keeps them (10 days by default); empty without the recorder or with *Now
playing* off. This integration's.

**Calendar**: *Limits and bedtime*, what the console allows, day by day: a whole-day event with each day's limit (none on a day without one) and the bedtime that starts each evening, up to the morning. Read from the console's state (the week's limits and the bedtime hours), so it looks ahead as far as the calendar is asked; the bedtime going on, else the next one, makes it *on*. Empty while the play timer is off: nothing blocks then. This integration's.

**Media player**: *Console*, read-only: *playing* while a game runs (its name as the title, its icon as the picture, its id as the content id), *idle* while something else is in front or nothing is, *off* while the console is off the broker. For the media card, the overview and voice or HomeKit exposure. Nothing can be controlled from it: the console is not stopped from Home Assistant. *Now playing*, *Current app* and the icon image stay.

**Image**: *Current app icon*, the icon of the app in front, of any type (a
homebrew's too), from a PlayGuard that publishes the games' icons (*Remote
access › Publish the games' icons*: every installed or played game's, and the
agent's for the app in front when PlayGuard is closed): for a picture card or
a notification's image. Boréale's own icon while its applet is in front.
Unknown while no app is in front, for a system program (it has no icon), or
before its icon arrived (a game installed since PlayGuard last ran: once PlayGuard opens).

**Update**: *PlayGuard*, config: the version installed on the console against
the latest release on GitHub, with its release notes, in *Settings ›
Updates* too. PlayGuard installs it on the console (it offers it when it
checks for updates); nothing is installed from Home Assistant. The release
is read when the entity is added, then again with the console's documents
once six hours have passed, or fifteen minutes when GitHub did not answer (`api.github.com`, the only request the
integration makes outside the broker). Until the release was read (GitHub out
of reach) the entity shows *unknown*, not *up to date*. The console's build
is not a version (`1.4.0+abc1234` is the 1.4.0 release), and a development
build (`1.4.0-dev.7`) counts as behind the 1.4.0 release.

**Update**: *Pulka*, config, on a console with Pulka: the version installed
against Pulka's latest release on GitHub, with its release notes, as for
*PlayGuard*. It stays while Pulka is closed (the version installed does not
change then), neither unavailable nor hidden. Pulka updates itself on the
console; nothing is installed from Home Assistant. **Pulka has no published
release yet**: the newest version is unknown and no update is announced. A
Pulka that only gives a bare number (`1.0.0`, from before it said its full
build) shows no installed version: update it on the console.

**Updates from the agent's checks**: *System firmware*, *Atmosphère*,
*hekate* and *Boréale integration*, diagnostic: the version installed (the
console's, or this integration's) against the newest one the agent found
(`latest` of the system document: the releases' pages and switchbrew's
firmware table, no request from Home Assistant). Nothing is installed from
Home Assistant. Without *Check the versions* on in the agent (off by default)
the newest is unknown and the entity shows *unknown*, not *up to date*.

**The console itself** (`playguard/<id>/system`, kept fresh by the agent
while PlayGuard is closed):

| Entity | What it says | Notes |
|---|---|---|
| Battery, Charging, Docked | Its charge, whether a charger gives power, whether it is docked. | Battery and Charging diagnostic, Docked off on a new console¹ |
| SD card free space, Internal storage free space | The space left on the SD card and on the system's user storage (the emuMMC's on an emuMMC), shown in GiB. | read every 5 minutes; their sizes are diagnostic, disabled by default, on a new console¹ the SD card's is diagnostic, the internal storage's is off |
| Model | Switch (2017), Switch (2019), Switch Lite, Switch OLED, Development unit. | diagnostic, disabled by default |
| Console nickname, Region, System, hekate | System Settings' nickname, the region, sysMMC or emuMMC, hekate on the SD card. | diagnostic, disabled by default |
| kaiHEN, kaiHEN fork | **Switch 2 only**, in place of Atmosphère and hekate (see [supported devices](getting-started.md)): the kaiHEN release on the SD card, and whose it is: Sean, okaihen, Original (ouncebrew), or Unknown when the release alone cannot tell. The device's software shows both (*23.0.1 · kaiHEN 20261219.1 (Sean)*). | diagnostic |
| PRODINFO blanked | Atmosphère hides the console's identity. | diagnostic, disabled by default |
| Temperature, Connection, IP address, Wi-Fi signal | The internal sensor, Wi-Fi or ethernet, the console's address, 0–3 bars. | diagnostic, disabled by default |
| Last started | When the console started (not when it last woke up). | diagnostic, disabled by default |
| PlayGuard last opened, PlayGuard last closed | When the agent last saw PlayGuard open and close, from the `console` block of the state document (shown while PlayGuard is closed too; unknown until the agent has seen a session). | diagnostic, off on a new console¹ |
| Agent memory used | What the agent holds of its fixed heap (bytes, shown in KiB), from the `agent` block of its system document; the budget to watch when a module is added. | diagnostic, disabled by default |
| Agent uptime | How long the agent has been running (seconds, shown in hours). | diagnostic, disabled by default |
| Network clock offset, User clock offset | How far the console's clocks are ahead of a time server's, in seconds (negative: behind): the network clock (what the play timer counts on) and the one the user set. From the `clock` block of the system document. | diagnostic; the user clock's disabled by default; only with *Check the clocks* on in the agent (off by default). A clock the agent could not read shows *Failed*, with the agent's error code in the `error_code` attribute (the other clock still shows its offset); with the check off, *Not activated*, the network clock's is off on a new console¹ |
| Serial number | The console's real serial number (from Atmosphère's backup when PRODINFO is blanked). | diagnostic, disabled by default; only with *Publish the serial number* on the console |
| Wi-Fi network | The network's name. | diagnostic, disabled by default |

**Games** (`playguard/<id>/games`, which PlayGuard publishes after each read
of the play log): *Games installed*, with every game the console lists in
`games` (the last played first: `app_id`, `name`, `minutes`, `installed`,
`last_played`; not recorded), *Play time (all time)* (every game, every
account), *User accounts* (diagnostic, disabled by default), and from
PlayGuard 1.5 *Homebrews* (the `.nro` files on the SD card) and *Forwarders*
(installed): PlayGuard lists games only, the homebrews as counts; their play
time is in *Play time today*'s and *Play time last 7 days*'s `homebrew`
attribute and in the week's days (the console's timer counts it).
(On a new console¹, *Play time (all time)*, *Homebrews* and *Forwarders* are off,
*Games installed* and *Homebrew notifications* are diagnostic.)
*Homebrew notifications* counts what waits on you or failed in the console's
Boréale homebrews (PlayGuard, Pulka…), from their shared bell
(`boreale/<id>/notices`): its attributes give `to_do`, `failed` and each
homebrew's notices (`title`, `detail`, `level`, `progress`); unavailable on
the topic tree before Boréale's.

There is **no sensor per game**: a game's time today is in the play log's
`games` attribute, this week's in *Play time last 7 days*'s, since it was first
played in *Games installed*'s, and its history in its long-term statistic
(above). 0.3 had a sensor per game; updating removes them (and their option),
and the statistics stay. For an automation on one game, a template reads the
attribute:

```jinja
{{ (state_attr('sensor.living_room_play_time_today', 'games') or {})
   .get('Comet Kart Racers', 0) > 60 }}
```

The entities that change the play timer (limits, bedtime, extra time,
blocking all games, profiles) need *Orders may change the play timer* on the
console; without it, they are refused here with the reason, and so is
unlocking the lock. Locking it again and the restrictions do not need it.

**What PlayGuard publishes**: its *Remote access › What is published* turns
off the play time, the games, the console's state, the network, the versions
and hardware, the serial number or the reports. Their entities then leave
Home Assistant (and are not created again at the next start); turned back
on, the entry reloads and they come back. The parental controls are always
published.

**A console without PlayGuard.** The agent can run on its own, with PlayGuard
not installed or its remote link not allowed: the console then says so in
`capabilities` and publishes only its own documents. It is found by its system
document, under its nickname; the parental controls, play time, games and
PlayGuard's update entities are not created. When PlayGuard is closed while the
agent stays, those entities stay in place, *unavailable* (your dashboards and
automations keep them), and have their values again when PlayGuard opens; the
console's own ones always work (hardware, power, network, storage, the notices,
*Last seen*, *Online*).

**Pulka** (needs the PlayGuard agent and a Pulka that announces itself):
while Pulka is open, the agent publishes its state and the console lists it
as a module; these entities then appear on the console's device, with Pulka's
first state (a console without Pulka never has them). When Pulka closes, they go
unavailable and are hidden: the dashboards Home Assistant makes by itself no
longer show them, until Pulka opens again (the device page still lists them,
marked *Hidden*). They are not removed: their history stays, and a dashboard or an automation that names one
keeps it. To see one at all times, turn *Visible* on in its settings while it is
hidden: it is not hidden again. *Pulka downloads left* (the count not
finished), *Pulka download progress* (the running one, in %), *Pulka
downloading now* (its title), *Pulka paused downloads* (their count), *Pulka last
installed* (the last game finished in its queue), *Pulka SD card free space*
(off on a new console¹),
*Pulka downloading* and *Pulka download problem* (on when a download runs,
or one failed), and the buttons *Pause Pulka downloads* and *Resume Pulka
downloads*, which pause the queue and take it up again while Pulka is open
(pressed while it is closed, they do nothing). *Resume Pulka downloads* needs a
Pulka that takes this order: with an older one the button is not created, and you
resume from the console.

*Pulka events* says what Pulka does as it does it: *Download finished*,
*Download failed* and *Queue empty*, with the game's title (`title`), the reason of a
failure (`reason`, technical and in English; `cause`, one of `network`, `server`,
`auth`, `gone`, `certificate`, `no_space`, `corrupt`, `unsigned`, `server_gone` or
`other`, empty with an older Pulka) and the downloads left (`pending`) as attributes. One that was
said while Home Assistant was off is not told again afterwards. It needs a Pulka
that publishes them; with an older one, the entity stays without a value. The
blueprint *Pulka: a download finished* uses them.

**Common play time** *(from version 0.11; needs consoles linked in PlayGuard, and an agent that shares
their time)*: consoles linked to each other in PlayGuard keep **the same play-time settings** (each day's
limit, the weekly limit, the breaks, the bedtime) and share each day's limit. A setting changed on any of
them, in PlayGuard or with one of the [limit entities and actions](actions-and-events.md) here, applies to
all. Each console's agent counts what the others played, lowers its own console's limit and says what it
worked out; Home Assistant works nothing out. The entities are on each console's own device. They appear the
first time a console tells a common time (a console that is not linked never has them), and are hidden while
it has no group, like Pulka's.

| Entity | What it is |
|---|---|
| *Play time today (household)* | What all the linked consoles played today. |
| *Play time left (household)* | What this console may still play of the shared time. |
| *Extra time (household)* | The extra time given to the whole group today. |
| *Common play time* | How the count stands: *No limit today*, *Up to date*, *Waiting for the other consoles*, *A console is missing* or *This console was cut off* (it lost the broker: it says so once it is back). Its attributes give the household's limit today, the offline buffer, what is reserved for a console that is never online, what was played here and what is counted for the others, whether the limit is applied on this console, whether the settings are in conflict, and each linked console (its name when it is set up in Home Assistant, else its id; online or not; how it counts; its minutes). |
| *Offline buffer (household)* | What a linked console that lost the others may still play (15 minutes unless changed). |
| *Household extra time +15 min*, *+30 min*, *+1 h* | Buttons: more time today for all the linked consoles, counted once whichever console plays it. |
| *Linked console out of reach* | On while a linked console left the network or sleeps. |

**Ordering for the group.** The buffer and the extra time go to **one** console, and the others follow: the
console you use when it is on the broker, else a linked one that is (set up in Home Assistant), else it
waits for yours. The actions `boreale.add_group_bonus_time` and `boreale.set_group_offline_buffer` send one
order per group, whatever they target. Like any order that changes play time they need the console's remote
timer control. Extra time needs a limit today. Extra time given to one linked console (*Extra time +15 min*,
`boreale.add_bonus_time`) is the group's too.

**When the console asks first.** With *Ask on the console*, an order for the group waits (event
`command_waiting`) until PlayGuard is in front on the console that got it; the parent confirms it there with
the parental PIN, once for every linked console. The *Household* card says which console that is, then
whether the order was accepted, refused or expired. An order waits for as long as PlayGuard stays closed,
and one pressed too long ago is dropped (expired) when PlayGuard is opened. This needs a PlayGuard and an
agent that can ask for the group: with older ones, Home Assistant refuses the order at once, since nothing
would ever ask.

*Linked console out of reach* turns on two minutes after the console was last heard (the agents cannot tell
asleep and gone apart). Until it is back, the other consoles count what it had played **plus its offline
buffer**: that is the time it may still play alone, so the household never goes over its limit, and the count
may be off meanwhile. Its attributes name the consoles out of reach and the minutes set aside. Use it in an
automation, or let the [alerts](features.md#alerts-on-your-phone) tell your phone.

Two repairs watch the group: one while linked consoles hold different settings changed on both at once (the
stricter ones apply until a setting is changed again), one when a console has not taken the group's play-time
settings for five minutes while both are on the broker (seen for consoles set up in Home Assistant).
[The Boréale dashboard](features.md#the-boréale-dashboard) has a *Household* view that shows all of
this on one card for the group.

**Each person's time.** An account is one console's: to add up what a person played on all of them, say in
PlayGuard which accounts are the same person (*Linked consoles*, *Who plays*). This needs a PlayGuard that
has that screen; without the table, each account keeps its own sensors on its own console.

| Entity | What it is |
|---|---|
| *Person*'s household play time today | What that person played today on all the linked consoles. |
| *Person*'s household play time last 7 days | The same over the last seven days. |

A person with accounts on two consoles gets this pair on the device of each console they have an account on:
it is the same total on both, so take one, never their sum. The attribute `consoles` gives the minutes on
each console, `not_counted` the consoles whose time is not in the total (not set up in Home Assistant, or
their time by account not published). Each account counts once, and an account nobody matched is never added
to another. A person taken apart in PlayGuard keeps their sensors, hidden, with their history.

Pulka was called PlayShelf during its development. A console that still runs a
PlayShelf build fills the same entities, and an entity created before the new
name keeps its id, its history and your automations: only its displayed name
changes. Once Pulka runs on the console, the integration empties what PlayShelf
left on the broker.

0.5 replaces *Unlocked*, *Turn parental controls back on* and *Temporarily
unlocked* with the lock: updating removes them, so check the automations that
used them.

Home Assistant builds the entity ids itself, from the device's and the
entities' names, when they are first registered, and you can change them: they
may differ from those of the console's own MQTT device, so check the
automations that used those.

The names changed in 0.11 (*Screen time remaining* is now *Play time left*,
*Max screentime today* is *Limit today*…), so a console added since has ids such
as `sensor.living_room_play_time_left`, where an older one keeps
`sensor.living_room_screen_time_remaining`. The examples here use the new ones.

An account's sensor created before the console had said the account's name has
a code in its id (`sensor.living_room_a1b2c3d4_s_play_time_today`). A repair
offers to put the name there: the history and the statistics follow, the
automations, scripts and dashboards that use the old id have to be corrected by
hand. Ignore the repair to keep the ids.
