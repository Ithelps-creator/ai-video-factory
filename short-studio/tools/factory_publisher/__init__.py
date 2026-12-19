"""Loopback dashboard integration for the independent publisher."""
import fcntl
import re
import threading
import time

from .store import Store

ID = re.compile(r"[0-9a-f]{64}")


class Publisher:
    def __init__(self, root, factory_busy):
        self.store = Store(root)
        self.factory_busy = factory_busy
        self.thread = threading.Thread(target=self.loop, name="factory-publisher", daemon=True)
        self.thread.start()

    def loop(self):
        lock_path = self.store.database.parent / "owner.lock"
        with lock_path.open("a") as owner:
            while True:
                try:
                    fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    time.sleep(15)
            self.store.recover()
            next_analytics = next_health = 0
            while True:
                if not self.factory_busy():
                    try:
                        if time.time()-self.store.last_scan > 60:
                            self.store.discover()
                        if time.time() >= next_health:
                            next_health = time.time()+21600
                            self.store.instagram_health()
                        if not self.store.tick() and time.time() >= next_analytics:
                            next_analytics = time.time()+1800
                            self.store.collect_one_due_snapshot()
                    except Exception as error:
                        self.store.scan_message = f"Publisher paused one cycle ({type(error).__name__})."
                        self.store.last_scan = time.time()
                time.sleep(4)

    def get(self, handler, path):
        if path == "/api/publisher":
            return handler.json(self.store.catalog())
        match = re.fullmatch(r"/publisher-media/(" + ID.pattern + ")", path)
        if match:
            return handler.send_file(self.store.preview(match[1]))
        handler.send_error(404)

    def post(self, action, body):
        if not isinstance(body, dict):
            raise ValueError("Expected a publishing request")
        if action == "schedule":
            self.store.schedule_policy(body["enabled"])
        elif action == "approve":
            return {"queued": self.store.approve(body["ids"], body["platforms"],
                        confirmations=body["confirmations"], scheduled_for=body.get("due"))}
        elif action == "metadata":
            self.store.edit(body["id"], body["metadata"])
        elif action == "reconcile":
            self.store.retry(body["id"], body["platform"])
        elif action == "withdraw":
            self.store.cancel(body["id"], body["platform"])
        elif action == "health":
            return self.store.instagram_health()
        elif action == "analytics":
            self.store.analytics(body["id"], body["platform"])
        else:
            raise ValueError("Unknown publishing action")
        return {"ok": True}
