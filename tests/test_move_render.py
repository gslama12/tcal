"""Moving an event with move_up / move_down moves its painted block by the step and keeps
its height (user report: a 07:30-08:15 event changed height, other moves didn't show)."""

from datetime import datetime, timedelta

import pytest
from conftest import TODAY, RecordingApp
from rich.color import Color

from tcal.model import Event
from tcal.providers.fake import FakeProvider
from tcal.store import Store
from tcal.sync import SyncEngine
from tcal.tz import local_zone
from tcal.ui.theme import event_colors
from tcal.ui.timelayout import LOWER_HALF, UPPER_HALF, sub_columns
from tcal.ui.timepaint import paint
from tcal.ui.widgets.timegrid import TimeGrid

SIZE = (140, 45)  # 35-row grid: 2 rows/hour


SUN = TODAY + timedelta(days=4)  # its morning is free in the demo data


def at(hhmm: str) -> datetime:
    return datetime.combine(SUN, datetime.strptime(hhmm, "%H:%M").time(), local_zone())


@pytest.fixture
def provider() -> FakeProvider:
    provider = FakeProvider(today=TODAY)
    provider.create_event(Event("gym", "sport", "Gym", at("07:30"), at("08:15")))
    return provider


def painted_halves(grid: TimeGrid) -> tuple[int, int]:
    """The half rows (of the whole grid) the selected Gym block's fill covers on screen."""
    (block,) = [b for b in grid._block_list() if b.occ.event.uid == "gym"]
    frame = grid._frame()
    fill = Color.parse(event_colors(frame.color(block.occ.calendar_id), frame.palette, True)[0])
    x = sub_columns(block, frame.xs)[1] - 1  # right of its text
    lines = paint(frame, grid.size.width, grid.size.height)
    covered: list[int] = []
    for y in range(frame.header, grid.size.height):
        segment = next(iter(lines[y].crop(x, x + 1)))
        row, style = y - frame.header + frame.top, segment.style
        assert style is not None
        if segment.text in (LOWER_HALF, UPPER_HALF) and style.color == fill:
            covered.append(2 * row + (segment.text == LOWER_HALF))
        elif segment.text not in (LOWER_HALF, UPPER_HALF) and style.bgcolor == fill:
            covered += [2 * row, 2 * row + 1]
    assert covered == list(range(covered[0], covered[-1] + 1))
    return covered[0], covered[-1] + 1


@pytest.mark.parametrize(("key", "step"), [("K", -1), ("J", 1)])
async def test_each_move_moves_the_block_a_half_row(
    app: RecordingApp, provider: FakeProvider, store: Store, key: str, step: int
) -> None:
    async with app.run_test(size=SIZE) as pilot:
        grid = app.query_one(TimeGrid)
        gym = next(o for o in grid._occurrences() if o.event.uid == "gym")
        grid.select(gym)
        await pilot.pause()
        top, bottom = painted_halves(grid)
        assert (top, bottom) == (30, 33)  # 07:30-08:15: row 15 and the upper half of 16
        for i in range(1, 9):
            await pilot.press(key)
            SyncEngine(provider, store, today=TODAY).sync()  # pushed and pulled back
            app.refresh_data()
            await pilot.pause()
            assert grid.selected is not None and grid.selected.event.uid == "gym"
            assert grid.selected.start == at("07:30") + timedelta(minutes=15 * step * i)
            assert painted_halves(grid) == (top + step * i, bottom + step * i)
        (cal,) = [c for c in provider.list_calendars() if c.id == "sport"]
        server = provider.fetch_events(cal, at("00:00"), at("00:00") + timedelta(days=1))
        assert next(e for e in server if e.uid == "gym").start == at("07:30") + timedelta(
            minutes=15 * step * 8
        )
