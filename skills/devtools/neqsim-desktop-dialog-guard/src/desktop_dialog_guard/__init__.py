"""Keep pop-up dialogs from stopping desktop automation (COM, batch executables, UI)."""

from .guard import (
    CLOSE,
    DialogGuard,
    caption,
    decide,
    guarded,
    pid_of_window,
    pids_by_image,
    watch,
)

__all__ = [
    "CLOSE",
    "DialogGuard",
    "caption",
    "decide",
    "guarded",
    "pid_of_window",
    "pids_by_image",
    "watch",
]
