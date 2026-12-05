"""Pure geometry of the Week time grid (no widgets), shared with the month view.

``TimeScale`` maps minutes to grid rows (``fit_scale`` fits a day range to a
height); ``layout_blocks`` stacks overlapping timed occurrences (``cascade``),
``layout_bars`` all-day / multi-day ones into strip lanes (``is_bar`` decides which).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from fractions import Fraction
from typing import Any, TypeVar

from tcal.model import Occurrence

# A span edge: a day index, or ``(half row, minute)`` so that events whose times
# overlap count as overlapping even when they round to touching half rows.
Edge = TypeVar("Edge", int, tuple[int, int])

ZOOMS = (1, 2, 3, 4, 6, 8)  # rows per hour
INDENT = 2  # cells per cascade level of overlapping events
MIN_WIDTH = 4  # narrowest event block; a cluster needing narrower ones collapses
MINUTES = 24 * 60
LOWER_HALF, UPPER_HALF = "▄", "▀"  # a block's top / last row it covers only half of


def _nearest(x: Fraction) -> int:
    """``x`` rounded to the nearest integer, ties down."""
    return math.ceil(x - Fraction(1, 2))


@dataclass(frozen=True)
class TimeScale:
    """Mapping between minutes after midnight and grid rows: ``rows_per_hour`` whole
    rows per hour from midnight (a zoom level), so every hour cell has as many rows.

    A minute belongs to the row whose start is nearest (ties: the earlier row), so the
    cursor, hour labels and now line all round the same way; 24:00 is the end of the
    grid. Event blocks are placed in half rows (``halves``): their height depends only
    on their duration.
    """

    rows_per_hour: int

    @property
    def per_row(self) -> Fraction:
        return Fraction(60, self.rows_per_hour)

    @property
    def total_rows(self) -> int:
        return 24 * self.rows_per_hour

    def row_of(self, minute: int) -> int:
        """The row whose start is nearest ``minute`` (24:00: the row after the last)."""
        if minute >= MINUTES:
            return self.total_rows
        return min(_nearest(minute / self.per_row), self.total_rows - 1)

    def minute_of(self, row: int) -> int:
        """Start minute of ``row`` (``row_of`` round-trips)."""
        return max(0, math.ceil(row * self.per_row))

    def halves(self, start: int, end: int) -> tuple[int, int]:
        """Half rows [top, bottom) of an event block for the minutes [start, end).

        The top is the half row nearest ``start``; the height is the duration in half rows
        (rounded, at least one row), so it never depends on the start. A block running
        to 24:00 ends on the grid's last line; near midnight blocks are clipped to the grid.
        """
        half = self.per_row / 2
        last = 2 * self.total_rows
        height = max(2, _nearest((end - start) / half))
        if end >= MINUTES:
            return max(0, last - height), last
        top = min(_nearest(start / half), last - 2)
        return top, min(top + height, last)


def fit_scale(height: int, start: int, end: int) -> TimeScale:
    """The largest zoom level that shows the minutes [start, end) in ``height`` rows
    (at least the smallest). Spare rows show the hours around them, or stay empty
    below 24:00 when the whole day is shorter than ``height``.
    """
    fitting = [z for z in ZOOMS if (end - start) * z <= height * 60]
    return TimeScale(fitting[-1] if fitting else ZOOMS[0])


def _greedy(spans: Sequence[tuple[Edge, Edge]], order: Sequence[int]) -> dict[int, int]:
    """Assign each span (in ``order``) the first lane that is free at its start."""
    lane_ends: list[Edge] = []
    lanes: dict[int, int] = {}
    for i in order:
        start, end = spans[i]
        lane = next((k for k, e in enumerate(lane_ends) if e <= start), len(lane_ends))
        if lane == len(lane_ends):
            lane_ends.append(end)
        else:
            lane_ends[lane] = end
        lanes[i] = lane
    return lanes


def _order(spans: Sequence[tuple[Edge, Edge]]) -> list[int]:
    """Indices by start, the longer span first."""
    by_end = sorted(range(len(spans)), key=lambda i: spans[i][1], reverse=True)
    return sorted(by_end, key=lambda i: spans[i][0])


def pack_lanes(spans: Sequence[tuple[Edge, Edge]]) -> list[int]:
    """Lane per [start, end) span so that spans in one lane never overlap."""
    lanes = _greedy(spans, _order(spans))
    return [lanes[i] for i in range(len(spans))]


def cascade(spans: Sequence[tuple[Edge, Edge]]) -> list[tuple[int, int, int]]:
    """``(depth, column, columns)`` per [start, end) span for the stacked layout.

    Google-style cascade: spans are taken by start (the longer first, so of two
    with the same start the shorter goes on top); each is one level deeper than
    the deepest earlier span it overlaps (touching is no overlap). Spans with the
    same start *and* end would cover each other, so they share one level side by
    side (``column`` of ``columns``).
    """
    result: list[tuple[int, int, int]] = [(0, 0, 1)] * len(spans)
    same: dict[tuple[Edge, Edge], list[int]] = {}
    for i in _order(spans):
        same.setdefault(spans[i], []).append(i)
    placed: list[tuple[tuple[Edge, Edge], int]] = []  # (span, depth), earlier first
    for span, members in same.items():
        start, end = span
        depth = 1 + max((d for (s, e), d in placed if s < end and start < e), default=-1)
        placed.append((span, depth))
        for col, i in enumerate(members):
            result[i] = (depth, col, len(members))
    return result


def _clusters(spans: Sequence[tuple[Edge, Edge]]) -> list[list[int]]:
    """Indices of transitively overlapping spans, in ``_order`` (the cascade's)."""
    clusters: list[list[int]] = []
    ends: list[Edge] = []  # the end of the current cluster
    for i in _order(spans):
        start, end = spans[i]
        if not clusters or start >= ends[-1]:
            clusters.append([])
            ends.append(end)
        clusters[-1].append(i)
        ends[-1] = max(ends[-1], end)
    return clusters


def is_bar(occ: Occurrence) -> bool:
    """All-day and >= 24 h events go to the all-day strip, not the grid."""
    return occ.all_day or occ.end - occ.start >= timedelta(days=1)


def minute_in(day: date, moment: datetime) -> int:
    """Wall-clock minute of ``moment`` relative to ``day``, clamped to [0, 1440]."""
    if moment.date() < day:
        return 0
    if moment.date() > day:
        return MINUTES
    return moment.hour * 60 + moment.minute


@dataclass(frozen=True)
class Block:
    """A timed occurrence drawn in day column ``day``, rows [top, bottom): from the lower
    half of its top row if ``half_top``, to the upper half of its last row if ``half_bottom``."""

    occ: Occurrence
    day: int
    top: int
    bottom: int
    depth: int = 0  # cascade level: indented ``INDENT`` cells per level
    col: int = 0  # side by side with events of the same times: column ``col`` of ``cols``
    cols: int = 1
    group: tuple[Occurrence, ...] = ()  # a collapsed cluster: its events (``occ`` first)
    half_top: bool = False
    half_bottom: bool = False

    @classmethod
    def of_halves(cls, occ: Occurrence, day: int, top: int, bottom: int, **kw: Any) -> "Block":
        """The block over the half rows [top, bottom)."""
        rows = top // 2, (bottom + 1) // 2
        return cls(occ, day, *rows, **kw, half_top=top % 2 == 1, half_bottom=bottom % 2 == 1)

    @property
    def halves(self) -> tuple[int, int]:
        """The half rows [top, bottom) it covers."""
        return 2 * self.top + self.half_top, 2 * self.bottom - self.half_bottom

    def partial(self, row: int) -> str:
        """``"▄"`` / ``"▀"`` if only the lower / upper half of ``row`` is the block's, else ``""``."""
        if self.half_top and row == self.top:
            return LOWER_HALF
        return UPPER_HALF if self.half_bottom and row == self.bottom - 1 else ""

    @property
    def occs(self) -> tuple[Occurrence, ...]:
        """The occurrences drawn in this block."""
        return self.group or (self.occ,)


@dataclass(frozen=True)
class Bar:
    """An all-day / multi-day occurrence over day columns [first, last) in ``lane``."""

    occ: Occurrence
    first: int
    last: int
    lane: int


def layout_blocks(
    occs: Sequence[Occurrence],
    days: Sequence[date],
    scale: TimeScale,
    width: int | None = None,
) -> list[Block]:
    """Grid blocks of the timed occurrences, clipped per day and stacked (``cascade``),
    in drawing order (bottom first).

    Blocks are placed in half rows (``TimeScale.halves``); events crossing midnight
    get one block per day. Events overlap if their half rows or their times do (so a
    short overlap shows even when the half rows only touch). A cluster with a block
    narrower than ``MIN_WIDTH`` in a day column ``width`` cells wide becomes one
    block over the whole column (``group``).
    """
    blocks: list[Block] = []
    for i, day in enumerate(days):
        spans: list[tuple[Occurrence, int, int]] = []  # (occ, top, bottom) in half rows
        minutes: list[tuple[int, int]] = []
        for occ in occs:
            if is_bar(occ):
                continue
            start, end = minute_in(day, occ.start), minute_in(day, occ.end)
            if start < end or (start == end and occ.start.date() == day and start < MINUTES):
                spans.append((occ, *scale.halves(start, end)))
                minutes.append((start, end))
        edges = [((t, s), (b, e)) for (_, t, b), (s, e) in zip(spans, minutes, strict=True)]
        stacked = cascade(edges)
        for cluster in _clusters(edges):
            if width is not None and any(_width(width, stacked[j]) < MIN_WIDTH for j in cluster):
                top, bottom = spans[cluster[0]][1], max(spans[j][2] for j in cluster)
                group = tuple(sorted((spans[j][0] for j in cluster), key=_by_start))
                blocks.append(Block.of_halves(group[0], i, top, bottom, group=group))
                continue
            for j in cluster:  # in cascade order: the lower block first
                (occ, top, bottom), (depth, col, cols) = spans[j], stacked[j]
                blocks.append(Block.of_halves(occ, i, top, bottom, depth=depth, col=col, cols=cols))
    return blocks


def _width(width: int, stacked: tuple[int, int, int]) -> int:
    """Narrowest block width of a ``(depth, col, cols)`` block (1-col gaps)."""
    depth, _, cols = stacked
    return (width - INDENT * depth + 1) // cols - 1


def _by_start(occ: Occurrence) -> tuple[datetime, datetime]:
    return occ.start, occ.end


def layout_bars(occs: Sequence[Occurrence], days: Sequence[date]) -> list[Bar]:
    """Strip bars of the all-day / multi-day occurrences, packed into lanes."""
    first_day = days[0]
    spans: list[tuple[Occurrence, int, int]] = []
    for occ in occs:
        if not is_bar(occ):
            continue
        end = occ.end.date() if occ.end.time() == time() else occ.end.date() + timedelta(days=1)
        first = max(0, (occ.start.date() - first_day).days)
        last = min(len(days), (end - first_day).days)
        if first < last:
            spans.append((occ, first, last))
    lanes = pack_lanes([(first, last) for _, first, last in spans])
    return [Bar(occ, f, la, lane) for (occ, f, la), lane in zip(spans, lanes, strict=True)]


def sub_columns(block: Block, xs: Sequence[int]) -> tuple[int, int]:
    """[x0, x1) of ``block`` in its day column (``xs``: the column dividers): indented
    by its depth; side-by-side blocks leave a 1-col gap to their right neighbour
    (the last one's gap is the divider)."""
    x0, x1 = xs[block.day] + 1 + INDENT * block.depth, xs[block.day + 1]
    inner = x1 - x0 + 1
    left = x0 + inner * block.col // block.cols
    right = x0 + inner * (block.col + 1) // block.cols - 1
    return left, min(right, x1)


def _overlap(a: tuple[int, int], b: tuple[int, int]) -> int:
    return min(a[1], b[1]) - max(a[0], b[0])


def beside(
    blocks: Sequence[Block], day: int, days: Sequence[date], occ: Occurrence, step: int, width: int
) -> Occurrence | None:
    """The event drawn left (``step`` -1) / right (1) of ``occ`` on day column ``day``
    (a column ``width`` cells wide): in the nearest column holding an event that
    overlaps ``occ`` in time, the one overlapping most (ties: the nearest start)."""
    xs = (0, width)

    def left(block: Block) -> int:
        return sub_columns(replace(block, day=0), xs)[0]

    def span(o: Occurrence) -> tuple[int, int]:
        return minute_in(days[day], o.start), minute_in(days[day], o.end)

    day_blocks = [b for b in blocks if b.day == day]
    here = next((left(b) for b in day_blocks if occ in b.occs), None)
    if here is None:
        return None
    mine = span(occ)
    found = [
        (abs(left(b) - here), -_overlap(span(o), mine), abs(span(o)[0] - mine[0]), o)
        for b in day_blocks
        for o in b.occs
        if (left(b) - here) * step > 0 and _overlap(span(o), mine) > 0
    ]
    return min(found, key=lambda f: f[:3], default=(0, 0, 0, None))[3]


def best_overlap(
    occs: Sequence[Occurrence], day: date, around: tuple[int, int]
) -> Occurrence | None:
    """Of the timed ``occs`` the one overlapping the minutes ``around`` (of ``day``) the
    most (ties: the nearest start); with no overlap the one whose centre is nearest the
    centre of ``around`` (ties: the earlier)."""
    centre = sum(around) / 2

    def span(occ: Occurrence) -> tuple[int, int]:
        return minute_in(day, occ.start), minute_in(day, occ.end)

    def key(occ: Occurrence) -> tuple[int, float, int]:
        start, end = span(occ)
        return (-max(_overlap(span(occ), around), 0), abs((start + end) / 2 - centre), start)

    return min(occs, key=key, default=None)
