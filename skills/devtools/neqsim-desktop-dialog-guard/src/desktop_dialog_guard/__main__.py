"""Watch a running application and answer its dialogs: ``python -m desktop_dialog_guard``.

Run it in a second terminal while a script drives an application that is already open, for
example ``python -m desktop_dialog_guard --image unisimdesign.exe --allow-dir <task folder>``.
It stops when every watched process has ended or after ``--seconds``.
"""

from __future__ import annotations

import argparse
import sys
import time

from .guard import DialogGuard, pids_by_image


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m desktop_dialog_guard", description=__doc__
    )
    p.add_argument(
        "--pid", type=int, action="append", default=[], help="process id (repeatable)"
    )
    p.add_argument(
        "--image",
        action="append",
        default=[],
        help="image name, e.g. unisimdesign.exe, UniSimFlare.exe, EXCEL.EXE (repeatable)",
    )
    p.add_argument("--seconds", type=float, default=3600.0)
    p.add_argument("--escalate-after", type=float, default=None)
    p.add_argument(
        "--allow-dir",
        action="append",
        default=[],
        help="folder where 'overwrite?' may be answered Yes",
    )
    p.add_argument(
        "--rule",
        action="append",
        default=[],
        help="REGEX=>Button[,Button] answered before the defaults, e.g. 'save changes=>No'",
    )
    p.add_argument("--name", default="APP")
    a = p.parse_args(argv)
    rules = []
    for r in a.rule:
        pattern, _, buttons = r.partition("=>")
        if not buttons:
            p.error(f"--rule needs REGEX=>Button: {r!r}")
        rules.append((pattern, tuple(b.strip() for b in buttons.split(","))))

    def source() -> set[int]:
        return set(a.pid) | set(pids_by_image(*a.image))

    if not source():
        print("No matching process is running.")
        return 3
    g = DialogGuard(
        source,
        rules=rules,
        escalate_after=a.escalate_after,
        allowed_dirs=a.allow_dir,
        name=a.name,
    )
    g.start()
    print(f"Watching dialogs of {sorted(source())} (Ctrl+C to stop)", flush=True)
    end = time.time() + a.seconds
    try:
        while time.time() < end and source():
            time.sleep(2.0)
    except KeyboardInterrupt:
        pass
    g.stop()
    for line in g.report_lines():
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
