import duckdb
from .config import *


def connect():
    if not DB.exists():
        build()
    c = duckdb.connect(str(DB), read_only=True); c.execute("set timezone='UTC'"); return c


def build():
    c = duckdb.connect(str(DB)); c.execute("set timezone='UTC'")
    c.execute((ROOT / "sql" / "schema.sql").read_text().replace("{data}", str(DATA).replace("'", "''")))
    c.close()


def quality():
    c = connect(); out = {}
    for block in (ROOT / "sql" / "quality_checks.sql").read_text().split("-- name: ")[1:]:
        head, q = block.split("\n", 1)
        out[head.split()[0]] = len(c.execute(q).fetchall())
    c.close(); return out


if __name__ == "__main__":
    build(); print(quality())
    c = connect(); print(c.execute("select * from monthly order by month").df().round(2).to_string())
