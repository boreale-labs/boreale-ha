# Securing the broker

Boréale for Home Assistant trusts the broker: whoever can publish on a console's topics can
send it an order (`<prefix>/<id>/<order>/set`) or make up its `state`. The integration reads only documents whose `schema` it knows, and the console
checks what it accepts (*Orders received*, *Orders
may change the play timer*), but it cannot tell a client from another one: that is the broker's job.
This page gives a Mosquitto set-up where each client can do only what it needs, with **one
account for each console**, limited to that console's own topics.

**What the broker protects**: it decides who may read a console's state and who may send it
orders. With the settings below, apart from Home Assistant, a console's account orders and
describes that console only. Without them, any client that can log in can do both, on every
console.

## The console's password is on its SD card

PlayGuard, Pulka and their agent share one broker account, written in `config/boreale/link.conf`
on the SD card. **Any homebrew run on the console can read that file**, and so can whoever holds
the card or a copy of it. The access list does not keep the password secret: it limits what a
stolen password is worth.

So:

- Make an account for the console alone, with a password used nowhere else. Not Home
  Assistant's user, not yours.
- Never give that account to another app, script or device, not even another homebrew that asks
  for it.
- If the card is lost or the password may have leaked, set a new one on the broker and on the
  console.

## What each client does

| Client | Reads | Writes |
|---|---|---|
| **Home Assistant** (the integration) | everything the console publishes: `state`, `system`, `games`, `availability`, `activity`, `activity/<date>`, `names`, `week`, `event`, `report`, `capabilities`, `icon/+`; also the orders `<id>/<order>/set`, to show which limits still wait | the orders `<id>/<order>/set` (retained), `<id>/pulka/<order>/set` (Pulka, not retained), its version on `<id>/integration` (retained, emptied when the entry is removed), and an empty message on `<id>/playshelf/state` (Pulka's former name) once the console runs Pulka; empty messages under an id the console had before a reset, once it speaks under its new one |
| **The console** (PlayGuard, Pulka, or their agent) | its orders `<order>/set`, `integration` and `homeassistant/status`; with linked consoles, their documents (below) | its own documents (everything above), its last will on `availability`, its MQTT discovery message `homeassistant/device/boreale_<id>/config`; it empties each order once handled (an empty retained message on `<order>/set`) |
| **A Lantern bridge** | `<id>/order/+` (the rescan button) | `<id>/state`, `availability`, `event` (its journal, with the names of accounts and devices, never the text of a message) |

`<prefix>` is `boreale` (Boréale's tree) or `playguard` (the earlier tree, or a prefix of
your own); a console's own topics are under `<prefix>/<id>/`, those of PlayGuard under
`<prefix>/<id>/playguard/`, Pulka's under `<prefix>/<id>/pulka/` (`<prefix>/<id>/playshelf/`
for a build from before its new name). Adding a console by hand
also listens to `+/+/state`, `+/+/+/state` and `+/+/+/+/state` for a few seconds.

## Mosquitto

`mosquitto.conf`:

```
listener 8883
cafile   /etc/mosquitto/certs/ca.crt
certfile /etc/mosquitto/certs/server.crt
keyfile  /etc/mosquitto/certs/server.key
tls_version tlsv1.2

allow_anonymous false
password_file /etc/mosquitto/passwd
acl_file      /etc/mosquitto/acl
```

Create the users with `mosquitto_passwd -c /etc/mosquitto/passwd homeassistant`, then
`mosquitto_passwd /etc/mosquitto/passwd playguard` for the console (and one for each other console
and for the bridge, if any). Anonymous access
is refused: without a user name, a client reads and writes nothing.

`/etc/mosquitto/acl`. The console's user is `playguard`, the bridge's `lantern-bridge`.
`a1b2c3d4` stands for your console's id (8 characters, in PlayGuard › *Console › Remote access ›
Console id*): put yours in its place, and your prefix in place of `boreale` if you changed it.
If the console's id changes (see [troubleshooting](troubleshooting.md) on a reset), change it here too:
until then the broker refuses what the console publishes, without telling it.

```
# Home Assistant: reads every console, sends orders, tells the version.
user homeassistant
topic read  boreale/#
topic read  playguard/#
topic write boreale/+/+/set
topic write boreale/+/+/+/set
topic write boreale/+/integration
topic write boreale/+/playshelf/state
topic write playguard/+/+/set
topic write playguard/+/integration
topic read  lantern-bridge/#
topic write lantern-bridge/+/order/+
# Home Assistant's own MQTT discovery (the MQTT integration), and the console's.
topic readwrite homeassistant/#

# One console (PlayGuard, Pulka and their agent): its own topics only.
user playguard
topic readwrite boreale/a1b2c3d4/#
topic write homeassistant/device/boreale_a1b2c3d4/config
topic read homeassistant/status

# A Lantern bridge: publishes its state, reads its orders.
user lantern-bridge
topic write lantern-bridge/+/state
topic write lantern-bridge/+/availability
topic write lantern-bridge/+/event
topic read  lantern-bridge/+/order/+
```

The development environment (`scripts/dev.sh up`, see CONTRIBUTING.md) runs a Mosquitto with exactly
these rules (`dev/mosquitto/acl`), a quick way to see them at work.

The two `homeassistant/` lines serve MQTT discovery and Home Assistant's restarts. Through the
first one, whoever has the password can still declare a device and entities in Home Assistant. If
the console's *Create the device in Home Assistant (MQTT discovery)* is off and was never on, you
can leave that line out.

### Several consoles

Give each console its own user (`playguard-bedroom`) and its own block, with its id. A console
that also starts from an emuMMC has a second id there, with the same account (the card holds one
`link.conf`): repeat the first two `topic` lines with that id.

Consoles **linked** in PlayGuard read each other. Add to the block of each linked console, here
for the console `a1b2c3d4`:

```
topic read boreale/+/availability
topic read boreale/+/playguard/group
topic read boreale/+/playguard/state
topic read boreale/+/playguard/activity/#
topic read boreale/+/playguard/names
topic read boreale/+/playguard/people
topic read boreale/+/playguard/a1b2c3d4/+
```

They let it read what the others publish there, never write it. Without them the link to the
broker works, but the console sees no other console.

Notes:

- Mosquitto's rules only add up: a topic not listed is refused. `#` never matches `$SYS`.
- If Home Assistant's MQTT is used for other things, keep the access they need (often
  `topic readwrite #` for `homeassistant`); the lines above are the minimum for Boréale.
- The console clears an order by publishing on `<order>/set`, so it needs to write there. Whoever
  has its password can therefore order that console (give it more time, for one) and make up its
  state. The access list keeps them off your other consoles' orders and the rest of the broker.
- After a reset gave a console a new id, Home Assistant empties what the console left under the
  former one. The rules above do not let it: nothing breaks (what is left is no longer proposed), it
  only stays on the broker. To have it emptied, add `topic write boreale/<former id>/#` for `homeassistant`,
  restart Home Assistant with the console on, then remove the line.
- A console used before the topics moved from `playguard/` to `boreale/` empties its old ones at
  its next connection, and a refusal goes unnoticed. To have them emptied, add `topic write
  playguard/<id>/#` and `topic write homeassistant/device/playguard_<id>/config` to its block
  before that connection, then remove them.
- With the Mosquitto app of Home Assistant, the app's own settings (users, ACL) replace the files above; the
  rules are the same.
- With TLS, give the broker's address in the console's link (*Remote access › MQTT / Home
  Assistant*) and Home Assistant's MQTT integration; a self-signed certificate must be trusted by
  both.

## What Home Assistant refuses to read

Whoever can publish on the broker can send Home Assistant a huge or deeply
nested document. The integration ignores, without an error, any retained
document over 256 KiB (1 MiB for `games`) or nested deeper than 32 levels,
and does the same for a Lantern bridge's `state` and for the state it finds
during discovery; a bridge's `event` line is capped at 16 KiB. The last good
state stays; the log (Debug) says why one was skipped. Keep the ACL above
for the rest: a cap is a safety net, not access control.

## Check

Use a made-up topic, so that a wrong ACL cannot hurt: Home Assistant's user must not write
outside the order topics, and an anonymous client must get nothing.

```
mosquitto_sub -h <broker> -p 8883 --cafile ca.crt -u playguard -P … -t 'boreale/<id>/check' &
mosquitto_pub -h <broker> -p 8883 --cafile ca.crt -u homeassistant -P … -t 'boreale/<id>/check' -m x
mosquitto_sub -h <broker> -p 8883 --cafile ca.crt -t '#' -C 1 -W 3
```

The first subscriber must not see `x` (Mosquitto drops the message without telling the sender;
the broker's log with `log_type all` shows it). The last line, without a user name, must be
refused.

Other brokers (EMQX, HiveMQ, NanoMQ, VerneMQ) have their own rules; the table above says what
each client needs.
