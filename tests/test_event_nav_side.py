"""Event mode h/l: the event beside the selected one, else the adjacent day's best match."""

from datetime import date, datetime, timedelta

import pytest
from conftest import TODAY, RecordingApp

from tcal.model import Event, Occurrence
from tcal.providers.fake import FakeProvider
from tcal.tz import local_zone
from tcal.ui.timelayout import best_overlap
from tcal.ui.widgets import timegrid
from tcal.ui.widgets.timegrid import TimeGrid

SIZE = (140, 45)
THU, FRI, SUN, NEXT_MON = (TODAY + timedelta(days=n) for n in (1, 2, 4, 5))


def at(hhmm: str, day: date = TODAY) -> datetime:
    return datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time(), local_zone())


EVENTS = (  # (summary, day, start, end)
    ("A", TODAY, "09:00", "10:00"),  # A and B: same times, side by side
    ("B", TODAY, "09:00", "10:00"),
    ("E", TODAY, "11:00", "12:00"),
    ("C", TODAY, "13:00", "16:00"),  # D lies on C, cascaded
    ("D", TODAY, "14:00", "15:00"),
    ("F", THU, "08:00", "09:00"),
    ("G", THU, "09:30", "10:30"),
    ("L", THU, "09:00", "10:00"),
    ("H", THU, "14:00", "14:30"),
    ("I", THU, "15:00", "17:00"),
    ("J", SUN, "10:00", "11:00"),
    ("K", NEXT_MON, "10:30", "11:30"),
)


@pytest.fixture
def provider() -> FakeProvider:
    provider = FakeProvider(today=TODAY, demo=False)
    for n, (summary, day, start, end) in enumerate(EVENTS):
        provider.create_event(Event(str(n), "work", summary, at(start, day), at(end, day)))
    mon, tue = TODAY - timedelta(days=2), TODAY - timedelta(days=1)
    for uid, summary, first, last in (("bar1", "Bar1", mon, tue), ("bar2", "Bar2", tue, tue)):
        begin, finish = at("00:00", first), at("00:00", last + timedelta(days=1))
        provider.create_event(Event(uid, "work", summary, begin, finish, all_day=True))
    return provider


@pytest.fixture(autouse=True)
def fixed_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timegrid, "now", lambda: at("10:15"))


def pick(grid: TimeGrid, summary: str) -> None:
    grid.select(next(o for o in grid._occurrences() if o.summary == summary))


def summary(grid: TimeGrid) -> str | None:
    return grid.selected.summary if grid.selected else None


async def test_side_by_side_neighbour_before_the_next_day(app: RecordingApp) -> None:
    async with app.run_test(size=SIZE) as pilot:
        grid = app.query_one(TimeGrid)
        pick(grid, "A")
        await pilot.press("l")
        assert (summary(grid), app.state.day) == ("B", TODAY)
        await pilot.press("h")
        assert summary(grid) == "A" and app.state.day == TODAY
        await pilot.press("h")  # nothing left of A: Tuesday, with only bars
        assert app.state.day == TODAY - timedelta(days=1) and summary(grid) == "Bar1"


async def test_last_column_goes_to_the_day_after(app: RecordingApp) -> None:
    async with app.run_test(size=SIZE) as pilot:
        grid = app.query_one(TimeGrid)
        pick(grid, "B")
        await pilot.press("l")  # Thu: L (9-10) overlaps B fully, G (9:30) half
        assert app.state.day == THU and summary(grid) == "L"


async def test_cascaded_event_is_the_right_neighbour(app: RecordingApp) -> None:
    async with app.run_test(size=SIZE) as pilot:
        grid = app.query_one(TimeGrid)
        pick(grid, "C")
        await pilot.press("l")
        assert summary(grid) == "D" and app.state.day == TODAY
        await pilot.press("h")
        assert summary(grid) == "C"
        await pilot.press("l", "l")  # past D: Thu, I (15-17) overlaps D (14-15) most? no: H
        assert app.state.day == THU and summary(grid) == "H"


async def test_adjacent_day_with_no_overlap_takes_the_nearest_centre(app: RecordingApp) -> None:
    async with app.run_test(size=SIZE) as pilot:
        grid = app.query_one(TimeGrid)
        pick(grid, "E")  # 11-12, centre 11:30: G (10:00 centre) is nearest on Thursday
        await pilot.press("l")
        assert app.state.day == THU and summary(grid) == "G"


async def test_wider_overlap_wins_on_the_adjacent_day(app: RecordingApp) -> None:
    async with app.run_test(size=SIZE) as pilot:
        grid = app.query_one(TimeGrid)
        pick(grid, "I")  # 15-17 on Thu; Wed's C is 13-16, D 14-15
        await pilot.press("h")
        assert app.state.day == TODAY and summary(grid) == "C"


async def test_empty_day_keeps_the_cursor_minute(app: RecordingApp) -> None:
    async with app.run_test(size=SIZE) as pilot:
        grid = app.query_one(TimeGrid)
        pick(grid, "G")
        await pilot.press("l")  # Friday is empty
        assert app.state.day == FRI and grid.selected is None
        assert grid.cursor_time == at("09:30", FRI)
        await pilot.press("l", "l")  # Sat empty, Sun: J (10-11) is nearest to 9:30
        assert app.state.day == SUN and summary(grid) == "J"


async def test_all_day_bar_goes_to_the_next_days_first_bar(app: RecordingApp) -> None:
    async with app.run_test(size=SIZE) as pilot:
        grid = app.query_one(TimeGrid)
        mon = TODAY - timedelta(days=2)
        pick(grid, "Bar1")
        assert app.state.day == mon
        await pilot.press("l")  # Tuesday: Bar1 goes on, and stays on Tuesday
        assert app.state.day == mon + timedelta(days=1) and summary(grid) == "Bar1"
        await pilot.press("l")  # Wednesday has no bar: its first event
        assert app.state.day == TODAY and summary(grid) == "A"


async def test_crossing_the_week_edge(app: RecordingApp) -> None:
    async with app.run_test(size=SIZE) as pilot:
        grid = app.query_one(TimeGrid)
        pick(grid, "J")
        await pilot.press("l")
        assert app.state.day == NEXT_MON and summary(grid) == "K"
        await pilot.press("h")
        assert app.state.day == SUN and summary(grid) == "J"


def occ(summary: str, start: str, end: str) -> Occurrence:
    return Occurrence(Event(summary, "work", summary, at(start), at(end)), at(start), at(end))


def test_best_overlap_prefers_overlap_then_centre_then_earlier() -> None:
    occs = [occ("a", "08:00", "09:00"), occ("b", "10:00", "11:00"), occ("c", "12:00", "13:00")]
    pick_ = lambda lo, hi: best_overlap(occs, TODAY, (lo, hi))  # noqa: E731
    got = pick_(10 * 60 + 30, 12 * 60 + 15)  # b overlaps 30, c 15
    assert got is not None and got.summary == "b"
    got = pick_(9 * 60 + 30, 10 * 60)  # nothing overlaps, centre 9:45: b is nearer than a
    assert got is not None and got.summary == "b"
    got = pick_(11 * 60 + 30, 11 * 60 + 30)  # tie between b and c centres: the earlier
    assert got is not None and got.summary == "b"
    assert best_overlap([], TODAY, (0, 60)) is None
