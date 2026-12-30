---
applyTo: "skills/**/*"
---

# Desktop automation: pop-up dialogs must not stop a run

A skill that drives a Windows desktop application (COM `Dispatch`/`DispatchEx`, a batch executable,
a 32-bit host such as `SysWOW64\cscript.exe` or `powershell.exe`, or an application the user
already has open) must run the dialog guard from `skills/devtools/neqsim-desktop-dialog-guard`
(package `desktop_dialog_guard`) for the whole session:

- Out-of-process server: `watch(proc.pid, images=["<Server>.exe"], allowed_dirs=[out], name="APP")`.
- Excel/Word: set `DisplayAlerts` off and also watch `pid_of_window(app.Hwnd)` (a VBA `MsgBox` is
  not an alert).
- In-process COM server: `watch(include_self=True, ...)`.
- Stop the guard when the session closes and surface `guard.report_lines()` in the result.
- Import it softly (`try: from desktop_dialog_guard import watch`, warn on ImportError) and offer it
  as an optional extra (`dialogs = ["neqsim-skill-desktop-dialog-guard"]`).

Add application rules (`rules=[(regex, ("No",))]`) for recurring harmless dialogs, typically
"save changes?" -> No when the skill saves explicitly. Never answer sign-in, licence, elevation or
access-permission prompts, never press Yes/Save/Delete on an unknown dialog, never tick
"Do not ask again". Document the dialogs answered and the escalation behaviour in `SKILL.md`.
