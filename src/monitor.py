"""Offline ticket observations. No browser control, credentials, or order actions."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from enum import Enum


class Signal(str, Enum):
    UNKNOWN = "unknown"
    BLOCKED = "blocked"
    LOGIN = "login"
    DELISTED = "delisted"
    RESTOCKING = "restocking"
    DISABLED = "disabled"
    SCHEDULE = "schedule"
    CLOSED = "closed"
    ENTRY = "entry"                # Activity-wide button, no day verified
    LABEL = "label"                # A particular ticket's text looks positive
    SELECTED = "selected"          # Exact day, type, unit price, quantity and usable control


@dataclass(frozen=True)
class Target:
    platform: str
    listing: str
    wave: str
    day: str
    session: str
    tier: str
    price_fen: int
    quantity: int = 1

    def key(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)


XM = Target("xm", "279514", "round-1", "2026-12-26", "day1", "普通票", 10800)


def xiaomang(result: dict, target: Target = XM) -> Signal:
    """Interpret the CP33 activity page. The caller binds a selected day separately."""
    if target != XM or not isinstance(result, dict):
        return Signal.UNKNOWN
    state = result.get("state")
    if not isinstance(state, str) or any(not isinstance(result.get(k, ""), str) for k in ("day", "kind")):
        return Signal.UNKNOWN
    if state == "panel":
        return {"selected": Signal.SELECTED, "unavailable": Signal.CLOSED,
                "possible": Signal.ENTRY}.get(result.get("day"), Signal.UNKNOWN)
    if state == "no_store":
        return {"delisted": Signal.DELISTED, "disabled": Signal.DISABLED,
                "sold_out": Signal.CLOSED, "restocking": Signal.RESTOCKING,
                "next_round": Signal.SCHEDULE}.get(result.get("kind"), Signal.UNKNOWN)
    return {"login": Signal.LOGIN, "blocked": Signal.BLOCKED, "entry": Signal.ENTRY,
            "possible": Signal.ENTRY, "ended": Signal.CLOSED}.get(state, Signal.UNKNOWN)


def bili_label(payload: dict, target: Target, *, listing: str, wave: str, project: str) -> Signal:
    """Read an offline display snapshot. session and tier must be pre-mapped exact labels.
    A status string cannot certify actual stock, a live price, or buyer eligibility.
    """
    if (target.platform != "bili" or target.listing != listing or target.wave != wave
            or not project or not isinstance(payload, dict) or payload.get("success") is False
            or payload.get("code") not in (None, 0)):
        return Signal.UNKNOWN
    data = payload.get("data")
    if not isinstance(data, dict) or data.get("name") != project:
        return Signal.UNKNOWN
    screens = data.get("screen_list")
    if not isinstance(screens, list):
        return Signal.UNKNOWN
    rows = []
    for screen in screens:
        if not isinstance(screen, dict):
            return Signal.UNKNOWN
        if (screen.get("name") or screen.get("screen_name")) != target.session:
            continue
        tickets = screen.get("ticket_list")
        if not isinstance(tickets, list):
            return Signal.UNKNOWN
        for ticket in tickets:
            if not isinstance(ticket, dict):
                return Signal.UNKNOWN
            if (ticket.get("desc") or ticket.get("name")) == target.tier:
                rows.append(ticket)
    if len(rows) != 1:
        return Signal.UNKNOWN
    status = rows[0].get("sale_flag")
    if isinstance(status, dict):
        status = status.get("display_name")
    if status in ("可购买", "有票", "在售"):
        return Signal.LABEL
    if status in ("已售罄", "售罄", "无票", "暂时售罄"):
        return Signal.CLOSED
    if status in ("未开售", "即将开售"):
        return Signal.SCHEDULE
    return Signal.UNKNOWN


# Notification topics are descriptive only. A confirmed order is never inferred here.
TOPIC = {Signal.ENTRY: "check_entry", Signal.LABEL: "check_label",
         Signal.SELECTED: "candidate", Signal.SCHEDULE: "check_schedule",
         Signal.BLOCKED: "needs_attention", Signal.LOGIN: "needs_login"}
OFF = {Signal.CLOSED, Signal.RESTOCKING, Signal.DELISTED, Signal.DISABLED}


class Watch:
    """SQLite state and pending notices share a transaction. Use one DB per input environment."""
    def __init__(self, path=":memory:", window_s=120):
        if type(window_s) is not int or window_s < 1:
            raise ValueError("window_s must be positive")
        self.db = sqlite3.connect(path, isolation_level=None)
        self.window_s = window_s
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS latest(
                k TEXT PRIMARY KEY, t INTEGER, revision INTEGER, signal TEXT,
                first_seen INTEGER, sent TEXT);
            CREATE TABLE IF NOT EXISTS outbox(
                id INTEGER PRIMARY KEY, k TEXT, t INTEGER, topic TEXT, acknowledged INTEGER DEFAULT 0);
            CREATE INDEX IF NOT EXISTS notice_by_target ON outbox(k, topic, id);
        """)

    def close(self):
        self.db.close()

    def observe(self, target: Target, signal: Signal, *, seen_s: int, revision: int) -> list[str]:
        """revision is an increasing source generation, not a polling counter.
        Re-reading one document can change its label but cannot confirm itself.
        seen_s is local receipt time in epoch seconds. Use a single writer per stream.
        Returns new logical events for diagnostics. A sender must consume pending(), not this list.
        """
        if (type(seen_s) is not int or seen_s < 0 or type(revision) is not int or revision < 0
                or not isinstance(signal, Signal)):
            raise ValueError("Invalid observation")
        k = target.key()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute(
                "SELECT t,revision,signal,first_seen,sent FROM latest WHERE k=?", (k,)).fetchone()
            if row:
                t, rev, prev, first, encoded = row
                if seen_s < t or revision < rev or (revision == rev and signal.value == prev):
                    self.db.rollback()
                    return []
                sent = set(json.loads(encoded))
            else:
                prev, rev, first, sent = None, -1, None, set()
            events = []
            if signal in OFF:
                sent.clear()
            elif signal == Signal.SCHEDULE:
                sent.intersection_update({"check_schedule"})
            elif signal in (Signal.ENTRY, Signal.LABEL, Signal.SELECTED):
                sent.difference_update({"needs_login", "needs_attention"})
            if prev == Signal.DELISTED.value and signal in (Signal.RESTOCKING, Signal.DISABLED):
                events.append("listing_changed")
            topic = TOPIC.get(signal)
            supported = [topic] if topic else []
            if signal == Signal.SELECTED:
                if prev != signal.value or first is None or seen_s - first > self.window_s:
                    first = seen_s
                elif revision > rev:
                    supported.append("seen_again")
            else:
                first = None  # a missing observation breaks positive evidence, not deduplication
            if prev != signal.value:
                # Keep an audit trail, but never deliver a stale notice for a superseded state.
                self.db.execute("UPDATE outbox SET acknowledged=-1 WHERE k=? AND acknowledged=0", (k,))
            retries = []
            for event in supported:
                if event not in sent:
                    sent.add(event)
                    events.append(event)
                    continue
                # A read error may have invalidated the original, undelivered notice.
                # Renew it only when fresh evidence supports that same topic again.
                last = self.db.execute(
                    "SELECT id,t,acknowledged FROM outbox WHERE k=? AND topic=? ORDER BY id DESC LIMIT 1",
                    (k, event)).fetchone()
                if last and (last[2] == -1 or (last[2] == 0 and seen_s - last[1] > self.window_s)):
                    self.db.execute("UPDATE outbox SET acknowledged=-1 WHERE id=?", (last[0],))
                    retries.append(event)
            self.db.execute("INSERT OR REPLACE INTO latest VALUES(?,?,?,?,?,?)",
                            (k, seen_s, revision, signal.value, first, json.dumps(sorted(sent))))
            self.db.executemany("INSERT INTO outbox(k,t,topic) VALUES(?,?,?)",
                                [(k, seen_s, event) for event in events + retries])
            self.db.commit()
            return events
        except BaseException:
            self.db.rollback()
            raise

    def pending(self, now_s: int):
        return self.db.execute(
            "SELECT id,k,t,topic FROM outbox WHERE acknowledged=0 AND t BETWEEN ? AND ? ORDER BY id",
            (now_s - self.window_s, now_s)).fetchall()

    def acknowledge(self, notice_id: int):
        """The downstream notifier calls this only after a successful handoff."""
        self.db.execute("UPDATE outbox SET acknowledged=1 WHERE id=? AND acknowledged=0", (notice_id,))
