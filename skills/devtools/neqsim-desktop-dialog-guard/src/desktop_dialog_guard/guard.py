"""Answer modal dialogs of a desktop application so COM or batch automation cannot hang.

A modal dialog stops every COM call into an application until a button is pressed. The watcher
thread in this module looks at the visible dialogs of the watched processes every 0.4 s and decides
per dialog, in this order (see :func:`decide`):

1. Sign-in, password, MFA, licence-server, elevation and certificate prompts are never touched;
   they are reported so the user can act.
2. Rules given by the caller (regex on dialog text and button captions -> buttons to press).
3. "File exists / overwrite?" is answered Yes only when the path in the text lies in one of the
   caller's own output folders.
4. Information-only dialogs (one OK/Close button) are dismissed at once.
5. Any other dialog still open after ``escalate_after`` seconds is answered with the least
   committal button (Cancel, Close, No) or closed with WM_CLOSE. Yes/OK/Save/Delete are never
   pressed on an unknown dialog and check boxes ("Do not ask again") are never ticked.

Every dialog seen is recorded with its text, buttons, decision and reason, so a run reports what
it answered instead of hanging silently until its time limit.
"""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager

SENSITIVE = re.compile(
    r"password|passord|sign[ -]?in|log ?in|logg inn|credential|user ?name|brukernavn|"
    r"authenticat|verification code|one[- ]time|\bmfa\b|\bpin\b|user account control|"
    r"run as administrator|elevat|licen[cs]e server|activation key|certificate|"
    r"a program is trying to (access|send)",
    re.IGNORECASE,
)
OVERWRITE = re.compile(
    r"already exists|overwrite|replace (it|the existing)|erstatte|overskriv",
    re.IGNORECASE,
)
SAFE_ESCAPE = ("cancel", "avbryt", "close", "lukk", "no", "nei")
INFO_ONLY = ("ok", "close", "lukk")
YES = ("yes", "ja", "ok", "replace", "erstatt")
DIALOG_CLASSES = ("#32770",)
TEXT_CLASSES = ("Static", "Edit", "RichEdit20W", "RichEdit20A", "RICHEDIT50W")
CLOSE = "WM_CLOSE"

Rule = tuple[str, Sequence[str]]
PidSource = int | Iterable[int] | Callable[[], Iterable[int]]


def caption(text: str) -> str:
    """Return a button caption without accelerator marks and trailing dots, lower case."""
    return text.replace("&", "").strip().rstrip(".").strip().lower()


def _norm_path(path: str) -> str:
    return os.path.normcase(os.path.abspath(path)).rstrip("\\/")


def decide(
    body: str,
    buttons: Sequence[str],
    rules: Iterable[Rule] = (),
    age: float = 0.0,
    escalate_after: float = 20.0,
    allowed_dirs: Iterable[str] = (),
) -> tuple[str | None, str]:
    """Decide how to answer one dialog.

    Args:
        body: dialog text.
        buttons: push-button captions as shown.
        rules: (regex, buttons in order of preference) for this application.
        age: seconds the dialog has been open.
        escalate_after: seconds before an unknown dialog gets the least committal answer.
        allowed_dirs: the caller's own output folders ("overwrite?" may be answered Yes there).

    Returns:
        (button, reason): ``button`` is a caption from ``buttons``, ``"WM_CLOSE"`` or None (leave
        it for now); ``reason`` is sensitive, rule, overwrite-in-output, info, escalated or waiting.
    """
    caps = [caption(b) for b in buttons]
    text = (body or "") + " " + " ".join(buttons)

    def pick(wanted: Iterable[str]) -> str | None:
        for w in wanted:
            if caption(w) in caps:
                return buttons[caps.index(caption(w))]
        return None

    if SENSITIVE.search(text):
        return None, "sensitive"
    for pattern, wanted in rules:
        if re.search(pattern, text, re.IGNORECASE):
            hit = pick(wanted)
            if hit:
                return hit, "rule"
    dirs = [d for d in allowed_dirs if d]
    if dirs and OVERWRITE.search(text):
        low = os.path.normcase(text)
        if any(_norm_path(d) in low for d in dirs):
            hit = pick(YES)
            if hit:
                return hit, "overwrite-in-output"
    if len(caps) == 1 and caps[0] in INFO_ONLY:
        return buttons[0], "info"
    if age >= escalate_after:
        return pick(SAFE_ESCAPE) or CLOSE, "escalated"
    return None, "waiting"


def pids_by_image(*names: str) -> list[int]:
    """Return the PIDs of running processes whose image name matches one of ``names``."""
    if os.name != "nt" or not names:
        return []
    wanted = {n.lower() for n in names}
    out = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout
    pids = []
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[0].strip('"').lower() in wanted:
            try:
                pids.append(int(parts[1].strip('"')))
            except ValueError:
                pass
    return pids


def pid_of_window(hwnd: int) -> int | None:
    """Return the PID that owns a window handle (for example ``excel.Hwnd``)."""
    if os.name != "nt" or not hwnd:
        return None
    import ctypes
    from ctypes import wintypes

    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(int(hwnd), ctypes.byref(pid))
    return pid.value or None


def _descendants(pids: set[int]) -> set[int]:
    """Return all descendant PIDs of ``pids`` (Toolhelp32 snapshot, no extra packages)."""
    if os.name != "nt" or not pids:
        return set()
    import ctypes
    from ctypes import wintypes

    class ProcessEntry32(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return set()
    parent: dict[int, list[int]] = {}
    try:
        entry = ProcessEntry32()
        entry.dwSize = ctypes.sizeof(ProcessEntry32)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            parent.setdefault(entry.th32ParentProcessID, []).append(entry.th32ProcessID)
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    found: set[int] = set()
    stack = list(pids)
    while stack:
        for child in parent.get(stack.pop(), []):
            if child not in found and child not in pids:
                found.add(child)
                stack.append(child)
    return found


class DialogGuard(threading.Thread):
    """Watch the dialogs of one or more processes and answer them with :func:`decide`.

    ``target`` is a PID, a list of PIDs or a callable returning PIDs (for out-of-process COM
    servers that start later or are not children of the started process). Child processes are
    included. After the run: ``answered`` (body, button, reason), ``unknown`` (body, buttons) for
    dialogs no rule covered, ``escalated`` and ``sensitive`` (body, buttons).
    """

    def __init__(
        self,
        target: PidSource,
        rules: Iterable[Rule] = (),
        escalate_after: float | None = None,
        allowed_dirs: Iterable[str] | None = None,
        name: str = "APP",
        dialog_classes: Sequence[str] = DIALOG_CLASSES,
        include_children: bool = True,
        poll: float = 0.4,
        echo: bool = True,
    ) -> None:
        super().__init__(daemon=True, name="dialog-guard-" + name)
        self.target = target
        self.rules = list(rules)
        env = os.environ.get("DIALOG_ESCALATE_AFTER")
        self.escalate_after = float(
            escalate_after if escalate_after is not None else (env or 20.0)
        )
        self.allowed_dirs = list(allowed_dirs or [])
        self.app_name = name
        self.dialog_classes = tuple(dialog_classes)
        self.include_children = include_children
        self.poll = poll
        self.echo = echo
        self.stop_flag = threading.Event()
        self.answered: list[tuple[str, str, str]] = []
        self.unknown: list[tuple[str, list[str]]] = []
        self.escalated: list[tuple[str, list[str]]] = []
        self.sensitive: list[tuple[str, list[str]]] = []
        self._first_seen: dict[int, float] = {}
        self._pressed: dict[int, float] = {}
        self._reported: set[tuple[str, tuple[str, ...]]] = set()

    def stop(self) -> None:
        """Stop watching (the thread ends within one poll interval)."""
        self.stop_flag.set()

    def _say(self, text: str) -> None:
        if self.echo:
            print(text, flush=True)

    def pids(self) -> set[int]:
        """Return the PIDs currently watched."""
        if callable(self.target):
            pids = set(self.target())
        elif isinstance(self.target, int):
            pids = {self.target}
        else:
            pids = set(self.target)
        if self.include_children:
            pids |= _descendants(pids)
        return pids

    def report_lines(self) -> list[str]:
        """Return one line per answered dialog and per dialog left for the user."""
        lines = [
            f"{self.app_name} DIALOG answered ({r}): {b[:160]!r} -> {btn}"
            for b, btn, r in self.answered
        ]
        lines += [
            f"UNANSWERED {self.app_name} DIALOG (needs the user): {b[:200]!r} buttons={btns}"
            for b, btns in self.sensitive
        ]
        return lines

    def run(self) -> None:
        if os.name != "nt":
            return
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        smto_abortifhung = 0x0002

        def text_of(h: int) -> str:
            n = user32.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(max(n, 0) + 1)
            user32.GetWindowTextW(h, buf, n + 1)
            return buf.value

        def wm_gettext(h: int) -> str:
            buf = ctypes.create_unicode_buffer(4096)
            res = wintypes.DWORD()
            user32.SendMessageTimeoutW(
                h,
                0x000D,
                4096,
                ctypes.cast(buf, ctypes.c_void_p),
                smto_abortifhung,
                1000,
                ctypes.byref(res),
            )
            return buf.value

        def cls_of(h: int) -> str:
            buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(h, buf, 64)
            return buf.value

        def dialogs(pids: set[int]) -> list[int]:
            found: list[int] = []

            def cb(h: int, _: int) -> bool:
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                if (
                    pid.value in pids
                    and user32.IsWindowVisible(h)
                    and cls_of(h) in self.dialog_classes
                ):
                    found.append(h)
                return True

            user32.EnumWindows(enum_proc(cb), 0)
            return found

        def children(h: int) -> list[int]:
            kids: list[int] = []

            def cb(c: int, _: int) -> bool:
                kids.append(c)
                return True

            user32.EnumChildWindows(h, enum_proc(cb), 0)
            return kids

        def press(dlg: int, btn: int | None) -> None:
            res = wintypes.DWORD()
            if btn:
                user32.SendMessageTimeoutW(
                    btn, 0x00F5, 0, 0, smto_abortifhung, 2000, ctypes.byref(res)
                )  # BM_CLICK
                time.sleep(0.5)
                if user32.IsWindow(dlg) and user32.IsWindowVisible(dlg):
                    # some dialogs ignore BM_CLICK from another thread: send the button's command
                    user32.PostMessageW(dlg, 0x0111, user32.GetDlgCtrlID(btn), btn)
            else:
                user32.PostMessageW(dlg, 0x0010, 0, 0)  # WM_CLOSE

        while not self.stop_flag.is_set():
            open_now: set[int] = set()
            for h in dialogs(self.pids()):
                open_now.add(h)
                first = self._first_seen.setdefault(h, time.time())
                kids = children(h)
                texts = [
                    text_of(k) if cls_of(k) == "Static" else wm_gettext(k)
                    for k in kids
                    if cls_of(k) in TEXT_CLASSES
                ]
                body = " ".join(t for t in texts if t) or text_of(h)
                # check boxes and radio buttons are Buttons too: only push buttons may be pressed
                buttons = [
                    (k, text_of(k))
                    for k in kids
                    if cls_of(k) == "Button"
                    and text_of(k)
                    and (user32.GetWindowLongW(k, -16) & 0xF) in (0, 1)
                ]
                captions = [t for _, t in buttons]
                choice, reason = decide(
                    body,
                    captions,
                    self.rules,
                    time.time() - first,
                    self.escalate_after,
                    self.allowed_dirs,
                )
                key = (body, tuple(captions))
                if reason == "sensitive":
                    if key not in self._reported:
                        self._reported.add(key)
                        self.sensitive.append((body, captions))
                        self._say(
                            f"UNANSWERED {self.app_name} DIALOG (sign-in/licence/elevation, "
                            f"needs the user): {body[:200]!r} buttons={captions}"
                        )
                    continue
                if reason != "rule" and key not in self._reported:
                    self._reported.add(key)
                    self.unknown.append((body, captions))
                    self._say(
                        f"{self.app_name} DIALOG (not in rules): {body[:200]!r} buttons={captions}"
                    )
                if choice is None or time.time() - self._pressed.get(h, 0.0) < 3.0:
                    continue
                self._pressed[h] = time.time()
                self.answered.append((body, choice, reason))
                if reason == "escalated":
                    self.escalated.append((body, captions))
                self._say(
                    f"{self.app_name} DIALOG answered ({reason}): {body[:120]!r} -> {choice}"
                )
                press(h, next((k for k, t in buttons if t == choice), None))
            for h in list(self._first_seen):
                if h not in open_now:
                    del self._first_seen[h]
                    self._pressed.pop(h, None)
            self.stop_flag.wait(self.poll)


def watch(
    pid: int | Iterable[int] | None = None,
    *,
    images: Sequence[str] = (),
    hwnd: int | None = None,
    include_self: bool = False,
    **kwargs: object,
) -> DialogGuard:
    """Start and return a guard for a process, image names, a window owner and/or this process.

    Image names are resolved on every poll, so a COM server that starts after the guard is covered.
    Use ``include_self=True`` for in-process COM servers (their dialogs appear in this process).
    """
    fixed: set[int] = set()
    if isinstance(pid, int):
        fixed.add(pid)
    elif pid is not None:
        fixed.update(pid)
    owner = pid_of_window(hwnd) if hwnd else None
    if owner:
        fixed.add(owner)
    if include_self:
        fixed.add(os.getpid())
    if not fixed and not images:
        raise ValueError(
            "give a pid, image names, a window handle or include_self=True"
        )

    def source() -> set[int]:
        return fixed | set(pids_by_image(*images)) if images else set(fixed)

    guard = DialogGuard(source, **kwargs)  # type: ignore[arg-type]
    guard.start()
    return guard


@contextmanager
def guarded(*args: object, **kwargs: object) -> Iterator[DialogGuard]:
    """Context manager around :func:`watch`: stops the guard and prints its report on exit."""
    guard = watch(*args, **kwargs)  # type: ignore[arg-type]
    try:
        yield guard
    finally:
        guard.stop()
        for line in guard.report_lines():
            guard._say(line)
