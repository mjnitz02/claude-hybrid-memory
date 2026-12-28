"""What bin/mem runs: `mem` from this checkout, with nothing installed."""

import sys
from pathlib import Path

# Python puts this directory on the path itself, unless PYTHONSAFEPATH is set.
src = str(Path(__file__).resolve().parent)
if src not in sys.path:
    sys.path.insert(0, src)

from claude_hybrid_memory.cli import main  # noqa: E402

sys.exit(main())
