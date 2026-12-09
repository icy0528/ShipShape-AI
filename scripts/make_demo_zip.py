"""Create the deterministic ZIP used by the Phase 7 demo.

The fixture contains exactly one safely patchable Ruff F401 finding and a
pytest test so the approval/verification flow can be demonstrated end to end.
"""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

FILES = {
    "app.py": (
        "import os\n"
        "\n"
        "\n"
        "def hello():\n"
        "    return 'hello from ShipShape'\n"
    ),
    "tests/test_app.py": (
        "import app\n"
        "\n"
        "\n"
        "def test_hello():\n"
        "    assert app.hello() == 'hello from ShipShape'\n"
    ),
    "conftest.py": (
        "import sys\n"
        "from pathlib import Path\n"
        "\n"
        "sys.path.insert(0, str(Path(__file__).parent))\n"
    ),
    "README.md": (
        "# ShipShape demo fixture\n"
        "\n"
        "This project intentionally contains one unused import (F401).\n"
        "The automated patch removes it only after approval and verification.\n"
    ),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("/tmp/shipshape-demo.zip"),
        help="Output ZIP path (default: /tmp/shipshape-demo.zip)",
    )
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in FILES.items():
            archive.writestr(name, content)
    print(args.output)


if __name__ == "__main__":
    main()
