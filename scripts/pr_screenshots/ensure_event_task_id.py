#!/usr/bin/env python3
"""Fill event_task_id in demo state when an older seed omitted it.

Before stacks run the merge-base seed, which still records demo:blocked-deps
under tasks. Proof shots need event_task_id on that same state file.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


def main() -> None:
    path = Path(os.environ["WAYMARK_DEMO_STATE"])
    state = json.loads(path.read_text(encoding="utf-8"))
    tasks = state.get("tasks") or {}
    event_id = state.get("event_task_id") or tasks.get("demo:blocked-deps")
    if not event_id:
        raise SystemExit(f"demo event task missing in {path}")
    state["event_task_id"] = event_id
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
