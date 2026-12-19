"""Reconcile only explicitly selected, already approved Instagram containers."""
import argparse
import fcntl
from pathlib import Path
import time

from .platforms import Instagram, RemoteError
from .store import Store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("containers", nargs="+")
    args = parser.parse_args()
    containers = list(dict.fromkeys(args.containers))
    if any(not (item.isascii() and item.isdecimal()) for item in containers):
        parser.error("Supply existing numeric Instagram container IDs.")
    # Fail before mutating queue state if this host cannot authenticate to Meta.
    try:
        identity, label = Instagram().account()
    except (ValueError, OSError) as error:
        parser.exit(1, f"Instagram connection check failed: {error}\n" if isinstance(error, RemoteError)
                    else "Instagram connection check failed. Login Keychain is unavailable.\n")
    store = Store(Path(__file__).resolve().parents[2])
    with (store.database.parent / "owner.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, "The dashboard currently owns the publisher queue. Use its Retry or reconcile controls.\n")
        with store.db() as db:
            for container in containers:
                row = db.execute("SELECT account_id,phase FROM jobs "
                                 "WHERE platform='instagram' AND resource=?", (container,)).fetchall()
                if (len(row) != 1 or row[0]["account_id"] != identity
                        or row[0]["phase"] not in {"processing", "upload_unconfirmed", "publishing",
                                                  "reconciling", "confirming", "published"}):
                    parser.exit(1, f"{container} is outside the eligible approved recovery scope.\n")
            for container in containers:
                db.execute("UPDATE jobs SET state='queued',tries=0,next_at=? "
                           "WHERE platform='instagram' AND resource=? "
                           "AND state IN ('queued','failed','needs_review','auth','running')",
                           (time.time(), container))
        print(f"Reconciling {len(containers)} approved containers on {label}.", flush=True)
        deadline = time.monotonic() + 330
        while True:
            for container in containers:
                store.tick(instagram_container=container)
            with store.db() as db:
                rows = [db.execute("SELECT state,error,remote_url FROM jobs "
                                   "WHERE platform='instagram' AND resource=?", (item,)).fetchone()
                        for item in containers]
            if all(row["state"] != "queued" for row in rows) or time.monotonic() >= deadline:
                break
            time.sleep(5)
        for container, row in zip(containers, rows):
            print(container, row["state"], row["remote_url"] or row["error"])
        return 0 if all(row["state"] == "published" and row["remote_url"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
