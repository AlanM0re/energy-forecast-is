"""GridTensor for Windows. No HTTP service, no external database."""

import multiprocessing
import os
import sys
import tempfile
import traceback
from pathlib import Path


def main():
    os.environ.pop("DATABASE_URL", None)
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "LOKY_MAX_CPU_COUNT"):
        os.environ[name] = "1"
    checking = len(sys.argv) == 3 and sys.argv[1] == "--self-test"
    if checking:
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
    else:
        root = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local/share") / "GridTensor"
    root.mkdir(exist_ok=True, parents=True)
    os.environ["ENERGY_DATA"] = str(root)
    from PySide6.QtCore import QLocale
    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    app = QApplication([sys.argv[0]])
    app.setApplicationName("GridTensor")
    app.setOrganizationName("GridTensor")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI" if os.name == "nt" else "Inter", 10))
    QLocale.setDefault(QLocale(QLocale.Russian, QLocale.Russia))
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "desktop/grid.png")))
    try:
        from desktop.window import Window

        if checking:
            from desktop.check import exercise

            exercise(app, root, Path(sys.argv[2]))
            return 0
        win = Window(root)
        win.show()
        return app.exec()
    except Exception:
        if checking:
            raise
        file = root / "error.log"
        file.write_text(traceback.format_exc(), encoding="utf-8")
        QMessageBox.critical(None, "GridTensor", f"Ошибка запуска. Подробности в файле {file}")
        return 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        sys.exit(main())
    except Exception:
        if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
            Path(sys.argv[2]).with_suffix(".log").write_text(traceback.format_exc(), encoding="utf-8")
        raise
