#!/usr/bin/env python3
"""A made-up Boréale agent, to try the integration without a console.

It speaks MQTT like the console's agent (PlayGuard, Pulka) or like a
Lantern bridge: the same topics, the same documents (the examples of
`tests/fixtures/`, with made-up games and names), the same last will. Point
it at the broker a real Home Assistant uses, add the integration there, and
the entities come alive. The broker scenarios of `tests/broker/` use the very
same documents.

    python3 tools/fake_agent.py --host 192.168.1.10 --scenario both
    python3 tools/fake_agent.py --scenario bridge --username ha --password '…'
    python3 tools/fake_agent.py --scenario group    # a console that shares its play time with another

While it runs, type a command on its input: `crash` (vanish, the broker
publishes the will), `return`, `leave` (clean goodbye), `online`, `bump`
(more Pulka downloads, a minute more of play), `reject` (refuse the next
order), `lose` and `find` (the linked console of `--scenario group` goes out
of reach, comes back), `quit`. Orders from Home Assistant are logged, and accepted unless
`reject` was typed. Needs `paho-mqtt` (installed with the test requirements).
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys
import threading
import time
from typing import Any

import paho.mqtt.client as paho

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
CONSOLE_ID = "a1b2c3d4"  # the id in PlayGuard's state example
BRIDGE_UID = "0c9c2a8e-5d3a-4c7e-8b0a-6f1d2e3c4b5a"

SHELF_STATE: dict[str, Any] = {
    "schema": 1,
    "version": "1.2.0+abc1234",
    "downloads": {"pending": 3, "running": 1, "paused": 0, "failed": 0, "progress": 42, "current": "Tiny Farm"},
    "last_installed": "Pixel Cats",
    "storage": {"free": 5368709120},
}
BRIDGE_STATE: dict[str, Any] = {
    "schema": 1,
    "ts": 1_000_000,
    "bridge": {"uid": BRIDGE_UID, "name": "Shelf", "version": "0.1.0"},
    "status": "ok",
    "checks": [{"name": "disk", "status": "ok"}, {"name": "index", "status": "ok"}, {"name": "backup", "status": "ok"}],
    "library": {"titles": 12, "apps": 14},
    "files": {"hashed": 30, "pending": 3, "pending_bytes": 100},
    "traffic": {"requests": 9, "sent_bytes": 1000, "errors": 4, "refused": 0, "transfers": 1},
    "sources": [{"id": "games", "kind": "folder", "up": True, "degraded": False, "latency": 0.03}],
    "uptime": 60,
    "index": {"ok": True, "rebuilt": False},
    "backup": {"last": 1_000_000 - 3600, "ok": True, "count": 3},
}
LINKED_ID = "1a2b3c4d"  # the console linked to ours in the group scenario
MODULES = {"playguard": {"schema": 1, "version": "1.4.0", "group_confirm": True}, "pulka": {"version": "1.2.0+abc1234"}}


def fixture(name: str) -> Any:
    """A JSON example of tests/fixtures (PlayGuard's own)."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def playguard_state() -> dict[str, Any]:
    """PlayGuard's example state, with orders allowed to change the timer, everything published and two profiles."""
    doc = fixture("state.json")
    doc["link"]["remote_timer_writes"] = True
    doc["link"]["publishes"] = dict.fromkeys(doc["link"]["publishes"], True)  # everything, the serial number too
    doc["profiles"] = ["School week", "Holidays"]
    return doc


def capabilities(*modules: str) -> dict[str, Any]:
    return {"schema": 1, "platform": "switch", "modules": {m: MODULES[m] for m in modules}}


def console_documents(with_playguard: bool = True, with_shelf: bool = True) -> dict[str, Any]:
    """The documents a console's agent keeps on the broker, by sub-topic (all retained)."""
    modules = [m for m, wanted in (("playguard", with_playguard), ("pulka", with_shelf)) if wanted]
    docs: dict[str, Any] = {"capabilities": capabilities(*modules)}
    if with_playguard:
        docs["playguard/state"] = playguard_state()
        docs["playguard/activity"] = fixture("activity.json")
        docs["system"] = fixture("system.json")
    if with_shelf:
        docs["pulka/state"] = copy.deepcopy(SHELF_STATE)
    return docs


def common_time(
    away: bool = False, *, own: int = 40, used: int = 35, quota: int = 120, other: str = LINKED_ID
) -> dict[str, Any]:
    """What the agent tells of the play time its console shares with one linked console
    (`playguard/common`, boreale-link's reference): two hours a day for the household, 40 minutes played
    here and 35 on the other console. Away, the other console's offline buffer is set aside too."""
    buffer = 15 if away else 0
    member = {"id": other, "online": not away, "how": "away" if away else "live", "used_min": used}
    return {
        "schema": 1,
        "group": "7f3a9c21",
        "active": True,
        "status": "degraded" if away else "ok",
        "local_date": "2026-10-05",
        "quota_min": quota,
        "offline_cap_min": 15,
        "reserved_min": 0,
        "conflict": False,
        "applied": True,
        "limit_min": max(0, quota - used - buffer),
        "own_min": own,
        "others_min": used + buffer,
        "played_min": own + used + buffer,
        "left_min": max(0, quota - own - used - buffer),
        "members": [{**member, "buffer_min": buffer, "counted_min": used + buffer}],
    }


class FakeAgent:
    """One agent on one tree (`<base>`): documents, availability and a last will."""

    def __init__(self, base: str, docs: dict[str, Any], host: str, port: int, auth: tuple[str, str] | None) -> None:
        self.base, self.docs = base, docs
        self.host, self.port = host, port
        self.orders: list[tuple[str, str]] = []
        self.reject_next = False
        self.obeys = False  # carries the limits' orders out, and clears each order as the agent does
        self.asleep = False  # its orders wait on the broker
        self._kept: dict[str, str] = {}
        self.to_confirm: dict[str, str] = {}  # orders for the group that wait on the console's screen, by topic
        self.up = False
        self._client = self._new_client(auth)
        self._auth = auth

    def _new_client(self, auth: tuple[str, str] | None) -> paho.Client:
        client = paho.Client(paho.CallbackAPIVersion.VERSION2)
        if auth:
            client.username_pw_set(*auth)
        client.will_set(f"{self.base}/availability", "offline", qos=1, retain=True)
        client.on_connect = self._on_connect
        client.on_message = self._on_message
        return client

    # -- the broker's side --

    def _on_connect(self, client: paho.Client, _u: Any, _f: Any, reason: Any, _p: Any = None) -> None:
        if getattr(reason, "is_failure", False):
            log(f"connection refused: {reason}")
            return
        log(f"connected to {self.host}:{self.port}, tree {self.base}")
        client.subscribe(f"{self.base}/+/set", qos=1)
        client.subscribe(f"{self.base}/+/+/set", qos=1)
        client.subscribe(f"{self.base}/order/#", qos=1)
        self.publish_all()

    def _on_message(self, _c: paho.Client, _u: Any, msg: paho.MQTTMessage) -> None:
        payload = msg.payload.decode(errors="replace")
        if self.obeys and not payload:
            return  # its own clearing
        self.orders.append((msg.topic, payload))
        log(f"order {msg.topic[len(self.base) + 1 :]} = {payload!r}")
        if self.reject_next and msg.topic.endswith("/set") and "/playguard/" in msg.topic:
            self.reject_next = False
            entity = msg.topic.removesuffix("/set").rsplit("/", 1)[-1]
            self.event("playguard/event", entity, payload, reason="busy")
            log(f"  refused ({entity})")
            if self.obeys:
                self._client.publish(msg.topic, "", qos=1, retain=True)
        elif self.obeys and "/playguard/" in msg.topic:
            self._kept[msg.topic] = payload
            if not self.asleep:
                self.carry_out()

    def carry_out(self) -> None:
        """The orders that waited, one by one."""
        while self._kept:
            topic, payload = self._kept.popitem()
            entity = topic.removesuffix("/set").rsplit("/", 1)[-1]
            timer = self.docs["playguard/state"]["timer"]
            if payload.startswith("{"):
                payload = json.loads(payload)["value"]  # a one-shot's envelope: the answer says the value
            if entity.startswith("group_") and self.docs["playguard/state"]["link"].get("policy") == "ask":
                self.to_confirm[topic] = payload  # the broker keeps it until it is answered
                self.event("playguard/event", entity, payload, "waiting_for_confirmation", "command_waiting")
                continue
            if entity.startswith("group_"):
                self._group_order(entity, payload)
            elif (day := entity.removeprefix("limit_")) in timer["limits"]:
                timer["limits"][day] = int(payload)
                self.docs["playguard/state"]["ts"] = int(time.time())
                self.publish("playguard/state", self.docs["playguard/state"])
            self.event("playguard/event", entity, payload)
            self._client.publish(topic, "", qos=1, retain=True)

    def answer(self, refusal: str | None = None) -> None:
        """The parent's answer to the orders that wait on the screen: accepted, else why not (`not_confirmed`,
        `expired`)."""
        while self.to_confirm:
            topic, payload = self.to_confirm.popitem()
            entity = topic.removesuffix("/set").rsplit("/", 1)[-1]
            if refusal is None:
                self._group_order(entity, payload)
            self.event("playguard/event", entity, payload, refusal)
            self._client.publish(topic, "", qos=1, retain=True)

    def _group_order(self, entity: str, payload: str) -> None:
        """An order for the group (boreale-link's reference): the buffer, or extra time for everyone, told back
        in the common time."""
        doc = self.docs.get("playguard/common")
        if doc is None:
            return
        if entity == "group_offline_cap":
            doc["offline_cap_min"] = int(payload)
        else:
            extra = int(payload) if entity == "group_add_bonus_time" else int(entity.rsplit("_", 1)[-1])
            doc["extra_min"] = doc.get("extra_min", 0) + extra
            doc["limit_min"] += extra
            doc["left_min"] += extra
        self.publish("playguard/common", doc)

    def event(self, sub: str, entity: str, payload: str, reason: str | None = None, kind: str | None = None) -> None:
        self.publish(
            sub,
            {
                "schema": 1,
                "source": "agent",
                "ts": int(time.time()),
                "event_type": kind or ("command_rejected" if reason else "command_applied"),
                "entity": entity,
                "payload": payload,
                "reason": reason,
                "rc": None,
            },
            retain=False,
        )

    # -- what the agent says --

    def publish(self, sub: str, doc: Any, retain: bool = True) -> None:
        payload = doc if isinstance(doc, str) else json.dumps(doc)
        self._client.publish(f"{self.base}/{sub}", payload, qos=1, retain=retain)

    def publish_all(self) -> None:
        for sub, doc in self.docs.items():
            self.publish(sub, doc)
        self.publish("availability", "online")

    def connect(self) -> None:
        self._client.connect(self.host, self.port)
        self._client.loop_start()
        self.up = True

    def crash(self) -> None:
        """Vanishes without a goodbye: the broker publishes the last will."""
        if not self.up:
            return
        self._client.loop_stop()
        self._client._sock.close()  # noqa: SLF001
        self.up = False
        log("crashed: waiting for the broker's will")

    def comes_back(self) -> None:
        if self.up:
            return
        self._client = self._new_client(self._auth)
        self.connect()

    def leave(self) -> None:
        if not self.up:
            return
        self._client.publish(f"{self.base}/availability", "offline", qos=1, retain=True).wait_for_publish(5)
        self._client.disconnect()
        self._client.loop_stop()
        self.up = False
        log("left (offline published)")

    def lose(self, away: bool) -> None:
        """The linked console goes out of reach, or comes back (the group scenario)."""
        if "playguard/common" in self.docs:
            self.docs["playguard/common"] = common_time(away)
            self.publish("playguard/common", self.docs["playguard/common"])
            log("the linked console is out of reach" if away else "the linked console is back")

    def bump(self) -> None:
        """Something moved: more downloads, one more minute of play, a newer timestamp."""
        shelf = self.docs.get("pulka/state")
        if shelf:
            shelf["downloads"]["pending"] += 1
            self.publish("pulka/state", shelf)
        activity = self.docs.get("playguard/activity")
        if activity:
            activity["total_s"] += 60
            activity["total_min"] = activity["total_s"] // 60
            self.publish("playguard/activity", activity)
        if "state" in self.docs:  # a bridge
            self.docs["state"]["ts"] += 60
            self.docs["state"]["library"]["titles"] += 1
            self.publish("state", self.docs["state"])
        log("bumped")


def log(text: str) -> None:
    print(f"[fake agent] {text}", flush=True)


def build(args: argparse.Namespace) -> list[FakeAgent]:
    auth = (args.username, args.password) if args.username else None
    agents: list[FakeAgent] = []
    if args.scenario in ("playguard", "pulka", "both", "group"):
        docs = console_documents(with_playguard=args.scenario != "pulka", with_shelf=args.scenario != "playguard")
        if args.scenario == "group":
            docs["playguard/common"] = common_time()
        agents.append(FakeAgent(f"{args.prefix}/{args.console_id}", docs, args.host, args.port, auth))
    if args.scenario == "bridge":
        uid = args.bridge_uid
        docs = {"state": {**copy.deepcopy(BRIDGE_STATE), "bridge": {**BRIDGE_STATE["bridge"], "uid": uid}}}
        agents.append(FakeAgent(f"{args.bridge_prefix}/{uid}", docs, args.host, args.port, auth))
    return agents


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="A made-up Boréale agent for a real Home Assistant and broker.")
    p.add_argument("--host", default="127.0.0.1", help="the MQTT broker (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--username")
    p.add_argument("--password", default="")
    p.add_argument(
        "--scenario",
        choices=("playguard", "pulka", "both", "group", "bridge"),
        default="both",
        help="what the agent is: PlayGuard, Pulka, a console with both (default), the same console sharing "
        "its play time with a linked one, or a Lantern bridge",
    )
    p.add_argument("--prefix", default="boreale", help="the console's topic prefix (default boreale)")
    p.add_argument("--console-id", default=CONSOLE_ID)
    p.add_argument("--bridge-prefix", default="lantern-bridge")
    p.add_argument("--bridge-uid", default=BRIDGE_UID)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    agents = build(args)
    for agent in agents:
        agent.obeys = True
        agent.connect()
    log("commands: crash, return, leave, online, bump, reject, lose, find, quit")
    try:
        for line in sys.stdin:
            command = line.strip()
            for agent in agents:
                if command == "crash":
                    agent.crash()
                elif command == "return":
                    agent.comes_back()
                elif command == "leave":
                    agent.leave()
                elif command == "online":
                    agent.publish_all()
                elif command == "bump":
                    agent.bump()
                elif command in ("lose", "find"):
                    agent.lose(command == "lose")
                elif command == "reject":
                    agent.reject_next = True
                    log("the next order will be refused")
            if command == "quit":
                break
        else:  # no input (a service, a pipe that closed): stay up until interrupted
            threading.Event().wait()
    except KeyboardInterrupt:
        pass
    for agent in agents:
        agent.leave()
    return 0


if __name__ == "__main__":
    sys.exit(main())
