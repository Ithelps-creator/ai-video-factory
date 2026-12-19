"""Offline publishing contracts. No test carries credentials or can publish."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
import json
import time

from tools.factory_publisher import library
from tools.factory_publisher.platforms import Instagram, RemoteError, Pending, YouTube, transport
from tools.factory_publisher.store import Store, INDIA, when

MEDIA = {"duration": 30, "width": 1080, "height": 1920, "eligible": ["youtube", "instagram"], "error": ""}


class PublisherTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fake_y = Mock()
        self.fake_y.account.return_value = ("channel", "Test Channel")
        self.fake_i = Mock()
        self.fake_i.account.return_value = ("123", "@fixture")
        self.adapters = {"youtube": lambda: self.fake_y, "instagram": lambda: self.fake_i}
        self.store = Store(self.root, adapters=self.adapters)
        source = self.root / "factory/jobs/job-000000000000"
        source.mkdir(parents=True)
        self.media = source/"example-motion.mp4"
        self.media.write_bytes(b"completed-video-fixture")
        (source/"state.json").write_text(json.dumps({"status": "complete", "output": self.media.name}))
        (source/"request.json").write_text(json.dumps({"topic": "How sediment moves through rivers"}))
        (source/"plan.json").write_text(json.dumps({"scenes": [{"narration": "Watch the grains move in the current."}]}))
        self.video_id = library.fingerprint(self.media)
        self.confirm = {"approved": True, "youtube": "channel", "instagram": "123", "visible": True}
        guard = patch("tools.factory_publisher.platforms.build_opener", side_effect=AssertionError("Unexpected live network"))
        guard.start()
        self.addCleanup(guard.stop)
        guard = patch("tools.factory_publisher.store.library.reel_delivery", side_effect=lambda path, *a: path)
        guard.start()
        self.addCleanup(guard.stop)

    def ingest(self):
        with patch.object(library, "inspect", return_value=MEDIA):
            self.store.discover()
        video = self.store.video(self.video_id)
        self.store.edit(self.video_id, {**video["meta"], "kids": False, "synthetic": True})
        self.store.record_account("youtube", "channel", "Test Channel")
        self.store.record_account("instagram", "123", "@fixture")

    def test_discovery_deduplicates_and_ignores_failed_and_preview_files(self):
        same = self.root/".scratch/archive"
        same.mkdir(parents=True)
        (same/"copy-motion.mp4").write_bytes(self.media.read_bytes())
        (same/"copy-motion.timeline.json").write_text("{}")
        (same/"qa.json").write_text("{}")
        for name in ("copy-motion-preview", "unfinished-motion"):
            (same/(name+".mp4")).write_bytes(b"excluded")
        (same/"copy-motion-preview.timeline.json").write_text("{}")
        with patch.object(library, "inspect", return_value=MEDIA) as inspect:
            self.store.discover()
            self.store.discover()
            inspect.assert_called_once()
        data = self.store.catalog()
        self.assertEqual(len(data["videos"]), 1)
        video = data["videos"][0]
        self.assertEqual(video["category"], "production")
        self.assertEqual(video["narration"], "Watch the grains move in the current.")
        self.assertEqual(video["meta"]["privacy"], "private")
        self.assertIn("#sediment", video["meta"]["caption"])
        self.assertFalse(data["jobs"])
        self.assertFalse(data["scheduling"])

    def test_batch_is_atomic_account_bound_and_experimental_is_held(self):
        self.ingest()
        with self.assertRaisesRegex(ValueError, "Explicit publication"):
            self.store.approve([self.video_id], ["youtube"], confirmations={})
        with self.assertRaisesRegex(ValueError, "exact youtube"):
            self.store.approve([self.video_id], ["youtube"], confirmations={**self.confirm,"youtube":"wrong"})
        with self.assertRaisesRegex(ValueError, "outside private"):
            self.store.approve([self.video_id], ["instagram"], confirmations={**self.confirm,"visible":False})
        with self.assertRaisesRegex(ValueError, "Video not found"):
            self.store.approve([self.video_id,"absent"], ["youtube"], confirmations=self.confirm)
        self.assertFalse(self.store.catalog()["jobs"])
        with self.store.db() as db:
            db.execute("UPDATE videos SET category='experimental' WHERE id=?", (self.video_id,))
        with self.assertRaisesRegex(ValueError, "archive or experimental"):
            self.store.approve([self.video_id], ["youtube"], confirmations=self.confirm)
        self.assertEqual(self.store.approve([self.video_id], ["youtube"],
                         confirmations={**self.confirm,"archive":True}), 1)
        with self.assertRaisesRegex(ValueError, "already has a job"):
            self.store.approve([self.video_id], ["youtube"], confirmations={**self.confirm,"archive":True})

    def test_ist_schedule_is_disabled_and_persists(self):
        self.ingest()
        now = datetime(2030,1,10,12,0,tzinfo=INDIA).timestamp()
        self.assertEqual(when("2030-01-10T12:10", now), (now+600, 1))
        with patch("tools.factory_publisher.store.time.time", return_value=now):
            with self.assertRaisesRegex(ValueError, "disabled"):
                self.store.approve([self.video_id], ["youtube"], confirmations=self.confirm,
                                   scheduled_for="2030-01-10T12:10")
            self.store.schedule_policy(True)
            self.store.approve([self.video_id], ["youtube"], confirmations=self.confirm,
                               scheduled_for="2030-01-10T12:10")
            reopened = Store(self.root, adapters=self.adapters)
            self.assertTrue(reopened.catalog()["scheduling"])
            self.assertFalse(reopened.tick())
        with patch("tools.factory_publisher.store.time.time", return_value=now+610):
            reopened.schedule_policy(False)
            self.assertFalse(reopened.tick())
            reopened.schedule_policy(True)
            self.fake_y.step.side_effect = lambda job,path,update: update(state="uploaded",remote_id="yt1")
            self.assertTrue(reopened.tick())
        self.assertEqual(reopened.catalog()["jobs"][0]["state"], "uploaded")

    def test_platform_retry_does_not_duplicate_already_uploaded_video(self):
        self.ingest()
        self.store.approve([self.video_id], ["instagram","youtube"], confirmations=self.confirm)
        self.fake_i.step.side_effect = RemoteError("expired", status=401)
        self.fake_y.step.side_effect = lambda job,path,update: update(state="uploaded", remote_id="yt1", published_at=time.time())
        self.store.tick()
        self.store.tick()
        state = {j["platform"]:j["state"] for j in self.store.catalog()["jobs"]}
        self.assertEqual(state, {"youtube":"uploaded","instagram":"auth"})
        self.store.record_account("instagram", "123", "@fixture")
        self.fake_i.step.side_effect = lambda job,path,update: update(state="published",remote_id="ig1")
        self.store.retry(self.video_id, "instagram")
        self.store.tick()
        self.assertEqual(self.fake_y.step.call_count, 1)
        self.assertEqual(self.fake_i.step.call_count, 2)
        self.assertNotIn("resource", self.store.catalog()["jobs"][0])

    def test_restarted_claim_is_reconciled_with_same_remote_state(self):
        self.ingest()
        self.store.approve([self.video_id], ["youtube"], confirmations=self.confirm)
        with self.store.db() as db:
            db.execute("UPDATE jobs SET state='running',resource='private-session',phase='upload'")
        self.store.recover()
        def resume(job,path,update):
            self.assertEqual(job["resource"], "private-session")
            update(state="uploaded", remote_id="yt1")
        self.fake_y.step.side_effect=resume
        self.store.tick()
        self.assertEqual(self.store.catalog()["jobs"][0]["remote_id"], "yt1")
        self.assertNotIn("private-session", json.dumps(self.store.catalog()))

    def test_changed_media_or_wrong_account_cannot_be_uploaded(self):
        self.ingest()
        self.store.approve([self.video_id], ["youtube"], confirmations=self.confirm)
        self.fake_y.account.return_value=("different","Wrong")
        self.store.tick()
        self.fake_y.step.assert_not_called()
        self.store.record_account("youtube","channel","Test Channel")
        self.fake_y.account.return_value=("channel","Test Channel")
        self.media.write_bytes(b"changed")
        self.store.retry(self.video_id,"youtube")
        self.store.tick()
        self.fake_y.step.assert_not_called()

    def test_analytics_preserves_zero_missing_and_history(self):
        self.ingest()
        self.store.approve([self.video_id], ["youtube"], confirmations=self.confirm)
        self.fake_y.step.side_effect=lambda job,path,update: update(state="uploaded",remote_id="id",published_at=time.time())
        self.store.tick()
        self.fake_y.metrics.return_value={"views":4,"likes":0,"comments":None,"shares":None}
        self.store.analytics(self.video_id,"youtube")
        with self.assertRaisesRegex(ValueError, "six hours"):
            self.store.analytics(self.video_id,"youtube")
        with patch("tools.factory_publisher.store.time.time", return_value=time.time()+21601):
            self.fake_y.metrics.return_value={"views":10,"likes":0,"comments":1,"shares":0}
            self.store.analytics(self.video_id,"youtube")
        history=self.store.catalog()["jobs"][0]["history"]
        self.assertEqual((len(history),history[0]["engagement_percent"],history[1]["likes"]), (2,10,0))
        self.assertIsNone(history[1]["comments"])


    def test_approval_does_not_let_existing_youtube_job_block_instagram(self):
        self.ingest()
        self.assertEqual(self.store.approve([self.video_id], ["youtube"], confirmations=self.confirm), 1)
        self.assertEqual(self.store.approve([self.video_id], ["youtube", "instagram"], confirmations=self.confirm), 1)
        self.assertEqual(len(self.store.catalog()["jobs"]), 2)

    def test_instagram_worker_passes_compatible_derivative_to_adapter(self):
        self.ingest()
        self.store.approve([self.video_id], ["instagram"], confirmations=self.confirm)
        delivery = self.root / "compatible.mp4"
        delivery.write_bytes(b"delivery fixture")
        self.fake_i.step.side_effect = lambda job, path, update: update(state="queued")
        with patch.object(library, "reel_delivery", return_value=delivery):
            self.store.tick()
        self.assertEqual(self.fake_i.step.call_args.args[1], delivery)
        with self.store.db() as db:
            detail = json.loads(db.execute("SELECT detail FROM diagnostics").fetchone()[0])
        self.assertEqual(detail["sha256"], library.fingerprint(delivery))

    def test_targeted_instagram_recovery_only_runs_an_existing_started_container(self):
        self.ingest()
        self.store.approve([self.video_id], ["instagram"], confirmations=self.confirm)
        with self.store.db() as db:
            db.execute("UPDATE jobs SET scheduled=1,resource='987',phase='container'")
        self.assertFalse(self.store.tick(instagram_container="987"))
        with self.store.db() as db:
            db.execute("UPDATE jobs SET phase='processing'")
        self.assertFalse(self.store.tick())
        self.assertFalse(self.store.tick(instagram_container="654"))
        self.fake_i.step.side_effect = lambda job, path, update: update(state="published")
        self.assertTrue(self.store.tick(instagram_container="987"))
        self.assertIsNone(self.fake_i.step.call_args.args[1])
        with self.store.db() as db:
            row = db.execute("SELECT scheduled,resource,state FROM jobs").fetchone()
        self.assertEqual(tuple(row), (1, "987", "published"))


class AdapterTests(TestCase):
    def test_youtube_status_probe_resumes_bytes_and_keeps_private_metadata(self):
        with TemporaryDirectory() as context:
            path=Path(context)/"clip.mp4"
            path.write_bytes(b"0123456789")
            session="https://youtube.googleapis.com/upload/youtube/v3/videos?upload_id=fixture"
            request=Mock(side_effect=[({"access_token":"fixture"}, {}, 200),
                ({},{"Location":session},200), ({},{"Range":"bytes=0-4"},308), ({"id":"video1"},{},200),
                ({"items":[{"snippet":{"channelId":"channel"},"status":{"privacyStatus":"private",
                 "uploadStatus":"processed"}}]}, {},200)])
            adapter=YouTube(request, {"client_id":"fixture","refresh_token":"fixture"})
            job={"account_id":"channel","resource":"","remote_id":"","meta":{"title":"Fixture","description":"",
                 "privacy":"private","kids":False,"synthetic":True,"tags":[]}}
            adapter.step(job,path,lambda **fields: job.update(fields))
            self.assertEqual(job["remote_id"],"video1")
            adapter.step(job,path,lambda **fields: job.update(fields))
            self.assertEqual(job["state"],"uploaded")
            self.assertEqual(request.call_args_list[1].kwargs["payload"]["status"]["privacyStatus"],"private")
            self.assertEqual(request.call_args_list[3].kwargs["body"],b"56789")

    def test_instagram_never_calls_publish_again_after_ambiguous_response(self):
        adapter=Instagram(Mock(), {"page":"100","version":"v27.0","token":"fixture"})
        adapter.graph=Mock(side_effect=[{"status_code":"FINISHED"},RemoteError("interrupted",retry=True,ambiguous=True),
                                      {"status_code":"PUBLISHED"}, {"data":[{"id":"reel1","caption":"Hello",
                                         "timestamp":datetime.now(INDIA).isoformat(),"media_product_type":"REELS"}]}])
        job={"resource":"container1","account_id":"101","phase":"processing","remote_id":"","meta":{"caption":"Hello"}}
        with self.assertRaisesRegex(RemoteError,"interrupted"):
            adapter.step(job,Path("unused"),lambda **fields:job.update(fields))
        self.assertEqual(job["phase"],"publishing")
        adapter.step(job,Path("unused"),lambda **fields:job.update(fields))
        self.assertEqual(job["remote_id"],"reel1")
        self.assertEqual(sum(call.args[0]=="POST" for call in adapter.graph.call_args_list),1)

    def test_instagram_local_upload_uses_official_resumable_destination(self):
        with TemporaryDirectory() as root:
            path=Path(root)/"media.mp4";path.write_bytes(b"fixture")
            request=Mock(return_value=({"success":True},{},200))
            adapter=Instagram(request, {"page":"100","version":"v27.0","token":"fixture"})
            adapter.graph=Mock(return_value={"id":"container1"})
            job={"resource":"","account_id":"101","phase":"","remote_id":"","meta":{"caption":"Hello","cover_ms":200}}
            adapter.step(job,path,lambda **fields:job.update(fields))
            self.assertEqual(job["phase"],"processing")
            self.assertEqual(adapter.graph.call_args.kwargs["body"]["upload_type"],"resumable")
            self.assertEqual(request.call_args.args[1],"https://rupload.facebook.com/ig-api-upload/v27.0/container1")

    def test_instagram_resume_only_polls_unconfirmed_existing_container(self):
        adapter = Instagram(Mock(), {"page": "100", "version": "v27.0", "token": "fixture"})
        adapter.graph = Mock(return_value={"status_code": "IN_PROGRESS"})
        job = {"resource": "container1", "account_id": "101", "phase": "upload_unconfirmed",
               "remote_id": "", "progress": .65}
        with self.assertRaisesRegex(Pending, "receipt is unconfirmed"):
            adapter.step(job, None, lambda **fields: job.update(fields))
        adapter.graph.assert_called_once_with("GET", "container1", {"fields": "status_code,status"})
        adapter.request.assert_not_called()

    def test_meta_diagnostic_retains_codes_without_credentials(self):
        from email.message import Message
        from io import BytesIO
        from urllib.error import HTTPError

        origin = "https://rupload.facebook.com/ig-api-upload/v27.0/123"
        secret = "privateFixture"
        response = {"error": {"code": 100, "error_subcode": 2207027, "fbtrace_id": "Trace123",
                              "message": f"Processing delayed for OAuth {secret}"}}
        opener = Mock()
        opener.open.side_effect = HTTPError(origin, 400, "Bad request", Message(),
                                            BytesIO(json.dumps(response).encode()))
        with patch("tools.factory_publisher.platforms.build_opener", return_value=opener):
            with self.assertRaises(RemoteError) as raised:
                transport("POST", origin, headers={"Authorization": f"OAuth {secret}"})
        self.assertEqual(raised.exception.diagnostic["error_subcode"], 2207027)
        self.assertEqual(raised.exception.diagnostic["fbtrace_id"], "Trace123")
        self.assertIn("Processing delayed", str(raised.exception))
        self.assertNotIn(secret, repr(raised.exception.diagnostic))

    def test_private_transport_rejects_untrusted_session_host(self):
        with self.assertRaisesRegex(RemoteError,"unexpected HTTPS"):
            transport("PUT","https://offsite.example/upload",token="fixture")

    def test_rate_limit_backoff_has_no_provider_body_in_the_error(self):
        from email.message import Message
        from io import BytesIO
        from urllib.error import HTTPError
        headers=Message()
        headers["Retry-After"]="120"
        error=HTTPError("https://graph.facebook.com/v27.0/100",429,"fixture",headers,
                        BytesIO(b'{"error":{"message":"secret fixture token"}}'))
        opener=Mock()
        opener.open.side_effect=error
        with patch("tools.factory_publisher.platforms.build_opener",return_value=opener):
            with self.assertRaises(RemoteError) as raised:
                transport("GET","https://graph.facebook.com/v27.0/100",token="fixture")
        self.assertTrue(raised.exception.retry)
        self.assertEqual(raised.exception.wait,120)
        self.assertNotIn("secret fixture token",str(raised.exception))


class DashboardIntegrationTests(TestCase):
    def test_publishing_approval_requires_same_origin_and_explicit_header(self):
        from email.message import Message
        from io import BytesIO
        import sys

        with patch.object(sys,"path",[str(Path.cwd()/"factory"),*sys.path]):
            import server
        publishing=Mock()
        publishing.post.return_value={"queued": 1}
        endpoint="/api/publisher/approve"
        wanted=b'{"ids":["example"]}'
        def handler(origin, marker):
            headers=Message()
            for name,value in {"Host":f"127.0.0.1:{server.PORT}","Origin":origin,"Content-Type":"application/json",
                               "Content-Length":str(len(wanted))}.items():
                headers[name]=value
            if marker:
                headers["X-Factory-Publisher"]="1"
            return Mock(path=endpoint,headers=headers,rfile=BytesIO(wanted))
        with patch.object(server,"PUBLISHER",publishing):
            wrong=handler("https://unrelated.example",True)
            server.Handler.do_POST(wrong)
            self.assertEqual(wrong.json.call_args.args[1],403)
            sans=handler(f"http://127.0.0.1:{server.PORT}",False)
            server.Handler.do_POST(sans)
            self.assertEqual(sans.json.call_args.args[1],403)
            publishing.post.assert_not_called()
            valid=handler(f"http://127.0.0.1:{server.PORT}",True)
            server.Handler.do_POST(valid)
            publishing.post.assert_called_once_with("approve",{"ids":["example"]})
