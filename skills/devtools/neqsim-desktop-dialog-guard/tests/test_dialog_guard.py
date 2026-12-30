"""Dialog guard: decision rules, and live checks against real Windows message boxes."""

import os
import subprocess
import sys
import time

import pytest
from desktop_dialog_guard import CLOSE, DialogGuard, decide, guarded, pids_by_image

RULES = [(r"switch(ing)? to dynamics", ("Yes",)), (r"save (the )?changes", ("No",))]


def test_rule_wins_over_defaults():
    assert decide("Switch to dynamics now?", ["&Yes", "&No"], RULES) == ("&Yes", "rule")
    assert decide("Save changes to case.usc?", ["Yes", "No", "Cancel"], RULES) == (
        "No",
        "rule",
    )


def test_info_only_dialog_is_dismissed_at_once():
    assert decide("Column did not converge", ["OK"], RULES, age=0.0) == ("OK", "info")


def test_unknown_dialog_waits_then_takes_least_committal_button():
    buttons = ["Yes", "No", "Cancel"]
    assert decide("Delete all streams?", buttons, RULES, 5, 20) == (None, "waiting")
    assert decide("Delete all streams?", buttons, RULES, 25, 20) == (
        "Cancel",
        "escalated",
    )
    assert decide("Proceed?", ["Yes", "No"], RULES, 25, 20) == ("No", "escalated")
    assert decide("Proceed?", ["Yes", "Apply"], RULES, 25, 20) == (CLOSE, "escalated")


def test_sign_in_licence_and_access_prompts_are_never_touched():
    assert decide("Enter your password", ["OK", "Cancel"], RULES, 999) == (
        None,
        "sensitive",
    )
    assert decide("Cannot reach licence server", ["OK"], RULES, 999) == (
        None,
        "sensitive",
    )
    text = "A program is trying to access e-mail address information"
    assert decide(text, ["Allow", "Deny"], RULES, 999) == (None, "sensitive")


def test_overwrite_only_inside_own_output_folder(tmp_path):
    inside = str(tmp_path / "case.usc")
    yes = decide(
        f"{inside} already exists. Replace it?",
        ["Yes", "No"],
        (),
        0,
        20,
        [str(tmp_path)],
    )
    assert yes == ("Yes", "overwrite-in-output")
    other = r"C:\Shared\case.usc already exists. Replace it?"
    assert decide(other, ["Yes", "No"], (), 0, 20, [str(tmp_path)]) == (None, "waiting")


BOX = (
    "import ctypes,sys; r=ctypes.windll.user32.MessageBoxW(0, sys.argv[1], 'guard test',"
    " int(sys.argv[2])); print(r)"
)
windows = pytest.mark.skipif(os.name != "nt", reason="Windows message boxes")


@windows
@pytest.mark.parametrize(
    ("text", "style", "expected"),
    [
        ("Information only", 0x0, 1),  # MB_OK -> IDOK at once
        ("Delete everything?", 0x3, 2),  # MB_YESNOCANCEL -> IDCANCEL after escalation
        ("Save changes to case?", 0x3, 7),  # rule -> IDNO
    ],
)
def test_live_message_box_is_answered(text, style, expected):
    p = subprocess.Popen(
        [sys.executable, "-c", BOX, text, str(style)], stdout=subprocess.PIPE, text=True
    )
    g = DialogGuard(p.pid, rules=RULES, escalate_after=1.0, name="TEST")
    g.start()
    try:
        out, _ = p.communicate(timeout=20)
    finally:
        g.stop()
    assert int(out.strip()) == expected
    assert g.answered and g.answered[0][0].startswith(text[:10])


@windows
def test_live_password_box_is_left_for_the_user():
    p = subprocess.Popen(
        [sys.executable, "-c", BOX, "Enter password", "1"],
        stdout=subprocess.PIPE,
        text=True,
    )
    g = DialogGuard(p.pid, escalate_after=0.5, name="TEST")
    g.start()
    time.sleep(3)
    still_open = p.poll() is None
    g.stop()
    p.kill()
    assert still_open and g.sensitive and not g.answered


@windows
def test_guard_covers_a_process_started_after_it():
    # the PID source is evaluated on every poll, so a COM server that starts later is covered
    late: list[int] = []
    g = DialogGuard(lambda: late, escalate_after=1.0, name="TEST")
    g.start()
    p = subprocess.Popen(
        [sys.executable, "-c", BOX, "Late box", "0"], stdout=subprocess.PIPE, text=True
    )
    late.append(p.pid)
    try:
        out, _ = p.communicate(timeout=20)
    finally:
        g.stop()
    assert int(out.strip()) == 1
    assert any(b.startswith("Late box") for b, _, _ in g.answered)


@windows
def test_pids_by_image_finds_this_interpreter():
    assert os.getpid() in pids_by_image(os.path.basename(sys.executable))


def test_watch_needs_a_target():
    with pytest.raises(ValueError), guarded():
        pass
