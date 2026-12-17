"""Drive Excel through COM with every pop-up handled: VBA MsgBox, link and save prompts.

Run on Windows with Excel installed: ``python guard_excel_com.py <workbook.xlsx> <output folder>``.
"""

import shutil
import sys
from pathlib import Path

from desktop_dialog_guard import pid_of_window, watch


def main(workbook: str, out_dir: str) -> None:
    import win32com.client

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    copy = out / Path(workbook).name
    shutil.copyfile(workbook, copy)  # never open the source in place
    xl = win32com.client.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = (
        False  # suppresses Excel's own alerts; macros' MsgBox needs the guard
    )
    guard = watch(
        pid_of_window(xl.Hwnd),
        rules=[(r"save (the )?changes", ("No", "Don't Save"))],
        allowed_dirs=[str(out)],
        name="EXCEL",
    )
    try:
        wb = xl.Workbooks.Open(str(copy), UpdateLinks=0, ReadOnly=True)
        print(wb.Worksheets(1).Range("A1").Value)
        wb.Close(SaveChanges=False)
    finally:
        xl.Quit()
        guard.stop()
        print("\n".join(guard.report_lines()))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
