import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

# Keep the suite independent of the developer's own git identity and colors.
os.environ.setdefault("NO_COLOR", "1")
