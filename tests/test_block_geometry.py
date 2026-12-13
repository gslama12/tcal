"""Event blocks keep their height and move with every step (user report: a moved event
didn't move, a 07:30-08:15 one changed height; half rows looked ragged). Exhaustive over
start minutes, durations and zoom levels, in the layout and in the painted cells."""

from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest
from rich.color import Color

from tcal.colors import BLUE, GREEN
from tcal.model import Event, Occurrence
from tcal.tz import local_zone
from tcal.ui.theme import EDGE, FOLLOW_ALPHA, TOKYO_NIGHT, event_colors
from tcal.ui.timelayout import ZOOMS, TimeScale, fit_scale, layout_blocks
from tcal.ui.timepaint import HOUR_LINE, GridFrame, paint

DAY = date(2026, 11, 18)
STARTS = range(0, 24 * 60, 15)
DURATIONS = range(15, 241, 15)
WIDTH = 30  # one day column: dividers at 6 and 30
FILL = Color.parse(event_colors(GREEN, TOKYO_NIGHT, False)[0])


def occ(start: int, minutes: int, uid: str = "", cal: str = "cal") -> Occurrence:
    s = datetime.combine(DAY, datetime.min.time(), local_zone()) + timedelta(minutes=start)
    e = s + timedelta(minutes=minutes)
    return Occurrence(Event(uid or f"e{start}", cal, "x", s, e), s, e)


def rows(scale: TimeScale, start: int, minutes: int) -> tuple[int, int]:
    (block,) = layout_blocks([occ(start, minutes)], [DAY], scale)
    return block.top, block.bottom


def frame(scale: TimeScale, *occs: Occurrence) -> GridFrame:
    return GridFrame(
        days=[DAY], xs=[6, WIDTH], scale=scale, top=0, strip_rows=0, bars=[],
        blocks=layout_blocks(list(occs), [DAY], scale), day=DAY, cursor_rows=range(0),
        cursor_minute=0, selected=None,
        now=datetime.combine(DAY - timedelta(days=1), datetime.min.time(), local_zone()),
        palette=TOKYO_NIGHT, color=lambda _: GREEN,
    )  # fmt: skip


def painted(scale: TimeScale, start: int, minutes: int) -> tuple[int, int]:
    """The rows the block's fill covers in the painted grid (a cell right of its text)."""
    f = frame(scale, occ(start, minutes))
    lines = paint(f, WIDTH + 1, f.header + scale.total_rows)[f.header :]
    covered = []
    for row, line in enumerate(lines):
        (segment,) = line.crop(WIDTH - 2, WIDTH - 1).simplify()
        assert segment.text not in "▄▀▖▘", "whole rows only"
        if segment.style is not None and segment.style.bgcolor == FILL:
            covered.append(row)
    assert covered == list(range(covered[0], covered[-1] + 1)), "one contiguous block"
    return covered[0], covered[-1] + 1


@pytest.mark.parametrize("rph", ZOOMS)
@pytest.mark.parametrize("minutes", DURATIONS)
def test_height_depends_only_on_the_duration(rph: int, minutes: int) -> None:
    scale = TimeScale(rph)
    tops = []
    for start in STARTS:
        top, bottom = rows(scale, start, minutes)
        if start + minutes <= 24 * 60:
            assert bottom - top == minutes * rph // 60, (start, top, bottom)
            tops.append(top)
        else:  # clipped at midnight: up to the grid's end
            assert bottom == scale.total_rows
    steps = {later - top for top, later in zip(tops, tops[1:], strict=False)}
    assert steps == {rph // 4}, "every 15-min step moves the block by the same rows"


@pytest.mark.parametrize("rph", ZOOMS)
def test_hour_blocks_fill_their_hour_cells(rph: int) -> None:
    scale = TimeScale(rph)
    for hour in range(24):
        assert rows(scale, 60 * hour, 60) == (scale.row_of(60 * hour), scale.row_of(60 * hour + 60))


@pytest.mark.parametrize("rph", ZOOMS)
@pytest.mark.parametrize("minutes", DURATIONS)
def test_painted_blocks_keep_height_and_move(rph: int, minutes: int) -> None:
    scale = TimeScale(rph)
    for start in STARTS:
        if start + minutes > 24 * 60:
            break
        assert painted(scale, start, minutes) == rows(scale, start, minutes), start


def test_odd_minutes_round_to_the_nearest_row() -> None:
    scale = TimeScale(4)
    assert rows(scale, 10 * 60 + 7, 30) == (40, 42)  # 10:07 -> the 10:00 row
    assert rows(scale, 10 * 60 + 8, 30) == (41, 43)  # 10:08 -> the 10:15 row
    assert rows(scale, 10 * 60, 5) == (40, 41)  # at least one row


@pytest.mark.parametrize("height", range(8, 220))
def test_fit_is_the_largest_fitting_zoom_level(height: int) -> None:
    start, end = 6 * 60 + 30, 24 * 60
    rph = fit_scale(height, start, end).rows_per_hour
    assert rph in ZOOMS
    if rph > ZOOMS[0]:
        assert (end - start) * rph <= height * 60
    bigger = [z for z in ZOOMS if z > rph]
    assert not bigger or (end - start) * bigger[0] > height * 60


@pytest.mark.parametrize("rph", ZOOMS)
@pytest.mark.parametrize("start", (15, 30, 45, 75))
@pytest.mark.parametrize("minutes", (15, 45, 75))
def test_accent_bar_runs_from_top_to_bottom(rph: int, start: int, minutes: int) -> None:
    """The accent bar is the thin ``EDGE`` in every row of the block, nothing else."""
    scale = TimeScale(rph)
    f = frame(scale, occ(start, minutes))
    (block,) = f.blocks
    lines = paint(f, WIDTH + 1, f.header + scale.total_rows)[f.header :]
    for row in range(block.top, block.bottom):
        (bar,) = lines[row].crop(7, 8).simplify()
        assert bar.style is not None
        assert (bar.text, bar.style.color) == (EDGE, Color.parse(GREEN))


def fill_at(lines: list, row: int) -> Color | None:
    """The fill of the cell right of the text on grid ``row``."""
    (cell,) = lines[row].crop(WIDTH - 2, WIDTH - 1).simplify()
    assert cell.text == " " and cell.style is not None
    return cell.style.bgcolor


@pytest.mark.parametrize("rph", ZOOMS)
def test_back_to_back_blocks_alternate_their_tone(rph: int) -> None:
    """Events of one calendar back to back would run together (user: "the weird top
    bar of the lower item"): each block right below one of the same colour gets the
    fainter fill, alternating down a chain; whole rows, no line glyphs."""
    scale = TimeScale(rph)
    f = frame(scale, occ(600, 15, "a"), occ(615, 30, "b"), occ(645, 15, "c"), occ(660, 60, "d"))
    lines = paint(f, WIDTH + 1, f.header + scale.total_rows)[f.header :]
    faint = Color.parse(event_colors(GREEN, TOKYO_NIGHT, False, FOLLOW_ALPHA)[0])
    tones = [FILL, faint, FILL, faint]
    for block, tone in zip(f.blocks, tones, strict=True):
        for row in range(block.top, block.bottom):
            assert fill_at(lines, row) == tone
            (bar,) = lines[row].crop(7, 8).simplify()
            assert bar.text == EDGE
    assert HOUR_LINE not in "".join(lines[f.blocks[1].top].text)


def test_tone_only_where_needed() -> None:
    """Other calendars, a selected neighbour and a gap keep the normal fill."""
    scale = TimeScale(4)
    other = occ(630, 30, "o", "cal2")
    colors = {"cal": GREEN, "cal2": BLUE}
    f = replace(frame(scale, occ(600, 30, "a"), other, occ(720, 30, "g")), color=colors.__getitem__)
    lines = paint(f, WIDTH + 1, f.header + scale.total_rows)[f.header :]
    blue = Color.parse(event_colors(BLUE, TOKYO_NIGHT, False)[0])
    assert [fill_at(lines, b.top) for b in f.blocks] == [FILL, blue, FILL]
    upper, lower = occ(600, 30, "a"), occ(630, 30, "b")
    f = replace(frame(scale, upper, lower), selected=upper)
    lines = paint(f, WIDTH + 1, f.header + scale.total_rows)[f.header :]
    assert fill_at(lines, f.blocks[1].top) == FILL
