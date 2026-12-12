"""The lab's own look (pgtrail lab NAME --pace ...): a mad scientist's lab.

Professor Krank, a cranky genius, runs the experiment and explains it; Pip,
his eager assistant, presses the buttons that break things. The specimen
tubes show the key quantity of each lab (table size, the planner's guess
against the real rows, the dead rows VACUUM could not remove), the monitor
types the SQL, and the notebook fills with the measured results.
"""
import textwrap

from .arcade import KEYS_HINT, PAGE_FRAMES, Canvas, _width, wrap_items
from .catch import READ_FRAMES_PER_WORD, TYPE_SPEED
from .palette import BG, DIM, EXPLAIN, TEXT, rgb

TOXIC = rgb(120, 255, 90, "1;32")
GLASS = rgb(150, 200, 210, "1;36")
PURPLE = rgb(175, 105, 255, "1;35")
HAZARD = rgb(255, 160, 40, "1;33")
DANGER = rgb(255, 80, 80, "1;31")
COAT = rgb(235, 235, 245, "1;37")
SCREEN = rgb(95, 230, 120, "32", bold=False)
HAIR = rgb(200, 205, 220, "1;37")
SHIRT = rgb(255, 205, 60, "1;33")
ROLE = {"setup": ("SETUP", DIM), "baseline": ("BASELINE", TOXIC), "break": ("BREAK IT", DANGER),
        "fix": ("FIX IT", TOXIC), "proof": ("PROOF", HAZARD)}
SPEAKER = {"break": "PIP"}                   # everything else, the Professor says

# layout of the 100x30 screen
ROOM_Y, MONITOR_X = 2, 34
TUBE_Y, TUBE_H = 12, 7
NOTE_X = 30
TEXT_Y = 25


class LabGame:
    W, H = 100, 30
    name = "lab"

    def __init__(self, result, reading=1.0):
        self.r = result
        self.extra_rows = 0
        self.detail = "full"
        self.skip = False
        self.reading = reading
        self.frame = 0
        self.step = None
        self.n = 0
        self.typed = self.sql_typed = 0
        self.fun = self.plain = ""
        self.speaker = "KRANK"
        self.overlay = None
        self.flash = 0                       # frames of hazard lights (break) or green glow (fix)
        self.beam = -1                       # the tracing scan line on the monitor
        self.state = {}                      # the latest measure and facts, for the tubes
        self.shown_rows = 0                  # notebook rows revealed so far

    # ---- drawing ---------------------------------------------------------
    def draw(self):
        c = Canvas(self.W, self.H, BG)
        self.frame += 1
        self.typed += TYPE_SPEED
        self.sql_typed += 2
        blink = (self.frame // 5) % 2 == 0
        alarm = self.flash > 0 and self.step and self.step["role"] == "break"
        self.flash = max(0, self.flash - 1)

        c.put(1, 0, "PGTRAIL LAB", TOXIC)
        c.put(14, 0, f"EXPERIMENT: {self.r['title'].upper()}", PURPLE)
        if self.step:
            word, style = ROLE[self.step["role"]]
            c.put(70, 0, f"STEP {self.n}/{len(self.r['steps'])}", TEXT)
            c.put(83, 0, f" {word} ", (DANGER if blink else HAZARD) if alarm else style)
        c.put(1, 1, f"scratch schema {self.r['schema']} · PostgreSQL {self.r['server_version']}", DIM)

        frame_style = (DANGER if blink else HAZARD) if alarm else PURPLE
        c.box(1, ROOM_Y, 31, 8, frame_style, "THE LAB")
        self._krank(c, 3, ROOM_Y + 1, self.speaker == "KRANK")
        self._pip(c, 19, ROOM_Y + 2, self.speaker == "PIP")
        if alarm:
            c.put(10, ROOM_Y + 6, "⚠ HAZARD ⚠", DANGER if blink else HAZARD)

        c.box(MONITOR_X, ROOM_Y, self.W - MONITOR_X - 1, 8, GLASS, "MONITOR")
        lines = []
        for q in (self.step or {}).get("sql", []):
            lines.append(("lab=# " + " ".join(q.split()), SCREEN))
        if self.step and self.step["facts"]:
            lines.append(("lab=# " + self.r["query"] + "   -- traced", TOXIC))
        text, left = [], self.sql_typed
        for line, style in lines:
            if left <= 0:
                break
            text.append((line[:left], style))
            left -= len(line)
        width = self.W - MONITOR_X - 5
        wrapped = wrap_items(text, width)[-5:]       # a terminal: the newest lines stay on screen
        for i, (line, style) in enumerate(wrapped):
            c.put(MONITOR_X + 2, ROOM_Y + 1 + i, line, style)
        if 0 <= self.beam < 6:
            c.put(MONITOR_X + 1, ROOM_Y + 1 + self.beam, "▔" * (width + 2), TOXIC)
            c.put(MONITOR_X + width - 8, ROOM_Y + 6, " TRACING ", TOXIC if blink else HAZARD)

        self._tubes(c)
        self._notebook(c)

        c.box(0, TEXT_Y, self.W, 5, PURPLE)
        c.put(self.W - len(KEYS_HINT) - 2, TEXT_Y + 4, KEYS_HINT, DIM)
        who = {"KRANK": "PROF. KRANK", "PIP": "PIP"}[self.speaker]
        c.put(2, TEXT_Y, f" {who} ", HAZARD if self.speaker == "PIP" else TOXIC)
        done = self.typed >= len(self.fun)
        body = [(self.fun[: self.typed], TEXT)] + ([(self.plain, EXPLAIN)] if done and self.plain else [])
        since = max(0, (self.typed - len(self.fun)) // TYPE_SPEED)
        c.paged(2, TEXT_Y + 1, 94, 3, body, since, DIM)
        if done and blink:
            c.put(97, TEXT_Y + 3, "▼", HAZARD)

        if self.overlay:
            h = len(self.overlay) + 4
            w = max(_width(t) for t, _ in self.overlay) + 8
            x0, y0 = (self.W - w) // 2, (self.H - h) // 2
            c.box(x0, y0, w, h, TOXIC)
            for i, (line, style) in enumerate(self.overlay):
                c.center(y0 + 2 + i, line, style, x0, x0 + w)
        return c

    def _krank(self, c, x, y, talking):
        mouth = "o" if talking and (self.frame // 4) % 2 else "_"
        hair = HAIR if talking else DIM
        c.put(x, y, "\\\\\\|||///", hair)
        c.put(x + 1, y + 1, f"(◉{mouth}◉)", COAT if talking else DIM)
        c.put(x + 1, y + 2, "/|▓▓▓|\\", COAT if talking else DIM)
        c.put(x + 2, y + 3, "|   |", COAT if talking else DIM)
        c.put(x, y + 5, "PROF. KRANK", TOXIC if talking else DIM)

    def _pip(self, c, x, y, talking):
        mouth = "o" if talking and (self.frame // 4) % 2 else "▿"
        bounce = 1 if talking and (self.frame // 6) % 2 else 0
        style = SHIRT if talking else DIM
        c.put(x + 1, y - bounce, ",,,", style)
        c.put(x, y + 1 - bounce, f"(°{mouth}°)", TEXT if talking else DIM)
        c.put(x, y + 2 - bounce, "/|█|\\", style)
        c.put(x + 1, y + 3 - bounce, "/ \\", TEXT if talking else DIM)
        c.put(x + 1, y + 4, "PIP", HAZARD if talking else DIM)

    # ---- the specimen tubes ------------------------------------------------
    def tubes(self):
        """[(label, [(fraction, style)], value text)] for the lab at hand."""
        lab, m, f = self.r["lab"], self.state.get("measure") or {}, self.state.get("facts") or {}
        if lab == "bloat" and m.get("pages"):
            biggest = max(s["measure"]["pages"] for s in self.r["steps"] if s["measure"])
            base = next(s["measure"]["pages"] for s in self.r["steps"] if s["measure"])
            size = m["pages"] / biggest
            free = min(1.0, m["free_bytes"] / (m["pages"] * 8192))
            live = min(1.0 - free, base / m["pages"])
            dead = max(0.0, 1.0 - free - live)
            return [("TABLE FILE", [(size * live, TOXIC), (size * dead, DANGER), (size * free, DIM)],
                     f"{m['pages']:,} pg")]
        if lab == "stale-stats" and f:
            top = max((s["facts"]["actual_rows"] or 0) for s in self.r["steps"] if s["facts"]) or 1
            return [("GUESS", [(f["estimated_rows"] / top, PURPLE)], f"{f['estimated_rows']:,.0f}"),
                    ("REAL", [(f["actual_rows"] / top, TOXIC)], f"{f['actual_rows']:,.0f}")]
        if lab == "idle-in-transaction" and "removed" in m:
            top = max(1, m["removed"] + m["not_removable"])
            return [("REMOVED", [(m["removed"] / top, TOXIC)], f"{m['removed']:,}"),
                    ("STUCK", [(m["not_removable"] / top, DANGER)], f"{m['not_removable']:,}")]
        return []

    def _tubes(self, c):
        c.put(1, TUBE_Y - 1, "SPECIMEN", TOXIC)
        tubes = self.tubes()
        if not tubes:
            c.put(1, TUBE_Y + 2, "(waiting for", DIM)
            c.put(1, TUBE_Y + 3, " a reading)", DIM)
        bubble = "°o·"
        for i, (label, parts, value) in enumerate(tubes):
            x = 1 + i * 13
            c.put(x, TUBE_Y, label[:12], TEXT)
            for row in range(TUBE_H):
                c.put(x + 2, TUBE_Y + 1 + row, "│" + " " * 6 + "│", GLASS)
            c.put(x + 2, TUBE_Y + 1 + TUBE_H, "╰──────╯", GLASS)
            # fill from the bottom, part by part
            cells, level = [], 0.0
            for fraction, style in parts:
                # anything at all shows as a sliver: a tiny guess must not look like none
                cells += [style] * max(1 if fraction > 0 else 0, round(fraction * TUBE_H * 2))
                level += fraction
            for k, style in enumerate(cells[: TUBE_H * 2]):
                row = TUBE_H - 1 - k // 2
                glyph = "▄" if k % 2 == 0 else "█"
                if style is DANGER and (self.frame // 6 + k) % 3 == 0:
                    glyph = bubble[(self.frame // 4 + k) % 3]
                c.put(x + 3, TUBE_Y + 1 + row, glyph * 6, style)
            c.put(x + 2, TUBE_Y + 2 + TUBE_H, value[:10], TEXT)
        if tubes and self.r["lab"] == "bloat":
            c.put(1, TUBE_Y + 3 + TUBE_H, "█ live ", TOXIC)
            c.put(8, TUBE_Y + 3 + TUBE_H, "█ dead ", DANGER)
            c.put(15, TUBE_Y + 3 + TUBE_H, "█ free", DIM)

    # ---- the notebook -------------------------------------------------------
    def _notebook(self, c):
        table = self.r["table"]
        c.box(NOTE_X - 2, TUBE_Y - 1, self.W - NOTE_X + 1, 12, GLASS, "LAB NOTEBOOK · measured")
        rows = table["rows"][: self.shown_rows]
        cols = table["columns"]
        width = self.W - NOTE_X - 3
        cells = [[str(v) for v in r] for r in [cols] + rows]
        widths = [max(len(r[i]) for r in cells) for i in range(len(cols))]
        # the step label stays whole; the widest of the others gives way first
        while sum(widths) + 2 * (len(widths) - 1) > width and max(widths[1:]) > 6:
            i = max(range(1, len(widths)), key=lambda k: widths[k])
            widths[i] -= 1
        for y, r in enumerate(cells[:10]):
            line = "  ".join((v if len(v) <= w else v[: w - 1] + "…").ljust(w) for v, w in zip(r, widths))
            c.put(NOTE_X, TUBE_Y + y, line[:width], TEXT if y else HAZARD)
        if not rows:
            c.put(NOTE_X, TUBE_Y + 2, "no measurements yet", DIM)

    # ---- timing --------------------------------------------------------------
    def hold(self, frames):
        for _ in range(frames):
            if self.skip:
                break
            yield self.draw()
        self.skip = False

    def read_time(self, extra):
        words = len(f"{self.fun} {self.plain}".split())
        typing = -(-len(self.fun) // TYPE_SPEED)
        reading = round((extra + READ_FRAMES_PER_WORD * words) * self.reading)
        lines = len(wrap_items([(self.fun, ""), (self.plain, "")], 94))
        pages = -(-lines // 3)
        return typing + (max(reading, pages * PAGE_FRAMES) if pages > 1 else reading)

    def tell(self, speaker, fun, plain="", extra=14):
        self.speaker, self.fun, self.plain, self.typed = speaker, fun, plain, 0
        yield from self.hold(self.read_time(extra))

    def card(self, title, title_style, lines):
        width = 76
        rows = [(title, title_style), ("", "")]
        for line in lines:
            rows += [(part.ljust(width), TEXT) for part in textwrap.wrap(line, width)] or [("", "")]
        return rows

    # ---- the story -------------------------------------------------------------
    def run(self):
        r = self.r
        self.overlay = self.card("PGTRAIL LAB", TOXIC, [f"Experiment: {r['title']}", "", r["story"]])
        yield from self.tell("KRANK", f"Welcome to the lab. Today's experiment: {r['title'].lower()}.",
                             "a real experiment on your server, in a scratch schema that is dropped afterwards", 40)
        self.overlay = None
        rows_by_step = {row[0]: i + 1 for i, row in enumerate(r["table"]["rows"])}

        for self.n, self.step in enumerate(r["steps"], 1):
            s = self.step
            self.sql_typed = 0
            self.flash = 60 if s["role"] in ("break", "fix") else 0
            speaker = SPEAKER.get(s["role"], "KRANK")
            yield from self.tell(speaker, s["fun"] or s["title"], s["title"], 10)
            typing = sum(len(q) for q in s["sql"]) // 2 + 10
            yield from self.hold(min(typing, 120))
            if s["facts"]:
                self.sql_typed = 10_000
                for self.beam in list(range(6)) * 3:
                    yield from self.hold(3)
                self.beam = -1
            if s["measure"]:
                self.state["measure"] = s["measure"]
            if s["facts"]:
                self.state["facts"] = s["facts"]
            label = f"{self.n} {s['role']}"
            if label in rows_by_step:
                self.shown_rows = rows_by_step[label]
            yield from self.tell(speaker, s["fun"] or s["title"], s["words"] + self.reading_words(s), 20)

        self.overlay = self.card("LESSON", TOXIC, [r["lesson"]])
        yield from self.tell("KRANK", "And that, Pip, is why we don't press buttons we don't understand.",
                             "the full text report: the same command without --pace", 60)
        self.overlay = None

    def reading_words(self, s):
        f = s["facts"]
        if not f:
            return ""
        guess = (f"; the planner guessed {f['estimated_rows']:,.0f} rows and got {f['actual_rows']:,.0f}"
                 if f["estimated_rows"] is not None else "")
        ms = f", execute {f['execute_ms']:.3f} ms" if f["execute_ms"] is not None else ""
        return f". Traced: {f['plan']}, {f['pages']:,} pages{ms}{guess}"
