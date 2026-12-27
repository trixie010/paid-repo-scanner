"""Entry point. MODE=watchlist | discovery | all"""

import os
import sys
from datetime import datetime, timedelta, timezone

from scanner import discovery, notify, state as state_mod, watchlist

MODE = os.environ.get("MODE", "all").lower()
STATE_PATH = os.environ.get("STATE_PATH", "data/seen.json")
DRY_RUN = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")


DISCOVERY_MARKER = "__last_run__"
DISCOVERY_CATCHUP_AGE = timedelta(hours=24, minutes=30)


def _mark_discovery_run(state):
    state.data["discovery"][DISCOVERY_MARKER] = datetime.now(timezone.utc).isoformat()


def _discovery_overdue(state, now=None):
    """True when no discovery run has completed in the last ~24.5 hours.

    The daily cron can be delayed or skipped by GitHub; this lets an ordinary
    watchlist run catch up automatically instead of waiting another full day.
    """
    last = state.data.get("discovery", {}).get(DISCOVERY_MARKER)
    if not last:
        return True
    try:
        ts = datetime.fromisoformat(last.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return True
    now = now or datetime.now(timezone.utc)
    return now - ts >= DISCOVERY_CATCHUP_AGE


def run_watchlist(state):
    if not os.path.exists(watchlist.WATCHLIST_PATH):
        print("No watchlist.json, skipping watchlist.")
        return
    alerts, keys = watchlist.collect(state, dry_run=DRY_RUN)
    print(f"Watchlist: {len(alerts)} new available issues")
    if not alerts:
        return
    if notify.notify(watchlist.format_message(alerts), "Watchlist: new issues"):
        for k in keys:
            state.mark("watchlist", k)   # only after a successful send
    else:
        print("[warn] not delivered, will retry next run")


def run_discovery(state):
    items = discovery.collect(state)
    _mark_discovery_run(state)
    print(f"Discovery: {len(items)} candidates")
    if not items:
        return
    entries, shown_keys, hidden = discovery.group(items)
    if notify.notify(discovery.format_message(entries, hidden), "Discovery: possible paid work"):
        for k in shown_keys:              # only what you actually received
            state.mark("discovery", k)
        print(f"Sent {len(entries)} repos, {hidden} held for next run")
    else:
        print("[warn] not delivered, will retry next run")


def main():
    if not DRY_RUN and not (notify.TG_TOKEN and notify.TG_CHAT_ID):
        sys.exit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID (or DRY_RUN=1).")
    state = state_mod.State(STATE_PATH)
    try:
        run_modes(state)
    except Exception as e:
        if e.__class__.__name__ == "GitHubAuthError":
            print(f"[fatal] {e}")
            sys.exit(1)
        raise
    if not DRY_RUN:
        state.save()


def run_modes(state):
    if MODE in ("watchlist", "all"):
        run_watchlist(state)
        if MODE == "watchlist" and _discovery_overdue(state):
            print("Discovery is overdue (missed/delayed daily run) — running catch-up.")
            run_discovery(state)
    if MODE in ("discovery", "all"):
        run_discovery(state)


if __name__ == "__main__":
    main()
