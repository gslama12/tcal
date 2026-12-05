"""Event blocks keep their height and move with every step (user report: a moved event
didn't move, a 07:30-08:15 one changed height). Exhaustive over start minutes, durations
and zoom levels, in the layout and in the painted cells."""

from datetime import date, datetime, timedelta

import pytest
from rich.color import Color
from rich.style import Style

from tcal.colors import GREEN
from tcal.model import Event, Occurrence
from tcal.tz import local_zone
from tcal.ui.theme import EDGE, TOKYO_NIGHT, blend, event_colors
from tcal.ui.timelayout import LOWER_HALF, UPPER_HALF, ZOOMS, TimeScale, fit_scale, layout_blocks
from tcal.ui.timepaint import HALF_EDGE, HALF_EDGE_ALPHA, GridFrame, paint

DAY = date(2026, 11, 18)
STARTS = range(0, 24 * 60, 15)
DURATIONS = range(15, 241, 15)
WIDTH = 30  # one day column: dividers at 6 and 30
FILL = Color.parse(event_colors(GREEN, TOKYO_NIGHT, False)[0])


def occ(start: int, minutes: int) -> Occurrence:
    s = datetime.combine(DAY, datetime.min.time(), local_zone()) + timedelta(minutes=start)
    e = s + timedelta(minutes=minutes)
    return Occurrence(Event(f"e{start}", "cal", "x", s, e), s, e)


def halves(scale: TimeScale, start: int, minutes: int) -> tuple[int, int]:
    (block,) = layout_blocks([occ(start, minutes)], [DAY], scale)
    return block.halves


def painted(scale: TimeScale, start: int, minutes: int) -> tuple[int, int]:
    """The half rows the block's fill covers in the painted grid (a cell right of its text)."""
    event = occ(start, minutes)
    blocks = layout_blocks([event], [DAY], scale)
    frame = GridFrame(
        days=[DAY], xs=[6, WIDTH], scale=scale, top=0, strip_rows=0, bars=[], blocks=blocks,
        day=DAY, cursor_rows=range(0), cursor_minute=0, selected=None,
        now=datetime.combine(DAY - timedelta(days=1), datetime.min.time(), local_zone()),
        palette=TOKYO_NIGHT, color=lambda _: GREEN,
    )  # fmt: skip
    lines = paint(frame, WIDTH + 1, frame.header + scale.total_rows)[frame.header :]
    covered: list[int] = []
    for row, line in enumerate(lines):
        segment = line.crop(WIDTH - 2, WIDTH - 1).simplify()
        char, style = next(iter(segment)).text, next(iter(segment)).style
        assert style is not None
        if style.bgcolor == FILL and char not in (LOWER_HALF, UPPER_HALF):
            covered += [2 * row, 2 * row + 1]
        elif char == LOWER_HALF and style.color == FILL:
            covered.append(2 * row + 1)
        elif char == UPPER_HALF and style.color == FILL:
            covered.append(2 * row)
    assert covered == list(range(covered[0], covered[-1] + 1)), "one contiguous block"
    return covered[0], covered[-1] + 1


@pytest.mark.parametrize("rph", ZOOMS)
@pytest.mark.parametrize("minutes", DURATIONS)
def test_height_depends_only_on_the_duration(rph: int, minutes: int) -> None:
    scale = TimeScale(rph)
    expected = max(2, round(minutes * rph / 30 - 1e-9))  # half rows, ties down
    tops = []
    for start in STARTS:
        top, bottom = halves(scale, start, minutes)
        if start + minutes <= 24 * 60:
            assert bottom - top == expected, (start, top, bottom)
        else:  # clipped at midnight: up to the grid's end
            assert bottom == 2 * scale.total_rows
        if start + max(minutes, 60 // rph) <= 24 * 60:  # not pushed up by the grid's end
            tops.append(top)
    assert tops == sorted(tops), "monotonic in the start"
    for top, later in zip(tops, tops[1:], strict=False):
        if rph >= 2:  # half rows of <= 15 min: every 15-min step moves the block
            assert later > top
    for top, later in zip(tops, tops[2:], strict=False):
        assert later > top  # 1 row/hour: half rows of 30 min, every other step moves it


@pytest.mark.parametrize("rph", ZOOMS)
def test_hour_blocks_fill_their_hour_cells(rph: int) -> None:
    scale = TimeScale(rph)
    for hour in range(24):
        (block,) = layout_blocks([occ(60 * hour, 60)], [DAY], scale)
        assert (block.top, block.bottom) == (scale.row_of(60 * hour), scale.row_of(60 * hour + 60))
        assert not block.half_top and not block.half_bottom


@pytest.mark.parametrize("rph", ZOOMS)
@pytest.mark.parametrize("minutes", DURATIONS)
def test_painted_blocks_keep_height_and_move(rph: int, minutes: int) -> None:
    scale = TimeScale(rph)
    last = None
    for start in STARTS:
        if start + max(minutes, 60 // rph) > 24 * 60:
            break
        assert painted(scale, start, minutes) == halves(scale, start, minutes), start
        if last is not None and rph >= 2:
            assert painted(scale, start, minutes)[0] > last
        last = halves(scale, start, minutes)[0]


def test_gym_0730_0815_keeps_its_height() -> None:
    for rph in ZOOMS:
        scale = TimeScale(rph)
        sizes = {
            painted(scale, start, 45)[1] - painted(scale, start, 45)[0] for start in STARTS[:90]
        }
        assert len(sizes) == 1, rph
    # 2 rows/hour: 07:30-08:15 is rows 15 and the upper half of 16; 07:15 starts mid-row 14.
    assert halves(TimeScale(2), 450, 45) == (30, 33)
    assert halves(TimeScale(2), 435, 45) == (29, 32)


@pytest.mark.parametrize("height", range(8, 220))
def test_fit_is_the_largest_fitting_zoom_level(height: int) -> None:
    start, end = 6 * 60 + 30, 24 * 60
    rph = fit_scale(height, start, end).rows_per_hour
    assert rph in ZOOMS
    if rph > ZOOMS[0]:
        assert (end - start) * rph <= height * 60
    bigger = [z for z in ZOOMS if z > rph]
    assert not bigger or (end - start) * bigger[0] > height * 60


@pytest.mark.parametrize("rph", (2, 3))
@pytest.mark.parametrize("start", (15, 30, 45, 75))
@pytest.mark.parametrize("minutes", (45, 50, 75))
def test_accent_bar_reaches_half_rows(rph: int, start: int, minutes: int) -> None:
    """The accent bar runs from the block's first row to its last: in a half row as a
    quadrant (half accent, half fill), never as a full-width accent half block."""
    scale = TimeScale(rph)
    blocks = layout_blocks([occ(start, minutes)], [DAY], scale)
    frame = GridFrame(
        days=[DAY], xs=[6, WIDTH], scale=scale, top=0, strip_rows=0, bars=[], blocks=blocks,
        day=DAY, cursor_rows=range(0), cursor_minute=0, selected=None,
        now=datetime.combine(DAY - timedelta(days=1), datetime.min.time(), local_zone()),
        palette=TOKYO_NIGHT, color=lambda _: GREEN,
    )  # fmt: skip
    (block,) = blocks
    accent, fill = Color.parse(GREEN), event_colors(GREEN, TOKYO_NIGHT, False)[0]
    lines = paint(frame, WIDTH + 1, frame.header + scale.total_rows)[frame.header :]
    for row in range(block.top, block.bottom):
        bar, *rest = lines[row].crop(7, WIDTH).simplify().divide([1])[0]
        half = block.partial(row)
        assert bar.style is not None
        if half:
            assert bar.text == HALF_EDGE[half]
            assert bar.style.color == Color.parse(blend(GREEN, fill, HALF_EDGE_ALPHA))
        else:
            assert (bar.text, bar.style.color) == (EDGE, accent)
        for seg in lines[row].crop(8, WIDTH).simplify():
            assert seg.style is None or seg.style.color != accent, (row, seg.text)



def test_half_rows_meeting_keep_both_fills() -> None:
    """Where one block ends and the next starts in the same row, that row's bar cell shows
    both fills (two bars cannot end in one cell), not the upper block's quadrant."""
    scale = TimeScale(3)
    upper, lower = occ(10 * 60, 75), occ(11 * 60 + 15, 60)  # meet in the middle of row 33
    blocks = layout_blocks([upper, lower], [DAY], scale)
    frame = GridFrame(
        days=[DAY], xs=[6, WIDTH], scale=scale, top=0, strip_rows=0, bars=[], blocks=blocks,
        day=DAY, cursor_rows=range(0), cursor_minute=0, selected=None,
        now=datetime.combine(DAY - timedelta(days=1), datetime.min.time(), local_zone()),
        palette=TOKYO_NIGHT, color=lambda _: GREEN,
    )  # fmt: skip
    a, b = blocks
    assert a.bottom - 1 == b.top == 33 and a.half_bottom and b.half_top
    lines = paint(frame, WIDTH + 1, frame.header + scale.total_rows)[frame.header :]
    (cell,) = lines[33].crop(7, 8).simplify()
    assert (cell.text, cell.style) == (LOWER_HALF, Style(color=FILL.name, bgcolor=FILL.name))
