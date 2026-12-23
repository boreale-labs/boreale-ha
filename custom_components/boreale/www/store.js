// One subscription to the integration's data for every card of the page, and the games' icons.

/** The newest `schema` this script reads: a page left open over an update asks to be loaded again. */
export const SCHEMA = 1;
const RETRY = 5000;
const SETTLE = 3000; // right after a restart, the consoles' documents follow within a moment

const cards = new Set();
const icons = new Map(); // "app id:version" -> a data URL, or null while it is asked for
let link = null; // Home Assistant's connection
let stop = null; // ends the subscription
let turn = 0; // the subscription wanted now: an older one that answers late is dropped
let timer = 0;

export const store = { consoles: null, outdated: false };

function changed() {
  for (const card of cards) card.changed();
}

function receive(message) {
  store.outdated = message.schema > SCHEMA;
  if (!store.outdated) store.consoles = message.consoles;
  changed();
}

async function open() {
  close();
  const mine = turn;
  try {
    // Not resubscribed by the connection: after a restart the integration may come up later than Home Assistant.
    const end = await link.subscribeMessage(receive, { type: "boreale/dashboard/subscribe" }, { resubscribe: false });
    if (mine === turn) stop = end;
    else end().catch(() => {});
  } catch {
    if (mine === turn) timer = setTimeout(open, RETRY);
  }
}

function close() {
  turn += 1;
  clearTimeout(timer);
  stop?.().catch(() => {});
  stop = null;
}

function ready() {
  stop = null; // it went with the connection
  open();
}

/** `card.changed()` is called at each change, until `leave(card)`. */
export function join(card, hass) {
  cards.add(card);
  if (link === hass.connection) return;
  link?.removeEventListener("ready", ready);
  link = hass.connection;
  link.addEventListener("ready", ready);
  open();
}

export function leave(card) {
  cards.delete(card);
  // A view that changes takes its cards out and puts others in: wait for them.
  setTimeout(() => {
    if (cards.size || !link) return;
    close();
    link.removeEventListener("ready", ready);
    link = null;
  }, 5000);
}

/** The first data, for a strategy: null when none came in time. */
export function first(hass, wait = 20000) {
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(late);
      leave(waiter);
      resolve(store.consoles);
    };
    const changed = () => {
      if (!store.consoles?.some((c) => c.playguard?.status === "waiting")) return done();
      clearTimeout(late);
      late = setTimeout(done, SETTLE);
    };
    const waiter = { changed };
    let late = setTimeout(done, wait);
    const live = link === hass.connection && store.consoles;
    join(waiter, hass);
    if (live) changed();
  });
}

/** A game's icon as an image address, or null; asked for once, the cards are told when it comes. */
export function icon(console, game) {
  if (!game?.icon) return null;
  const key = `${game.app_id}:${game.icon}`;
  if (icons.has(key)) return icons.get(key);
  icons.set(key, null);
  link
    ?.sendMessagePromise({ type: "boreale/dashboard/icon", entry_id: console.entry_id, app_id: game.app_id })
    .then((answer) => {
      icons.set(key, `data:image/jpeg;base64,${answer.jpeg}`);
      changed();
    })
    .catch(() => setTimeout(() => icons.delete(key), 60000));
  return null;
}
