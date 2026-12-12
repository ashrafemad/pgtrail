"""Layer 4b: the buffer manager's I/O, as PostgreSQL 18 counts it for one backend.

pg_stat_get_backend_io(pid) splits the backend's reads, writes, hits and
evictions by context: "normal" is shared_buffers as usual; "bulkread",
"bulkwrite" and "vacuum" are small ring buffers that big scans, bulk loads and
VACUUM reuse so that they do not push everyone else's pages out. A backend's
counters reach the shared statistics only when it flushes them, so the target
flushes right before and right after the statement.
"""
_COLUMNS = ("reads", "read_bytes", "writes", "write_bytes", "extends", "hits",
            "evictions", "reuses", "fsyncs")
_QUERY = f"""
    select object, context, {", ".join(f"coalesce(sum({c}), 0)::bigint" for c in _COLUMNS)}
    from pg_stat_get_backend_io(%s) group by object, context
"""


def available(obs):
    return bool(obs.execute("select to_regproc('pg_stat_get_backend_io')").fetchone()[0])


def flush(tgt):
    tgt.execute("select pg_stat_force_next_flush()")


def snapshot(obs, pid):
    return {(r[0], r[1]): dict(zip(_COLUMNS, r[2:])) for r in obs.execute(_QUERY, (pid,))}


def diff(before, after):
    """What changed, per (object, context), dropping all-zero rows."""
    out = []
    for (obj, ctx), now in sorted(after.items()):
        was = before.get((obj, ctx), {})
        delta = {c: now[c] - was.get(c, 0) for c in _COLUMNS}
        if any(delta.values()):
            out.append({"object": obj, "context": ctx, **delta})
    return out
