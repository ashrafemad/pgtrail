"""pgtrail lab: break PostgreSQL on purpose, watch what goes wrong, fix it.

Each lab works only in its own scratch schema, pgtrail_lab, which it creates
and drops again; it never touches your tables. A lab is a list of steps: some
change something (load rows, forget an open transaction, VACUUM), some measure
(sizes, dead rows, what VACUUM could remove), and the key ones trace a query
with run_trace, so the before and after are real measured traces.
"""
import psycopg

from .render import estimate, plan_nodes
from .tracer import TraceError, run_trace

SCHEMA = "pgtrail_lab"
MARK = "pgtrail lab scratch space, safe to drop"


class LabError(Exception):
    pass


# ---- measuring ----------------------------------------------------------

def trace_facts(trace):
    """The numbers a lab compares, from one trace."""
    plan = (trace.get("plan") or {}).get("Plan") or {}
    nodes = plan_nodes(trace)
    scans = [n for n in nodes if n.get("Relation Name")]
    worst = max((n for n in nodes if estimate(n)), key=lambda n: estimate(n)[2], default=None)
    est, got, off = estimate(worst) if worst else (None, None, None)
    if worst and worst.get("Actual Loops", 1) > 1:     # parallel workers: rows are per worker
        est, got = est * worst["Actual Loops"], got * worst["Actual Loops"]
    execute = next((s["elapsed_ms"] for s in trace.get("stages", []) if s["stage"] == "execute"), None)
    return {
        "plan": " + ".join(dict.fromkeys(f"{n['Node Type']} on {n['Relation Name']}" for n in scans))
                or plan.get("Node Type", "?"),
        "estimated_rows": est,
        "actual_rows": got,
        "off_by": round(off, 1) if off else None,
        "pages_hit": plan.get("Shared Hit Blocks", 0),
        "pages_read": plan.get("Shared Read Blocks", 0),
        "pages": plan.get("Shared Hit Blocks", 0) + plan.get("Shared Read Blocks", 0),
        "execute_ms": execute,
        "round_trip_ms": trace["protocol"]["round_trip_ms"],
        "result": trace["result"]["status"],
    }


def table_facts(conn, table):
    """Size, live and dead rows, free space, and what the planner believes."""
    pages, live, dead, free, believed_rows, believed_pages = conn.execute(
        f"""select pg_relation_size(%(t)s::regclass) / current_setting('block_size')::int,
                   s.tuple_count, s.dead_tuple_count, s.free_space,
                   c.reltuples::bigint, c.relpages
            from {SCHEMA}.pgstattuple(%(t)s::regclass) s, pg_class c
            where c.oid = %(t)s::regclass""", {"t": table}).fetchone()
    return {"pages": pages, "live_rows": live, "dead_rows": dead, "free_bytes": free,
            "stats_rows": max(believed_rows, 0), "stats_pages": believed_pages}


class Lab:
    name = title = ""
    query = ""
    tables = ()

    def __init__(self, dsn):
        self.dsn = dsn
        self.conn = None
        self.steps = []

    # ---- the frame of every lab ----------------------------------------
    def run(self, keep=False):
        self.conn = psycopg.connect(self.dsn, autocommit=True, application_name="pgtrail-lab")
        try:
            self._make_schema()
            self.experiment()
            return {
                "lab": self.name, "title": self.title, "story": self.story,
                "server_version": self.conn.execute("show server_version").fetchone()[0].split()[0],
                "schema": SCHEMA, "query": self.query, "steps": self.steps,
                "table": self.table(), "lesson": self.lesson, "kept": keep,
            }
        finally:
            if not keep:
                self.conn.execute(f"drop schema if exists {SCHEMA} cascade")
            self.conn.close()

    def _make_schema(self):
        if not self.conn.execute("select rolsuper from pg_roles where rolname = current_user").fetchone()[0]:
            raise LabError("Connect as a superuser: the lab traces queries the same way pgtrail does.")
        row = self.conn.execute(
            "select obj_description(oid, 'pg_namespace') from pg_namespace where nspname = %s",
            (SCHEMA,)).fetchone()
        if row and row[0] != MARK:
            raise LabError(f"A schema named {SCHEMA} exists and pgtrail did not make it; not touching it.")
        self.conn.execute(f"drop schema if exists {SCHEMA} cascade")
        self.conn.execute(f"create schema {SCHEMA}")
        self.conn.execute(f"comment on schema {SCHEMA} is '{MARK}'")
        self.conn.execute(f"create extension if not exists pgstattuple schema {SCHEMA}")

    def sql(self, *statements):
        for s in statements:
            self.conn.execute(s)
        return list(statements)

    def step(self, role, title, words, sql=(), trace=False, measure=None, fun="", commit=False):
        """One step of the experiment. role: setup, baseline, break, fix or proof. A traced
        query is rolled back unless commit."""
        step = {"role": role, "title": title, "words": words, "fun": fun, "sql": list(sql),
                "facts": None, "trace": None, "measure": measure}
        if trace:
            try:
                t = run_trace(self.dsn, self.query, commit=commit, show_trees=False)
            except TraceError as e:
                raise LabError(str(e))
            step["trace"], step["facts"] = t, trace_facts(t)
        self.steps.append(step)
        return step

    def label(self, step):
        return f"{self.steps.index(step) + 1} {step['role']}"

    def facts(self, table):
        return table_facts(self.conn, f"{SCHEMA}.{table}")


# ---- the labs -------------------------------------------------------------

class StaleStats(Lab):
    name, title = "stale-stats", "Stale statistics"
    summary = "a bulk load without ANALYZE"
    story = ("The planner never looks at your table while it plans: it reads the statistics that "
             "ANALYZE saved. Load a lot of new rows, skip ANALYZE, and it plans for a table that no "
             "longer exists.")
    query = f"select count(*), sum(payload) from {SCHEMA}.events where kind = 7"
    lesson = ("The plan is only as good as the statistics. Autovacuum runs ANALYZE after about 10% of a "
              "table changes, but a bulk load is over long before it gets there, and here it was off. "
              "After a big load, run ANALYZE yourself, and when a plan looks strange, compare the "
              "planner's guess with the actual rows: a guess that is 10× off is the first suspect.")

    def experiment(self):
        sql = self.sql(
            f"create table {SCHEMA}.events (id serial primary key, kind int not null, payload int) "
            "with (autovacuum_enabled = off)",
            f"insert into {SCHEMA}.events (kind, payload) "
            "select g % 100 + 1, g from generate_series(1, 100000) g",
            f"create index on {SCHEMA}.events (kind)",
            f"vacuum analyze {SCHEMA}.events")
        self.step("setup", "A table of 100,000 events, 100 kinds of 1,000 each",
                  "autovacuum is off for it, so nothing refreshes its statistics behind our back",
                  sql, fun="Right. A nice, boring table. 100 kinds, 1,000 rows each. Statistics fresh.")
        self.step("baseline", "Count the events of kind 7",
                  "fresh statistics: the planner expects about 1,000 rows and reads them through the index",
                  trace=True, measure=self.facts("events"),
                  fun="Baseline. The planner guesses, then we count what really came back.")
        sql = self.sql(
            f"insert into {SCHEMA}.events (kind, payload) select 7, g from generate_series(1, 300000) g",
            f"select count(*) from {SCHEMA}.events")
        self.step("break", "Load 300,000 more events, all of kind 7, and skip ANALYZE",
                  "kind 7 is now three quarters of the table, but the statistics still say 1% (the count(*) "
                  "only sets hint bits, so the timings compare fairly)",
                  sql, measure=self.facts("events"),
                  fun="Ooh, a bulk load button! 300,000 rows of kind 7. Who needs ANALYZE anyway?")
        self.step("break", "The same query, on the stale statistics",
                  "the planner still believes kind 7 is rare, and picks the plan for a few rows",
                  trace=True, fun="Same query. Same plan as before. For a very different table.")
        sql = self.sql(f"analyze {SCHEMA}.events")
        self.step("fix", "ANALYZE", "a fresh sample of the table: kind 7 is now the most common value",
                  sql, measure=self.facts("events"),
                  fun="ANALYZE. It reads a sample and writes down what the table looks like now.")
        self.step("fix", "The same query, on fresh statistics",
                  "now the planner knows most rows match, and reads the whole table instead",
                  trace=True, fun="Same query, honest statistics, different plan.")

    def table(self):
        cols = ["step", "guessed", "got", "off", "plan", "pages", "execute"]
        rows = []
        for s in self.steps:
            f = s["facts"]
            if f:
                rows.append([self.label(s), _n(f["estimated_rows"]), _n(f["actual_rows"]),
                             f"{f['off_by']:.0f}×" if f["off_by"] else "", f["plan"].replace(" on ", " · "), _n(f["pages"]),
                             _ms(f["execute_ms"])])
        return {"columns": cols, "rows": rows}


class Bloat(Lab):
    name, title = "bloat", "Bloat"
    summary = "updates with nobody vacuuming"
    story = ("An UPDATE never changes a row in place: it writes a new version and leaves the old one "
             "behind, dead, until VACUUM clears it. Update a table a few times with nobody vacuuming, "
             "and every query reads through the graveyard.")
    query = f"select sum(v) from {SCHEMA}.items"
    lesson = ("Dead row versions take space until VACUUM marks it free, and a scan reads every page, "
              "dead or alive. VACUUM makes the space reusable but does not shrink the file; VACUUM FULL "
              "rewrites the table to its real size, under a lock that blocks everyone while it runs. "
              "Keep autovacuum on and keep up with it, and bloat never needs VACUUM FULL.")

    def experiment(self):
        sql = self.sql(
            f"create table {SCHEMA}.items (id int primary key, v int, pad text) "
            "with (autovacuum_enabled = off)",
            f"insert into {SCHEMA}.items select g, g % 100, repeat('x', 60) from generate_series(1, 20000) g",
            f"vacuum analyze {SCHEMA}.items")
        self.step("setup", "A table of 20,000 rows", "autovacuum is off for it: nobody cleans up but us",
                  sql, fun="20,000 rows, packed tight. Look at it. Beautiful.")
        self.step("baseline", "Sum a column: a scan of the whole table",
                  "a fresh table: every page is full of live rows", trace=True, measure=self.facts("items"),
                  fun="Baseline. A full scan reads every page. Remember the page count.")
        sql = self.sql(*[f"update {SCHEMA}.items set v = v + 1"] * 4)
        m = self.facts("items")
        self.step("break", "Update every row, four times",
                  f"80,000 new row versions were written; the table grew from 247 to {m['pages']:,} pages. "
                  f"Only {m['dead_rows']:,} dead versions are left because each update pruned what it "
                  "could on the pages it visited, but pruning cannot give the space back to the file",
                  sql, measure=m, fun="Ooh, an UPDATE button! Click. Click. Click. Click!")
        self.step("break", "The same scan, through the dead rows",
                  "still 20,000 live rows, but the scan has to read every page, dead versions and all",
                  trace=True, fun="Same 20,000 rows. Five times the pages. Every one of them read.")
        sql = self.sql(f"vacuum {SCHEMA}.items")
        self.step("fix", "VACUUM", "the dead versions are removed and their space marked free, inside the pages",
                  sql, measure=self.facts("items"),
                  fun="VACUUM. Dead rows out, free space in. Now look at the file size.")
        self.step("fix", "The same scan after VACUUM",
                  "the file did not shrink: the free space is inside the pages, and a scan still reads them all",
                  trace=True, fun="Clean... but just as big. VACUUM doesn't give space back to the disk.")
        sql = self.sql(f"update {SCHEMA}.items set v = v + 1")
        self.step("proof", "Update every row once more",
                  "the new versions land in the space VACUUM freed, so the table does not grow",
                  sql, measure=self.facts("items"),
                  fun="Another update. And the table... stays the same size. That's VACUUM paying off.")
        sql = self.sql(f"vacuum full {SCHEMA}.items")
        self.step("fix", "VACUUM FULL",
                  "rewrites the table into a new file, only the live rows, under an ACCESS EXCLUSIVE lock "
                  "that blocks every reader and writer until it is done",
                  sql, measure=self.facts("items"),
                  fun="VACUUM FULL. The big hammer: a brand new file, and nobody touches the table meanwhile.")
        self.step("fix", "The same scan after VACUUM FULL", "back to the size of the live data",
                  trace=True, fun="Back to fighting weight.")

    def table(self):
        cols = ["step", "pages", "live", "dead", "free", "scan read", "execute"]
        rows, last = [], None
        for s in self.steps:
            m = s["measure"] or last
            if s["measure"]:
                last = s["measure"]
            if not m or s["role"] == "setup":
                continue
            f = s["facts"] or {}
            rows.append([self.label(s), _n(m["pages"]), _n(m["live_rows"]), _n(m["dead_rows"]),
                         f"{m['free_bytes'] // 1024:,} kB", _n(f.get("pages")) if f else "",
                         _ms(f.get("execute_ms")) if f else ""])
        return {"columns": cols, "rows": rows}


class IdleInTransaction(Lab):
    name, title = "idle-in-transaction", "The forgotten transaction"
    summary = "an open transaction that holds VACUUM back"
    story = ("VACUUM may only remove a dead row version once no transaction could still need it. "
             "One session that opened a transaction and wandered off holds that line for the whole "
             "database: dead rows pile up and VACUUM can only watch.")
    query = f"update {SCHEMA}.accounts set balance = balance + 1 where id <= 1000"
    lesson = ("An idle transaction is not harmless: its snapshot sets how far VACUUM may clean, in every "
              "table of the database. Look for 'idle in transaction' in pg_stat_activity, with an old "
              "xact_start and a backend_xmin, and set idle_in_transaction_session_timeout so a forgotten "
              "session ends itself.")

    def vacuum(self):
        notes = []

        def note(d):
            notes.append(d.message_primary or "")
        self.conn.add_notice_handler(note)
        self.conn.execute("set client_min_messages = info")
        self.conn.execute(f"vacuum (verbose) {SCHEMA}.accounts")
        self.conn.execute("reset client_min_messages")
        self.conn.remove_notice_handler(note)
        lines = [line.strip() for n in notes for line in n.splitlines()]
        out = {"lines": [line for line in lines if line.startswith(("tuples:", "removable cutoff:"))]}
        for line in lines:
            if line.startswith("removable cutoff:"):
                out["cutoff"] = line.split()[2].rstrip(",")
            if line.startswith("tuples:"):
                parts = line.removeprefix("tuples:").split(",")
                nums = [int(p.split()[0]) for p in parts]
                out.update(removed=nums[0], remain=nums[1], not_removable=nums[2] if len(nums) > 2 else 0)
        return out

    def experiment(self):
        sql = self.sql(
            f"create table {SCHEMA}.accounts (id int primary key, balance int) with (autovacuum_enabled = off)",
            f"insert into {SCHEMA}.accounts select g, 100 from generate_series(1, 10000) g",
            f"vacuum analyze {SCHEMA}.accounts")
        self.step("setup", "A table of 10,000 accounts", "autovacuum is off for it: we vacuum by hand",
                  sql, fun="10,000 accounts. Clean as a whistle.")
        other = psycopg.connect(self.dsn, autocommit=True, application_name="pgtrail-lab-forgotten")
        try:
            other.execute("begin isolation level repeatable read")
            other.execute(f"select count(*) from {SCHEMA}.accounts")
            pid, state, xmin = self.conn.execute(
                "select pid, state, backend_xmin::text from pg_stat_activity where pid = %s",
                (other.info.backend_pid,)).fetchone()
            self.step("break", "Another session opens a transaction, reads, and walks away",
                      f"session {pid} is now '{state}', holding a snapshot (backend_xmin {xmin}): row "
                      "versions it might still see must be kept",
                      ["BEGIN ISOLATION LEVEL REPEATABLE READ;", f"SELECT count(*) FROM {SCHEMA}.accounts;",
                       "-- and nothing else, for as long as you like"],
                      measure={"pid": pid, "state": state, "backend_xmin": xmin},
                      fun="Ooh, a BEGIN button! I'll just... read something... and go get a snack.")
            self.step("break", "Meanwhile: update 1,000 accounts and commit",
                      "1,000 new versions; the old ones are dead to everyone, except maybe the forgotten "
                      "session", trace=True, commit=True,
                      fun="Meanwhile, normal life: 1,000 accounts updated and committed.")
            v = self.vacuum()
            self.step("break", "VACUUM, while the forgotten session is still open",
                      f"{v.get('removed', 0):,} removed, {v.get('not_removable', 0):,} dead but not yet "
                      "removable: the old snapshot might still need them", [f"VACUUM (VERBOSE) {SCHEMA}.accounts"],
                      measure=v, fun="VACUUM! ...and it removes nothing. It's not allowed to.")
        finally:
            other.close()
        self.step("fix", "End the forgotten session", "its snapshot is gone, and with it the line VACUUM had to stop at",
                  ["ROLLBACK;  -- or: SELECT pg_terminate_backend(pid)"],
                  fun="Pip. Your session. Close it. Thank you.")
        v = self.vacuum()
        self.step("fix", "VACUUM again", f"{v.get('removed', 0):,} removed, {v.get('not_removable', 0):,} left",
                  [f"VACUUM (VERBOSE) {SCHEMA}.accounts"], measure=v,
                  fun="VACUUM again. Now it can do its job.")

    def table(self):
        cols = ["step", "removed", "dead but stuck", "VACUUM's cutoff xid"]
        rows = [[self.label(s), _n(s["measure"].get("removed")), _n(s["measure"].get("not_removable")),
                 s["measure"].get("cutoff", "")]
                for s in self.steps if s["measure"] and "removed" in s["measure"]]
        return {"columns": cols, "rows": rows}


LABS = {lab.name: lab for lab in (StaleStats, Bloat, IdleInTransaction)}


def run_lab(name, dsn, keep=False):
    return LABS[name](dsn).run(keep)


def _n(v):
    return "" if v is None else f"{v:,.0f}"


def _ms(v):
    return "" if v is None else f"{v:,.3f} ms"


# ---- the text report -----------------------------------------------------

ROLE_WORDS = {"setup": "SETUP", "baseline": "BASELINE", "break": "BREAK IT", "fix": "FIX IT", "proof": "PROOF"}


def render_lab(result, color=None):
    import sys
    import textwrap
    from .render import Style
    st = Style(sys.stdout.isatty() if color is None else color)
    role_style = {"setup": st.dim, "baseline": st.good, "break": st.bad, "fix": st.good, "proof": st.warn}
    out = [st.bold(f"pgtrail lab · {result['lab']}") + "  " + st.head(result["title"].upper()),
           st.dim(f"PostgreSQL {result['server_version']} · everything happens in the scratch schema "
                  f"{result['schema']}, " + ("kept (--keep)" if result["kept"] else "dropped afterwards")), ""]
    out += ["   " + line for line in textwrap.wrap(result["story"], 94)]
    for i, s in enumerate(result["steps"], 1):
        out.append("")
        out.append(st.head(f"{i:>2}  ") + role_style[s["role"]](ROLE_WORDS[s["role"]]) + "  " + st.bold(s["title"]))
        for line in textwrap.wrap(s["words"], 92):
            out.append("      " + st.dim(line))
        for q in s["sql"]:
            for j, line in enumerate(textwrap.wrap(q, 88)):
                out.append("      " + st.warn(("SQL> " if j == 0 else "     ") + line))
        f = s["facts"]
        if f:
            out.append("      " + st.warn("SQL> " + result["query"]) + st.dim("   traced with pgtrail"))
            guess = (f"planner guessed {f['estimated_rows']:,.0f} rows, got {f['actual_rows']:,.0f}"
                     + (f" ({f['off_by']:.0f}× off)" if f["off_by"] and f["off_by"] >= 2 else "")
                     if f["estimated_rows"] is not None else "")
            parts = [f"plan: {f['plan']}", guess, f"{f['pages']:,} pages read ({f['pages_read']:,} from the OS)",
                     f"execute {f['execute_ms']:.3f} ms" if f["execute_ms"] is not None else ""]
            for line in textwrap.wrap(" · ".join(p for p in parts if p), 92):
                out.append("      " + line)
    table = result["table"]
    if table["rows"]:
        out += ["", st.head(" RESULTS")]
        widths = [max(len(str(r[c])) for r in table["rows"] + [table["columns"]]) for c in range(len(table["columns"]))]
        room = 96 - sum(widths[:-1]) - 2 * (len(widths) - 1)
        widths[-1] = max(20, min(widths[-1], room))
        out.append("   " + st.bold("  ".join(c.ljust(w) for c, w in zip(table["columns"], widths))))
        for r in table["rows"]:
            last = textwrap.wrap(str(r[-1]), widths[-1]) or [""]
            head = "  ".join(str(v).ljust(w) for v, w in zip(r[:-1], widths))
            out.append("   " + head + "  " + last[0])
            for more in last[1:]:
                out.append("   " + " " * (len(head) + 2) + more)
    out += ["", st.head(" LESSON")] + ["   " + line for line in textwrap.wrap(result["lesson"], 94)]
    out += ["", "   " + st.dim("every traced step in full: the same command with --json")]
    return "\n".join(out)
