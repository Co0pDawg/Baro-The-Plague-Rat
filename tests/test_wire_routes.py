"""Tests that every added or moved wire stays on the author's wiring channels."""

from __future__ import annotations

from pathlib import Path
import re
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import build
from tools import subfile
from tools.fixes import wire_routes
from tools.xmltext import XmlEditError, apply_replacements, iter_item_blocks, set_wire_nodes


class WireRoutesTest(unittest.TestCase):
    """Checks on the routing step and on the committed sub."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.base = subfile.read_sub(build.BASE_SUB_PATH)
        cls.before = build.build_xml(cls.base, skip=("wire_routes",))
        cls.after = subfile.read_sub(build.OUTPUT_SUB_PATH)

    def _routes(self, text: str) -> dict[int, list[tuple[float, float]]]:
        return {
            b.item_id: pts for b in iter_item_blocks(text) if (pts := wire_routes.wire_nodes(b))
        }

    def test_built_sub_is_clean(self) -> None:
        """The committed sub has no stray wire; the step before it had many."""
        self.assertEqual(wire_routes.route_problems(self.after), [])
        self.assertGreater(len(wire_routes.route_problems(self.before)), 30)
        author = set(map(tuple, self._routes(self.base).values()))
        ours = [pts for pts in self._routes(self.after).values() if tuple(pts) not in author]
        self.assertGreater(len(ours), 40)
        self.assertLessEqual(max(map(wire_routes.off_channel_length, ours)), 32)

    def test_only_nodes_change(self) -> None:
        """Apart from wire nodes and the checksum, routing changes nothing."""
        def strip(text: str) -> str:
            return re.sub(r'\b(nodes|checkval)="[^"]*"', "", text)

        self.assertEqual(strip(self.before), strip(self.after))

    def test_wire_ends_do_not_move(self) -> None:
        """Each wire still starts and ends where it did."""
        before, after = self._routes(self.before), self._routes(self.after)
        self.assertEqual(before.keys(), after.keys())
        for wire_id, pts in before.items():
            with self.subTest(wire=wire_id):
                self.assertEqual((pts[0], pts[-1]), (after[wire_id][0], after[wire_id][-1]))

    def test_author_routes_untouched(self) -> None:
        """A wire still on its original route is left exactly as the author drew it."""
        base, before, after = (self._routes(t) for t in (self.base, self.before, self.after))
        kept = [w for w, pts in before.items() if base.get(w) == pts]
        self.assertGreater(len(kept), 200)
        for wire_id in kept:
            self.assertEqual(after[wire_id], base[wire_id])

    def test_problems_flag_diagonal_and_stray_runs(self) -> None:
        """A diagonal shortcut and a long run off the channels are both reported."""
        block = next(b for b in iter_item_blocks(self.after) if b.item_id == 160)
        (x0, y0), (x1, y1) = (wire_routes.wire_nodes(block)[i] for i in (0, -1))
        for nodes, expected in (
            ([(x0, y0), (x1, y1)], "diagonal"),
            ([(x0, y0), (x0, y0 - 1000), (x1, y0 - 1000), (x1, y1)], "off the wiring channels"),
        ):
            with self.subTest(expected=expected):
                bad = apply_replacements(
                    self.after, [(block.start, block.end, set_wire_nodes(block.text, nodes))]
                )
                problems = wire_routes.route_problems(bad)
                self.assertEqual(len(problems), 1)
                self.assertIn(expected, problems[0])

    def test_second_run_rejected(self) -> None:
        """Running the step on an already routed sub raises."""
        with self.assertRaises(XmlEditError):
            wire_routes.fix(self.after)


if __name__ == "__main__":
    unittest.main()
