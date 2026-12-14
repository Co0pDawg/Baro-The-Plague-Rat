"""Build the patched submarine file deterministically from the unmodified git base."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import check
from tools import subfile
from tools.fixes import ALL_FIXES
from tools.xmltext import set_attr_in_tag

BASE_REV = "161c3e0"
BASE_SUB_REL = "The Plague Rat - H&H Updated/The Plague Rat 2.9.4.sub"
OUTPUT_SUB_PATH = (
    REPO_ROOT / "The Plague Rat - H&H Updated" / "The Plague Rat - H&H Updated.sub"
)
OLD_SUB_NAME = "The Plague Rat 2.9.4"
NEW_SUB_NAME_XML = "The Plague Rat - H&amp;H Updated"


def build_xml(base_xml: str) -> str:
    """Apply fixes A-E and package rename to unmodified submarine XML text.

    Args:
        base_xml: Unmodified submarine XML text from commit `161c3e0`.

    Returns:
        Patched submarine XML text.
    """
    text = base_xml
    for _, fix_fn in ALL_FIXES:
        text = fix_fn(text)
    return set_attr_in_tag(
        text,
        "Submarine",
        "name",
        NEW_SUB_NAME_XML,
        expected_old=OLD_SUB_NAME,
    )


def main(argv: list[str] | None = None) -> int:
    """Build, check, and write the updated `.sub` file.

    Args:
        argv: Optional CLI argument list (expects no arguments).

    Returns:
        0 on success, 1 on any error or check failure.
    """
    args = sys.argv[1:] if argv is None else argv
    if args:
        print("FAIL usage: python -I tools/build.py", file=sys.stderr)
        return 1

    try:
        raw_base = subfile.git_show_bytes(BASE_REV, BASE_SUB_REL, REPO_ROOT)
        base_xml = subfile.read_sub_bytes(raw_base)
        built_xml = build_xml(base_xml)
    except Exception as err:
        print(f"FAIL build: {err}", file=sys.stderr)
        return 1

    failures, stats = check.check_xml(built_xml)
    for reason in failures:
        print(f"FAIL {reason}", file=sys.stderr)
    if failures:
        return 1

    subfile.write_sub(OUTPUT_SUB_PATH, built_xml)
    subfile.round_trip_check(OUTPUT_SUB_PATH)
    digest = hashlib.sha256(OUTPUT_SUB_PATH.read_bytes()).hexdigest()
    print(
        f"OK built {OUTPUT_SUB_PATH.relative_to(REPO_ROOT)} "
        f"sha256={digest} items={stats['items']} wires={stats['wires']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
