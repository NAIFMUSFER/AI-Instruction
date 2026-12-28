"""Offline: exercise the real application lifecycle with local RPC doubles."""
import asyncio
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, MagicMock, call

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_admin as admin
import acs_journey as journey
import acs_logging as logging
import acs_openai_design as design

ENV = {journey.KEY_ENV: "j" * 40, "ACS_AUTH_SUPABASE_URL": "https://fixture.invalid",
       "ACS_AUTH_SUPABASE_PUBLISHABLE_KEY": "fixture"}


class Retention(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        journey.reset_status()
        self.addCleanup(journey.reset_status)
        for stub in (patch.dict(os.environ, ENV), patch.object(logging.LOG, "warn"),
                     patch("urllib.request.urlopen", side_effect=AssertionError("Unexpected request"))):
            stub.start()
            self.addCleanup(stub.stop)

    async def test_idle_rpc_uses_existing_writer_key_and_empty_events_without_a_session(self):
        response = MagicMock(status=200)
        response.read.return_value = b'{"stored":0,"expired":2}'
        with patch("urllib.request.urlopen") as rpc:
            rpc.return_value.__enter__.return_value = response
            await journey.cleanup_once()
        rpc.assert_called_once()
        request, = rpc.call_args.args
        self.assertTrue(request.full_url.endswith("/rest/v1/rpc/acs_journey_record"))
        self.assertEqual(request.get_header("Apikey"), "fixture")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertEqual(json.loads(request.data), {"p_key": ENV[journey.KEY_ENV], "p_anon": None,
                                                     "p_account": None, "p_events": []})
        writer = admin.journey_writer()
        self.assertEqual(writer["cleanup"], {"state": "ok", "expired": 2, "minutes": 0})
        self.assertEqual((writer["state"], writer["stored"], writer["dropped"]), ("idle", 0, 0))
        self.assertNotIn(ENV[journey.KEY_ENV], json.dumps(writer))

    async def test_bounded_batches_include_last_partial_batch_and_stop_at_the_cap(self):
        with patch.object(journey, "_record", side_effect=[{"stored": 0, "expired": 64},
                                                           {"stored": 0, "expired": 1}]) as rpc:
            await journey.cleanup_once()
            self.assertEqual(rpc.call_args_list, [call(None, None, [])] * 2)
            self.assertEqual(journey.cleanup_status()["expired"], 65)
        with patch.object(journey, "_record", return_value={"stored": 0, "expired": 64}) as rpc:
            await journey.cleanup_once()
            self.assertEqual(rpc.call_count, journey.CLEANUP_MAX_BATCHES)
            self.assertEqual(journey.cleanup_status()["state"], "limit")

    async def test_unconfigured_or_malformed_results_never_report_success(self):
        with patch.dict(os.environ, {journey.KEY_ENV: ""}), patch.object(journey, "_record") as rpc:
            await journey.cleanup_once()
            rpc.assert_not_called()
            self.assertEqual(journey.cleanup_status()["state"], "off")
        for invalid in (None, True, -1, 65, "0"):
            with self.subTest(expired=invalid), patch.object(journey, "_record", return_value={"stored": 0, "expired": invalid}):
                await journey.cleanup_once()
                self.assertEqual(journey.cleanup_status()["state"], "error")

    async def test_loop_runs_at_startup_recovers_after_an_outage_and_cancels_cleanly(self):
        states = []

        async def wait(seconds):
            self.assertEqual(seconds, 3600)
            states.append(journey.cleanup_status()["state"])
            if len(states) == 2:
                raise asyncio.CancelledError

        with patch.object(journey, "_record", side_effect=[OSError(ENV[journey.KEY_ENV]), {"stored": 0, "expired": 0}]), \
                patch.object(asyncio, "sleep", wait):
            with self.assertRaises(asyncio.CancelledError):
                await journey.cleanup_loop()
        self.assertEqual(states, ["error", "ok"])
        self.assertNotIn(ENV[journey.KEY_ENV], str(logging.LOG.warn.call_args_list))

    async def test_application_starts_maintenance_only_in_production_and_cancels_on_shutdown(self):
        import acs_understand_api as api
        with patch.dict(os.environ, {"ACS_ENV": "test"}):
            await api._start_retention()
            self.assertFalse(getattr(api.app.state, "retention_tasks", None))
        local = {"ACS_ENV": "production", "ACS_SINGLE_INSTANCE": "1", "WEB_CONCURRENCY": "1"}
        cpu = {"executor": "test", "isolated": False, "workers": 1, "queue": 1}
        with patch.dict(os.environ, local, clear=True), patch.object(api._CPU, "warmup", return_value=cpu), \
                patch.object(api.WORKSPACE_HTTP.DESIGNER, "start_watcher", return_value=False), \
                patch.object(api.FINISHER, "start", return_value=False), \
                patch.object(design, "sweep_answers") as sweep, patch.object(journey, "cleanup_once") as run:
            async with api.app.router.lifespan_context(api.app):
                await asyncio.sleep(0)
                tasks = api.app.state.retention_tasks
                self.assertEqual(len(tasks), 2)
                await api._start_retention()
                self.assertIs(api.app.state.retention_tasks, tasks)
                sweep.assert_called_once()
                run.assert_awaited_once()
            self.assertTrue(all(task.cancelled() for task in tasks))
            self.assertFalse(api.app.state.retention_tasks)

    async def test_notice_covers_cleanup_without_visits(self):
        notice = " ".join((ROOT / "public/privacy.html").read_text(encoding="utf-8").split())
        self.assertIn("كل ساعة حتى دون زيارات", notice)
        self.assertIn("every hour even without visits", notice)


if __name__ == "__main__":
    unittest.main(verbosity=2)
