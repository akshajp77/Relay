import unittest
from diagnose import analyze


def row(second, **data):
    return dict(at=f"2026-01-01T00:00:{second:02}+00:00", **data)


class DiagnosisTests(unittest.TestCase):
    def test_healthy(self):
        self.assertEqual(list(analyze([row(0, catalog="ok", container="running")])), [])

    def test_delayed_exit(self):
        result, = analyze([row(0,catalog="probe failed"),row(2,container="exited"),
                           row(14,event="RECOVERED",seconds_since_first_failed_sample=12)])
        self.assertEqual(result["first_symptom_to_verification_s"],14)
        self.assertEqual(result["controller_seconds"],12)
        self.assertEqual(result["candidates"][0]["component"],"product-catalog")

    def test_shared_dependency(self):
        result, = analyze([row(0,docker=["astronomy-db Exited (1)"]),
                           row(1,docker=["product-catalog Up (unhealthy)",
                                         "recommendation Up (unhealthy)"])])
        self.assertEqual(result["candidates"][0]["component"], "astronomy-db")
        self.assertEqual(len(result["candidates"][0]["explains"]),2)

    def test_no_invented_service(self):
        result, = analyze([row(0,catalog="probe failed")])
        self.assertEqual([c["component"] for c in result["candidates"]],["catalog-api"])
        self.assertEqual(result["status"],"unverified")

    def test_session_boundary(self):
        self.assertEqual(len(list(analyze([row(0,container="exited"),row(1,event="ARMED"),
                                          row(2,container="exited")]))),2)

    def test_observer(self):
        result, = analyze([row(0,catalog={"status":"probe failed"}),
                           row(1,catalog={"status":"ok"},storefront={"status":"ok"})])
        self.assertEqual(result["status"],"probes normal again")
