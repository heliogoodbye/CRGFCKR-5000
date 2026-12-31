# CRGFCKR 5000

**Version 1.0** · Follows [The Rules of Flat Track Roller Derby](https://rules.wftda.com), January 1, 2025

The Harbor Hellcats just got a point back. Did your scoreboard update? Did your broadcast graphic? And why does the jam appear twice?

**CRGFCKR 5000** runs a simulated roller derby game through a real instance of CRG ScoreBoard. It creates the teams, fields the lineups, runs the clocks and makes the occasional spectacularly bad decision at the scoring table. Use it to test CRG on its own or rehearse with overlays, stats tools and [Thin Mint Announcer’s View](https://github.com/heliogoodbye/Thin-Mint-Announcers-View).

> [!WARNING]
> **Keep this off the live scoreboard.** Use a dedicated test instance you control. The script writes to CRG and makes a new game current on every connected screen. It keeps writing to the current game, so stop the script before switching games. Stopping it leaves the test game in CRG.

[Open the field guide and fillable test record](./Documentation/CRGFCKR%205000%20Field%20Guide.pdf) · [Python script](CRGFCKR_5000.py) · [License](LICENSE)

## Run your first game

You need **CRG ScoreBoard 2025 or newer**, a current version of **Python 3** and permission to write to the test scoreboard. The script uses the Python standard library. No pip installs or additional apps are required.

1. Download and extract the ZIP or clone this repository.
2. Start your test copy of CRG. For this first run, use the same computer for CRG and the script.
3. Open a terminal in the folder containing `CRGFCKR_5000.py`. Pick the command for your system.

**macOS or Linux**

```sh
python3 CRGFCKR_5000.py
```

**Windows PowerShell**

```powershell
py -3 CRGFCKR_5000.py
```

Check the address at **Go ahead?** The default is `localhost:8000`. Type `n` if the address or game looks wrong. Otherwise type `y`, pick **1** at **How much fckery?** and pick **2** at **Game length?** for a short game. Save the game number printed in the terminal.

Look for **Neon City Rollers vs Harbor Hellcats**. The first whistle comes about 30 seconds later at normal speed. A short game has five-minute periods and a one-minute halftime, so the period clock starts at **5:00**. A full game has 30-minute periods and a five-minute halftime. The script tells you where the clock will start before the game begins.

**To stop early**, press Ctrl+C. The script tries to end an active jam. Let it finish on its own to get the final score, penalties and event counts.

## Play your own teams

Neon City Rollers and Harbor Hellcats play by default. Add `--teams` to pick from the teams saved in CRG:

```sh
python3 CRGFCKR_5000.py --teams
```

Or name both teams:

```sh
python3 CRGFCKR_5000.py --teams "Team One" "Team Two"
```

Each team needs at least seven skaters. Bench staff and anyone marked Not Skating sit this one out. CRG doesn't store who jams, so the script picks jammers at random. The test game is separated from your saved teams, so their rosters don't change.

## How much fckery?

| Level | What to expect | What to check |
| --- | --- | --- |
| 1 · LIGHT FCKERY | A planned situation about once every four jams | Lineups, scores and clocks |
| 2 · MODERATE FCKERY | A tighter game with a planned situation in roughly 55% of jams | Lead changes, penalties and corrections |
| 3 · HEAVY FCKERY | One planned situation per jam, with a push toward overtime | Late scoring, the period transition and ties |
| 4 · ULTIMATE FCKERY | Up to three situations per jam, including deliberate operator errors | Wrong-team calls, accidental jam endings and corrected names |

The script also generates ordinary game events. A planned situation can fall through, and overtime is never guaranteed. The **What came up** report tells you which events the simulator recorded. A dash means that event didn't happen on this run. Check CRG and any connected displays yourself to see whether they handled it correctly.

## Make CRG ScoreBoard cry for mercy

On Windows, substitute `py -3` for `python3` in the examples below.

**Run Level 4 at eight times normal speed.** Some waits still happen in real time.

```sh
python3 CRGFCKR_5000.py --fckery 4 --speed 8
```

**Revisit a game.** Replace `404` with your game number. Match the original version, teams, level, speed, period length and halftime. Timing and CRG responses can change the outcome, even with the same seed.

```sh
python3 CRGFCKR_5000.py --fckery 4 --period 30 --halftime 5 --speed 8 --seed 404
```

**Use a test board on another computer.** Substitute its hostname or IP and port. Leave off the URL scheme and path.

```sh
python3 CRGFCKR_5000.py --host 192.168.1.25 --port 8000 --fckery 2
```

## Playing by the rules

Games follow the WFTDA rules dated January 1, 2025, using CRG's built-in WFTDA ruleset. That includes the two-blocker limit in the penalty box, shared penalty time for jammers, substitutes for skaters who foul out, lead jammer eligibility, and one official review per period with one chance to keep it.

This is a stress test, not a perfect simulation. It plays on even if foul-outs leave a team short, and Level 4 makes operator errors on purpose.

## Command reference

| Option | Default | Effect |
| --- | --- | --- |
| `--fckery 1` through `--fckery 4` | Ask | Select the level directly. |
| `--teams` | Built-in teams | Pick from the teams saved in CRG, or give two names in quotes. |
| `--host HOST` | `localhost` | Computer running CRG. |
| `--port PORT` | `8000` | CRG port from 1 to 65535. |
| `--period MIN` | Ask | Length of each of two periods, 1 to 30 minutes. Skips the game length question. |
| `--halftime MIN` | `5`, or `1` in a short game | Halftime, 0 to 60 minutes. The lineup still takes time. |
| `--speed N` | `1` | Speed multiplier, 1 to 20. A faster game gets a shorter period clock. The three timing options accept decimals. |
| `--seed N` | Random | Integer game number for a similar run. |
| `--yes` | Off | Skip the usual questions. Defaults to Level 3 and a full game. An unfinished game still triggers a prompt. |
| `--version` | | Print the version and ruleset, then exit. |
| `-h`, `--help` | | Print help and exit without connecting. |

## What broke?

- **CRG won't connect.** Check the host and port. If CRG denies write access, find the script's device in CRG Settings and grant write access on the test instance.
- **A jam is running.** The script checks at connection and again before setup. If it sees an active jam, it exits. Use another test board.
- **A penalty appears without a code.** The script normally puts the skater in the box first. Wait for the code, then verify that a correction doesn't add a second penalty.
- **A penalized blocker isn't in the box.** Two blockers per team can sit at once. A third stays on the track until a seat opens, and the terminal says so.
- **The period clock moves back a second or two.** That can happen when the script undoes a false start or a jam ended by mistake.
- **An overlay is out of sync.** Capture both displays before refreshing. Check where the mismatch appears first, then repeat the run with CRG alone.

For a bug report, include the command, script version, game number, CRG and Python versions, operating system, period, jam, clock, expected result and what actually happened. Include the connected app and version if relevant. Page 7 of the [field guide](./Documentation/CRGFCKR%205000%20Field%20Guide.pdf) has a fillable report. Remove private addresses and other identifying details before sharing logs or screenshots.

## License

Copyright © 2026 Haley “Thin Mint” Stelly.

CRGFCKR 5000 is free software licensed under the [GNU General Public License, version 3 only](LICENSE) (`GPL-3.0-only`). It comes without warranty.

**Disclaimer:** CRGFCKR 5000 is an independent, community-developed project and is not affiliated with, endorsed by, or officially supported by CRG ScoreBoard or WFTDA.

*Another ✨Thinmintovation✨*
