import unittest
import tempfile
from relay import Shop, experiment, decide


class RecoveryTests(unittest.TestCase):
    def check_recovery(self, case, signal, action):
        row = experiment(case, "relay")
        self.assertEqual((row["signal"], row["action"]), (signal, action))
        self.assertTrue(row["verified"])
        self.assertNotEqual(row["initial_pid"], row["final_pid"])

    def test_exit(self):
        self.check_recovery("crash", "exited", "restart")

    def test_timeout(self):
        self.check_recovery("hang", "timeout", "restart")

    def test_price(self):
        self.check_recovery("regression", "wrong price", "rollback")

    def test_healthy(self):
        row = experiment("healthy", "relay")
        self.assertTrue(row["verified"])
        self.assertEqual(row["action"], "none")
        self.assertEqual(row["initial_pid"], row["final_pid"])

    def test_baseline(self):
        self.assertFalse(experiment("regression", "restart-only")["verified"])

    def test_no_unknown_action(self):
        self.assertEqual(decide("unknown", "relay", "2"), "none")
        self.assertEqual(decide("wrong price", "relay", "1"), "none")

    def test_retry_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            shop = Shop(directory)
            try:
                shop.request({"order": "test"})
                shop.launch("1")
                self.assertEqual(shop.request("count"), 1)
                shop.request({"order": "test"})
                self.assertEqual(shop.request("count"), 1)
            finally:
                shop.close()
