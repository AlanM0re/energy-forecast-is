"""Combine notices accompanying the runtime into a file inside the executable."""

import sys
from importlib.metadata import distributions
from pathlib import Path

source = Path(__file__).parent
out = source.parent / "build" / "ThirdPartyNotices.txt"
out.parent.mkdir(exist_ok=True)
sections = [
    """GridTensor 1.0.0 • Third-party notices

Qt, Qt for Python (PySide6 and Shiboken6) 6.8.3
Copyright The Qt Company Ltd and other contributors.
Qt libraries are used under the GNU Lesser General Public License, version 3.
Source for the corresponding versions:
https://download.qt.io/archive/qt/6.8/6.8.3/single/
https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.8.3-src/
https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.8.3

The application can be rebuilt with modified versions of these shared libraries.
See https://github.com/AlanM0re/energy-forecast-is/tree/gridtensor-v1.0.0/desktop
and desktop/build.ps1. The rights to modify these libraries and debug those
modifications by reverse engineering are preserved.
"""
]
for file in sorted((source / "licenses").glob("*.txt")):
    sections.append(file.read_text(encoding="utf-8"))
cpython = Path(sys.base_prefix) / "LICENSE.txt"
if cpython.is_file():
    sections.append(cpython.read_text(encoding="utf-8", errors="replace"))
for pkg in sorted(distributions(), key=lambda d: d.name.lower()):
    if pkg.name.lower() in {"pip", "setuptools", "wheel"}:
        continue
    docs = [f"{pkg.name} {pkg.version}"]
    for entry in pkg.files or []:
        if entry.name.lower().split(".")[0] in {"copying", "license", "licence", "notice", "authors"}:
            file = Path(pkg.locate_file(entry))
            if file.is_file():
                docs.append(file.read_text(encoding="utf-8", errors="replace"))
    if len(docs) == 1:
        docs.append(
            pkg.metadata.get("License")
            or pkg.metadata.get("License-Expression")
            or f"https://pypi.org/project/{pkg.name}/{pkg.version}/"
        )
    sections.append("\n".join(docs))
out.write_text(("\n\n" + "-" * 72 + "\n\n").join(sections), encoding="utf-8")
