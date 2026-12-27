"""Local shop worker. Line-delimited JSON over private pipes."""
import json
import sqlite3
import sys
import time

db = sqlite3.connect(sys.argv[1])
version = sys.argv[2]
with db:
    db.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY)")
for line in sys.stdin:
    request = json.loads(line)
    if request == "hang":
        time.sleep(60)
    elif request == "quote":
        # Release 2 has a deliberate cents-to-dollars regression.
        result = 1299 if version == "1" else 13
    elif request == "count":
        result = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    else:
        with db:
            db.execute("INSERT OR IGNORE INTO orders VALUES (?)", (request["order"],))
        result = "accepted"
    print(json.dumps(result), flush=True)
