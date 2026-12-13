# Changelog

## v0.1.2

A small UI fix, and tcal now also shows the other calendars of your Apple Calendar that
live in iCloud.

### Added

- Calendars you subscribed to in Apple's Calendar with *Location: iCloud* now appear under
  **Other calendars** (read-only, iCloud's name and colour), with no config needed.

### Docs

- Which calendars of Apple's Calendar are not in iCloud (holidays, birthdays, *On My Mac*)
  and how to add the holiday calendar (e.g. *Österreichische Feiertage*) as a subscription.

### Fixed

- Back-to-back events of the same calendar are told apart by a fainter fill on the later
  one (alternating down a chain) instead of a thin line that started after its title and
  only ran part of the way across. Their text and accent bars are unchanged, and events of
  different calendars or next to a selected event look as before.

## v0.1.1

Bug fix release for the week grid.

### Fixed

- Moving an event up or down (15-minute steps) no longer leaves it in place with only its
  time text changing, and an event no longer changes height while it is moved
  (e.g. a 07:30–08:15 event grew and shrank). Start and end were rounded to rows separately
  at fractional zoom levels.
- Events now always fill whole rows: no jagged short events, no stray squares or notches at
  the corners, and the coloured bar on the left runs from the top of an event to its bottom.
- Overlapping events no longer pile up unreadably, and back-to-back events of the same
  calendar get a thin line between them instead of merging into one block.
- Blocks, grid lines and hour labels stay aligned at every terminal size and while resizing.

### Changed

- Zoom levels are 4 and 8 rows per hour, so 15 minutes is always a whole number of rows.
  `[view] rows_per_hour` accepts `0` (fit to the terminal), `4` or `8`; the day scrolls
  when it does not fit.
- Left/right in event mode first go to the event drawn beside the selected one, then to the
  best-overlapping event on the adjacent day, instead of the first event of that day.

## v0.1.0

First release.
