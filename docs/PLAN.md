# tcal — implementation plan & decision log

Terminal calendar (Python + Textual) that syncs with iCloud via CalDAV.
Look & feel modelled on todooit; layout modelled on the Google Calendar web app.

> GitHub issues were not available (gh CLI not authenticated), so decisions are
> tracked here instead. Each work package below = one "issue". Notes are a log: a later
> note overrides an earlier one (stale details are marked *superseded*).

## Status (2026-11-21)

- **Done:** all six work packages plus QA rounds 1–4. Week/month/year/schedule views,
  sidebar, event CRUD (incl. recurring scopes, repeat ends), detail extras, quick add,
  yank/paste/duplicate/move, undo stack (20), goto, search, help, iCloud CalDAV sync with
  offline queue, subscriptions, `tcal login|sync|calendars|doctor|config`, five themes.
  User docs: README.md and the docs site (see "Docs site"; the key table is in
  `site/docs/guide/keybindings.md`).
- **Not verified:** everything against a real iCloud account (only the fake server in
  `tests/icloud_http.py`).
- **Open:** no log file — `logging` warnings from sync (skipped resources) are not visible
  anywhere (H1); no "this and following" edit scope (H2); no drag & drop (D7); one provider
  only (D9).

## Architecture (keep it simple)

```
tcal/
  __main__.py        click CLI: `tcal` (TUI, `--demo`), `tcal login|sync|calendars|doctor`,
                     `tcal config path|edit|check`
  dates.py           pure date helpers: parse_date (goto, event prompt), add_months
  quickadd.py        the event prompt's language: parse, apply
  repeat.py          RRULEs in words, and their ends (UNTIL)
  doctor.py          `tcal doctor` checks
  ics.py             iCalendar text <-> Event (edits written into Event.raw), extras
  paths.py           XDG paths; TCAL_HOME env var relocates config/data/cache into one dir
  config.py          TOML config (~/.config/tcal/config.toml) merged over defaults:
                     account, theme, keybinds, view settings (day_start "06:30", day_end "24:00",
                     row height / zoom, week_start, default view)
  model.py           dataclasses: Calendar(id, name, color, visible, readonly),
                     Event(uid, calendar_id, summary, start, end, all_day, location,
                           description, rrule, recurrence_id, etag, href) ; Occurrence(event, start, end)
  store.py           SQLite cache (stdlib sqlite3): calendars, events (raw ICS + parsed fields),
                     pending ops queue (create/update/delete) for offline edits
  recurrence.py      expand events (RRULE/EXDATE/RECURRENCE-ID) into Occurrences for a date range
  providers/
    base.py          Provider protocol: list_calendars(), fetch_events(cal, start, end),
                     create/update/delete_event(...)
    icloud.py        CalDAV via `caldav` lib, https://caldav.icloud.com, Apple ID + app-specific pw
    fake.py          in-memory provider for tests and `--demo`
    ics_url.py       read-only `[[subscription]]` feeds (webcal/https)
  sync.py            SyncEngine: push pending ops, then pull window (today -3 months .. +12 months);
                     runs in the background, periodic (config interval)
  background.py      SyncRunner: syncs in daemon threads; finish_sync: wait for one after quitting
  credentials.py     password from: keyring -> `password_cmd` in config -> TCAL_PASSWORD env
  source.py          EventSource / StoreSource: the UI's only data access
  tz.py              local zone
  ui/
    app.py           TcalApp: layout, bindings from config, data seam, sync, actions
    state.py         immutable AppState (day, view, hidden calendars)
    keys.py          binding(action): Binding.id == [keys] action
    editing.py       Editor: event prompt and form, yank/paste/duplicate, moves, resizes
    undo.py          UndoHistory (undo + redo); clipboard.py: pure event transforms
    timelayout.py    time-grid geometry; timepaint.py: pure painting; canvas.py; calgrid.py
    sync_status.py   SyncStatus for the status bar
    theme.py         palette (todooit look: dark bg1/bg2/bg3, fg1-3, accent colors), Textual Theme
    styles.tcss
    widgets/
      minical.py     small month calendar (sidebar top)
      calendar_list.py  toggleable calendar list with colors (sidebar)
      view_switcher.py  Week | Month | Year tabs + current range title + "Today"
      timegrid.py    the Week view: cursor/scroll/zoom/selection/mouse (drawing: timepaint)
      month_view.py  6x7 grid with event chips, "+N more"
      year_view.py   12 mini-months, days with events highlighted
      schedule_view.py  upcoming events as a list (A1)
      minimonth.py, day_cursor.py, base.py  shared view helpers
      statusbar.py   mode / sync status / hints (todooit-like bar)
    screens/
      main.py        the base screen (no tab focus cycling)
      event_prompt.py  create by typing one line, live preview card (NL1)
      event_form.py  modal: edit an event field by field (EF1; values: `ui/formvalues.py`)
      event_detail.py  modal: view event, e=edit, d=delete
      help.py        keybinding list
      goto.py        jump to date prompt (parser: `tcal/dates.py`)
      search.py      search events in cache
      prompt.py      the one y/n / scope question box
tests/               pytest + pytest-asyncio, Textual pilot tests, fake provider
```

## Key decisions

- **D1 Stack:** Python ≥3.11, uv, textual, caldav, icalendar, python-dateutil,
  recurring-ical-events, click, keyring, tomllib (stdlib). Dev: pytest, pytest-asyncio, ruff, mypy.
- **D2 iCloud auth:** CalDAV with Apple ID + **app-specific password** (appleid.apple.com).
  No 2FA flow needed. Stored in system keyring via `tcal login`.
- **D3 Offline-first:** UI only reads the SQLite cache; sync runs in the background and
  refreshes the UI on completion. Edits are written to cache + pending-op queue, then pushed.
- **D4 Recurring events:** expanded at read time (recurrence.py). Editing or deleting an
  instance asks "this event" (edit: an override VEVENT with RECURRENCE-ID; delete: EXDATE)
  or "all events" (the series' master). See F4.
- **D5 Time grid:** default visible range 06:30–24:00; zoom changes rows-per-hour (1..8),
  default chosen to fit the terminal height; `day_start`/`day_end` configurable; scrolling
  can reveal 00:00–06:30. *Superseded by MR1 (fit = largest whole zoom level).* The fitted default is a *fractional* rows-per-hour so that
  `day_start`..`day_end` fills the grid exactly (no empty rows below 24:00); its slot times are
  shown rounded up to 5 min. +/- step through the whole zoom levels; zoom-out stops before the
  day gets shorter than the grid.
- **D6 Keybinds:** vim-like, all configurable in `[keys]` of config.toml (action -> list of keys).
  Current defaults (all: `site/docs/guide/keybindings.md`): h/j/k/l move cursor,
  H/L prev/next period, t today, w/m/Y/s week/month/year/schedule view, +/- zoom,
  enter open, v grid mode (E1), a/i new event, A quick add, e edit,
  d delete, u undo, ctrl+r redo, y yank, p paste, D duplicate, J/K/</> move (ctrl+j/k/h/l too),
  o resize mode (RM1), f flash jump (week), g goto date, / search, r sync, c focus calendar
  list, M focus mini month, space toggle calendar, tab mark event (batch copy, B1), b sidebar,
  ? help, q quit, ctrl+s save, esc cancel. (Originally `y` = year view and `dd` delete: see
  S2, Y1.)
- **D7 Mouse:** click date in minical, click calendar checkbox, click view tabs,
  click event to open, click slot to select. No drag & drop.
- **D8 Look:** todooit palette & rounded borders, focused pane gets accent border,
  event blocks use calendar color as background.
- **D9 Multi-provider later:** everything goes through `providers/base.py`.
- **D1a (backend):** recurrence is expanded with python-dateutil (`recurrence.py`), not
  recurring-ical-events (dropped): the cache holds parsed `Event`s, so expanding them
  directly avoids re-parsing iCalendar on every redraw. Series expand in the wall-clock
  time of their own zone (DST-safe); UNTIL in any form is handled.
- Unknown theme (QA2 #1): the TUI falls back to the default theme with a warning notice
  instead of refusing to start; `tcal config check` still reports it as an error.
- Sidebar (QA2 #9/#11): the toggle key pins the user's choice (resizes no longer change it);
  unpinned on a narrow terminal, a sidebar shown by `focus_calendars` hides again when focus
  leaves it. (Text in calendar colours: see "Colour polish".)
- Flash jump (`f`, day/week): `tcal/ui/flash.py` (pure: targets from the `GridFrame`, labels,
  overlay over the painted lines; `timepaint` untouched). todooit's alphabet and red labels, but
  labels mix single keys and pairs (prefix-free) so the targets nearest the cursor get one key;
  targets are events (incl. all-day bars) plus each column's grid-mode slots (G3). While labels
  are up the grid's `on_key` swallows every key; a non-label key cancels and is used up (as in
  todooit).
- Other Apple calendars (more-cals): what Calendar.app shows but tcal did not are calendars
  outside iCloud's CalDAV home. Seen on the real account (via Calendar.app's local database;
  the keychain was not reachable for a live PROPFIND): the iCloud store holds exactly the
  event calendars tcal lists; the holidays calendar ("Österreichische Feiertage",
  `calendars.icloud.com/holidays/at_de-at.ics`, same content as `at_de.ics`) is in a separate
  on-device "Subscribed Calendars" store; Birthdays and an "On My Mac" calendar are local.
  So: holidays are a documented `[[subscription]]` (no new setting). What CalDAV does carry,
  subscriptions made with *Location: iCloud* (`cs:subscribed` collections with a
  `cs:source` URL, skipped before), now become read-only subscription calendars of the
  account (`ICloudProvider.feeds` fetches the feed; a failing one is handled like any
  subscription). The same feed also in the config: the config's name and colour win.

## Work packages (≈ issues)

| # | Package | Owner | Branch |
|---|---------|-------|--------|
| 1 | Scaffold: pyproject, package skeleton, paths, config, model, theme, app shell with placeholder panes, fake provider, test infra, CLAUDE.md | agent `scaffold` | feat-scaffold |
| 2 | Backend: store, recurrence, iCloud provider, sync engine, credentials, `tcal login/sync` | agent `backend` | feat-backend |
| 3 | Time grid (day/week) | agent `timegrid` | feat-timegrid |
| 4 | Sidebar (minical, calendar list), view switcher, month & year views | agent `views` | feat-views |
| 5 | Event CRUD screens, detail, goto, search, help, keybind wiring, status bar | agent `crud` | feat-crud |
| 6 | Integration, README, polish, review fixes | orchestrator + agent `review` | feat-polish |

Order: 1 → (2, 3, 4 in parallel) → 5 → 6.

### Scaffold notes (package 1)

- **S1 Data seam:** `tcal/source.py` defines `EventSource` (`calendars()`,
  `occurrences(start_day, end_day)`); `TcalApp` takes one. `ProviderSource` (provider +
  dateutil expansion) backs `--demo` until the backend swaps in store + recurrence.py.
- **S2 Keybinds:** `dd` (delete) is not a default: `d` is the day view and Textual has no
  chords; delete is `x`. Bindings use Textual keymaps (`Binding.id == [keys] action`).
- **S3 State:** `AppState` is frozen; `TcalApp.state` is a reactive (`always_update`), so
  `refresh_data()` re-fires watchers. The selected day field is `day`.
- **S4 Time:** model datetimes are tz-aware; all-day events are local midnight → next
  midnight (exclusive). `Occurrence` times are converted to local time.

### Backend notes (package 2)

- **B1 Model:** `Event` gained `exdates` (deleted instances) and `raw` (the resource's
  iCalendar text, `compare=False`). `ics.to_ics` writes edits into `raw`, so alarms,
  attendees and server-side overrides survive. Times are stored with their named zone;
  `tcal/tz.py` gives the DST-aware local zone (`local_zone()`, `local_midnight()`).
- **B2 Data seam:** `ProviderSource` is gone; `StoreSource(Store)` reads the SQLite cache +
  `recurrence.expand`. `EventSource` gained `save_event` / `delete_event(uid, occurrence)`.
  UI code calls `app.save_event(event)` / `app.delete_event(uid, occurrence)` (cache write,
  redraw, background push). For one instance of a series pass its original start:
  `occ.event.recurrence_id or occ.start`.
- **B3 Sync:** `TcalApp(source, config, sync=sync_job(...))` runs the job in a thread worker on
  start, every `[sync] interval`, on `r` and after edits; `app.sync_status` is shown in the
  status bar. The worker opens its own `Store` connection (SQLite WAL).
  Conflicts (412 / etag mismatch): server wins, logged, op dropped. Other errors abort the
  sync and keep the queue. Moving an event to another calendar = delete there + create here.
- **B4 iCloud:** `ICloudProvider` (plain WebDAV on the caldav client; discovery by caldav).
  Calendar ids are collection URLs; VTODO-only lists are skipped; read-only from
  `current-user-privilege-set`; order from Apple's `calendar-order`.
- **B5 Demo:** `tcal --demo` syncs a `FakeProvider` into `data/demo.db` (recreated each run)
  through the same store/sync path; the real cache is never touched.

### Views notes (package 4)

- **V1 Messages:** `tcal/ui/messages.py` defines `NewEventRequested(start: date | datetime)`
  (a `date` = a whole day, from month/year views) and `EventSelected(occurrence)`. Views post
  them; the app (crud package) handles `on_new_event_requested` / `on_event_selected`.
- **V2 Shared helpers:** `tcal/ui/calgrid.py` (pure month-grid date math, occurrences per
  day), `widgets/minimonth.py` (small month block for MiniCal + YearView),
  `widgets/day_cursor.py` (`DayCursorView`: h/l ±1 day, j/k ±1 week, enter → Day view).
  `state.add_months` is now public (was `_add_months`; *moved to `tcal/dates.py`*, rev2b).
- **V3 Keys:** new `[keys] toggle_calendar = ["space"]` (calendar list; enter works too).
  MiniCal reuses `cursor_*`/`prev_period`/`next_period`/`open` with its own cursor that
  only commits on enter (click commits at once).
- **V5 Year layout (QA #7):** all 12 months always shown, as 4x3 / 3x4 / 2x6 — whichever
  gives the largest day cells; cells scale up (`mini_month(cell=, row_height=)`) and the gaps
  spread to fill the panel, with ≥ 1 blank line between rows. If no grid fits (e.g. 100x35),
  the weekday initials are dropped first, then the blank lines (no scrolling).
- **V4 Titles:** kept the scaffold's `AppState.title()` format ("16 – 22 November 2026").

### Time grid notes (package 3)

- **T1 Messages:** views post `tcal.ui.messages.EventSelected(occurrence)` (enter / click on an
  event) and `NewEventRequested(start)` (enter on an empty slot, `new_event` key while a grid is
  focused), handled by `TcalApp.on_event_selected` / `on_new_event_requested`.
- **T2 Keys:** new `[keys]` actions `next_event` (n) / `prev_event` (p) cycle through the events
  in view (by day, all-day first, then start time). *Removed, see NN1.*
- **T3 Zoom (levels now 4 and 8, MR5):** levels 1, 2, 3, 4, 6, 8 rows/hour (3 = 20-min slots fits ~53-row grids); cursor
  and scroll position are kept in minutes so they survive zoom and resize.
- **T5 Fit (QA #1/#4–6), uneven slots superseded by MR1:** a minute belongs to the row whose start is *nearest* (ties: earlier
  row) — event tops/bottoms, hour labels, cursor and now-line all round the same way, so
  back-to-back events never share a row and starts sit on their hour label. Fitted (uneven)
  slots show the roundest :00/:30/:15/:05 minute of the row (15-min snapping while rows are
  ≥ 15 min); zoom levels keep their exact slot starts (e.g. :20 at 3 rows/h). The fit is one stop
  on the `+`/`-` ladder (choosing it re-fits and puts `day_start` on top). Each column shows
  `▲ N earlier` / `▼ N later` (or `▲N`) for timed events scrolled out of view.
- **T6 Overlaps (QA #2/#3/#8), superseded by "Stacked blocks" below:** clusters needing blocks
  narrower than `MIN_WIDTH` (4) in the narrowest day column collapse into one `Block` with `group`
  (its events by start): drawn as "N events" (plus the selected event's title/time), enter/click
  opens the first. The now-line `●` replaces the column's divider.
- **T4 Strip:** all-day events and timed events lasting ≥ 24 h are bars in the all-day strip
  (max 3 lanes, "+N" in the axis for the rest); shorter events crossing midnight are split.

### Help + status bar notes

- **H1 Sync status:** `app.sync_status` is a `tcal.ui.sync_status.SyncStatus` (state off /
  syncing / synced / offline / failed, `last_sync`, `error`), not a string. Errors that are
  `OSError`s (connection, timeout) count as offline. Status bar: view badge · selected date ·
  sync status, `↑N pending` (new `EventSource.pending_count()` / `Store.pending_count()`), help key.
- **H2 Help:** `HelpScreen(config.keys)` lists the active keymap grouped by `help.GROUPS`;
  actions not listed there (new `[keys]` entries) appear under "Other" — add them to GROUPS.
  One column; the box is as wide as its longest line needs (`line_width`), so lines wrap only
  on terminals narrower than that.

### Goto / search notes (package 5)

- **G1 Goto:** `tcal/ui/screens/goto.py` `parse_date(text, today)`; everything is relative to
  the real today, not the selected day (QA #18): dates without a year are in today's year, a
  weekday means the next one after today, `+2w` counts from today; `+Ny` works besides d/w/m.
- **G2 Search:** searches the visible calendars over the sync window (today − past_months ..
  + future_months); a series is listed once (its next instance). `app.show_occurrence(occ)`
  keeps the current view (QA2 #7): goes to `occ`'s day, selects it via `select(occ)`
  (TimeGrid / MonthView / ScheduleView) and opens its detail, like Google.

### Detail notes (package 5, detail)

- **E1 Detail:** `screens/event_detail.py`: `EventDetail(occ)` opens from `on_event_selected`
  (e edit, x delete, esc/q close). `confirm_delete(app, occ)` is the one delete flow (also the
  app's `x`): read-only calendar -> notice; recurring -> o "this event" / s "all events".
- **E2 Selection:** `app.selected_occurrence()` = the focused day/week grid's or month view's
  `selected`; the year view has no event cursor, so `x`/`e` there say "No event selected".
- **E3 Edit hook:** `TcalApp.edit_occurrence(occ)` opens the event form (`edit_event(occ.event)`);
  both `e` in the detail modal and the app's `edit_event` action call it.

### Event form notes (package 5, form)

- **F1 API:** `app.new_event(start)` (datetime → 1 h slot; date → all-day, 09:00–10:00 prefilled
  for unticking) and `app.edit_event(event)` open `screens/event_form.EventForm`; the form
  returns the edited `Event` and the app saves it (`save_event`). Read-only calendar → notice.
  The `edit_event` key edits the focused view's `selected` occurrence (time grids only).
- **F2 Fields:** the end date is always shown (timed events may cross midnight); end follows a
  start change. Unchanged fields keep the event's own values (time zone, custom RRULE).
  Repeat none/daily/weekly/monthly/yearly ↔ `FREQ=…`; disabled for an overridden instance.
- **F3 Keys:** new `[keys] save = ["ctrl+s"]` (priority) and `cancel = ["escape"]`;
  `binding()` gained `priority`. Test apps that record view messages call `prevent_default()`
  so TcalApp's handlers don't also open the form.

### Form fixes (QA #12, #16, #17, #22)

- **F4 Edit scope:** `app.edit_occurrence(occ)` on a recurring event shows `EditScope`
  (o this event / s all events; shares `ScopeDialog` with `ConfirmDelete`). "This event" edits
  `app.instance_of(occ)` — the existing override, or the master copied with `recurrence_id` =
  the instance start (in the master's zone), no RRULE/EXDATEs; `Store.save_event` writes it into
  the resource. The form fixes repeat *and calendar* for an instance. "All events" edits the
  master (new `EventSource.get_event(uid)`). `FakeProvider.fetch_events` now returns every
  VEVENT of a resource (like CalDAV), so overrides survive a sync.
- **F5 New event key:** off the time grids (month/year view, sidebar) `a` makes a 1 h timed
  event at the next round hour (now + 1 h, max 23:00) on the selected day; in a day/week grid it
  uses the cursor slot. `app.new_event(date)` (all-day) stays for callers.
- **F6 Notices:** `app.check_writable(calendar_id)` is the one read-only check
  ("<Calendar> is read-only"), used by edit and delete. Form errors clear on any field change.

### Form/detail fixes (QA2 #6, #13–#16, #19)

- **F7 Vocabulary:** scopes are "This event (o) / All events (s)" for edit and delete; form
  titles "New event" / "Edit event" / "Edit this event" / "Edit all events" (a master with an
  RRULE). The series form keeps the series' dates (no shift-by-delta) and says so in `#note`.
- **F8 Repeat:** `REPEATS` maps choices to RRULEs and adds "Every weekday"
  (`FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR`); other rules show `describe_rrule` as the custom choice.
- **F9 Errors:** `FormError(message, field)`; the error `Static` moves below that field's row,
  the field gets `-invalid` (red border) and focus. Dates parse with goto's `parse_date`.
- **F10 Discard:** esc with changed fields (`values() != shown`) asks `ConfirmDiscard` (y/n).
  Read-only events' detail hints only "esc close". The all-day box is empty when off, ✓ on.

### Month view notes (QA #9–#11)

- **M1 Cursor:** `MonthView.selected` (click on a chip; n/p until NN1); enter opens it, else the Day
  view; h/j/k/l drop it. Events hidden behind "+N more" and days of the adjacent months are skipped
  (selecting those would switch month).
- **M2 Layout:** `layout_week` packs all-day / ≥24 h events (`timegrid.is_bar`/`layout_bars`)
  into lanes per week row → one bar across the cells and borders, title once (◂/▸ when it
  continues); timed chips follow the day's bars. Week rows share the full height (rows differ
  by ≤1 line); spare columns go to the weekend; no side padding so separators meet the border.

### QA fixes (feat-misc)

- **Q1 Undo delete:** `Store.delete_event` returns the event's rows as they were;
  `Store.restore(rows)` puts them back (cancels an unpushed delete op, else re-creates the
  resource; a deleted instance updates the series again). `EventSource.restore` passes it
  through; `app.delete_event` toasts `Deleted "X" · u undo` and `[keys] undo = ["u"]`
  (`app.undo()`) restores the last delete once. *Superseded by the undo stack (Y4).*

### iCloud hardening (feat-icloud, partial)

- **I1 Review vs caldav 3.7:** discovery (principal → calendar-home-set) and the move to the
  `pNN-caldav.icloud.com` host are done by caldav; tcal drops the home-set's `:443` and rebases
  every href onto the home's host so calendar ids stay stable (iCloud may answer on caldav.icloud.com).
- **I2 Parsing:** only 200 propstats are read (missing props come as empty 404 ones); colors
  `#RRGGBBAA`/`#RRGGBB`/`#RGB` → `#RRGGBB`, anything else → default; etags stripped; a PUT answer
  without `ETag` is followed by a Depth-0 PROPFIND for it.
- **I3 Robustness:** client timeout 60 s (caldav default 10 s); REPORT per ~quarter, resources
  deduped by href; any unreadable resource is skipped with a warning; caldav `AuthorizationError`/
  `DAVError` → `ProviderError` (auth hint mentions the app-specific password).
- **I4 Doctor (feat-doctor):** `tcal doctor` (`tcal/doctor.py`) runs account → password
  (`credentials.find_password` names the source) → sign-in (`ICloudProvider.principal_url`) →
  calendar home → calendars → this week's occurrences per calendar → write access (from the
  privilege set, nothing is written); stops at the first failure with hints, exit 1.
  `providers.base.AuthError(ProviderError)` marks rejected credentials (401/403) so the
  app-specific-password hint can be shown.
- **I5 Fixtures:** `tests/icloud_http.py` is a fake iCloud *below* caldav (patched
  `DAVClient.session.request`, 401 + `WWW-Authenticate` without Basic auth, home-set on
  `p42-caldav.icloud.com:443`, `#RRGGBBAA`, VTODO list, 404 propstats, TZID / EXDATE / override
  / all-day ICS); used by `test_icloud_http.py` and `test_doctor.py`.
- **I6 ics edge cases:** an all-day event without DTEND or with DTEND <= DTSTART lasts one day;
  a timed event ending before it starts is clamped to an instant.

### Performance notes (feat-perf)

- **P1 Bench:** `scripts/bench.py` (5000 events / 3 years / 6 calendars, 100 series) prints CPU ms
  per keypress (headless 160x50). `TcalApp` caches `source.occurrences` per day range until
  `refresh_data()` (so any data change must go through it); `recurrence._rules` caches parsed
  rule sets (dateutil `cache=True`) keyed by (rrule, start, exdates).

### Config notes (feat-config)

- **C1 Config UX:** `tcal config path|edit|check`. `edit` seeds a missing file with
  `commented_defaults()` (every default line commented out). Key conflicts
  (`config.key_conflicts`: one key in several actions' lists) are not errors — they warn
  via `check` (non-zero exit) and a startup toast. Themes: tokyo-night (default,
  todooit's palette), nord, gruvbox, catppuccin-mocha, catppuccin-latte (light: `theme.LIGHT`, `dark=False`);
  timegrid `_readable` now sorts its text colors by luminance so light palettes work.

### Schedule view notes (feat-agenda)

- **A1 Schedule:** `ViewMode.SCHEDULE` (`[keys] view_schedule = ["s"]`, tab "Schedule",
  `default_view = "schedule"` allowed): `widgets/schedule_view.py` lists the days from the
  selected day (header per non-empty day, today accented; events: time range / "All day", colour
  dot, title, dim location). j/k step through events, h/l jump to the previous/next day's
  first event; the cursor's day becomes `state.day` without restarting the list, any other change
  of `state.day` (H/L = ±14 days, goto, minical, today) restarts it there. Loads `CHUNK_DAYS` (28)
  more when the cursor or the mouse wheel reaches the end (one load scans ≤ 366 days). Own scroll
  offset (no scrollbar), like the time grid. Title: the selected day's month. `selected` works
  with the app's e/x. The view switcher drops the tabs' padding when even the short title does
  not fit (5 tabs at 70 columns).

### UI review notes (feat-revui)

- **R1 Tidy-up (no behaviour change):** the time grid's pure geometry (`TimeScale`, `fit_scale`,
  `pack_*`, `layout_blocks`/`layout_bars`, `is_bar`, `Block`/`Bar`) moved from
  `widgets/timegrid.py` to `tcal/ui/timelayout.py` (the month view uses it too, like `calgrid.py`).
  Views with an event cursor use `keys.EVENT_BINDINGS`, `CalendarView.cursor_style()`
  and `base.join_lines()`; `app.calendar(id)` is the one lookup.

### Quick add notes (feat-quickadd)

- **QA1 Quick add:** `[keys] quick_add = ["A"]` → `screens/quick_add.QuickAddScreen` (one line +
  live preview; enter saves via `app.save_event`, tab opens `EventForm` prefilled, esc cancels).
  Pure parser `tcal/quickadd.parse(text, today, calendar_names) -> QuickAdd` reuses goto's
  `parse_date` (any run of ≤ 4 words, optional "on"; relative to the real today like G1).
  Pieces are taken out in order `#cal` (name prefix, writable calendars only; unknown → error in
  the preview) → `for 2h|90m|1h30` → time range / single time (needs `:mm`, am/pm or `h`; a bare
  "12" stays text) → date; what's left after a word-initial `@` is the location (so `@` may come
  before the date/time). No time → all-day (a duration is then ignored); end ≤ start → next day.
- **QA3 (feat-g2):** dates also take `next/last <weekday>` (that weekday in the next/previous
  Mon-based week, so on Wed "next fri" is 9 days away) and `in N days|weeks|months|years` (goto
  too). Quick add reads a date range `<date> - <date>` (runs of ≤ 9 words; `dec 30 - jan 2` rolls
  the end into the next year) as a multi-day event. New events default to the first *shown*
  writable calendar; saving into a hidden one (`#work`, the form) shows it again. `#` also
  matches read-only calendars (after the writable ones) to say "Holidays is read-only".
  Quick add's keys are `[keys] cancel` and `focus_next` (tab; a separate key would collide with
  it), shown in its hint; the form opened from it asks "Discard changes?" (`EventForm(edited=True)`).

### Clipboard & moving (feat-yank)

- **Y1 Keys:** `yank` (y), `paste` (p, P: same action), `duplicate` (D), `move_down/up` (ctrl+j/k,
  ±15 min, timed events in a time grid only) and `move_left/right` (ctrl+h/l, ±1 day, any view
  with a selection). To free y/p: **`view_year` is now `Y`** (`prev_event`
  became `N`; removed, see NN1).
- **Y2 Behaviour:** `tcal/ui/clipboard.py` (`copy_at`, `shifted`). A paste/duplicate is a new
  one-off event (no RRULE/overrides) keeping the duration, in the source calendar or, if that is
  read-only, the first writable one; paste goes to the time grid's cursor slot, else the selected
  day at the event's time of day. Moves check `check_writable`; a series asks `MoveScope`
  (o this event = `instance_of` shifted / s all events = master shifted, EXDATEs along; existing
  overrides keep their RECURRENCE-IDs). The copy / moved event stays selected (`_select_moved`).

- **Y3 QA3 fixes (feat-g1):** views keep their pick by `Occurrence.key` (uid + start) and
  re-resolve it after a reload, so a sync's new etag no longer drops or swaps the selection.
  Default move keys are now **`J`/`K` (±15 min) and `<`/`>` (±1 day)**, `ctrl+j/k/h/l` stay as
  extras (`ctrl+h` arrives as backspace without the kitty protocol, see K5; tmux often takes ctrl+hjkl).
  An override moves without `MoveScope`; the scope answered for a series holds while the same
  occurrence keeps moving (`_move_run`, cleared by any other change). Paste/duplicate toast
  "Pasted “X” to Sun 22 · <calendar if different> · u undo".
- **Y4 Undo stack:** `app.save_event`/`delete_event` push an `UndoStep(uid, rows before, toast)`
  (`EventSource.rows(uid)`; at most `UNDO_DEPTH` = 20); `u` pops one: no rows → delete the
  created event, else `restore(rows)`. `Store.restore` now prefers an unpushed delete's old
  resource (also the one a move to another calendar queued) over the current row's href.

### Subscriptions + detail extras (feat-subs)

- **U1 Subscriptions:** `[[subscription]] name, url, color?` (`Config.subscriptions`, a list of
  tables, so `_merge` passes it through; `webcal://` → `https://`). `providers/ics_url.py`
  `IcsUrlProvider` (urllib, gzip bodies un-gzipped by magic bytes — Apple's holiday feeds) splits
  a feed into one resource per UID (+ the feed's VTIMEZONEs) so `raw` stays small; read-only.
  Calendar id = `model.SUBSCRIPTION_PREFIX + url` and `Calendar.subscribed` is derived from it
  (no store schema change). `SyncEngine(..., subscriptions=)` / `sync_job(..., subscriptions=)`
  pull feeds after the account; a failing feed (ProviderError/OSError) keeps its cache and is
  listed in `SyncSummary.failed`. Not used by `--demo` (no network). `CalendarList` shows feeds
  under "Other calendars".
- **U2 Detail extras:** `ics.extras(event)` → `Extras(organizer, attendees (name, PARTSTAT),
  url)` from `raw`. The detail
  shows `#timezone` (event zone + its times, only when its UTC offset differs from local),
  `#url`, `#people`. Alarms are not shown (the user doesn't use them; `ics.Alarm` and
  `#alarms` were removed); VALARMs stay in `raw` and survive edits.

### Detail, sync status, demo (feat-g3: QA3 #5, #6, #12, #14, #20)

- The detail's `#dialog` is a `VerticalScroll`; `#title`/`#hints` are docked so they stay put;
  `j`/`k` (`cursor_down/up`) scroll, the hints add "j/k scroll" when it overflows. `e`/`x` on a
  read-only event only toast, the detail stays open.
- `SyncStatus.failed_feeds` (from the worker's `SyncSummary`): status bar "⚠ synced 14:10 · X
  failed", a ⚠ after the feed in the calendar list; `conflicts` → a warning toast.
- `--demo` passes `fake.demo_feed()` (read-only "Team events" feed) as subscriptions; demo data
  has an invitation (Budget planning, yesterday), an alarm (Dentist) and a New York call.

### Visual polish (feat-g4, QA3 #15–#19, #21)

- **G4 Schedule:** a red now line (`HH:MM ●───`) sits in today's group before the first timed
  event starting after now (`build_rows(..., current)`, `schedule_view.now()` is the test seam;
  redrawn each minute); today's ended events are dimmed. While the schedule is shown, a list
  (re)start on an empty day moves `state.day` to the first day listed, so status/title match;
  H onto empty days loads earlier days instead of showing the same list again. A day header is
  never drawn on the last row. Time grid: titles word-wrap over the lines the time doesn't need
  (`_wrap`); `▲/▼ N` markers move one row in off the cursor/now row. Month chips/bars end cut
  titles with `…` (`widgets.base.fit`, shared with the grid). "Other calendars" is a rule with
  the title at the border title's column (the failing-feed marker is QA3 #5, not here).

### Structure cleanup (feat-rev2a)

- `app.py` split by responsibility: editing flows → `ui/editing.Editor` (composition,
  `app.editor`; the app keeps `new_event`/`edit_event`/`edit_occurrence` as one-line
  public entry points and the `action_*` methods, since bindings live on the app);
  undo stack + move run → `ui/undo.UndoHistory` (`app.history`); `instance_of` → `clipboard.py`.
- `timegrid.py` split: drawing → `ui/timepaint.py` (pure, takes a `GridFrame` snapshot),
  `Canvas` → `ui/canvas.py`, `sub_columns` → `timelayout.py`; its private `_readable`/`_luma`
  duplicated `theme.text_on`/`luma` and are gone. Behaviour unchanged.

### Tidy-up (feat-rev2b)

- `tcal/dates.py` holds the pure date helpers: `parse_date` (was in `ui/screens/goto.py`),
  `add_months` (was in `ui/state.py`; still importable from there), `WEEKDAYS`/`MONTHS`
  (also used by `config.py`). Quick add and the event form no longer import a UI screen.

### Form/detail vs. sync (feat-h1: QA4 #1, #5, #10, #12, #18)

- **H1 Form:** `#form` is a `VerticalScroll` (title in the border, `#hint` docked), so it
  scrolls to the focused field on short terminals. Saving toasts "Saved “X” · u undo"
  (quick add: "Added …"; `Editor.form_done(event, verb)`).
- **H2 Ends:** a series' "Ends" row (`#ends` never / on date / after + `#ends_value`) maps to
  `UNTIL` (all-day: a DATE; timed: the end of that local day in UTC) / `COUNT`;
  `split_end` / `end_rule` in `event_form.py`; `repeat_of` ignores the end, so
  `FREQ=WEEKLY;COUNT=5` is "Every week" + "After 5". No "this and following" scope (kept simple).
- **H3 Sync interplay:** the detail watches `app.state` and re-resolves its occurrence with
  `app.current_occurrence(occ)` (by key; a one-off also by uid after a move): newer version →
  recompose; gone → close + "“X” was deleted/changed on the server". The form snapshots the
  event's cache rows on mount (etag/href ignored, so our own push isn't a change); if they
  differ at save, `ServerChanged` asks o overwrite (rebased on the current etag/href, or created
  again if deleted) / d discard / esc back. `SyncSummary.conflicts` is now the list of titles,
  named in the toast. (`log.warning` reaching only stderr: fixed in feat-warn.)
- **H4 Detail wording:** durations "10 min" / "1 h" / "1 h 30 min"; people as "4 guests · 1 yes,
  1 maybe, 1 no, 1 awaiting" + one line per guest, the organizer marked, not repeated.

### Time grid fixes (feat-h2, QA4 #6–#8, #16)

- **H2 Cursor slot:** the cursor steps at least 15 min: at 8 rows/hour it covers two rows
  (`TimeGrid._cursor_rows()`, `GridFrame.cursor_rows`), so it never shows 7.5-min times; an
  event under either row is selected. Zooming adopts the shown time only when it is a
  quarter hour, so a level that can't show it (:20/:10 rows) doesn't make the cursor drift.
- Overlaps use `(row, minute)` edges: events overlap if their rows *or* their times do, so a
  30-min overlap that rounds to touching rows is still stacked.
- `timepaint.markers(frame, height)` places the `▲/▼` markers (also used for clicks): on the
  edge row, or the nearest row inwards that is not the cursor/now row and has room beside the
  events. Clicking one selects (and scrolls to) the first hidden event; it doesn't open it.

### QA4 fixes (feat-h3: #2, #9, #13, #15, #19, #20)

- Schedule now line is one row sized to the width (it wrapped, which broke the row arithmetic).
- **V5 amended:** when even the compact year grid is too tall (80x24), `Layout.build(w, h, show=)`
  scrolls so the selected month's row is visible, with ▲/▼ hints at the right edge.
- `widgets/base.SidebarWidget` (MiniCal, CalendarList): the `cancel` key focuses the main view
  (the narrow-terminal sidebar then hides as before). Clicking the minical's ‹ › still focuses it.
- Status bar: when the right side doesn't fit, "↑N pending" → "↑N", then the date is dropped;
  the date also slides left of centre before anything is cut.
- Search rows of a series add "· every week on Tue, Thu" (`describe_rrule`).
- Help: space/shift+space page, home/end and g/G jump (pageup/down already worked).

### Moves, toasts, quick add (feat-h4: QA4 #3, #4, #11, #14, #17)

- **H4:** `clipboard.shifted` shifts plain BYDAY weekdays by the
  days the start moves (an ordinal BYDAY like `2MO` returns None → "Change the days of this
  series in the form"). `app.save_event(event, undo_message)`: moves pass "Undid move of “X”
  (back to Mon 23 11:15)"; deletes toast "Deleted this “X” (Thu 19 09:00)" / "Deleted all “X”
  events". A failed sync toasts "Couldn't reach iCloud: … · r retry" when the sync key asked
  for it or nothing is cached yet (same error once in a row); `r` also toasts "Synced". With
  nothing synced yet, new events say "Not synced yet". Quick add reads repeats (`daily`,
  `every <weekday>`, `every weekday`, …; first day on/after the date), bare hours after a
  date, `14.30` (`H.MM` with MM ≤ 12 only when a date is given elsewhere) and `noon`/`midnight`.

### Sync warnings (feat-warn)

- **W1 Collect:** `tcal/synclog.py`: `collect()` gathers the WARNING+ records the sync's own thread
  logs under the `tcal` logger (so provider warnings like "skipping unreadable event" count too)
  into `SyncSummary.warnings`. Conflict/feed messages are now user-readable sentences.
- **W2 Toast:** after a sync, one line "N sync warning(s): <first> · R sync log" (replaces the
  conflicts toast); repeated only when the warnings change or the sync key asked (a feed failing on
  every periodic sync toasts once).
- **W3 Sync log:** `app.sync_log` (deque of `LogEntry(at, error, message)`, last 200, this session;
  failed syncs added as errors) shown by `SyncLogScreen` newest first. Key: **`R`**, not the
  brief's `L` — `L` is `next_period` (and `l` cursor right); `R` sits next to sync `r`.
- **W4 File:** `log_to_file(paths.log_file())` (`data/tcal.log`, rotating 256 kB, one backup) is
  attached by the CLI (TUI, `--demo`, `tcal sync`); `tcal sync` also prints each warning to stderr.

### Docs (feat-docs)

- README rewritten (features, commands, setup, config/themes, keys, subscriptions,
  troubleshooting, test list). *The key table is now on the docs site (DS1).* It is generated by
  `scripts/keys_table.py` from the default keymap + `help.GROUPS` (so it matches `?`);
  `tests/test_readme.py` fails when it is stale or an action lacks a help description.

### Time grid fixes (feat-k1, QA5 #1, #4, #5, #16)

- A grid scrolls its cursor slot into view when shown or resized (`TimeGrid._show_cursor`):
  views are mounted hidden (no size), so opening week from schedule showed day_start only.
- *Supersedes the feat-h2 marker note:* `▲/▼` markers stay on the edge row (right of its
  events); if that row is the cursor/now row or has no room they go to the right end of the
  column's header line (`Marker.y` = widget line, 0 for the header). Never mid-grid.
- *(Superseded by "Stacked blocks": a covered block's text skips the rows its cover hides.)*
- The now line is not drawn into the 1-col gap beside an event.

### Keys round (ui-keys)

- `focus_minical` (`M`) focuses the mini month (shows the sidebar like `c`); esc / view keys
  return to the main view. The help, sync log and event detail scroll with the configured
  `cursor_up`/`cursor_down` keys (detail hint shows them).
- Personal keymaps live only in the user's local config.

### Stacked blocks (ui-grid; replaces side-by-side overlaps)

- **Cascade:** `timelayout.cascade` takes spans by start (longer first) and puts each one level
  (`Block.depth`) above the deepest earlier span it overlaps; `sub_columns` indents a level by
  `INDENT` = 2 cells (Google-like), so the covered event keeps a 2-cell strip. Of two with the
  same start the shorter goes on top. Only events with identical start *and* end would cover each
  other completely: they share a level side by side (`col`/`cols`, 1-col gap). `layout_blocks`
  returns blocks in drawing order (bottom first); `layout_blocks(..., width)` takes the
  narrowest day column's width and collapses a cluster with a block under `MIN_WIDTH`.
- **Text:** a block's lines go only on rows that no block drawn above it covers, so a covered
  title moves below its cover (one free row: compact "HH:MM title"). Replaces `_place_time`.
- **Look:** fills are the calendar colour at `ALPHA` over the plain grid background (the
  cursor stays hidden under events); a block fully replaces
  a lower one, so overlapping colours never mix (nomix; it used to blend over the lower block); text colours: see "Colour polish". Hour lines (`▔`, see "Cell alignment") show through faintly
  (`HOUR_ALPHA`), the now line clearly (text covers them). *Superseded (ui-colors):* the
  quarter-block rounded corners looked stair-stepped; every event now has a thin accent bar `▎`
  in its calendar colour on its left edge; the left text
  pad is that bar's cell. Corners are plain square: `╭╮╰╯` are thin lines and cannot round a
  filled cell, so a clean rounded look (like the pane borders) is not achievable.
- **Picking:** the cursor selects the deepest block at its slot (side by side: the left one);
  clicks hit the topmost block under the pointer.

## Colour polish (ui-colors)

- **Calendar colours (apple-colors):** exactly the server's `calendar-color` (alpha byte dropped);
  `app.calendar_color` no longer adapts them to the theme (`harmonize`/`legible`/`text_on` are
  gone). `tcal/colors.py` holds Apple's picker palette (`APPLE_COLORS`): used by the demo
  calendars, iCloud calendars without a colour (blue) and `[[subscription]]`s without one (the
  next of the palette by position, so feeds differ). tcal has no colour picker; the default
  config lists the values. `symbolic-color` is ignored: the hex value is used as sent.
- **One event look (apple-colors, Apple Calendar's):** `theme.event_colors(color, palette,
  selected)` -> (fill, text), shared by timed blocks, all-day bars and month bars. Fill: the colour
  at `ALPHA` over the plain background, with an accent bar `EDGE` in the exact colour. Text:
  `theme.tint`, the colour mixed toward white (light themes: black), further until it has
  `MIN_CONTRAST`; titles (all wrapped lines) bold. Selected: filled with the full colour, no
  bar, white text if that has contrast 3 or more on it (of Apple's: red, brown; see
  `MIN_WHITE_CONTRAST`), else black; the now line through it is drawn in the text colour.
  Month chips: accent bar + tinted text, selected ones filled. Dots and squares (schedule,
  sidebar, search, detail) are the exact colour.
- **Quieter chrome:** hour lines are the divider colour at `LINE_ALPHA` over the background; the
  cursor slot is `primary` at `CURSOR_ALPHA` (not solid); the status bar's help chip is neutral
  (`foreground2` on `background3`), leaving `primary` for the mode chip and active view.

### Batch copy (batch-copy)

- **B1 Marks:** modelled on Apple Calendar (cmd-click several, copy, select a day, paste;
  Google Calendar has no multi-paste). `[keys] toggle_mark = ["tab"]` marks/unmarks the
  selected event in day/week/month/schedule (`AppState.marked`: `Occurrence.key`s, so marks
  survive navigation and syncs); `cancel` (esc) clears them. Both are in `EVENT_BINDINGS`
  (the focused view), so they win over the screen's built-in tab. Marked events get a ✓
  (time grid: a badge in the block's/bar's top-right cell, a post-pass `timepaint._marks`;
  month: before the chip; schedule: instead of the ●); the status bar shows "N selected".
- **B2 Tab:** `focus_next` is now `shift+tab` (described "Cycle panes"; Textual's screen binds
  shift+tab to focus-previous first, which cycles just as well). Quick add's "full form" key
  is a fixed `tab` (it was `[keys] focus_next`; like its fixed enter).
  *`focus_next` is gone, see K2.*
- **B3 Yank/paste:** `y` with marks copies the marked events still shown (by start) and clears
  the marks; `Editor.yanked` is a list. `p` with several: the earliest lands on the selected
  day, the others keep their day offsets, times of day and durations (all-day included); each
  a one-off `copy_at` as for a single paste (also into the source calendar or the first
  writable). Single yank/paste is unchanged. `app.save_events(events, message)` saves them
  as **one undo step**: `UndoStep.changes` is now a list of (uid, rows before).

### Event navigation (event-nav)

- **E1 Modes:** day/week start in **event mode**: `cursor_up/down` select the previous/next
  event of the selected day (all-day bars first, then by start; with none selected the
  first/last; stop at the ends), `cursor_left/right` go to the adjacent day and select its
  event nearest the current one (interval distance to its start minute, earlier on a tie; an
  all-day one goes to the day's first all-day event; empty day: the day only, the minute is
  kept for the next step). Crossing the week edge works as before (`select_date`).
  *Superseded by E1b.*
- **E1b Spatial left/right (nav-lr):** `cursor_left/right` first go to the event drawn beside
  the selected one (`timelayout.beside`: blocks to the left/right by `sub_columns` x, i.e.
  side-by-side columns and cascade levels; the nearest column holding an event that overlaps
  it in time; most overlap, then nearest start). With none, to the adjacent day's event with
  the most time overlap (`best_overlap`), else the one whose centre is nearest the current
  centre (earlier on a tie); all-day bars and empty days as in E1. `select(occ, day)` keeps a
  multi-day bar on the day navigated to (it used to jump back to the bar's first day). Month
  view needs nothing: its left/right only move the selected day, no event is picked.
  **Grid mode** (`[keys] grid_mode = ["v"]`, toggles; `cancel`/esc also leaves it, else esc
  clears marks as before) is the old 15-min slot cursor. Leaving selects the event under the
  cursor, else the nearest on that day. The mode is `AppState.grid` (set via
  `app.set_grid_mode`), shared by day and week; the status bar badge reads "WEEK · GRID".
- **E2 Event mode details:** no slot cursor is drawn (`GridFrame.cursor_rows` empty, placed
  at the selected event so flash labels still count from there); the view scrolls the selected
  event's block into view. `a`/`i` (and enter with nothing selected): a new event at the
  selected timed event's end, else at the next full hour; `p`: at the selected timed event's
  start (`TimeGrid.paste_at`), else on the day. Flash: event label selects (mode unchanged),
  slot label switches to grid mode at that slot. Clicks are unchanged in both modes.
  Old grid-cursor tests now call `app.set_grid_mode(True)` first.

### Resizing (resize)

- *R1's keys are superseded by resize mode (RM1–RM3 below).*
- **R1 Keys:** `end_earlier` (`,`, shift+up), `end_later` (`.`, shift+down), `start_earlier` (`;`)
  and `start_later` (`:`): unshifted / shifted `,` `.` on a German keyboard, no AltGr brackets.
  Like `move_up/down` they need a timed event in a time grid (event or grid mode).
- **R2 Behaviour:** `Editor.resize(occ, edge, step)` goes through the same `_shift` as `move`
  (read-only check, `ResizeScope` for a series with the answer shared with moves via `move_run`,
  one undo step, sync); `clipboard.shifted(event, start_by, end_by)` is a move when both deltas
  are equal. Unlike moves (a plain ±15 min) the edge snaps to the next/previous **quarter hour**
  (`quarter_step`: 23:59 → 24:00). A shrink below `STEP` (15 min) is refused; growing a shorter
  event is fine. A series' start pushed over midnight shifts its BYDAY days as a move does.

### Grid step (grid-step)

- **G1 Slots:** grid mode's cursor is a slot of `[view] grid_step` minutes (15, 30, 60; default
  60; supersedes H2/E1's 15 min): `j`/`k` move by it, the highlight covers it, new events and
  pastes start on it. Only the display snaps (`TimeGrid._slot_of`): `_cursor_min` keeps the exact
  time until the cursor moves, so entering grid mode floors it to the slot (10:50 → 10:00).
  Rows longer than the step (15 min at 2 rows/hour) are the slots themselves, as before.
  `GridFrame.cursor_minute` is the axis label.
- **G2** A picked event that starts in the slot stays selected even where its block rounds to
  the next row (10:50 at 2 rows/hour). Event mode keeps 15-min precision (double-click at 07:30
  still makes a 07:30 event) and zooming there no longer rounds the remembered time; moving/resizing events stays at 15 min.
- **G3 Flash (flash-step):** slot labels are exactly grid mode's slots (`TimeGrid._grid_slots`):
  one per `grid_step` and day, or one per row where rows are longer than the step. Jumping lands
  on the labelled slot's start. Event labels and their precedence on a shared cell are unchanged.

### Keys & redo (zoom-keys)

- **K1 Fewer / other default keys (user request):** zoom is only `+`/`-` (no ctrl+up/down), paste
  only `p` (no `P`), new event `a`/`i` (not `o`).
- **K2 No pane cycling (user request):** the `focus_next` action is removed (a config that still
  sets it gets the usual unknown-setting error) and `screens/main.MainScreen` drops Textual's
  built-in tab / shift+tab; panes have their own keys (`c`, `M`, esc). Dialogs keep tab.
- **K3 Redo:** `[keys] redo = ["ctrl+r"]`, `app.redo()`. `UndoStep` holds both toasts and both
  selections; undoing or redoing a step captures the current rows first (`UndoStep.inverse`) and
  pushes that on the other stack. A new change clears the redo stack.
- **K4 `Store.restore` across calendars:** if the current row is in another calendar than the
  restored one, its resource is deleted and a new one created (before, the push went to the
  old calendar's resource): redoing a calendar move, or undoing one already pushed.
- **K5 ctrl+h:** terminals without the kitty protocol send it as ^H, which Textual reports as
  backspace, so `move_left` did nothing there. `TcalApp.on_event` turns ^H (not DEL, the real
  Backspace key) into `ctrl+h` on the main screen. ctrl+non-ASCII keys (`ctrl+ö`) need the
  kitty protocol.

### Prompts (dialogs)

- **PR1 One prompt:** `screens/prompt.Prompt(question, choices, cancel)` replaces every dialog with
  buttons (`ScopeDialog`/`ConfirmDelete`/`EditScope`/`MoveScope`/`ResizeScope`, `ConfirmDiscard`,
  `ServerChanged`): `scope_prompt(verb, occ)` and `delete_prompt` in `event_detail.py`,
  `discard_prompt` and `server_changed_prompt` in `event_form.py`. A compact box with the question
  and clickable key hints (todooit asks in its bar; a box was requested). Keys are the old ones
  (y, o/s, o/d); enter still takes the first choice (bold), esc and n cancel in all of them.
  Deleting is no longer red. Questions longer than 80 % of the screen's width wrap.
- **PR2 dd (dd-delete, user request):** the `[keys] delete_event` key(s) also confirm a delete
  (`Prompt(also=…)`: keys that take the first choice, like enter), shown as `y/d delete · n/esc
  cancel`. For a series they mean "this event" (`o/d`), the first and smaller choice. Keys with a
  meaning in the prompt keep it (a delete key `n` still cancels, `s` is still all events).
  Deleting ignores the marks (they are for copying, B1): it is always the selected event.

### Cell alignment (align)

- **AL1 Hour lines:** drawn as `▔` on the *top edge* of the hour's first row (was `╌`, mid-row, so a
  block filling its rows stuck out half a row above the line and ended half a row before the
  next). An hour's cell is now exactly the rows between two lines, which a 1-hour block and the
  slot cursor fill; a block's first row shows no line (it is the block's own border).
- **AL2 Ends of the day:** `row_of(24:00)` is always `total_rows` (with a `day_end` before 24:00 at
  an uneven fit, late events left a gap row) and no minute before it is past the last row (a
  23:45 event at 1 row/hour was drawn below the grid). `TimeScale.aligned` rounds ties so that
  `row_of(0)` is 0 (was -1 for e.g. 08:00–24:00 with a tie).

### Resize mode (resize-mode)

- **RM1 Keys:** `[keys] resize_mode = ["o"]` replaces `end_earlier/end_later/start_earlier/start_later`
  (a config that still sets them gets the usual unknown-setting error). On a timed, writable event
  in a time grid it enters resize mode with the end active, pressed again it toggles the edge;
  `cursor_up`/`cursor_down` move it (`Editor.resize`), `cancel` leaves and keeps the changes.
- **RM2 State:** `AppState.resize: Resize(uid, edge) | None` (`app.set_resize`). Other actions are
  refused by `check_action` (`RESIZE_ACTIONS` in `app.py` and `timegrid.py`: undo, redo, zoom, sync,
  help and quit still work), so remapped keys need nothing special. The mode also ends with a
  click in the grid, a view change, focus leaving the grid (not the terminal), or when its event
  is not the selected one any more (undo of another change, sync, other day).
- **RM3** Each step is its own undo step, as before: `u` in the mode takes back one step and stays
  in it. The series scope is asked once (`move_run`; again after an undo).
- **RM4 Look:** status chip `RESIZE · START`/`RESIZE · END` (yellow, instead of the view badge); a
  post-pass `timepaint._edge` draws the active edge's row of the block bright (without
  its hour or now line) with ▲/▼ at its right end. Not marked: bars (24 h and longer) and
  collapsed clusters (chip only).

### No next/prev event keys (rm-next)

- **NN1 (user request):** the `next_event` / `prev_event` actions (n / N, `action_cycle`) are gone;
  a config that still sets them gets the usual unknown-setting error. Day/week step through events
  with j/k/h/l in event mode (and flash), the schedule with j/k. The month view has no key to pick
  an event any more: click one, or use enter (Day view) or search. `n` still means "no" in prompts.

### Event prompt (nl-form)

Supersedes the event form (E3 ff.) and the quick-add screen (QA1, QA3): both are gone.
*Editing superseded by EF1–EF4 (the form is back): NL3, `to_text`, `no repeat`.*

- **NL1 One screen:** `screens/event_prompt.EventPrompt(event, calendars, today, new)` for new
  events and editing: an `Input`, a live preview card, a box with the syntax. Enter (or
  `[keys] save`) dismisses with the `Event`; esc cancels at once (no "Discard changes?": it is
  one line). Tab completes the calendar after `#`, again cycles. `Editor._open` /
  `prompt_done`. `quick_add` (`A`) stays as an alias of `new_event` so configs keep loading.
- **NL2 Language:** `quickadd.parse(text, today, names, draft=None)`: what the line leaves out
  comes from `draft` (slot / edited event); `has_date/has_time/has_repeat` say what it gave
  (the rest is dim). New: `"literal"`, `// notes`, `all day`, durations without "for" (a bare
  `7h`+ stays a time unless there is another one), `every 2 weeks [on mon, wed]`, `every other
  week`, `until <date|month>` (a month: through its end), `N times`, `no repeat`, calendar names
  with spaces (exact beats prefix), a weekday before a date (`thu 24 dec`, also in goto).
  A date range without a time is all day. `warnings` (time/date/repeat look-alikes that stay
  text) don't block saving; `error` (unknown calendar, end before start) does.
- **NL3 Editing:** `to_text(event, today, calendar)` prefills the line and checks itself by
  parsing (else it quotes title/location). `apply(event, q, shown, calendars)`: whatever equals
  the prefilled line's value keeps the event's own (time zone, multi-line location, exact RRULE).
  Multi-line notes and rules without words (`BYDAY=3WE`…) are not in the text but kept; `//`
  replaces (or empties) the notes, `until`/`N times` still set such a rule's end. Deleting the
  date, time or `#calendar` keeps the event's; deleting the repeat, `@place` or `// notes`
  removes it. One instance of a series refuses `#calendar` and repeats.
- **NL4:** `describe_rrule`/`until_date` moved from `event_detail.py` to `tcal/repeat.py`;
  `server_changed_prompt` (PR1) now lives in `event_prompt.py`; `discard_prompt` is gone.

### No Day view (no-day)

- **ND1 (user request):** the Day view is gone (`view_day`, `ViewMode.DAY`, `DayView`,
  `default_view = "day"`: all now unknown/invalid in a config). `TimeGrid` *is* the week view
  (no `WeekView` subclass; `GridFrame.header_formats` is the constant `HEADER_FORMATS`). What
  opened the Day view (enter / click on a month or year day, "+N more") goes to that day's week.
- **ND2 (user request):** `delete_event = ["d"]` (x is unbound; supersedes S2). Older notes above
  that mention day/week or `x` describe the state at their time.

### Grid mode cursor (grid-vis)

- **GV1 Visible over events:** the slot cursor is one rectangle over the whole day column, events
  included: `CURSOR_ALPHA` fill (opaque, so no mixing with calendar colours), black/white text by
  contrast, `▐`/`▌` in `primary` on the column's dividers. `_block` paints it: inside the slot an
  event keeps its text and its accent bar (`▌` the selected one, `▎` the others). Supersedes "the
  cursor stays hidden under events".
- **GV2 Start:** `v` with a timed event selected puts the cursor on the slot holding the event's
  end (as `a` in event mode; past midnight: on the next day, even next week). All-day events and
  no selection: at the cursor as before. Flash to a slot still goes to that slot.
- **GV3:** in resize mode no slot cursor is drawn (the keys move the edge, whose highlight it
  would cover).

### Short dates and times (nl-parse)

- **NP1 Forms:** `parse_date` (so goto too) also takes `tom`/`tmr`/`tmrw`, `tod`, `yest`, 2-letter
  weekdays (`mo`..`su`, also `next fr`, `mo-fr`, `every mo, we`), `in 3d|3w|3y`, `1.1.27`, and
  `24/12[/26]` as day/month only when the day is above 12 (`5/12` and `12/24` are ambiguous or
  fractions: text in the prompt, with a warning if a year follows; goto's `parse_jump` still reads them month first) and never
  "24/7". `in 3m` is left out (minutes or months?), `12-24` is hours.
  Times: `1p`, `1:30p`, `1.30pm`, `9.00`, dotted ranges (`9.30-11`), `1pm-3` (the end is the next
  such o'clock, also `11am-1`), `at 13`, `at 1330`, `tom 1330`, `tom 9a`. Bare numbers: as before.
- **NP2 Date position:** forms that are something else too (`_SHORT_DATE`: `tom`, `tod`, 2-letter
  weekdays, slashes) count only if the line has no other date, a title remains, and they stand
  after `on`, before a time, or where the title ends / goes on with "with". Not after a
  word that takes a name (`_BEFORE_NAME`: with, and, call, mit …, or a comma). In the location
  only before a time (slashes never: "Main St 14/3"); `we` never just at the end. Removed times
  leave their own mark (`_TIME_GAP`) so this can be told. A dotted date that may be a time
  (`12.11`) now gives way to any other date in the line, wherever it is.
- **NP3:** "tom at 1pm" alone is an event called "tom" (a title must remain); it becomes
  tomorrow once a title follows. `at 9a` is a time anywhere, `9a` only right after a date ("Room
  5a"); `1p` also starting the line or where the title ends.

### False etag conflicts (fix-etag)

- **FE1 Cause:** the UI edits the event it last read. If a push ran in between (a pull of all
  calendars takes seconds, the UI re-reads only after it), `Store.save_event` wrote the UI's old
  etag over the pushed one, so the next PUT was a 412. Same for a create/delete/undo while a push
  was under way (they kept the old or no href).
- **FE2 Rows decide:** a saved event takes `href`/`etag` from its row (`Store._rebased`); create or
  update is decided when pushing. `Store.record_push(op, done)` (replaces `set_remote`) also updates
  a queued delete, deletes what was created meanwhile for a deleted/moved event, and un-hrefs
  an event restored during its delete. Writes are `BEGIN IMMEDIATE` transactions (`Store._write`).
- **FE3 Bases:** table `bases` = the server's copy the edits build on, the last one sent, and the
  etags our pushes replaced. On a 412, or with no known etag (nothing is overwritten unchecked),
  the sync reads the resource (new `Provider.fetch_event`): if it says what we know
  (`ics.same_content`: bookkeeping properties and `X-` ignored, other properties not), the op is
  sent again with its etag; else it is a real conflict (B3). An event someone else changed, pulled
  before the UI re-read it, stays a conflict too.
- **FE4:** edits made during a sync are pushed by another sync right after it (`_sync_again`), not
  at the next interval. Weak etags lose their `W/` (If-Match never matches those).
- **FE5 Tests:** `FakeProvider(put_etags=False)` sends no etag with a PUT, `touch(uid)` renews one
  without a change; `tests/test_rapid_edits.py`.

### Event form for editing (edit-form, user request)

- **EF1 Two screens:** new events are typed (`EventPrompt(draft, calendars, today)`), existing ones
  edited in `screens/event_form.EventForm(event, calendars, today)` (F2, F7–F9, H1–H3 hold again).
  `Editor.new_event` / `edit_event` open them, `Editor.edited` (was `prompt_done`) saves. The pure
  part (`FormValues`, `values_of`, `build_event`) is in `ui/formvalues.py`.
- **EF2 Prompt:** its edit path is gone: `to_text`, `title_end`, `repeat_phrase`, `end_phrase`,
  `date_text`, `no repeat`, drafts with a repeat rule; `apply(event, q, calendars)`.
  `discard_prompt` and `server_changed_prompt` (PR1) live in `event_form.py`.
- **EF3 Keys:** enter saves in every field except the notes (a new line; `save` there) — so a
  choice's list opens with space and "All day" is ticked with it. Cursor up/down go between the
  fields, left/right change a choice; letters bound to them are typed in text fields. No buttons:
  the box's bottom border shows the focused field's keys. Cancel asks only if something changed.
- **EF4 Changes to the old form:** saving unchanged closes without saving (no override, no undo
  step); ticking "All day" rewrites a series' UNTIL as a date (or back); locations of several
  lines are shown on one and kept unless changed; an unchanged zero-length event can be saved.
- **EF5 shift+tab (dd-delete, user report "only moves forward"):** it went back from every field
  (pilot, pty with the raw legacy and kitty sequences, herdr) except a choice's open list, where
  it only closed the list; `Choice.previous_field` now goes to the field before, as tab goes to
  the next. Tests cover all fields. The bottom hint stays `tab next` (no room at 80 columns).

### Quitting during a sync (quit-sync, user request)

- **QS1 Cause:** a Textual thread worker runs in asyncio's executor, which `asyncio.run` joins
  silently after the TUI has closed. Syncs now run in daemon threads (`tcal/background.SyncRunner`,
  `app.sync_runner`; replaces B3's thread worker); the app's worker only awaits the result.
- **QS2 After the TUI:** `finish_sync` (called by the CLI) prints to stderr "tcal: syncing… (ctrl+c
  to quit without waiting)", waits, pushes edits made during that sync with a second one, then
  prints "tcal: synced" (plus conflicts/failed feeds) or the error. Nothing when idle.
- **QS3 ctrl+c:** exits right away (code 0); the daemon thread dies with the process. Ops stay
  queued until answered, open transactions roll back, and a PUT that had arrived is recognised
  at the next start (FE3).
- **QS4:** idle with edits still queued (the last sync failed, e.g. offline): no new attempt, just
  "tcal: N changes stay queued for the next start".

### Docs site (docs-site, user request)

- **DS1:** `site/` is a VitePress site in todooit's style (base `/tcal/`, deployed to GitHub Pages by
  `.github/workflows/docs.yml` on a push to main). The key table (`scripts/keys_table.py`) moved from
  README.md to `site/docs/guide/keybindings.md`; `tests/test_docs_keys.py` (was `test_readme.py`)
  checks it there.
- **DS2:** `site/scripts/screenshots.py` and `demo.py` run the demo data through Textual's pilot at
  a fixed time (time-machine; fonttools and Pillow too only via `uv run --with`), with `HOME`
  in a temp dir rather than `TCAL_HOME`, so the paths shown are the default ones.

### Moved blocks (move-render, user report)

- **MR0 Cause:** at the fitted zoom (fractional rows/hour, e.g. 26 min per row) a block's start and
  end were rounded to rows independently: a 45-min event spanned 1–3 rows depending on its start
  (the 07:30–08:15 gym changed height when moved) and a 15-min step often rounded to the same row
  (only the time text changed). Not a stale occurrence: the moved one is re-read after save/sync.
- **MR1 Whole zoom levels:** with fractional rows/hour, hour cells are 2 or 3 rows, so "height
  depends only on the duration" and "a 1-hour block fills its hour cell" can't both hold.
  `fit_scale` now picks the largest of `ZOOMS` that shows `day_start..day_end` (at least 1);
  spare rows show earlier hours, or stay empty below 24:00 if the whole day is shorter than the
  grid (e.g. 1 row/hour in a 28-row grid). `TimeScale` lost `offset`/`aligned`/uneven slots.
- **MR2 Half rows (superseded by MR5):** blocks are laid out in half rows (`TimeScale.halves`): top = the half row
  nearest the start, height = the duration in half rows (ties down, at least one row), so it never
  depends on the start; a block reaching 24:00 ends on the last line. `Block` keeps whole rows
  `top`/`bottom` plus `half_top`/`half_bottom`; the cascade compares `(half row, minute)` edges.
  Painting: a half-covered row is `▄`/`▀` in the fill over what was there (another block's half
  glyph keeps its half; for the accent bar's cell see MR4); no text goes there
  unless the block has no whole row (then its first row carries the title, whole under the text).
  The cursor slot draws rows whole. Resize mode brightens the half too. Hour lines under a `▄`
  half are hidden. Result: from 2 rows/hour every 15-min step moves the block (3 and 6 rows/hour:
  by 1 or 2 half rows); at 1 row/hour a half row is 30 min, so it moves every other step.
- **MR4 Accent bar in half rows (superseded by MR5)** (user: the full-width accent half was a "square" in the corner;
  plain fill then left the bar short of the block's top/bottom). The bar's half-row cell would
  need three colours (accent, fill, what is under); compared as PNGs at 2/3 rows/hour in Tokyo
  Night and Catppuccin Latte: `▎` overshooting half a row (bar sticks out, notch in the fill),
  `▎` on the fill (a fill tab sticks out), `▖`/`▘` in the accent (a bright foot, the old square
  halved), the Unicode 16 quarter pieces U+1CEA4/U+1CEA7 (exact shape, but tofu in Terminal.app
  and most fonts: not reliable). Chosen: `▖`/`▘` in the accent blended 50% into the fill
  (`HALF_EDGE`, `_half_edge`): twice the bar's width at half its strength, the same ink as the
  thin bar, so from a normal distance the line runs on to the block's edge with no square. Where
  one block ends and the next starts in the same row both bars stop for that half row (the cell
  shows both fills: two bar ends don't fit one cell). Selected blocks have no bar; the cursor
  slot draws rows whole, so resize mode and the cursor are unaffected.
- **MR3 Tests:** `test_block_geometry.py` (all starts 00:00–23:45 × 15–240 min × all zooms, in the
  layout and in painted cells; fit), `test_move_render.py` (J/K ×8 with a sync after each).
- **MR5 Whole rows, zoom 4 and 8 (ui-polish, user: "items still look weird"; tested in the
  real terminal under herdr, captures rasterized to PNG):** half rows can't look clean: a block
  of one row's duration at an odd half (30 min at :15 at 2 rows/hour, an hour at :30 at 1) has
  no whole row for its title, so its title row was whole under the text and `▄` after it
  (ragged); the bar's `▖`/`▘` left a notch of the other colour beside it (a cell has two
  colours, the half-row bar cell needs three); at 1 row/hour back-to-back and overlapping events
  piled into unreadable clusters (Ccc 10:15 hidden under Ddd 10:45). The user's priorities: clean
  bars and blocks, every 15-min move visible, constant height. So blocks cover whole rows
  (`TimeScale.rows`: top = row nearest the start, height = duration in rows, at least 1) and
  `ZOOMS` (now in `config.py`) is 4 and 8 rows/hour, where a quarter hour is 1 or 2 rows: each
  J/K moves the block 1 or 2 rows, height never changes, no half glyphs (`LOWER_HALF`,
  `HALF_EDGE`, `Block.half_*`/`partial` removed). Cost: the whole 06:30-24:00 no longer fits a
  normal terminal (fit = 8 if it fits, else 4 with `day_start` on top; scroll for the rest);
  `rows_per_hour` accepts 0, 4, 8. Back-to-back blocks of one calendar ran together into one
  blob: a block starting on the row where another beside it ends gets a gap line (`▔` in the
  background colour) right of its title (`_follows`; superseded by MR6). Checked in captures at 80x24, 100x35,
  120x40, 160x50, 200x60 and on live resize (labels, hour lines and blocks line up; heights
  match durations). Tests: `test_block_geometry.py` (rewritten for whole rows, gap line),
  `test_move_render.py` (one row per step), `test_grid_sizes.py` (sizes + resize).
- **MR6 Touching events (touch-fix, user: "the weird top bar of the lower item"):** MR5's gap
  line (`▔` in the background colour right of the lower block's title) started after the text,
  ran only partly across and also showed between different calendars. A cell can't hold both a
  title glyph and a line, and a full-width line on its own row would cost short blocks their
  time line. Compared as PNGs (pilot paint + herdr capture, Tokyo Night and Catppuccin Latte,
  4 and 8 rows/hour, selected/cursor/side-by-side), the alternatives were a spacer row with the
  line and a fainter fill. Chosen: a block right below one of the same colour (same day,
  beside it, neither selected) gets the fill at `FOLLOW_ALPHA` (0.18 instead of 0.3), alternating
  down a chain (`_faint`). No glyphs, the bar stays continuous, text and heights unchanged.
