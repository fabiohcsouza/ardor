"""`uv run python -m tools.site`: see `build.py`. The date is fixed before the showcase loads, for equal builds."""

import sys

from .clock import freeze

if __name__ == "__main__":
    freeze()
    from .build import main

    sys.exit(main())
