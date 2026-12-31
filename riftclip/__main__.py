"""python -m riftclip"""
import sys
from pathlib import Path

if not __package__ and not getattr(sys, "frozen", False):  # started by path, as the autostart entry does
    sys.path[0] = str(Path(__file__).parent.parent)

from riftclip.app import main  # noqa: E402

if __name__ == "__main__":
    main()
