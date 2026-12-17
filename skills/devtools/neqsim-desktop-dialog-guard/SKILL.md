---
name: neqsim-desktop-dialog-guard
version: "1.0.0"
description: "Keeps pop-up dialogs from stopping desktop automation: a watcher answers modal dialogs of UniSim, UniSim Flare, PRO/II, Excel, NETool, Petex and other Windows apps driven via COM or batch - rules first, OK-only at once, unknown dialogs Cancel/Close/No after 20 s, sign-in/licence prompts left for the user - and reports every answer. USE WHEN: a script drives a Windows desktop application or a run hangs silently."
calculation_basis: "advisory"
last_verified: "2026-12-17"
requires:
  python_packages: []
  java_packages: []
  env: ["Windows (the guard is a no-op elsewhere)", "psutil optional (child processes)"]
  network: []
---

# Desktop Dialog Guard

A modal dialog blocks every COM call into an application until a button is pressed. An agent that
does not handle it hangs until its time limit and reports nothing useful. This skill provides one
watcher (`desktop_dialog_guard`) that every desktop-automation skill and ad-hoc script uses, so
pop-ups are answered safely, reported, and never stop progress silently.

## When to Use

- A skill or script drives UniSim Design, UniSim Flare, PRO/II, Excel/Word, NETool, Petex
  (GAP/PROSP/MBAL via OpenServer) or any other Windows application through COM or a batch executable.
- A script attaches to an application the user already has open (`Dispatch(...)` on a running instance).
- A run hangs with no output, or a COM call never returns.

## Inputs

- Which processes to watch: a PID, image names (`unisimdesign.exe`, `UniSimFlare.exe`, `EXCEL.EXE`),
  the owner of a window handle (`excel.Hwnd`), and/or this Python process (in-process COM servers).
- Application rules: `(regex on dialog text and buttons, (buttons in order of preference))`.
- The task's own output folders (the only place where "overwrite?" may be answered Yes).
- Escalation delay for unknown dialogs (default 20 s, environment `DIALOG_ESCALATE_AFTER`).

## Outputs

- One printed line per decision: `<APP> DIALOG answered (rule|info|escalated|overwrite-in-output): <text> -> <button>`
  and `UNANSWERED <APP> DIALOG (needs the user)` for sign-in, licence and elevation prompts.
- `guard.answered`, `guard.escalated`, `guard.sensitive`, `guard.unknown` for the task record.

## Engineering Method

Decision order per dialog (`decide`, pure and unit tested):

1. Sign-in, password, MFA, licence-server, elevation (UAC), certificate and "a program is trying to
   access e-mail" prompts are **never touched** and are reported.
2. Application rules (e.g. UniSim "save changes?" -> No, "switch to dynamics?" -> Yes).
3. "Already exists / overwrite?" -> Yes only when the path in the text is inside an allowed folder.
4. Information-only dialogs (a single OK/Close) -> pressed at once.
5. Anything else still open after the escalation delay -> Cancel, Close or No (in that order),
   otherwise WM_CLOSE.

Never pressed on an unknown dialog: Yes, OK, Save, Delete, Overwrite, Allow. Check boxes and radio
buttons (for example "Do not ask again") are never touched, so user settings do not change. An
escalated dialog means the guarded step did not run as intended: the numbers of that step must not
be used - fix the input and rerun.

## Python Usage Pattern

```python
from desktop_dialog_guard import guarded, pid_of_window, watch

# 1. A process this script starts (batch executable, 32-bit COM host):
proc = subprocess.Popen(cmd)
guard = watch(proc.pid, images=["UniSimFlare.exe"], allowed_dirs=[out], name="FLARE")
...
guard.stop(); print("\n".join(guard.report_lines()))

# 2. Excel/Word through COM (DisplayAlerts does not stop a VBA MsgBox):
xl = win32com.client.DispatchEx("Excel.Application"); xl.DisplayAlerts = False
with guarded(pid_of_window(xl.Hwnd), allowed_dirs=[out], name="EXCEL"):
    xl.Run("'book.xlsm'!Macro1")

# 3. An in-process COM server (dialogs appear in this Python process):
with guarded(include_self=True, name="NETOOL"):
    app = win32com.client.Dispatch("NETool.Application")

# 4. An application the user already has open, from a second terminal:
#    python -m desktop_dialog_guard --image unisimdesign.exe --allow-dir <task folder>
```

Rules: `watch(..., rules=[(r"save (the )?changes", ("No",))])`; on the command line
`--rule "save changes=>No"`.

## Validation Checklist

- [x] `decide` is unit tested for rules, info-only, escalation, sensitive prompts and overwrite.
- [x] Live tests answer real Windows message boxes in another process (OK, Yes/No/Cancel, late start).
- [x] A password box is left open and reported.
- [ ] Add a rule for each recurring harmless dialog of an application instead of raising timeouts.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Run hangs, no output | Script attached to an open application without a guard | `python -m desktop_dialog_guard --image <exe>` or `watch(...)` |
| Excel macro hangs despite `DisplayAlerts=False` | VBA `MsgBox` is not an Excel alert | Guard `pid_of_window(xl.Hwnd)` |
| Flare/OpenServer dialogs not seen | COM server is not a child of the started host | Add `images=["UniSimFlare.exe"]` (resolved every poll) |
| Results used after an escalated dialog | The step was cancelled | Read the report lines; fix and rerun |
| Close of a case hangs | "Save changes?" prompt | Rule `save changes => No`; save explicitly with SaveAs |

## Limitations

- Windows only (no-op elsewhere). Watches standard dialogs (`#32770`); add application classes with
  `dialog_classes` (UniSim also uses `HyNonMDIForm`).
- Does not type text, sign in, accept licences or change settings. Sign-in pages in a browser are
  for the user; Playwright already dismisses JavaScript dialogs unless a handler is registered.
- Answering Cancel/No keeps the run moving but can leave a step undone; the report says which.

## Related NeqSim Functionality

- Used by `neqsim-unisim-flare-automation` (UniSim Flare runs feeding NeqSim `PsvFlareRateLimit`).
- Used by NeqSim's own UniSim tooling pattern (`devtools/unisim_session.py` `PopupWatchdog` in the
  NeqSim repository follows the same safe-button policy).
- Enterprise COM skills (NETool, Petex OpenServer, PROSP/STEA Excel routes) depend on this package.

## References

- Microsoft Win32: `EnumWindows`, `BM_CLICK`, `WM_COMMAND`, `WM_CLOSE`, `SendMessageTimeout`.
- NeqSim repository: https://github.com/equinor/neqsim
