"""Wire routing: run every wire we added or moved along the author's wiring channels.

The author ran wires in shared horizontal and vertical lines (the ceiling line,
the deck line and a few risers). Those lines are read from the unmodified sub in
`base/`. Any wire whose route is not one of the author's own gets a new one:
only horizontal and vertical segments, on the author's lines wherever possible,
with short stubs to reach a part. Only the `nodes` attribute changes, so signals
and power are untouched.
"""

from __future__ import annotations

from collections import Counter
import heapq
from functools import lru_cache
from pathlib import Path

from tools import subfile
from tools.xmltext import (
    ItemBlock,
    XmlEditError,
    apply_replacements,
    iter_item_blocks,
    set_wire_nodes,
)

Point = tuple[int, int]

BASE_SUB_PATH = Path(__file__).resolve().parents[2] / "base" / "The Plague Rat 2.9.4.sub"
GRID = 8
MAX_STUB = 64  # longest total run off the author's lines for one wire, in sub units
MAIN_RUN_WIRES = 3  # a line shared by this many of the author's wires is a main run
COST_MAIN, COST_LINE, COST_OFF = 2, 3, 16  # per sub unit
COST_BEND = 64


def wire_nodes(block: ItemBlock) -> list[tuple[float, float]]:
    """Return a wire's route points; empty for a non-wire or a wire inside a container."""
    wire = block.elem.find("Wire")
    raw = wire.get("nodes") if wire is not None else None
    vals = [float(tok) for tok in (raw or "").split(";") if tok]
    if len(vals) % 2:
        raise XmlEditError(f"Wire #{block.item_id} has an odd number of node values")
    return list(zip(vals[::2], vals[1::2]))


def _snap(point: tuple[float, float]) -> Point:
    """Round a point to the author's 8-unit grid."""
    return (round(point[0] / GRID) * GRID, round(point[1] / GRID) * GRID)


def _unit_edges(a: Point, b: Point) -> list[tuple[Point, Point]]:
    """Split an axis-aligned segment into ordered one-grid-step edges."""
    if a[0] != b[0] and a[1] != b[1]:
        raise XmlEditError(f"Segment {a} -> {b} is not horizontal or vertical")
    lo, hi = min(a, b), max(a, b)
    axis = 0 if a[1] == b[1] else 1
    steps = range(lo[axis], hi[axis], GRID)
    if axis == 0:
        return [((v, lo[1]), (v + GRID, lo[1])) for v in steps]
    return [((lo[0], v), (lo[0], v + GRID)) for v in steps]


@lru_cache(maxsize=1)
def _author() -> tuple[frozenset[tuple[tuple[float, float], ...]], Counter]:
    """Return the author's own routes and how many of their wires share each grid edge."""
    routes = set()
    usage: Counter = Counter()
    for block in iter_item_blocks(subfile.read_sub(BASE_SUB_PATH)):
        pts = wire_nodes(block)
        if not pts:
            continue
        routes.add(tuple(pts))
        edges = set()
        for a, b in zip(pts, pts[1:]):
            sa, sb = _snap(a), _snap(b)
            if sa[0] == sb[0] or sa[1] == sb[1]:
                edges.update(_unit_edges(sa, sb))
        usage.update(edges)
    return frozenset(routes), usage


def _edge_cost(usage: Counter, a: Point, b: Point) -> int:
    """Cost of a straight run, cheapest on the author's shared lines."""
    total = 0
    for edge in _unit_edges(a, b):
        wires = usage[edge]
        rate = COST_MAIN if wires >= MAIN_RUN_WIRES else COST_LINE if wires else COST_OFF
        total += rate * GRID
    return total


def off_channel_length(nodes: list[tuple[float, float]]) -> int:
    """Return how far an axis-aligned route runs off the author's lines."""
    _, usage = _author()
    pts = [_snap(p) for p in nodes]
    return GRID * sum(not usage[e] for a, b in zip(pts, pts[1:]) for e in _unit_edges(a, b))


@lru_cache(maxsize=None)
def route(start: Point, end: Point) -> tuple[Point, ...]:
    """Find the cheapest horizontal/vertical route between two grid points.

    Args:
        start: First route point.
        end: Last route point.

    Returns:
        Corner points including both ends.

    Raises:
        XmlEditError: If the ends coincide.
    """
    if start == end:
        raise XmlEditError(f"Wire starts and ends at the same point {start}")
    _, usage = _author()
    xs = sorted({p[0] for e in usage for p in e if e[0][0] == e[1][0]} | {start[0], end[0]})
    ys = sorted({p[1] for e in usage for p in e if e[0][1] == e[1][1]} | {start[1], end[1]})
    xi, yi = {x: i for i, x in enumerate(xs)}, {y: i for i, y in enumerate(ys)}
    first = (start, -1)
    best: dict[tuple[Point, int], int] = {first: 0}
    came: dict[tuple[Point, int], tuple[Point, int]] = {}
    heap = [(0, start, -1)]
    while heap:
        cost, point, axis = heapq.heappop(heap)
        state = (point, axis)
        if cost > best[state]:
            continue
        if point == end:
            path = [point]
            while state != first:
                state = came[state]
                path.append(state[0])
            path.reverse()
            return tuple(
                p for i, p in enumerate(path)
                if i in (0, len(path) - 1)
                or not (path[i - 1][0] == p[0] == path[i + 1][0]
                        or path[i - 1][1] == p[1] == path[i + 1][1])
            )
        i, j = xi[point[0]], yi[point[1]]
        for ni, nj, new_axis in ((i - 1, j, 0), (i + 1, j, 0), (i, j - 1, 1), (i, j + 1, 1)):
            if not (0 <= ni < len(xs) and 0 <= nj < len(ys)):
                continue
            nxt = (xs[ni], ys[nj])
            bend = COST_BEND if axis not in (-1, new_axis) else 0
            new_cost = cost + bend + _edge_cost(usage, point, nxt)
            key = (nxt, new_axis)
            if new_cost < best.get(key, new_cost + 1):
                best[key] = new_cost
                came[key] = state
                heapq.heappush(heap, (new_cost, nxt, new_axis))
    raise XmlEditError(f"No wire route from {start} to {end}")


def _land_ends(
    corners: tuple[Point, ...],
    start: tuple[float, float],
    end: tuple[float, float],
) -> list[tuple[float, float]]:
    """Join a grid route to its exact end points, which may sit a few units off the grid."""
    pts: list[tuple[float, float]] = [(float(x), float(y)) for x, y in corners]
    for exact in (start, end):
        # Drop straight from the exact end onto the line its first run follows.
        on_line = (exact[0], pts[0][1]) if pts[0][1] == pts[1][1] else (pts[0][0], exact[1])
        pts = ([exact] if on_line == exact else [exact, on_line]) + pts[1:]
        pts.reverse()
    return pts


def route_problems(text: str) -> list[str]:
    """List wires that are neither on an author route nor cleanly on the author's lines.

    Args:
        text: Submarine XML text.

    Returns:
        One message per diagonal segment, zero-length segment or overlong stub.
    """
    routes, _ = _author()
    problems = []
    for block in iter_item_blocks(text):
        pts = wire_nodes(block)
        if not pts or tuple(pts) in routes:
            continue
        name = f"wire #{block.item_id}"
        if any((a[0] != b[0]) == (a[1] != b[1]) for a, b in zip(pts, pts[1:])):
            problems.append(f"{name} has a diagonal or zero-length segment: {pts}")
            continue
        stub = off_channel_length(pts)
        if stub > MAX_STUB:
            problems.append(f"{name} runs {stub} off the wiring channels (max {MAX_STUB}): {pts}")
    return problems


def fix(text: str) -> str:
    """Re-route every wire that does not follow one of the author's own routes.

    Args:
        text: Submarine XML text.

    Returns:
        Updated submarine XML text; only wire `nodes` differ.

    Raises:
        XmlEditError: If nothing needs routing (including a second run) or a
            route cannot stay on the author's lines.
    """
    routes, _ = _author()
    replacements = []
    for block in iter_item_blocks(text):
        pts = wire_nodes(block)
        if not pts or tuple(pts) in routes:
            continue
        new = _land_ends(route(_snap(pts[0]), _snap(pts[-1])), pts[0], pts[-1])
        if new != pts:
            replacements.append((block.start, block.end, set_wire_nodes(block.text, new)))
    if not replacements:
        raise XmlEditError("No wires need routing; wire_routes was already applied")
    result = apply_replacements(text, replacements)
    problems = route_problems(result)
    if problems:
        raise XmlEditError("; ".join(problems))
    return result
