"""2.15: the client of protocol v2 of the central server (one centre with Linux Maintenance Manager)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from wmm.agent import appsettings, central

CODE = "wmm://127.0.0.1:8770/ABCDEF-" + "A" * 20 + "#" + "AB" * 32


class CentralV2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.sent = []
        self.jobs = []

        def req(host, port, fp, path, corpo, secret, agent_id):
            self.sent.append(corpo)
            if path.endswith("/enroll"):
                return {"agent_id": "a1", "secret": "s" * 64, "protocol": 2}
            jobs, self.jobs = self.jobs, []
            return {"jobs": jobs, "ring": None, "server_time": "x", "protocol": 2}
        self.req = req
        central.enroll(self.dir, CODE, "PC-01", "M-1", req=req)
        central.set_client(self.dir, level="all")
        self.client = central.Client(self.dir, lambda j: {"ran": j["kind"]}, lambda: {"overall": 80}, "PC-01", "M-1", "2.15.0")

    def tearDown(self):
        self.tmp.cleanup()

    def contact(self):
        with mock.patch.object(central, "collect_inventory", return_value={"hardware": {}, "software": []}):
            return self.client.contact(req=self.req)

    def test_the_pc_says_which_protocol_it_speaks(self):
        self.contact()
        self.assertEqual((self.sent[-1]["protocol"], self.sent[-1]["os"]), (2, "windows"))

    def test_kinds_it_does_not_know_are_refused(self):
        for kind in ("tools", "packages", "modules", "access", "nonsense"):
            with self.subTest(kind):
                self.assertIn("does not understand", central.allowed_job("all", {"kind": kind, "payload": {}}))
        self.assertIsNone(central.allowed_job("all", {"kind": "settings", "payload": {}}))
        self.assertIn("everything", central.allowed_job("safe", {"kind": "settings", "payload": {}}))

    def test_settings_from_the_centre(self):
        self.jobs = [{"job_id": 7, "kind": "settings", "payload": {"values": {
            "block_high_risk": True, "retention": {"history_days": 400}, "https_lan": False, "lan_allow": "0.0.0.0/0",
            "org_name": "Acme", "maint_window": "every day"}}}]
        self.contact()
        self.contact()  # sends the result
        result = self.sent[-1]["results"][0]
        self.assertEqual(result["job_id"], 7)
        self.assertEqual(result["status"], "done")
        self.assertEqual(sorted(result["result"]["applied"]), ["block_high_risk", "org_name", "retention"])
        self.assertEqual(sorted(result["result"]["refused"]), ["https_lan", "lan_allow", "maint_window"])  # not allowed, or not valid
        saved = appsettings.load(self.dir)
        self.assertEqual((saved["block_high_risk"], saved["org_name"]), (True, "Acme"))

    def test_settings_need_the_level_everything(self):
        central.set_client(self.dir, level="safe")
        self.jobs = [{"job_id": 8, "kind": "settings", "payload": {"values": {"org_name": "Evil"}}}]
        self.contact()
        self.contact()
        self.assertEqual(self.sent[-1]["results"][0]["status"], "error")
        self.assertNotEqual(appsettings.load(self.dir).get("org_name"), "Evil")


if __name__ == "__main__":
    unittest.main()
