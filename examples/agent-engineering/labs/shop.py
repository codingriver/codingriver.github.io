"""14–17. One player and one item. Each connection owns a fresh database."""
from contextlib import closing
from graphlib import TopologicalSorter
import sqlite3


def connect():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE wallet(stock INTEGER NOT NULL CHECK(stock>=0), coins INTEGER NOT NULL);
        INSERT INTO wallet VALUES(10, 100);
        CREATE TABLE sales(id TEXT PRIMARY KEY, qty INTEGER, price INTEGER, amount INTEGER);
    """)
    return db


def receipt(db, key):
    return db.execute("SELECT qty, price, amount FROM sales WHERE id=?", (key,)).fetchone()


def snapshot(db):
    return (*db.execute("SELECT stock, coins FROM wallet").fetchone(),
            db.execute("SELECT count(*) FROM sales").fetchone()[0])


def sell(db, key, qty=3, price=4, fault=None):
    if not key or type(qty) is not int or type(price) is not int or min(qty, price) <= 0:
        raise ValueError("invalid order")
    if fault == "before":
        raise TimeoutError("request dropped")
    with db:
        db.execute("BEGIN IMMEDIATE")
        previous = receipt(db, key)
        if previous:
            if previous[:2] != (qty, price):
                raise ValueError("same id, different order")
            return previous
        amount = qty * price
        changed = db.execute("UPDATE wallet SET stock=stock-? WHERE stock>=?", (qty, qty))
        if not changed.rowcount:
            raise ValueError("out of stock")
        if fault == "abort":
            raise RuntimeError("cancelled during sale")
        if fault != "skip-credit":
            db.execute("UPDATE wallet SET coins=coins+?", (amount,))
        db.execute("INSERT INTO sales VALUES(?,?,?,?)", (key, qty, price, amount))
    if fault == "lost":
        raise TimeoutError("response dropped")
    return receipt(db, key)


def plan():
    graph = {"stock": (), "quote": (), "commit": ("stock", "quote"),
             "toast": ("commit",), "audit": ("commit",)}
    sorter = TopologicalSorter(graph)
    sorter.prepare()
    while sorter.is_active():
        ready = sorter.get_ready()
        print("ready", *sorted(ready))
        sorter.done(*ready)
    with closing(connect()) as db:
        print("T7", sell(db, "T7"), "state", snapshot(db))


def verify():
    for mode in ("skip-credit", "abort", None):
        with closing(connect()) as db:
            try:
                sell(db, "T7", fault=mode)
            except RuntimeError:
                pass
            expected = (10, 100, 0) if mode == "abort" else (7, 112, 1)
            record = None if mode == "abort" else (3, 4, 12)
            ok = snapshot(db) == expected and receipt(db, "T7") == record
            print(mode or "normal", snapshot(db), "receipt", bool(receipt(db, "T7")), "ok", ok)


def conflicts(writes):
    return {field: sorted(roles) for field, roles in writes.items() if len(roles) > 1}


def owners():
    writes = {"stock": {"bag"}, "coins": {"payment", "view"}, "toast": {"view"}}
    print("before", conflicts(writes))
    writes["coins"].remove("view")
    print("after", conflicts(writes))
    with closing(connect()) as db:
        qty, price, amount = sell(db, "T7")
        print(f"view: sold {qty} at {price}, +{amount}; coins={snapshot(db)[1]}")


def recover():
    for mode in ("before", "lost", "repeat"):
        with closing(connect()) as db:
            try:
                sell(db, "T7", fault=mode)
            except TimeoutError:
                print(mode, "confirmed" if receipt(db, "T7") else "absent", snapshot(db))
            if not receipt(db, "T7") or mode == "repeat":
                sell(db, "T7")
            print(mode, "final", snapshot(db))
