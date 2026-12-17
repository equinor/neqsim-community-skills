# neqsim-desktop-dialog-guard

Keeps pop-up dialogs from stopping desktop automation. A watcher thread answers modal dialogs of
UniSim Design, UniSim Flare, PRO/II, Excel, NETool, Petex and other Windows applications driven
through COM or batch executables, and reports every answer.

- Instructions: [SKILL.md](./SKILL.md). Category: `devtools`.
- Python package: `desktop_dialog_guard` (`pip install -e .`), command line
  `python -m desktop_dialog_guard --image <exe> --allow-dir <task folder>`.
- Tests: `pytest` (live tests need Windows).
