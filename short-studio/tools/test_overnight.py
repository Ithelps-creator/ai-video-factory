"""Scheduler tests using a simulated clock and child operations, never Codex."""
from datetime import datetime, timedelta
import fcntl
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import overnight as app


class SimClock:
    def __init__(self, now):
        self.now=now

    def __call__(self):
        return self.now

    def is_set(self):
        return False

    def wait(self, seconds):
        self.now+=timedelta(seconds=seconds)

    def set(self):
        pass


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        base=Path(root.name)
        self.base=base
        (base/"auth.json").touch()
        env=patch.multiple(app, ROOT=base, BASE=base, STATE=base/"state.json", PAUSE=base/"paused", CLI_HOME=base)
        env.start()
        self.addCleanup(env.stop)
        self.start=datetime(2026,12,5,tzinfo=app.IST)

    def test_window_edges(self):
        for delta, expected in [(-1,False),(0,True),(25199,True),(25200,False)]:
            self.assertEqual(app.in_window(self.start+timedelta(seconds=delta)),expected)
        self.assertEqual(app.cutoff(self.start),self.start+timedelta(hours=7))

    def test_december_four_extension(self):
        start=datetime(2026,12,4,tzinfo=app.IST)
        end=start+timedelta(hours=17)
        self.assertFalse(app.in_window(start-timedelta(seconds=1)))
        self.assertTrue(app.in_window(start))
        self.assertTrue(app.in_window(start+timedelta(hours=7)))
        self.assertTrue(app.in_window(end-timedelta(seconds=1)))
        self.assertFalse(app.in_window(end))
        self.assertEqual(app.cutoff(start),end)

    def test_outside_window_never_launches(self):
        with patch.object(app,"clock",return_value=self.start-timedelta(seconds=1)), patch.object(app.subprocess,"Popen") as spawn:
            app.serve()
        spawn.assert_not_called()
        self.assertFalse(app.STATE.exists())

    def test_lock_prevents_overlap(self):
        with (self.base/"lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with patch.object(app,"clock",return_value=self.start), patch.object(app.subprocess,"Popen") as spawn:
                app.serve()
            spawn.assert_not_called()

    def test_quota_retry_and_report(self):
        clock=SimClock(self.start)
        calls=[]
        def fake_attempt(state, deadline):
            calls.append(clock())
            result="quota" if len(calls)==1 else "complete"
            return dict(started=clock().isoformat(),ended=clock().isoformat(),result=result,
                        log="fake.log",retry_at=(clock()+timedelta(minutes=15)).isoformat(),summary={})
        with patch.multiple(app,clock=clock,STOP=clock,attempt=fake_attempt), patch.object(app.signal,"signal"), patch.object(app.subprocess,"Popen"), patch.object(app,"quota_reports"):
            app.serve()
        self.assertEqual(calls,[self.start,self.start+timedelta(minutes=15)])
        self.assertEqual(app.load()["status"],"complete")
        self.assertIn("paused until", (self.base/"OVERNIGHT_REPORT.md").read_text())

    def test_quota_pdfs_deduplicate_until_resumption(self):
        start=datetime.fromisoformat(app.QUOTA_PDF_NIGHT).replace(tzinfo=app.IST)
        rows=[]
        for minutes,result in ((0,"progress"),(5,"quota"),(20,"quota"),(35,"progress"),(40,"quota")):
            now=start+timedelta(minutes=minutes)
            rows.append(dict(started=now.isoformat(),ended=now.isoformat(),result=result,
                             log="fixture.log",retry_at=(now+timedelta(minutes=15)).isoformat(),
                             summary={"tests":[f"Title-only animation check {minutes}"]}))
        state={"night":app.QUOTA_PDF_NIGHT,"runs":rows[:3]}
        app.save(state)
        app.report(app.load())
        folder=self.base/"reports/overnight"
        first=list(folder.glob("*.pdf"))
        self.assertEqual(len(first),1)
        self.assertTrue(first[0].read_bytes().startswith(b"%PDF-"))
        baseline=first[0].stat().st_mtime_ns
        app.report({**state,"runs":rows})
        self.assertEqual(len(list(folder.glob("*.pdf"))),2)
        self.assertEqual(first[0].stat().st_mtime_ns,baseline)

    def test_permanent_error_does_not_spin(self):
        def fake_error(state,deadline):
            return dict(started=self.start.isoformat(),ended=self.start.isoformat(),result="permanent",
                        failure="invalid authentication",log="fake.log")
        with patch.object(app,"clock",return_value=self.start), patch.object(app,"attempt",side_effect=fake_error) as run, patch.object(app.signal,"signal"), patch.object(app.subprocess,"Popen"):
            app.serve()
        run.assert_called_once()
        self.assertEqual(app.load()["status"],"permanent")

    def test_cutoff_terminates_child_and_checkpoints(self):
        (self.base/"tools").mkdir()
        (self.base/"tools/overnight_prompt.md").write_text("Isolated test")
        deadline=self.start+timedelta(hours=7)
        start=deadline-timedelta(minutes=3)
        times=iter([start,deadline-timedelta(seconds=35)])
        def clock():
            return next(times,deadline)
        import sys
        command=[sys.executable,"-c","import time; time.sleep(90)"]
        with patch.object(app,"clock",side_effect=clock), patch.object(app,"cli_args",return_value=command), patch.object(app,"checkpoint",return_value="same") as snap:
            result=app.attempt({},deadline)
        self.assertEqual(result["result"],"slice-ended")
        self.assertEqual(snap.call_count,2)
        self.assertTrue((self.base/result["log"]).is_file())

    def test_usage_mentions_are_not_failures(self):
        file=self.base/"events.jsonl"
        file.write_text('{"type":"item.completed","item":{"text":"usage limit"}}\n')
        self.assertEqual(app.facts(file)[0],"error")
        file.write_text('{"type":"turn.failed","error":{"message":"usage_limit_reached"}}\n')
        self.assertEqual(app.facts(file)[0],"quota")


if __name__=="__main__":
    unittest.main()
