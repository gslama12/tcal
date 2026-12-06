"""The grid stays cohesive at any terminal size (user request): hour labels on the first row
of their hour cell, every block on the rows of its times with its height from its duration,
also after resizing while running."""

from datetime import datetime, timedelta

import pytest
from conftest import TODAY, RecordingApp

from tcal.model import Event
from tcal.providers.fake import FakeProvider
from tcal.tz import local_zone
from tcal.ui.theme import EDGE
from tcal.ui.timelayout import sub_columns
from tcal.ui.widgets.timegrid import TimeGrid

SIZES = [(80, 24), (100, 35), (120, 40), (160, 50), (200, 60)]
EXTRA = [("07:30", "08:15"), ("10:15", "10:45"), ("12:15", "12:30"), ("13:45", "14:15")]
SAT = TODAY + timedelta(days=3)  # free of demo events


def at(hhmm: str) -> datetime:
    return datetime.combine(SAT, datetime.strptime(hhmm, "%H:%M").time(), local_zone())


@pytest.fixture
def provider() -> FakeProvider:
    provider = FakeProvider(today=TODAY)
    for i, (start, end) in enumerate(EXTRA):
        provider.create_event(Event(f"x{i}", "work", f"X{i}", at(start), at(end)))
    return provider


def check(grid: TimeGrid) -> None:
    lines = [grid.render_line(y).text for y in range(grid.size.height)]
    header, top, scale = grid._header_height(), grid._top_row(), grid.scale
    labels = 0
    for y in range(header, len(lines)):
        if lines[y][:2].isdigit() and lines[y][2:5] == ":00":
            assert y - header + top == scale.row_of(int(lines[y][:2]) * 60), lines[y][:5]
            labels += 1
    assert labels
    xs, day = grid._columns(), grid.days().index(SAT)
    for block in grid._block_list():
        if block.day != day:
            continue
        occ, x0 = block.occ, sub_columns(block, xs)[0]
        start = occ.start.hour * 60 + occ.start.minute
        minutes = (occ.end - occ.start).seconds // 60
        assert block.top == scale.row_of(start)
        assert block.bottom - block.top == max(1, minutes * scale.rows_per_hour // 60)
        shown = range(max(block.top, top), min(block.bottom, top + grid._grid_height()))
        assert all(lines[header + row - top][x0] == EDGE for row in shown), occ.summary


@pytest.mark.parametrize("size", SIZES)
async def test_blocks_and_labels_line_up_at_any_size(app: RecordingApp, size) -> None:
    async with app.run_test(size=size) as pilot:
        app.select_date(SAT)
        await pilot.pause()
        grid = app.query_one(TimeGrid)
        grid._scroll(grid.scale.row_of(7 * 60) - grid._top_row())
        await pilot.pause()
        check(grid)
        await pilot.press("plus")
        check(grid)
        width, height = size
        for new in ((width, height + 7), (width + 20, height - 5)):
            await pilot.resize_terminal(*new)
            await pilot.pause()
            check(grid)
