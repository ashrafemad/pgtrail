"""Family theme: the trace as an episode of an animated family sitcom.

Original characters, each one a part of the engine, so the cast says
something about who does what:

  Hank      the loud dad on the couch: the client, sending statements
  Lex       the scheming genius baby: parser and planner, with his master plans
  Barkley   the dog with the martini: the buffer manager, fetching pages from
            the basement (the data files) into the fridge (shared buffers)
  Lorraine  mom, who writes everything in her diary first: the WAL and the
            transaction manager
  Peg       the teenager who holds the bathroom key: a lock someone waits for

The show's cutaway gags become metaphors, each followed by the plain words.
Same trace and numbers as every other theme.
"""
from .arcade import (_width, FULL_REPORT_HINT, KEYS_HINT, MAX_SLOTS, STAGE_ORDER, layout_overlay,
                     sql_canvas, wrap_items)
from .catch import CatchGame, MAX_ANIMATED_WAL, disk_line, draw_slots, more_pages, new_slot, wal_files
from .render import (TREE_TITLES, TREE_WORDS, book_events, considered, layout_view, plan_name, plan_table,
                     request, stage_cost, tree_pages, tree_rows, why_chosen, no_index_words, btree_pages,
                     wait_view)
from .palette import BG, DIM, EXPLAIN, DIRTY, DISK, GOLD, HIT, QUERY, READ, TEXT, WAL, rgb

WALL = rgb(120, 170, 120, "1;32")
FRAME = rgb(230, 150, 90, "1;33")
SKIN = rgb(250, 215, 175, "1;33")
HAIR = rgb(235, 110, 60, "1;31")
SWEATER = rgb(110, 190, 120, "1;32")
BABY = rgb(240, 200, 120, "1;33")
DOG = rgb(240, 240, 240, "1;37")
SLOT_STYLE = {"read": READ, "hit": HIT, "dirty": DIRTY, "soft": DIRTY, "clean": DISK, "new": GOLD}
SLOT_TAG = {"read": "FETCHED", "hit": "IN FRIDGE", "dirty": "DIRTY", "soft": "DIRTY*", "clean": "CLEAN",
            "new": "FRESH"}
LEGEND = (("message", QUERY), ("fetched", READ), ("in fridge", HIT), ("dirty", DIRTY),
          ("diary (WAL)", WAL), ("basement", DISK))
CAST = {"HANK": FRAME, "LEX": BABY, "BARKLEY": DOG, "LORRAINE": HAIR, "PEG": SWEATER, "NARRATOR": DIM}

# cutaway gags: a metaphor before the plain explanation
CUTAWAY = {
    "read": "This is like the time Hank drove to the store for one egg. Forty minutes. One egg.",
    "hit": "Like finding last night's pizza in the fridge. No trip to the store. Best day ever.",
    "new": "Like buying a brand new notebook because the old one was full. Nothing to look up.",
    "lock": "Remember when Peg took the bathroom key for three hours? Everybody remembers.",
    "fpi": "Lorraine photocopies the whole page before she changes one word. She's been burned before.",
    "split": "Like when Hank sat in the hammock. Snap. Now we have two hammocks, half a Hank each.",
    "newroot": "The family tree got a new great-great-grandpa on top. Everyone below moved down a branch.",
    "dedup": "Ten identical cousins? One name tag, with a list of ten addresses.",
    "toast": "Too big for the fridge, so it goes to the garage freezer, cut into pieces, with a note on the shelf.",
    "ring": "Barkley washes the same three plates over and over, so the kitchen never fills up.",
    "evict": "Fridge full. Out goes whatever nobody's touched in ages.",
    "write": "No clean plates left, so Barkley had to wash one himself before dinner.",
    "deadlock": "Like Hank and the neighbor, each waiting for the other to return the lawnmower. For a year.",
    "checkpoint": "Cleaning day! Everything dirty goes back down to the basement, nice and tidy.",
}
BOOK_SPEAKER = {"split": "LEX", "newroot": "LEX", "dedup": "LEX", "toast": "BARKLEY", "ring": "BARKLEY",
                "evict": "BARKLEY", "write": "BARKLEY"}
BOOK_FUN = {
    "split": "The page is full, so I cut it in two. Elegant, really.",
    "newroot": "The whole tree grows a new level on top. Tremble, mortals.",
    "dedup": "Equal keys? I'll squeeze them into one entry. Efficiency!",
    "toast": "This value won't fit on a page. Off to TOAST it goes.",
    "ring": "Big job. I'll keep reusing the same few buffers, thank you.",
    "evict": "No room in the fridge. Somebody's getting thrown out.",
    "write": "I had to write some pages to disk myself. Unbelievable.",
}
STAGE_LINES = {
    "parse": "Let me translate your grunting into a proper parse tree, Father.",
    "analyze": "Which 'accounts' do you mean? Let me check the catalogs.",
    "rewrite": "Any views or rules to expand? Splendid.",
    "plan": "And now, the plan. I have several. Naturally.",
    "execute": "Execute the plan! Barkley, fetch the pages!",
}

# layout of the 100x30 screen
ROOM_Y = 2
BOARD_X = 30
SLOT_Y, SLOT_H = 12, 7
BASEMENT_Y = 20
DIARY_Y = 23
TEXT_Y = 25
FRIDGE_TOP = SLOT_Y + SLOT_H
DOG_HOME = (79, 6)


class FamilyGame(CatchGame):
    W, H = 100, 30
    name = "family"

    def __init__(self, trace, reading=1.0):
        super().__init__(trace, reading)
        self.speaker = "NARRATOR"
        self.keys = []                  # (relation, mode): locks held, as bathroom keys
        self.sprites = []               # (x, y, glyph, style)
        self.cutaway = None             # a gag being told
        self.basement_flash = 0

    # ---- drawing ---------------------------------------------------------
    def draw(self):
        c = sql_canvas(self.t, self.W, self.H, BG, self.extra_rows, self.frame, DIM)
        self.frame += 1
        self.typed += 3
        blink = (self.frame // 5) % 2 == 0

        c.put(1, 0, "PGTRAIL", HAIR)
        c.put(11, 0, f"TIME {self.time_ms:8.3f} ms", TEXT)
        c.put(33, 0, f"FRIDGE {len(self.slots):02d}", HIT)
        c.put(47, 0, f"DIARY {self.wal_bytes:06d} B", WAL)
        c.put(66, 0, f"KEYS {len(self.keys):02d}", GOLD)

        c.box(1, ROOM_Y, 98, 7, WALL, "THE LIVING ROOM · the server")
        self._hank(c, 3, ROOM_Y + 1)
        self._lex(c, 15, ROOM_Y + 1)
        self._board(c)
        self._barkley(c, 73, ROOM_Y + 1)
        self._lorraine(c, 88, ROOM_Y + 1)

        text = "KEYS (locks)  " + ("  ".join(f"⊸ {rel} {mode}" for rel, mode in self.keys)
                                    if self.keys else "nobody has the bathroom key")
        c.paged(1, 9, 98, 1, [(text, GOLD if self.keys else DIM)], self.frame, DIM)
        x = 1
        for name, style in LEGEND:
            c.put(x, 10, "■", style)
            c.put(x + 2, 10, name, DIM)
            x += len(name) + 6

        c.put(1, 11, "THE FRIDGE", TEXT)
        c.put(12, 11, "shared buffers, in memory · ♥ usage count (max 5)", DIM)
        draw_slots(c, self.slots, blink, SLOT_Y, SLOT_STYLE, SLOT_TAG, self.frame)

        style = TEXT if self.basement_flash > 0 and blink else DISK
        self.basement_flash = max(0, self.basement_flash - 1)
        c.box(1, BASEMENT_Y, 98, 3, style, "THE BASEMENT · data files on disk")
        c.paged(3, BASEMENT_Y + 1, 94, 1, [(disk_line(self.slots, self.t), DIM)], self.frame, DIM)

        c.put(1, DIARY_Y, "DIARY", WAL)
        x = 8
        for i, rec in enumerate(self.tape):
            cell = f"[{rec['text']}]"
            if x + len(cell) > 76:
                c.put(x, DIARY_Y, f"+{len(self.tape) - i} more", DIM)
                break
            c.put(x, DIARY_Y, cell, DISK if rec["saved"] else WAL)
            x += len(cell)
        if self.tape:
            saved = all(r["saved"] for r in self.tape)
            c.put(85, DIARY_Y, "IN THE SAFE" if saved else "ON THE DESK", DISK if saved else WAL)

        c.box(0, TEXT_Y, self.W, 5, FRAME)
        c.put(2, TEXT_Y, f" {self.speaker} ", CAST.get(self.speaker, TEXT))
        c.put(self.W - len(KEYS_HINT) - 2, TEXT_Y + 4, KEYS_HINT, DIM)
        done = self.typed >= len(self.fun)
        body = [(self.fun[: self.typed], TEXT)] + ([(self.plain, EXPLAIN)] if done and self.plain else [])
        since = max(0, (self.typed - len(self.fun)) // 3)
        c.paged(2, TEXT_Y + 1, 94, 3, body, since, DIM)
        if done and blink:
            c.put(97, TEXT_Y + 3, "▼", GOLD)

        for sx, sy, glyph, st in self.sprites:
            c.put(sx, sy, glyph, st)

        overlay = self.overlay
        if self.cutaway:
            overlay = [("✦ CUTAWAY ✦", GOLD), ("", "")] + [(line, TEXT) for line in self.cutaway]
        if overlay:
            h = len(overlay) + 4
            w = max(_width(t) for t, _ in overlay) + 8
            x0, y0 = (self.W - w) // 2, (self.H - h) // 2
            c.box(x0, y0, w, h, GOLD if self.cutaway else FRAME)
            for i, (line, st) in enumerate(overlay):
                if isinstance(line, list):
                    x = x0 + (w - _width(line)) // 2
                    for piece, piece_style in line:
                        c.put(x, y0 + 2 + i, piece, piece_style or st)
                        x += len(piece)
                else:
                    c.center(y0 + 2 + i, line, st, x0, x0 + w)
        return c

    def _lit(self, who):
        return self.speaker == who

    def _mouth(self, who, closed):
        return "o" if self._lit(who) and (self.frame // 4) % 2 else closed

    def _hank(self, c, x, y):
        on = self._lit("HANK")
        c.put(x + 1, y, "▄▄▄▄", TEXT if on else DIM)
        c.put(x, y + 1, f"(◎ ◎)", SKIN if on else DIM)
        c.put(x, y + 2, f" ({self._mouth('HANK', '‿')}) ", SKIN if on else DIM)
        c.put(x, y + 3, "/█████\\", TEXT if on else DIM)
        c.put(x + 1, y + 4, "HANK", FRAME if on else DIM)

    def _lex(self, c, x, y):
        on = self._lit("LEX")
        c.put(x, y, "◢█████◣", BABY if on else DIM)       # the football-shaped head
        c.put(x, y + 1, f"◥ò {self._mouth('LEX', '‿')} ó◤", BABY if on else DIM)
        c.put(x + 2, y + 2, "/▓▓\\", TEXT if on else DIM)
        c.put(x + 2, y + 4, "LEX", BABY if on else DIM)

    def _barkley(self, c, x, y):
        on = self._lit("BARKLEY")
        if not any(g == "ᴥ" for _, _, g, _ in self.sprites):      # home, unless out fetching
            c.put(x, y, " /^ ^\\", DOG if on else DIM)
            c.put(x, y + 1, f"( •{'ᴥ' if not on or (self.frame // 4) % 2 == 0 else 'o'}• )Y", DOG if on else DIM)
            c.put(x, y + 2, "  /  \\ ", DOG if on else DIM)
        c.put(x, y + 4, "BARKLEY", DOG if on else DIM)

    def _lorraine(self, c, x, y):
        on = self._lit("LORRAINE")
        c.put(x + 1, y, "▲▲▲", HAIR if on else DIM)
        c.put(x, y + 1, f"(◕{self._mouth('LORRAINE', '‿')}◕)", SKIN if on else DIM)
        c.put(x + 1, y + 2, "/█\\", SWEATER if on else DIM)
        c.put(x - 1, y + 4, "LORRAINE", HAIR if on else DIM)

    def _board(self, c):
        c.put(BOARD_X, ROOM_Y + 1, "LEX'S MASTER PLAN", BABY)
        blink = (self.frame // 5) % 2 == 0
        for i, name in enumerate(STAGE_ORDER):
            x, state = BOARD_X + i * 8, self.stage_state.get(name)
            style = DIM if state is None else (GOLD if state == "active" and blink else
                                               TEXT if state == "active" else HIT)
            c.put(x, ROOM_Y + 2, name.upper()[:7], style)
            if state == "done" and self.stages[name].get("elapsed_ms") is not None:
                c.put(x, ROOM_Y + 3, f"{self.stages[name]['elapsed_ms']:.3f}", HIT)
        if self.track:
            label, sub, st = self.track
            c.put(BOARD_X, ROOM_Y + 5, f"{label} {sub}"[:40], st)

    # ---- talking and moving ----------------------------------------------
    def line(self, who, fun, plain="", extra=14):
        self.speaker = who
        yield from self.tell(fun, plain, extra)

    def gag(self, kind):
        """A cutaway, then back to the show."""
        if kind not in CUTAWAY:
            return
        words = CUTAWAY[kind]
        self.cutaway = wrap_items([(words, "")], 60)
        self.cutaway = [line for line, _ in self.cutaway]
        self.speaker = "NARRATOR"
        self.say("", "")
        yield from self.hold(max(60, round(len(words.split()) * 7 * self.reading)))
        self.cutaway = None

    def toss(self, x0, y0, x1, y1, glyph, style, steps=14):
        for s in range(steps + 1):
            f = s / steps
            self.sprites = [(round(x0 + (x1 - x0) * f), round(y0 + (y1 - y0) * f), glyph, style)]
            yield self.draw()
        self.sprites = []

    def fetch(self, index, from_basement):
        """Barkley runs to the basement for the page, or to the fridge for it."""
        sx = self.slot_x(index)
        if from_basement:
            yield from self.toss(*DOG_HOME, sx, BASEMENT_Y + 1, "ᴥ", DOG, 16)
            self.basement_flash = 8
            for dx in (0, 1, 0, -1, 0):
                self.sprites = [(sx + dx, BASEMENT_Y + 1, "ᴥ", DOG)]
                yield from self.hold(3)
            yield from self.toss(sx, BASEMENT_Y + 1, sx, FRIDGE_TOP, "ᴥ", READ, 6)
        else:
            yield from self.toss(*DOG_HOME, sx, FRIDGE_TOP, "ᴥ", DOG, 12)
        self.sprites = []

    def send(self, to_server, label, sub, style):
        """Hank yells across the room (a message to the server), or the answer comes back."""
        self.track = (label, sub, style)
        xs = (11, BOARD_X - 1) if to_server else (BOARD_X - 1, 11)
        yield from self.toss(xs[0], ROOM_Y + 3, xs[1], ROOM_Y + 3, "✉", style, 16)
        yield from self.hold(6)
        self.track = None

    # ---- the episode -------------------------------------------------------
    def run(self):
        t = self.t
        result, proto, end = t["result"], t["protocol"], t["end"]
        self.overlay = [("PGTRAIL", HAIR), ("", ""), ("tonight's episode:", DIM),
                        ("one statement, every layer", TEXT), ("", ""),
                        ("all characters are part of the database engine", DIM)]
        yield from self.hold(50)
        self.overlay = None

        label, size, words = request(t)
        sql = " ".join(t["meta"]["sql"].split())
        yield from self.line("HANK", f"Hey Lex! Run this for me: {sql[:60]}{'…' if len(sql) > 60 else ''} Heh heh heh.",
                             f"the client sends {words} ({size} bytes)")
        yield from self.send(True, label, f"{size} B", QUERY)

        for name in STAGE_ORDER:
            if name not in self.stages:
                continue
            stage = self.stages[name]
            ms = stage.get("elapsed_ms")
            took = (f" · {ms:.3f} ms" if ms is not None else "") + (
                f" · {stage_cost(stage)}" if stage_cost(stage) else "")
            self.stage_state[name] = "active"
            if name == (wait_view(t) or {}).get("stage"):
                yield from self.wait_scene()
            yield from self.line("LEX", STAGE_LINES[name], stage["what"] + took)
            if name == "execute":
                yield from self.tree_scene("btree")
                yield from self.execute()
            if name == "analyze":
                yield from self.tree_scene("query")
            if name == "plan":
                yield from self.plan_scene()
                yield from self.tree_scene("plan")
            self.stage_state[name] = "done"
            self.time_ms += ms or 0
            yield from self.hold(4)

        if result["error"]:
            yield from self.line("LEX", "Blast! " + result["error"].splitlines()[0],
                                 "the server answers with an ErrorResponse")
            yield from self.send(False, "ERROR", "", DIRTY)
        else:
            rows = f"{result['row_count']} row(s)" if result["columns"] else ""
            yield from self.line("LEX", f"Here is your answer, Father: {result['status']}. Try to keep up.",
                                 f"the result goes back to the client {rows}".rstrip())
            yield from self.send(False, (result["status"] or "DONE").upper(), rows, QUERY)
        self.time_ms = proto["round_trip_ms"]

        yield from self.finish(end)
        yield from self.aftermath()

        b = t.get("buffers", {}).get("summary", {})
        self.speaker = "NARRATOR"
        self.say("And that's the episode.", FULL_REPORT_HINT)
        self.overlay = [
            ("THE END" if not result["error"] else "THE END (it failed)", GOLD if not result["error"] else DIRTY),
            ("", ""),
            (f"ROUND TRIP                {proto['round_trip_ms']:9.3f} ms", TEXT),
            (f"{end['command']:<10}                {end['round_trip_ms']:9.3f} ms", TEXT),
            (f"BASEMENT TRIPS (disk reads)      {b.get('loaded', 0):5d}", READ),
            (f"FRIDGE HITS                      {b.get('touched', 0) - b.get('loaded', 0) - b.get('new', 0):5d}", HIT),
            (f"DIRTY PAGES                      {b.get('modified', 0):5d}", DIRTY),
            (f"DIARY (WAL)                   {self.wal_bytes:6d} B", WAL),
            (f"BATHROOM KEYS (locks)            {self.badges_earned:5d}", GOLD),
        ]
        yield from self.hold(75)

    def plan_scene(self):
        """Lex presents his plans; the cheapest one wins."""
        if self.detail == "summary":
            return
        plans = considered(self.t)
        if len(plans) < 2:
            return
        table = plan_table(plans, 64)

        def board(cursor, picked=False):
            rows = [("LEX'S PLANS", BABY), ("estimated cost", DIM), ("", "")]
            for text, i, first in table:
                mark = "▶" if i == cursor and first else " "
                style = HIT if picked and i == 0 else GOLD if i == cursor else DIM if picked else TEXT
                rows.append((f"{mark} {text}", style))
            return rows

        yield from self.line("LEX", f"I have devised {len(plans)} plans. Naturally.",
                             "the planner estimates the cost of each way to run it and keeps the cheapest")
        for i in list(range(1, len(plans))) + [0]:
            self.overlay = board(i)
            p = plans[i]
            ratio = "" if p["chosen"] else f", {p['ratio']:.2f}× the cheapest"
            yield from self.line("LEX", f"Plan {chr(65 + i)}: cost {p['total_cost']:,.2f}{ratio}.", p["summary"])
        self.overlay = board(0, picked=True)
        yield from self.line("LEX", f"Plan A it is: {plan_name(plans[0])}. Flawless, obviously.",
                             "why: " + why_chosen(self.t), 20)
        self.overlay = None

    def tree_scene(self, kind):
        if self.detail == "summary" or (self.detail == "detailed" and kind != "btree"):
            return
        pages = tree_pages(self.t, kind, 80, 13)
        if kind == "btree":
            pages = [[[(text, HIT if on else TEXT) for text, on in parts] for parts in page]
                     for page in btree_pages(self.t, 80, 13)]
        if kind == "btree" and no_index_words(self.t):
            yield from self.line("LEX", "No index this time. We read the whole thing, like peasants.",
                                 no_index_words(self.t).split(": ", 1)[1])
        if not pages or not pages[0]:
            return
        nodes = len(tree_rows(self.t, kind))
        width = max(_width(line) for page in pages for line in page)
        for n, page in enumerate(pages, 1):
            where = f" · page {n}/{len(pages)}" if len(pages) > 1 else ""
            self.overlay = [(TREE_TITLES[kind].upper(), BABY), (f"{nodes} {'steps' if kind == 'btree' else 'nodes'}{where}", DIM),
                            ("", "")] + [(line if isinstance(line, list) else line.ljust(width), TEXT) for line in page]
            fun = ("Down the B-tree we go, root to leaf." if kind == "btree"
                   else f"Behold, my {kind} tree: {nodes} nodes.")
            yield from self.line("LEX", fun, TREE_WORDS[kind])
        self.overlay = None

    def wait_scene(self):
        """Another session at the same time: Peg has the bathroom key."""
        v = wait_view(self.t)
        if not v:
            return
        if not v["blocked"]:
            self.overlay = [(v["title"], HIT), ("", "")] + [(line, TEXT) for line in v["box"]]
            yield from self.line("PEG", "I was in there too, but you didn't need my key. Whatever.", v["words"])
            self.overlay = None
            return
        if v["kind"] == "deadlock":
            yield from self.gag("deadlock")
        yield from self.line("PEG", "OCCUPIED!" if v["kind"] != "deadlock" else
                             "I'm not moving until you move. And you're waiting for me.", v["words"])
        frames = 90
        for i in range(1, frames + 1):
            self.overlay = ([(v["title"], DIRTY), ("", "")] + [(line, TEXT) for line in v["box"]]
                            + [("", ""), (f"waiting {v['waited'] * i / frames:8.1f} ms", GOLD),
                               ("█" * (i // 3) + "·" * (30 - i // 3), GOLD)])
            yield self.draw()
        mine = (self.t["lock_wait"].get("deadlock") or {}).get("victim") == "this statement"
        self.overlay[0] = ("DEADLOCK BROKEN" if v["kind"] == "deadlock" else "THE BATHROOM IS FREE", HIT)
        yield from self.line("LORRAINE", ("Enough! Hank, you're grounded: your statement is cancelled." if mine else
                                          "Enough! Peg, out. Hank, go ahead.") if v["kind"] == "deadlock" else
                             f"Peg finally came out after {v['waited']:.1f} ms. Go, Hank.",
                             "the other session ended its transaction and its locks were released"
                             if v["kind"] != "deadlock" else
                             "PostgreSQL's deadlock detector checks after deadlock_timeout and cancels one of the two")
        self.overlay = None

    def execute(self):
        t = self.t
        for lock in t["locks"] if isinstance(t["locks"], list) else []:
            if lock["locktype"] != "relation":
                continue
            mode = lock["mode"].replace("Lock", "")
            first = not self.keys
            self.keys.append((lock["target"], mode))
            self.badges_earned += 1
            if first:
                yield from self.gag("lock")
            yield from self.line("LEX", f"I'll take the {mode} key for {lock['target']}.",
                                 f"lock manager: {lock['mode']}, {lock['why']}")

        groups = t["buffers"].get("relations", []) if isinstance(t["buffers"], dict) else []
        pages = [(g, p) for g in groups for p in g["pages"]]
        pages.sort(key=lambda gp: (gp[0]["system"], gp[0]["kind"] != "index"))
        told = set()
        for g, p in pages:
            slot = new_slot(g, p)
            who = f"{slot['rel']} block {p['block']}"
            index = len(self.slots)
            if index >= MAX_SLOTS:
                self.slots.append(slot)
                continue
            kind = "new" if p.get("new") else "read" if p["loaded"] else "hit"
            if kind not in told:
                told.add(kind)
                yield from self.gag(kind)
            if kind == "new":
                slot.update(state="new", flash=8)
                self.slots.append(slot)
                yield from self.line("BARKLEY", f"A brand new page, {who}. Fresh out of the box.",
                                     f"no room left, so a new page was added at the end of "
                                     f"{slot['file'] or 'its file'}: nothing to read from disk")
            elif kind == "read":
                yield from self.line("BARKLEY", f"{who}? It's in the basement. I have a PhD, Hank. Fine.",
                                     "buffer manager: a miss, the page is not in shared buffers yet")
                yield from self.fetch(index, True)
                slot.update(state="read", flash=8)
                self.slots.append(slot)
                yield from self.line("BARKLEY", f"{who} is in the fridge now.",
                                     f"read from {slot['file'] or 'the OS'} into a free slot of shared buffers")
            else:
                yield from self.fetch(index, False)
                slot["flash"] = 8
                self.slots.append(slot)
                yield from self.line("BARKLEY", f"{who} was already in the fridge.",
                                     f"buffer manager: a hit, no disk read; usage count "
                                     f"{p['usage_before']}→{p['usage_after']}")
            if p["modified"]:
                slot.update(state="dirty", flash=8)
                yield from self.line("HANK", f"I changed {who}! It's... a little dirty now. Heh.",
                                     "modified in memory only, its data file is written later. MVCC: other "
                                     "sessions don't see the change until it commits")
            elif p["dirtied"]:
                slot.update(state="soft", flash=8)
                yield from self.line("BARKLEY", f"{who} got a little smudge.",
                                     "dirtied without a WAL record of its own (e.g. hint bits)")
        if len(pages) > MAX_SLOTS:
            yield from self.line("BARKLEY", f"...and {len(pages) - MAX_SLOTS} more. My back.",
                                 more_pages(pages[MAX_SLOTS:]), 20)

        wal = t["wal"].get("records", []) if isinstance(t["wal"], dict) else []
        wal = [r for r in wal if r["resource_manager"] != "Transaction" and (
            r["owner"] == "statement" or r["blocks"])]
        fpi_told = False
        for rec in wal[:MAX_ANIMATED_WAL]:
            index = self._slot_of(rec)
            start = (self.slot_x(index), FRIDGE_TOP) if index is not None else (90, 6)
            if rec["fpi_bytes"] and not fpi_told:
                fpi_told = True
                yield from self.gag("fpi")
            yield from self.line("LORRAINE", f"Writing it in my diary first: {rec['record_type']}, {rec['bytes']} bytes.",
                                 f"write-ahead log: record {rec['resource_manager']}/{rec['record_type']}, in "
                                 "memory, not on disk yet" + (f"; {rec['fpi_bytes']} B of it is a full copy of "
                                                              "the page, the first change since the last "
                                                              "checkpoint" if rec["fpi_bytes"] else ""))
            yield from self.toss(*start, self.tape_x(), DIARY_Y, "✎", WAL, 10)
            self.tape.append({"text": f"{rec['record_type']} {rec['bytes']}B", "saved": False})
            self.wal_bytes += rec["bytes"]
        rest = wal[MAX_ANIMATED_WAL:]
        if rest:
            for rec in rest:
                self.tape.append({"text": f"{rec['record_type']} {rec['bytes']}B", "saved": False})
                self.wal_bytes += rec["bytes"]
            yield from self.line("LORRAINE", f"...and {len(rest)} more entries in the diary.",
                                 f"{sum(r['bytes'] for r in rest)} more WAL bytes", 20)

        for kind, title, words in book_events(t):
            yield from self.gag(kind)
            self.overlay = [(title, GOLD)]
            yield from self.line(BOOK_SPEAKER[kind], BOOK_FUN[kind], words)
        self.overlay = None
        view = layout_view(t) if self.detail == "full" else None
        if view:
            styles = {"header": DIM, "pointers": GOLD, "free": DIM, "tuples": HIT, "special": DIM, "words": TEXT}
            self.overlay = layout_overlay(*view, styles, 70, BABY)
            yield from self.line("LEX", f"Observe the inside of {view[0]}.",
                                 "a slotted page: line pointers grow from the top, tuples from the bottom, "
                                 "and the page is full when they meet")
            self.overlay = None

    def finish(self, end):
        t = self.t
        cmd = end["command"]
        yield from self.line("HANK", f"{cmd}! Heh heh heh.", f"the client sends {cmd}")
        yield from self.send(True, cmd, "", QUERY)
        wal = t["wal"].get("records", []) if isinstance(t["wal"], dict) else []
        for rec in wal:
            if rec["resource_manager"] == "Transaction" and rec["owner"] == "statement":
                yield from self.toss(90, 6, self.tape_x(), DIARY_Y, "✎", WAL, 10)
                self.tape.append({"text": f"{rec['record_type']} {rec['bytes']}B", "saved": False})
                self.wal_bytes += rec["bytes"]
        if cmd == "COMMIT" and self.tape:
            self.speaker = "LORRAINE"
            self.say("Locking the diary in the safe. Nobody leaves until it's in the safe.",
                     "transaction manager: COMMIT waits while the WAL is flushed to disk (fsync)")
            for i in range(max(30, self.read_time(0))):
                self.overlay = [(f"INTO THE SAFE{'.' * (i // 5 % 4):<3}", GOLD), ("", ""), ("(fsync)", DIM)]
                yield self.draw()
            self.overlay = None
            for rec in self.tape:
                rec["saved"] = True
            yield from self.line("LORRAINE", "It's in the safe. Now it really happened.",
                                 "the WAL is on disk, so the change survives a crash, and the transaction is "
                                 "marked committed in pg_xact: everyone sees it now. " + wal_files(t))
        elif cmd == "ROLLBACK":
            yield from self.line("LORRAINE", "We'll pretend that never happened.",
                                 "ROLLBACK marks the transaction aborted in pg_xact; its row versions stay, "
                                 "but nobody will ever see them")
        self.keys = []
        yield from self.line("NARRATOR", f"{cmd} confirmed after {end['round_trip_ms']:.3f} ms",
                             "transaction over: locks released, the keys go back on the hook")
        yield from self.send(False, cmd, f"{end['round_trip_ms']:.3f} ms", QUERY)

    def aftermath(self):
        a = self.t.get("aftermath")
        dirty = [(i, s) for i, s in enumerate(self.slots) if s["state"] in ("dirty", "soft")]
        if not a or not dirty:
            return
        for _, s in dirty:
            s["alarm"] = True
        yield from self.line("LORRAINE", f"{len(dirty)} dirty page(s) in the fridge. Again.",
                             "dirty pages: the change is in memory and in the WAL, not in the data files", 30)
        if "checkpoint_ms" in a:
            yield from self.gag("checkpoint")
            for i, s in dirty:
                sx = self.slot_x(i)
                yield from self.toss(sx, FRIDGE_TOP, sx, BASEMENT_Y + 1, "ᴥ", DISK, 6)
                self.basement_flash = 6
                s.update(state="clean", alarm=False, flash=6)
                yield from self.line("BARKLEY", f"{s['rel']} block {s['block']}, back to the basement.",
                                     f"CHECKPOINT writes it to {s.get('file') or 'its data file'}", 6)
            yield from self.line("LORRAINE", "Spotless.", f"CHECKPOINT done in {a['checkpoint_ms']:.1f} ms: "
                                                          "data files and WAL agree", 24)
        else:
            yield from self.line("LORRAINE", "Cleaning day is another day.",
                                 "the checkpointer writes them eventually (try --checkpoint)", 24)
