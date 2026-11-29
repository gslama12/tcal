# Installation

tcal needs Python 3.11 or newer and runs on macOS, Linux and WSL. It is
published on PyPI as [`tcal-tui`](https://pypi.org/project/tcal-tui/), because
the name `tcal` was already taken there. The command you run is still `tcal`.

::: code-group

```bash [uv]
uv tool install tcal-tui
tcal --demo
```

```bash [pipx]
pipx install tcal-tui
tcal --demo
```

:::

Either puts `tcal` on your `PATH` in an environment of its own. `--demo` starts it
with sample data, no account needed. For your own calendars, go on with
[iCloud setup](/guide/icloud).

::: tip Terminal and font
Any terminal with true colour works. The screenshots on this site are rendered
in [JetBrainsMono Nerd Font](https://www.nerdfonts.com/font-downloads); tcal
draws no icons that need a patched font.

Below 120 columns the sidebar hides itself; `b` shows it and keeps it.
:::

## Updating

::: code-group

```bash [uv]
uv tool upgrade tcal-tui
```

```bash [pipx]
pipx upgrade tcal-tui
```

:::

If you installed tcal from git before it was on PyPI, swap that install for
the PyPI one. Your config and calendars stay where they are:

```bash
uv tool uninstall tcal
uv tool install tcal-tui
```

## From source

For development, or to try a branch:

```bash
git clone https://github.com/gslama12/tcal
cd tcal
uv sync
uv run tcal --demo
```

`uv tool install .` in the checkout installs that version as the global `tcal`.

## Try it without touching your calendar

Two ways, and neither can change your real data:

```bash
tcal --demo               # sample data in a throwaway cache
TCAL_HOME=~/scratch/tcal tcal   # a separate config and cache
```

The second is a complete instance of its own: it starts without an account, so
`TCAL_HOME=~/scratch/tcal tcal login` comes first. See
[Data & files](/reference/data#one-self-contained-instance).
