# PyInstaller recipe, used by build.cmd
from pathlib import Path

ROOT = Path(SPECPATH).parent
PACKAGE = ROOT / "riftclip"

a = Analysis(
    [str(PACKAGE / "__main__.py")],
    pathex=[str(ROOT)],
    datas=[(str(PACKAGE / "web"), "riftclip/web"), (str(PACKAGE / "assets"), "riftclip/assets")],
    excludes=["tkinter", "unittest"],
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="riftclip",
    console=False,
    icon=str(PACKAGE / "assets" / "riftclip.ico"),
)
COLLECT(exe, a.binaries, a.datas, name="riftclip")
