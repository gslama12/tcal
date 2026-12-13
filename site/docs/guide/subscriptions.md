# Subscriptions

Read-only iCalendar feeds — holidays, sports fixtures, a shared team calendar —
are added in the [config file](/reference/configuration), one block each:

```toml
[[subscription]]
name = "US Holidays"
url = "webcal://calendars.icloud.com/holidays/us_en.ics"
color = "#FF2968"     # optional

[[subscription]]
name = "Feiertage"
url = "https://calendars.icloud.com/holidays/at_de.ics"
```

They are listed under **Other calendars** in the sidebar, where they can be
shown and hidden like the rest. Calendars you subscribed to in Apple's Calendar
with *Location: iCloud* are there without any config: tcal finds them in your
[iCloud account](/guide/icloud#what-you-get). They are read-only: their events
open and can be copied, but not edited, moved or deleted. They are fetched on every sync and cached, so
they are there offline too.

| Setting | |
| --- | --- |
| `name` | What it is called in the calendar list. Required. |
| `url` | `webcal://`, `https://` or `http://`. Required. |
| `color` | `#RRGGBB`. Without one, the next of Apple's calendar colours is used, so feeds differ. |

## Holidays

The holiday calendar Apple's Calendar shows (such as *Österreichische
Feiertage*) is not stored in iCloud, so tcal cannot find it there. Its feed is
public; add it like this:

```toml
[[subscription]]
name = "Feiertage"
url = "https://calendars.icloud.com/holidays/at_de.ics"
```

The pattern is

```
https://calendars.icloud.com/holidays/<country>_<language>.ics
```

such as `us_en`, `gb_en`, `de_de`, or `at_de`. Like Apple's, these
include observances (Advent Sundays, Mother's Day, daylight saving time) next to
the public holidays.

## Finding a feed

For a subscription you already have in Calendar.app: right-click the calendar
→ *Get Info* → *Subscribed to*. (If its *Location* is iCloud, tcal already shows
it.)

## When a feed fails

It keeps the events it had, gets a ⚠ in the calendar list, and the status bar
names it. The reason is in the [sync log](/guide/sync#the-sync-log). The rest of
the sync is not affected.
