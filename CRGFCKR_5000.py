#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Haley "Thin Mint" Stelly
#
# CRGFCKR 5000 is free software. You may redistribute it and/or modify it
# under the terms of the GNU General Public License version 3, as published
# by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY, including the implied warranties of MERCHANTABILITY
# and FITNESS FOR A PARTICULAR PURPOSE. See LICENSE for the full terms.
# If you did not receive a copy, see <https://www.gnu.org/licenses/gpl-3.0.en.html>.
"""
CRGFCKR 5000 v1.0
No mercy, just jams.

Stress-test CRG ScoreBoard and optional connected apps with a simulated
roller derby game. Use a dedicated test instance of CRG 2025 or newer.
This script creates a game and makes it current on every connected screen.
Never point it at an event scoreboard. Stop the script before switching games.

Start CRG first. From the folder containing this file, run one of these:

    python3 CRGFCKR_5000.py
    python3 CRGFCKR_5000.py --fckery 4 --speed 8
    python3 CRGFCKR_5000.py --teams
    python3 CRGFCKR_5000.py --help

With no options, it asks for a level and a full or short game.
On Windows, replace python3 with py -3. No third-party packages are needed.

    1  LIGHT FCKERY       Occasional surprises.
    2  MODERATE FCKERY    A close game with trouble about every other jam.
    3  HEAVY FCKERY       A planned situation every jam. Overtime is possible.
    4  ULTIMATE FCKERY    Up to three situations per jam, including operator errors.

Games follow The Rules of Flat Track Roller Derby, January 1, 2025 (WFTDA):
https://rules.wftda.com
This is a stress test, not an official simulation. It isn't affiliated with WFTDA.

Neon City Rollers and Harbor Hellcats play unless you add --teams, which
lets you pick from the teams saved in CRG. Your saved teams aren't changed.

Use Ctrl+C to stop. The unfinished test game remains in CRG.
See README.md and CRGFCKR-5000-Field-Guide.pdf for detailed instructions.
"""
import argparse, base64, json, os, random, socket, struct, subprocess, sys, threading, time, uuid

NAME = "CRGFCKR 5000"
VERSION = "1.0"
RULES = "WFTDA rules, January 1, 2025"

# name, how often a jam gets a planned situation, how many it gets, penalties per team per jam (0, 1, 2, 3),
# then the odds of: a jammer penalty, a regular offender, a surprise star pass, a surprise timeout, a late timeout
LEVELS = {
    1: ("LIGHT FCKERY", .25, 1, (30, 38, 22, 10), .10, .25, .04, .05, .25),
    2: ("MODERATE FCKERY", .55, 1, (20, 37, 28, 15), .14, .40, .07, .06, .35),
    3: ("HEAVY FCKERY", 1, 1, (12, 34, 34, 20), .18, .55, .10, .06, .40),
    4: ("ULTIMATE FCKERY", 1, 3, (4, 22, 38, 36), .26, .65, .18, .20, .60),
}

# the first four on each team are the jammers
TEAMS = {
    1: ("Neon City Rollers", "Teal", [
        ("24", "Ctrl Alt Defeat"), ("1", "Tide Pod Racer"), ("00", "Oops All Jammers!"), ("16", "Webe Jammin"),
        ("55", "Pixel Punisher"), ("110", "Lava Lamprey"), ("13", "Wheel E. Hurt"), ("19", "Skate Expectations"),
        ("31", "Mosh Spice"), ("42", "Block Ness Monster"), ("6", "Smash Gordon"), ("666", "Hit Happens"),
        ("7", "Bruise Almighty"), ("88", "Nacho Average Blocker"), ("99", "Gruel Intentions")]),
    2: ("Harbor Hellcats", "Navy", [
        ("0", "Juke From Skate Farm"), ("8", "A Dell Rolling in the Deep"), ("13", "Frankly Jammin'"),
        ("404", "Jammer Not Found"), ("11", "Wanda Destruction"), ("18", "Penny Dreadful"), ("20", "Shove Actually"),
        ("3", "Claudia Shivers"), ("33", "Bass Drop"), ("4", "Slam Dunkin"), ("44", "Trample Stamp"),
        ("505", "Anchor Management"), ("51", "Misdemeanor Mayhem"), ("65", "Tara Dactyl"), ("77", "Punderwoman")]),
}
OFFICIALS = {
    "Ref": [("Head Referee", "Judge Judo"), ("Inside Pack Referee", "Whistle Blower"), ("Jammer Referee", "Star Wars"),
            ("Jammer Referee", "Point Taken"), ("Outside Pack Referee", "Outer Limits")],
    "Nso": [("Head Non-Skating Official", "Clipboard Jungle"), ("Jam Timer", "Tick Tock Doc"),
            ("Scorekeeper", "Count Pointula"), ("Penalty Tracker", "Call Me Maybe"),
            ("Penalty Box Manager", "Sit Happens"), ("ScoreBoard Operator", "Click Bait")],
}
CODES = "ABCDEFGHILMNPX"
# how often each penalty comes up, roughly
WEIGHTS = {"B": 6, "X": 7, "M": 5, "C": 4, "P": 4, "F": 4, "A": 3, "L": 4, "H": 2, "E": 1, "N": 3, "D": 2, "I": 1, "G": 1}
# every one of these gets its own jam, in a random order, then the list starts over
SITUATIONS = ["star pass", "power jam", "both jammers in the box", "lost lead", "no lead jammer", "injury",
              "full two-minute jam", "quick call-off", "five penalties at once", "false start", "late penalty",
              "score correction", "penalty code changed", "last-second jammer switch", "official review",
              "two stoppages in a row", "official timeout"]
# scoreboard operator mistakes, level 4 only
MISTAKES = ["lead given to the wrong team", "jam ended by mistake", "timeout given to the wrong team",
            "skater's name misspelled, then fixed"]
# these can't happen in the same jam
CLASHES = [{"injury", "full two-minute jam", "quick call-off", "jam ended by mistake"},
           {"no lead jammer", "lost lead", "quick call-off", "lead given to the wrong team"},
           {"power jam", "both jammers in the box", "lost lead", "star pass"},
           {"official review", "two stoppages in a row", "official timeout", "timeout given to the wrong team", "injury"}]
# minutes per period and halftime
LENGTHS = {
    1: ("Full game", 30, 5),
    2: ("Short game", 5, 1),
}
BOX_TIME = 30
BOX_SEATS = 2            # blockers per team who can sit at once, the rest wait their turn (rule 4.4.1)
INJURY_JAMS = 3          # jams an injured skater sits out (rule 1.2)
JAM_TIME = 120
PACK_TIME = 4            # seconds it takes a jammer to get through the pack
LINEUP_TIME = 30


# --teams needs at least this many skaters on each side
SMALLEST_ROSTER = 7


class Closed(Exception):
    pass


def can_skate(flags):
    """False for bench staff and anyone marked Not Skating in CRG."""
    return (flags or "") in ("", "C", "A")


class ScoreBoard:
    """A small WebSocket client, so there's nothing to install."""

    def __init__(self, host, port):
        self.host, self.port = host, port
        self.state, self.cookie, self.sock = {}, None, None
        self.lock = threading.RLock()
        self.denied = False
        self.pressed = 0                   # when a clock button was last used
        self.connect()
        threading.Thread(target=self.heartbeat, daemon=True).start()

    def connect(self):
        s = socket.create_connection((self.host, self.port), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode()
        lines = ["GET /WS/?source=crgfckr_5000&platform=python HTTP/1.1", f"Host: {self.host}:{self.port}",
                 "Upgrade: websocket", "Connection: Upgrade", f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13"]
        if self.cookie:
            lines.append("Cookie: " + self.cookie)
        s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        f = s.makefile("rb")
        status = f.readline().decode(errors="replace")
        if " 101 " not in status:
            s.close()
            raise OSError("that address answered, but it doesn't look like CRG (" + status.strip() + ")")
        while True:
            line = f.readline().decode(errors="replace").strip()
            if not line:
                break
            if line.lower().startswith("set-cookie:") and not self.cookie:
                self.cookie = line.split(":", 1)[1].split(";")[0].strip()
        s.settimeout(None)
        self.sock = s
        self.state = {}
        threading.Thread(target=self.read, args=(f,), daemon=True).start()
        self.send({"action": "Register", "paths": ["ScoreBoard.CurrentGame"]})
        time.sleep(1)

    def read(self, f):
        def need(n):
            data = f.read(n)
            if data is None or len(data) < n:
                raise Closed
            return data
        text = b""
        try:
            while True:
                a, b = need(2)
                size = b & 127
                if size == 126:
                    size = struct.unpack(">H", need(2))[0]
                elif size == 127:
                    size = struct.unpack(">Q", need(8))[0]
                data, op = need(size), a & 15
                if op == 8:
                    raise Closed
                if op == 9:
                    self.frame(10, data)
                if op in (0, 1):
                    text += data
                    if a & 128:
                        self.update(json.loads(text.decode()))
                        text = b""
        except (Closed, OSError, ValueError):
            pass

    def update(self, msg):
        if msg.get("authorization"):
            self.denied = True
        for k, v in (msg.get("state") or {}).items():
            if v is None:
                self.state.pop(k, None)
            else:
                self.state[k] = v

    def frame(self, op, data):
        mask = os.urandom(4)
        n = len(data)
        head = bytes([128 | op]) + (bytes([128 | n]) if n < 126 else bytes([254]) + struct.pack(">H", n))
        with self.lock:
            self.sock.sendall(head + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(data)))

    def send(self, msg):
        data = json.dumps(msg).encode()
        with self.lock:
            for attempt in range(30):
                try:
                    return self.frame(1, data)
                except OSError:
                    if attempt == 0:
                        print("  (lost the connection to CRG, trying to get it back)")
                    time.sleep(2)
                    try:
                        self.connect()
                    except OSError:
                        pass
        sys.exit("CRG stopped answering, so the game was stopped.")

    def heartbeat(self):
        while True:
            time.sleep(25)
            self.send({"action": "Ping"})

    def set(self, key, value):
        if key in ("StartJam", "StopJam", "Timeout") or key.endswith(".Calloff"):
            # CRG takes two different clock buttons within a second as a slip, and undoes the first one
            time.sleep(max(0, self.pressed + 1.15 - time.time()))
            self.pressed = time.time()
        self.send({"action": "Set", "key": "ScoreBoard.CurrentGame." + key, "value": value})

    def get(self, key, default=None):
        return self.state.get("ScoreBoard.CurrentGame." + key, default)

    def saved_teams(self):
        """The teams saved in CRG that have enough skaters to play, as (id, name, skaters), and the names of the rest."""
        self.send({"action": "Register", "paths": ["ScoreBoard.PreparedTeam"]})
        time.sleep(1.5)
        teams, people = {}, {}
        for key, value in list(self.state.items()):
            if not key.startswith("ScoreBoard.PreparedTeam("):
                continue
            team, _, rest = key[len("ScoreBoard.PreparedTeam("):].partition(").")
            if rest == "FullName":
                teams[team] = value
            elif rest.startswith("Skater("):
                skater, _, what = rest[len("Skater("):].partition(").")
                people.setdefault(team, {}).setdefault(skater, {})[what] = value
        sizes = {team: sum(can_skate(p.get("Flags")) for p in people.get(team, {}).values()) for team in teams}
        order = sorted(teams, key=lambda team: teams[team].lower())
        return ([(team, teams[team], sizes[team]) for team in order if sizes[team] >= SMALLEST_ROSTER],
                [teams[team] for team in order if 0 < sizes[team] < SMALLEST_ROSTER])


class Skater:
    def __init__(self, team, number, name, skater_id=None):
        self.team, self.number, self.name = team, number, name or f"#{number}"
        self.id = skater_id or str(uuid.uuid4())
        self.penalties = 0


class Game:
    def __init__(self, sb, args):
        self.sb, self.speed = sb, args.speed
        self.period_ms = int(args.period * 60000 / args.speed)
        self.half_ms = int(args.halftime * 60000 / args.speed)
        self.jammers, self.blockers, self.all = {}, {}, {}
        self.trouble = {}                  # two blockers per team who can't stay out of the box
        self.turn = {1: 0, 2: 0}
        self.box = {1: {}, 2: {}}          # position -> [skater, seconds left]
        self.owed = {1: {}, 2: {}}         # position -> seconds, for penalties still waiting for a seat
        self.line = {1: {}, 2: {}}         # position -> skater
        self.gone = {1: set(), 2: set()}   # positions left empty by a foul-out until the jam is over
        self.hurt = {}                     # skater -> jams left to sit out
        self.retained = set()              # teams that already won back a review this period
        self.timeouts = {1: 3, 2: 3}
        self.reviews = {1: 1, 2: 1}
        self.jam_no = 0
        self.level = args.fckery
        self.saved = args.saved            # the two teams picked from CRG, or None for the built-in ones
        self.names = {t: TEAMS[t][0] for t in (1, 2)}
        (self.title, self.how_often, self.how_many, self.penalty_odds, self.jammer_odds, self.offender_odds,
         self.star_pass_odds, self.timeout_odds, self.late_timeout_odds) = LEVELS[self.level]
        self.situations = SITUATIONS + (MISTAKES if self.level == 4 else [])
        self.todo = []
        self.count = {name: 0 for name in self.situations + ["foul-out", "blocker waited for a box seat", "overtime"]}
        self.mixup = False
        self.late = []                     # penalties to hand out once the next lineup is on the track
        self.scoring = []                  # the teams that got as far as a scoring trip in the last jam

    def did(self, name):
        self.count[name] += 1

    def next_plan(self):
        """What goes wrong in the next jam. Things that haven't happened yet go first."""
        plan = []
        if random.random() > self.how_often:
            return plan
        if len(self.todo) < self.how_many:
            more = [n for n in self.situations if n not in self.todo]
            self.todo += sorted(random.sample(more, len(more)), key=lambda n: self.count[n] > 0)
        for name in list(self.todo):
            if len(plan) == self.how_many:
                break
            if name == "false start" and self.jam_no == 0:
                continue
            if name in ("official review", "two stoppages in a row") and not any(self.reviews.values()):
                continue
            if not any(name in group and group & set(plan) for group in CLASHES):
                plan.append(name)
                self.todo.remove(name)
        return plan

    def sleep(self, seconds):
        time.sleep(max(0, seconds) / self.speed)

    def wait_for(self, test, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if test():
                return True
            time.sleep(.05)
        return False

    def clock(self):
        s = (self.sb.get("Clock(Period).Time") or 0) // 1000
        return f"{s // 60}:{s % 60:02d}"

    def score(self):
        return self.sb.get("Team(1).Score") or 0, self.sb.get("Team(2).Score") or 0

    # setup

    def setup(self):
        sb = self.sb
        # A jam can start while someone is answering the prompts.
        if sb.get("InJam"):
            sys.exit("A jam started before setup. No test game was created.")
        old = sb.get("Game")
        sb.send({"action": "StartNewGame", "data": {
            "Team1": self.saved[0] if self.saved else "", "Team2": self.saved[1] if self.saved else "", "Ruleset": "WFTDARuleset", "IntermissionClock": None,
            "Advance": False, "Points1": 0, "Points2": 0, "TO1": 0, "TO2": 0, "OR1": 0, "OR2": 0,
            "Period": 1, "Jam": 0, "PeriodClock": 0}})
        if not self.wait_for(lambda: sb.get("Game") not in (None, old) and sb.get("Team(2).Id"), 10):
            if sb.denied:
                sys.exit("CRG didn't give this script permission to control the scoreboard.\n"
                         "In CRG, open Settings, find this device in the list of devices, allow it to write, and try again.")
            sys.exit("CRG didn't start a new game. Check that it's CRG 2025 or newer.")
        time.sleep(.5)
        if self.saved:
            self.load_saved()
        else:
            for t, (name, color, roster) in TEAMS.items():
                sb.set(f"Team({t}).UniformColor", color)
                sb.set(f"Team({t}).LeagueName", "")
                sb.set(f"Team({t}).TeamName", name)
                people = [Skater(t, *r) for r in roster]
                for s in people:
                    sb.set(f"Team({t}).Skater({s.id}).RosterNumber", s.number)
                    sb.set(f"Team({t}).Skater({s.id}).Name", s.name)
                    time.sleep(.02)
                self.jammers[t], self.blockers[t], self.all[t] = people[:4], people[4:], people
        for t in (1, 2):
            self.trouble[t] = random.sample(self.blockers[t], 2)
        for kind, people in OFFICIALS.items():
            for role, name in people:
                key = f"{kind}({uuid.uuid4()})"
                sb.set(key + ".Role", role)
                sb.set(key + ".Name", name)
        time.sleep(.5)

    def load_saved(self):
        sb = self.sb
        for t in (1, 2):
            # cut the link to the saved team, so nothing in the test game can change its roster
            sb.set(f"Team({t}).PreparedTeamConnected", False)
            if not self.wait_for(lambda: sb.get(f"Team({t}).PreparedTeamConnected") is False):
                sys.exit("CRG wouldn't separate the test game from your saved teams, so the game was stopped before it started.")
        time.sleep(.3)
        used = None
        for t in (1, 2):
            self.names[t] = sb.get(f"Team({t}).Name") or f"Team {t}"
            start = f"ScoreBoard.PreparedTeam({self.saved[t - 1]}).UniformColor("
            colors = sorted(v for k, v in list(sb.state.items()) if k.startswith(start) and v)
            color = next((c for c in colors if c != used), None)
            if color:
                sb.set(f"Team({t}).UniformColor", color)
                used = color
            people = {}
            start = f"ScoreBoard.CurrentGame.Team({t}).Skater("
            for key, value in list(sb.state.items()):
                if key.startswith(start):
                    skater, _, what = key[len(start):].partition(").")
                    people.setdefault(skater, {})[what] = value
            people = sorted((Skater(t, p.get("RosterNumber") or "", p.get("Name"), skater)
                             for skater, p in people.items() if can_skate(p.get("Flags"))),
                            key=lambda s: (s.number, s.name))
            if len(people) < SMALLEST_ROSTER:
                sys.exit(f"CRG only loaded {len(people)} skaters for {self.names[t]}, so the game was stopped before it started.")
            # CRG doesn't say who jams, so pick a few at random
            self.jammers[t] = random.sample(people, min(4, len(people) // 4 + 1))
            self.blockers[t] = [s for s in people if s not in self.jammers[t]]
            self.all[t] = people

    # between jams

    def fit(self, s):
        return s.penalties < 7 and s not in self.hurt

    def pick_lines(self):
        for t in (1, 2):
            line = {pos: s for pos, (s, _) in self.box[t].items()}
            # anyone still waiting for a seat has to stay in too
            line.update({pos: self.line[t][pos] for pos in self.owed[t]
                         if pos in self.line[t] and self.line[t][pos].penalties < 7})
            for team, pos, s in self.late:
                if team == t and pos not in line and self.fit(s):
                    line[pos] = s
            if "Jammer" not in line:
                ready = [s for s in self.jammers[t] if self.fit(s) and s not in line.values()]
                ready = ready or [s for s in self.blockers[t] if self.fit(s) and s not in line.values()]
                # so many foul-outs that nobody's left: somebody skates anyway
                ready = ready or self.jammers[t]
                line["Jammer"] = ready[self.turn[t] % len(ready)]
                # mostly a steady rotation, with the odd change of plan
                self.turn[t] += random.choices((1, 2), (5, 1))[0]
            ready = [s for s in self.blockers[t] if self.fit(s) and s not in line.values()]
            random.shuffle(ready)
            # the ones in trouble skate most jams, so somebody is likely to foul out
            ready.sort(key=lambda s: s in self.trouble[t] and random.random() < .7)
            for pos in ("Pivot", "Blocker1", "Blocker2", "Blocker3"):
                if pos not in line and ready:
                    line[pos] = ready.pop()
            self.line[t] = line

    def lineup(self, seconds=LINEUP_TIME, switch=False):
        """Fields both teams a skater at a time, the way a lineup tracker would."""
        self.pick_lines()
        start = time.time()
        jobs = [(t, pos, s) for t in (1, 2) for pos, s in self.line[t].items() if pos not in self.box[t]]
        random.shuffle(jobs)
        self.sleep(3)
        for t, pos, s in jobs:
            self.sb.set(f"Team({t}).Position({pos}).Skater", s.id)
            self.sleep(min(1.8, (seconds - 8) / 10))
        for t in (1, 2):
            self.seat_waiting(t)
        for t, pos, s in self.late:
            if self.line[t].get(pos) is s and pos not in self.box[t] and pos not in self.owed[t]:
                code = self.penalty(s, pos, .5)
                print(f"        Late penalty: {s.name} {code}")
                self.did("late penalty")
        self.late = []
        self.sleep(seconds - 3 - (time.time() - start) * self.speed)
        if switch:
            t = random.choice((1, 2))
            ready = [s for s in self.jammers[t] if self.fit(s) and s not in self.line[t].values()]
            if ready and "Jammer" not in self.box[t] and "Jammer" not in self.owed[t]:
                s = self.line[t]["Jammer"] = random.choice(ready)
                self.sb.set(f"Team({t}).Position(Jammer).Skater", s.id)
                print(f"        Last-second switch: {s.name} takes the star")
                self.did("last-second jammer switch")
        self.sleep(seconds - (time.time() - start) * self.speed)

    def in_timeout(self):
        return bool(self.sb.get("Clock(Timeout).Running"))

    def stoppage(self, plan):
        """Timeouts and reviews: the planned ones, and more of them as a close game runs out."""
        t = random.choice((1, 2))
        a, b = self.score()
        late = self.sb.get("CurrentPeriodNumber") == 2 and (self.sb.get("Clock(Period).Time") or 0) < self.period_ms / 5
        if late and a != b:
            t = 1 if a < b else 2
        if "official timeout" in plan:
            self.timeout(0)
        elif "official review" in plan:
            t = t if self.reviews[t] else 3 - t
            if self.reviews[t]:
                self.timeout(t, review=True)
        elif "two stoppages in a row" in plan:
            t = t if self.reviews[3 - t] else 3 - t
            self.timeout(t if self.timeouts[t] else 0)
            time.sleep(1.2)
            if self.sb.get("InPeriod") and self.reviews[3 - t]:
                self.timeout(3 - t, review=True)
                self.did("two stoppages in a row")
        elif "timeout given to the wrong team" in plan:
            t = t if self.timeouts[t] else 3 - t
            self.mixup = bool(self.timeouts[t])
            self.timeout(t if self.mixup else 0)
        elif random.random() < (self.late_timeout_odds if late else self.timeout_odds) and self.timeouts[t]:
            self.timeout(t)

    def fix_score(self, t=None, points=None):
        t = t or random.choice(self.scoring or (1, 2))
        now = self.sb.get(f"Team({t}).TripScore") or 0
        # a correction is nearly always a single point
        new = min(4, now + (points or random.choice([n for n in (-1, 1) if 0 <= now + n <= 4])))
        self.sleep(random.uniform(3, 7))
        self.sb.set(f"Team({t}).TripScore", new)
        time.sleep(.3)
        a, b = self.score()
        print(f"        Score correction: {self.names[t]} {new - now:+d}, now {a}-{b}")
        self.did("score correction")

    def change_code(self):
        people = [s for t in (1, 2) for s in self.all[t] if s.penalties]
        if not people:
            return
        s = random.choice(people)
        code = random.choice(CODES)
        self.sleep(3)
        self.sb.set(f"Team({s.team}).Skater({s.id}).Penalty({s.penalties}).Code", code)
        print(f"        Penalty changed: {s.name}'s last one is now {code}")
        self.did("penalty code changed")

    def misspell(self):
        def spots(name):
            return [n for n in range(1, len(name) - 1) if name[n] != name[n + 1] and name[n:n + 2].isalpha()]
        people = [s for s in self.all[1] + self.all[2] if spots(s.name)]
        if not people:
            return
        s = random.choice(people)
        i = random.choice(spots(s.name))
        wrong = s.name[:i] + s.name[i + 1] + s.name[i] + s.name[i + 2:]
        key = f"Team({s.team}).Skater({s.id}).Name"
        self.sb.set(key, wrong)
        self.sleep(6)
        self.sb.set(key, s.name)
        print(f"        Name fixed: {wrong} is {s.name} again")
        self.did("skater's name misspelled, then fixed")

    def false_start(self):
        sb = self.sb
        sb.set("StartJam", True)
        self.wait_for(lambda: sb.get("InJam"), 3)
        time.sleep(1.5)
        sb.set("ClockUndo", True)
        if self.wait_for(lambda: not sb.get("InJam"), 3):
            print("        False start, jam called back")
            self.did("false start")
        time.sleep(1.5)

    def timeout(self, t, review=False):
        sb = self.sb
        self.sleep(random.uniform(4, 12))
        if not sb.get("InPeriod"):
            return
        sb.set("Timeout", True)
        if t and review:
            self.reviews[t] = 0
            self.did("official review")
        elif t:
            self.timeouts[t] -= 1
        else:
            self.did("official timeout")
        time.sleep(1.2)
        self.sleep(2)
        if t:
            if self.mixup:
                self.mixup = False
                sb.set("TimeoutOwner", sb.get(f"Team({3 - t}).Id"))
                self.sleep(5)
                print(f"        Oops: that timeout went to {self.names[3 - t]} first")
                self.did("timeout given to the wrong team")
            sb.set("TimeoutOwner", sb.get(f"Team({t}).Id"))
            what = f"{self.names[t]} timeout"
        else:
            sb.set("OfficialTimeout", True)
            what = "Official timeout"
        if review:
            self.sleep(1)
            sb.set("OfficialReview", True)
            what = f"{self.names[t]} official review"
        print(f"        {what}")
        if review:
            self.sleep(random.uniform(45, 100))
            # a team can only win its review back once a period
            if t not in self.retained and random.random() < .5:
                self.retained.add(t)
                sb.set(f"Team({t}).RetainedOfficialReview", True)
                self.reviews[t] = 1
                print("        Review retained")
            self.sleep(4)
        else:
            self.sleep(57 if t else random.uniform(20, 75))
        # CRG may have already ended a team timeout by itself
        if self.in_timeout():
            sb.set("StopJam", True)
            self.wait_for(lambda: not self.in_timeout(), 2)

    def shorten_period(self):
        """CRG goes back to its full period when the first jam of a period starts, so this is done right after."""
        if self.period_ms != 1800000:
            self.sb.set("Clock(Period).Time", self.period_ms)

    # jams

    def seats(self, t):
        return BOX_SEATS - sum(pos != "Jammer" for pos in self.box[t])

    def sit(self, t, pos, serve):
        s = self.line[t][pos]
        self.sb.set(f"Team({t}).Position({pos}).PenaltyBox", True)
        other = self.box[3 - t].get("Jammer")
        if pos == "Jammer" and other:
            # both jammers in the box: they serve the same time, so the one who's served more gets out
            same = min(serve, other[1])
            serve -= same
            other[1] -= same
            self.did("both jammers in the box")
        self.box[t][pos] = [s, serve]

    def seat_waiting(self, t):
        for pos, serve in list(self.owed[t].items()):
            if pos in self.line[t] and pos not in self.gone[t] and (pos == "Jammer" or self.seats(t) > 0):
                del self.owed[t][pos]
                self.sit(t, pos, serve)

    def penalty(self, s, pos, pause=1.5):
        t = s.team
        s.penalties += 1
        code = random.choices(CODES, [WEIGHTS[c] for c in CODES])[0]
        both = pos == "Jammer" and "Jammer" in self.box[3 - t]
        # sit first, then enter the code: with lineup tracking off in CRG's settings,
        # that's the only order where the box shows what the penalty was
        if pos == "Jammer" or self.seats(t) > 0:
            self.sit(t, pos, BOX_TIME)
        else:
            self.owed[t][pos] = BOX_TIME
            print(f"        The box is full: {s.name} waits for a seat")
            self.did("blocker waited for a box seat")
        self.sleep(pause)
        self.sb.set(f"Team({t}).Skater({s.id}).Penalty({s.penalties}).Code", code)
        if pos == "Jammer" and not both and self.sb.get("InJam"):
            self.did("power jam")
        if s.penalties == 7:
            print(f"        {s.name} fouls out")
            self.did("foul-out")
            if pos in self.owed[t]:
                self.gone[t].add(pos)
        return code

    def jam(self, overtime=False, plan=()):
        sb = self.sb
        self.jam_no += 1
        self.gone = {1: set(), 2: set()}
        self.hurt = {s: n - 1 for s, n in self.hurt.items() if n > 1}
        if "false start" in plan:
            self.false_start()
        sb.set("StartJam", True)
        self.wait_for(lambda: sb.get("InJam"), 3)
        if self.jam_no == 1 and not overtime:
            self.shorten_period()
        start, last = time.time(), 0
        first = {t: random.uniform(9, 22) for t in (1, 2)}
        next_pass = dict(first)
        trips = {1: 0, 2: 0}
        notes, points = [], {1: 0, 2: 0}
        lead, able, passed = 0, False, 0
        no_lead = overtime or "no lead jammer" in plan or random.random() < .04
        star_pass = random.choice((1, 2)) if "star pass" in plan or (not overtime and random.random() < self.star_pass_odds) else 0
        calls = []
        for t in (1, 2):
            for _ in range(random.choices((0, 1, 2, 3), self.penalty_odds)[0]):
                calls.append((random.uniform(4, 75), t, "Jammer" if random.random() < self.jammer_odds else
                             random.choice(("Pivot", "Blocker1", "Blocker2", "Blocker3"))))
        if "power jam" in plan:
            calls.append((random.uniform(8, 20), random.choice((1, 2)), "Jammer"))
        if "both jammers in the box" in plan:
            t = random.choice((1, 2))
            calls += [(12, t, "Jammer"), (random.uniform(18, 28), 3 - t, "Jammer")]
        if "five penalties at once" in plan:
            spots = [(t, pos) for t in (1, 2) for pos in ("Pivot", "Blocker1", "Blocker2", "Blocker3")]
            calls += [(18, t, pos) for t, pos in random.sample(spots, 5)]
        calls.sort(key=lambda c: c[0])
        injury = random.uniform(20, 60) if "injury" in plan or random.random() < .02 else 0
        patience = 999 if "full two-minute jam" in plan else 0 if "quick call-off" in plan else random.uniform(20, 80)
        given, oops = 0, False
        no_chance = set()                  # jammers with a penalty can't earn lead
        ended = "full two minutes"

        def out(t):
            """True while a team has no jammer on the track."""
            return passed != t and ("Jammer" in self.box[t] or "Jammer" in self.gone[t])

        def partway(t):
            """Points so far for a jammer who's still working through the pack."""
            if (trips[t] == 0 and not overtime) or out(t):
                return 0
            return max(0, min(3, int(PACK_TIME - (next_pass[t] - now))))

        def bank(t):
            n = partway(t)
            if n and not (self.last_chance() and not overtime):
                sb.set(f"Team({t}).TripScore", n)
                points[t] += n

        while True:
            now = (time.time() - start) * self.speed
            step, last = now - last, now
            if now >= JAM_TIME or not sb.get("InJam"):
                break
            if "jam ended by mistake" in plan and not oops and now > 22:
                oops = True
                sb.set("StopJam", True)
                if self.wait_for(lambda: not sb.get("InJam"), 3):
                    time.sleep(1.5)
                    sb.set("ClockUndo", True)
                    if self.wait_for(lambda: sb.get("InJam"), 3):
                        notes.append("jam ended by mistake, then restarted")
                        self.did("jam ended by mistake")
            if injury and now > injury:
                ended = "injury"
                break
            for t in (1, 2):
                for pos, seat in list(self.box[t].items()):
                    seat[1] -= step
                    if seat[1] <= 0:
                        sb.set(f"Team({t}).Position({pos}).PenaltyBox", False)
                        del self.box[t][pos]
                        if seat[0].penalties >= 7:
                            self.gone[t].add(pos)
                        elif pos == "Jammer":
                            next_pass[t] = now + random.uniform(5, 11)
                self.seat_waiting(t)
            while calls and calls[0][0] <= now:
                _, t, pos = calls.pop(0)
                if pos != "Jammer" and "five penalties at once" not in plan and random.random() < self.offender_odds:
                    pos = next((p for p, s in self.line[t].items() if s in self.trouble[t]
                                and p not in self.box[t] and p not in self.owed[t] and p not in self.gone[t]), pos)
                s = self.line[t].get(pos)
                busy = pos in self.box[t] or pos in self.owed[t] or pos in self.gone[t] or (passed == t and pos in ("Jammer", "Pivot"))
                if not s or busy or s.penalties >= 7:
                    continue
                code = self.penalty(s, pos, .1 if "five penalties at once" in plan else 1.5)
                given += 1
                notes.append(f"{s.name} {code}")
                if pos == "Jammer":
                    no_chance.add(t)
                if pos == "Jammer" and lead == t and able:
                    sb.set(f"Team({t}).Lost", True)
                    able = False
                    self.did("lost lead")
            if star_pass and not passed and now > 30 and not (lead == star_pass and able) \
                    and not {"Jammer", "Pivot"} & (set(self.box[star_pass]) | set(self.owed[star_pass]) | self.gone[star_pass]) \
                    and {"Jammer", "Pivot"} <= set(self.line[star_pass]):
                passed = star_pass
                sb.set(f"Team({passed}).StarPass", True)
                self.did("star pass")
                notes.append(f"star pass to {self.line[passed]['Pivot'].name}")
                next_pass[passed] = now + random.uniform(6, 12)
            for t in (1, 2):
                if out(t) or now < next_pass[t]:
                    continue
                if trips[t] == 0 and not overtime:
                    if not lead and not no_lead and passed != t and t not in no_chance:
                        if "lead given to the wrong team" in plan and trips[3 - t] == 0:
                            sb.set(f"Team({3 - t}).Lead", True)
                            self.sleep(2)
                            sb.set(f"Team({3 - t}).Lead", False)
                            notes.append("lead given to the wrong team, then fixed")
                            self.did("lead given to the wrong team")
                        sb.set(f"Team({t}).Lead", True)
                        lead, able = t, True
                        if "lost lead" in plan:
                            calls.insert(0, (now + random.uniform(3, 6), t, "Jammer"))
                    sb.set(f"Team({t}).AddTrip", True)
                else:
                    a, b = self.score()
                    behind = (b - a) if t == 1 else (a - b)
                    if self.last_chance() and not overtime and behind < 4:
                        # the clock is out: the team that's behind gets just enough to tie, and nobody else scores
                        if behind > 0:
                            sb.set(f"Team({t}).TripScore", behind)
                            points[t] += behind
                            self.sleep(1)
                        next_pass[t] = 999
                        continue
                    # a full trip is four points, now and then three when one of the passes wasn't earned
                    n = random.choices((4, 3, 2), (90, 9, 1))[0]
                    sb.set(f"Team({t}).TripScore", n)
                    points[t] += n
                    self.sleep(1)
                    sb.set(f"Team({t}).AddTrip", True)
                trips[t] += 1
                a, b = self.score()
                behind = (b - a) if t == 1 else (a - b)
                pace = .75 if out(3 - t) else 1
                if self.level > 1 and abs(behind) > 6:
                    # keeps it close: the pack holds up the team that's ahead
                    pace *= .8 if behind > 0 else 1.6
                next_pass[t] = now + random.uniform(14, 27) * pace
            if lead and able and not out(lead):
                a, b = self.score()
                # get out before the other jammer starts scoring
                threat = next_pass[3 - lead] - now < PACK_TIME and trips[3 - lead] > 0 and not out(3 - lead)
                some = partway(lead)
                ahead = points[lead] + some > points[3 - lead]
                if self.last_chance():
                    call = a == b
                elif "quick call-off" in plan:
                    call = True
                else:
                    call = (trips[lead] > 1 or some) and (now > patience or (patience < 999 and threat and ahead and random.random() < .3))
                if call:
                    for t in (1, 2):
                        bank(t)
                    self.sleep(1)
                    ended = "called off"
                    sb.set(f"Team({lead}).Calloff", True)
                    break
            time.sleep(min(.2, .2 / self.speed * 2))

        self.sleep(.4)
        if ended != "called off":
            for t in (1, 2):
                bank(t)
            if sb.get("InJam"):
                sb.set("StopJam", True)
        if not self.wait_for(lambda: not sb.get("InJam"), 2):
            sb.set("StopJam", True)
            self.wait_for(lambda: not sb.get("InJam"), 2)
        sb.pressed = time.time()           # CRG counts the end of a jam as a button too
        if ended == "injury":
            sb.set("Team(1).Injury", True)
            up = [s for t in (1, 2) for pos, s in self.line[t].items()
                  if self.fit(s) and pos not in self.box[t] and pos not in self.owed[t]]
            if up:
                s = random.choice(up)
                self.hurt[s] = INJURY_JAMS + 1
                notes.append(f"{s.name} hurt, out for the next {INJURY_JAMS} jams")
        time.sleep(.3)
        self.scoring = [t for t in (1, 2) if trips[t] or overtime]
        for name, happened in (("no lead jammer", not lead and not overtime), ("injury", ended == "injury"),
                               ("full two-minute jam", ended == "full two minutes" and now >= JAM_TIME - 1),
                               ("quick call-off", ended == "called off" and now < 30),
                               ("five penalties at once", "five penalties at once" in plan and given >= 5)):
            if happened:
                self.did(name)
        # someone who fouled out doesn't come back, and a teammate serves whatever is left
        for t in (1, 2):
            for pos, s in list(self.line[t].items()):
                if s.penalties >= 7:
                    if pos in self.box[t]:
                        left = self.box[t].pop(pos)[1]
                        if left > 0:
                            self.owed[t][pos] = left
                        sb.set(f"Team({t}).Position({pos}).PenaltyBox", False)
                    sb.set(f"Team({t}).Position({pos}).Skater", "")
        a, b = self.score()
        who = [("* " if lead == t else "") + self.line[t]["Jammer"].name + f" {points[t]}" for t in (1, 2)]
        print(f"P{sb.get('CurrentPeriodNumber')} J{self.jam_no:<3} {self.clock():>5}  {a:>3}-{b:<3}  {who[0]} / {who[1]}  ({ended})"
              + ("  " + ", ".join(notes) if notes else ""), flush=True)
        return ended

    def last_chance(self):
        """Levels 3 and 4 steer the end of the game toward a tie."""
        return self.level > 2 and self.sb.get("CurrentPeriodNumber") == 2 and (self.sb.get("Clock(Period).Time") or 0) <= 0

    # the whole game

    def period(self, number):
        sb = self.sb
        self.jam_no = 0
        self.reviews = {1: 1, 2: 1}
        self.retained = set()
        while True:
            plan = self.next_plan()
            before = dict(self.count)
            ended = self.jam(plan=plan)
            if "score correction" in plan:
                self.fix_score()
            if "penalty code changed" in plan:
                self.change_code()
            if "skater's name misspelled, then fixed" in plan:
                self.misspell()
            if "late penalty" in plan:
                t = random.choice((1, 2))
                pos = random.choice(("Pivot", "Blocker1", "Blocker2", "Blocker3"))
                if pos in self.line[t] and pos not in self.box[t] and pos not in self.owed[t]:
                    self.late = [(t, pos, self.line[t][pos])]
            if sb.get("InPeriod"):
                if ended == "injury":
                    self.timeout(0)
                else:
                    self.stoppage(plan)
            if sb.get("InPeriod"):
                self.lineup(switch="last-second jammer switch" in plan)
            for name in plan:
                if self.count[name] == before[name] and name not in self.todo:
                    # it didn't come off, so try again in a few jams
                    self.todo.insert(min(3, len(self.todo)), name)
            if not sb.get("InPeriod"):
                break
        a, b = self.score()
        print(f"\nEnd of period {number}: {self.names[1]} {a}, {self.names[2]} {b}\n", flush=True)

    def play(self):
        sb = self.sb
        self.setup()
        self.shorten_period()              # so the right time shows before the first whistle too
        print(f"\n{self.names[1]} vs {self.names[2]}")
        print(f"A * marks the lead jammer. The first whistle is in about {LINEUP_TIME / self.speed:g} seconds.\n", flush=True)
        self.lineup()
        self.period(1)
        self.wait_for(lambda: sb.get("Clock(Intermission).Running"), 5)
        sb.set("Clock(Intermission).Time", self.half_ms)
        print(f"Halftime. Period 2 starts in about {self.half_ms / 60000:.1f} minutes.\n", flush=True)
        time.sleep(max(0, self.half_ms / 1000 - LINEUP_TIME / self.speed))
        self.lineup()
        self.period(2)
        a, b = self.score()
        if self.level > 2 and a != b and abs(a - b) <= 4 - (sb.get(f"Team({1 if a < b else 2}).TripScore") or 0):
            self.fix_score(1 if a < b else 2, abs(a - b))
        while self.score()[0] == self.score()[1]:
            print("Tied! Overtime.", flush=True)
            self.did("overtime")
            sb.set("StartOvertime", True)
            self.lineup(60)
            self.jam(overtime=True)
        self.sleep(20)
        # CRG holds off on an official score for a little while, in case of a late review
        for _ in range(60):
            sb.set("OfficialScore", True)
            if self.wait_for(lambda: sb.get("OfficialScore"), 2):
                break
        a, b = self.score()
        print(f"\nFINAL: {self.names[1]} {a}, {self.names[2]} {b}\n\nPenalties:")
        for t in (1, 2):
            hit = sorted((s for s in self.all[t] if s.penalties), key=lambda s: -s.penalties)
            print(f"  {self.names[t]} ({sum(s.penalties for s in hit)}): " + ", ".join(f"{s.name} {s.penalties}" for s in hit))
        total = sum(s.penalties for t in (1, 2) for s in self.all[t])

        def some(n, one, many):
            return f"{n} {one if n == 1 else many}"
        print(f"\n💥 {NAME} 💥 {self.title}\n{some(total, 'penalty', 'penalties')}. "
              f"{some(self.count['foul-out'], 'foul-out', 'foul-outs')}. "
              f"{some(self.count['overtime'], 'overtime', 'overtimes')}. 0 mercy.")
        print("\nWhat came up:")
        for name, n in self.count.items():
            print(f"  {n:>3}  {name}" if n else f"    -  {name} (didn't happen this time)")


def pick_teams(sb, wanted, ask):
    """Two saved teams from CRG: by name, or from a numbered list."""
    teams, small = sb.saved_teams()
    if len(teams) < 2:
        sys.exit(f"CRG needs at least two saved teams with {SMALLEST_ROSTER} or more skaters for --teams, and it has {len(teams)}.\n"
                 "Add them in CRG under Teams, or leave out --teams to use the built-in ones.")
    if wanted:
        picked = []
        for name in wanted:
            found = [t for t in teams if t[1].lower() == name.lower()] or [t for t in teams if name.lower() in t[1].lower()]
            if len(found) != 1:
                sys.exit(f'{"More than one saved team matches" if found else "No saved team with enough skaters matches"} "{name}". '
                         "CRG has:\n" + "\n".join(f"  {t[1]} ({t[2]} skaters)" for t in found or teams))
            picked.append(found[0])
        if picked[0] == picked[1]:
            sys.exit("Those are the same team. Pick two different ones.")
        return picked
    if not ask:
        sys.exit('With --yes, name both teams: --teams "Team One" "Team Two"')
    print("Teams saved in CRG:")
    for n, (_, name, size) in enumerate(teams, 1):
        print(f"  {n:>2}  {name} ({size} skaters)")
    if small:
        print(f"  Too few skaters to play: {', '.join(small)}")
    picked = []
    for which in ("Team 1", "Team 2"):
        while True:
            answer = input(f"{which}? (1-{len(teams)}) ").strip()
            if answer.isdigit() and 1 <= int(answer) <= len(teams) and teams[int(answer) - 1] not in picked:
                picked.append(teams[int(answer) - 1])
                break
    print()
    return picked


def main():
    ap = argparse.ArgumentParser(
        prog="CRGFCKR_5000.py",
        description=f"{NAME} v{VERSION} | Stress-test CRG ScoreBoard with a simulated roller derby game. "
                    f"Follows {RULES}. "
                    "Use a test board only. This changes the current game on all connected screens.",
        epilog='Copyright (C) 2026 Haley "Thin Mint" Stelly. GNU GPL v3 only. '
               'No warranty. See LICENSE for details.')
    ap.add_argument("--version", action="version", version=f"{NAME} v{VERSION} ({RULES})")
    ap.add_argument("--fckery", type=int, choices=(1, 2, 3, 4), help="1 LIGHT FCKERY, 2 MODERATE FCKERY, 3 HEAVY FCKERY, 4 ULTIMATE FCKERY")
    ap.add_argument("--teams", nargs="*", metavar="NAME", help="use teams saved in CRG: pick from a list, or give two names in quotes")
    ap.add_argument("--host", default="localhost", help="where CRG is running (default: this computer)")
    ap.add_argument("--port", type=int, default=8000, help="CRG port (default 8000)")
    ap.add_argument("--period", type=float, metavar="MIN", help="minutes per period, 1 to 30 (asks for a full or short game if left out)")
    ap.add_argument("--halftime", type=float, metavar="MIN", help="minutes of halftime, 0 to 60 (default 5, or 1 in a short game)")
    ap.add_argument("--speed", type=float, default=1, help="speed multiplier, 1 to 20 (default 1, real time)")
    ap.add_argument("--seed", type=int, help="play a similar game again, using the number printed at the start")
    ap.add_argument("--yes", action="store_true", help="skip the usual questions and play a full game at level 3 unless other options are set. An unfinished game still requires confirmation")
    args = ap.parse_args()
    if args.teams and len(args.teams) != 2:
        ap.error('--teams takes two names, like --teams "Team One" "Team Two", or none to pick from a list')
    if not 1 <= args.port <= 65535:
        ap.error("--port must be between 1 and 65535")
    if (not 1 <= args.speed <= 20 or args.period is not None and not 1 <= args.period <= 30
            or args.halftime is not None and not 0 <= args.halftime <= 60):
        ap.error("--speed goes from 1 to 20, --period from 1 to 30 and --halftime from 0 to 60")

    # A redirected Windows terminal may use an encoding without emoji.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(f"\n💥 {NAME} 💥 v{VERSION}\nNo mercy ✊, just jams ✨\n{RULES}\n")
    print('Copyright (C) 2026 Haley "Thin Mint" Stelly. GNU GPL v3 only.')
    print("Free software, without warranty. See LICENSE for redistribution terms.\n")
    try:
        sb = ScoreBoard(args.host, args.port)
    except OSError as e:
        sys.exit(f"Couldn't reach CRG at {args.host}:{args.port} ({e}).\nMake sure CRG is running, then try again.")
    if sb.get("InJam"):
        sys.exit("There's a jam running on this scoreboard, so nothing was changed.\nUse a different copy of CRG for test games.")
    args.saved = None
    if args.teams is not None:
        picked = pick_teams(sb, args.teams, not args.yes)
        args.saved = [team[0] for team in picked]
        print(f"Playing {picked[0][1]} vs {picked[1][1]}.")
    unfinished = sb.get("State") == "Running"
    if unfinished:
        print(f"CRG has an unfinished game: {sb.get('Team(1).Name')} vs {sb.get('Team(2).Name')}.\n"
              "It will stay saved in CRG, but the test game will replace it on every screen.")
    if unfinished or not args.yes:
        print(f"This starts a new, very messy made-up game on CRG at {args.host}:{args.port} and makes it the current game.")
        if input("Go ahead? (y/n) ").strip().lower() not in ("y", "yes"):
            sys.exit("Nothing was changed.")

    if args.fckery is None and args.yes:
        args.fckery = 3
    while args.fckery is None:
        for n, level in LEVELS.items():
            print(f"  {n}  {level[0]}")
        answer = input("How much fckery? (1-4) ").strip()
        if answer in ("1", "2", "3", "4"):
            args.fckery = int(answer)
    length = 1
    if args.period is None and not args.yes:
        print()
        for n, (name, period, halftime) in LENGTHS.items():
            print(f"  {n}  {name}: {period}-minute periods, {halftime}-minute halftime")
        length = None
        while length not in LENGTHS:
            answer = input("Game length? (1-2) ").strip()
            length = int(answer) if answer in ("1", "2") else None
    if args.period is None:
        args.period = LENGTHS[length][1]
    if args.halftime is None:
        args.halftime = LENGTHS[length][2]

    print(f"\nLevel {args.fckery}: {LEVELS[args.fckery][0]}")
    # the clock in CRG always runs in real time, so a faster game gets a shorter one
    start = int(args.period * 60 / args.speed)
    print(f"The period clock in CRG will start at {start // 60}:{start % 60:02d}"
          + (f", which is {args.period:g} minutes at {args.speed:g}x speed." if args.speed != 1 else "."))

    seed = args.seed if args.seed is not None else random.randrange(10000)
    random.seed(seed)
    again = f"--fckery {args.fckery} --period {args.period:g} --halftime {args.halftime:g}"
    if args.speed != 1:
        again += f" --speed {args.speed:g}"
    print(f"Game number {seed}, v{VERSION} (use {again} --seed {seed} for a similar game)")
    if sys.platform == "darwin":
        # keeps the Mac from going to sleep in the middle of a game
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    try:
        Game(sb, args).play()
    except KeyboardInterrupt:
        if sb.get("InJam"):
            sb.set("StopJam", True)
        print("\nStopped. The unfinished game is still in CRG.")


if __name__ == "__main__":
    main()
