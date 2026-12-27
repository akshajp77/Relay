from unittest import TestCase, mock
import guard


class GuardTests(TestCase):
    def test_protection(self):
        for state, health, api, home in [
                ("running","starting","probe failed","ok"),
                ("exited","unhealthy","probe failed","ok"),
                ("running","unhealthy","ok","ok"),
                ("running","unhealthy","probe failed","probe failed")]:
            self.assertFalse(guard.eligible(dict(state=state,health=health),api,home))

    def simulate(self, apply):
        bad = dict(id="sample", state="running",health="unhealthy",started="1",restarts=0)
        good = dict(bad,health="healthy",started="2")
        with mock.patch.object(guard,"docker",return_value="unix:///test") as docker, \
             mock.patch.object(guard,"inspect_service",side_effect=[bad,good]*3+[bad,good,good]), \
             mock.patch.object(guard,"probe",side_effect=[{"status":"ok"},{"status":"probe failed"}]*3+[{"status":"ok"}]*2), \
             mock.patch.object(guard,"emit"), mock.patch.dict(guard.os.environ,{},clear=True), \
             mock.patch.object(guard.time,"sleep",side_effect=[None,None,None,KeyboardInterrupt]):
            if apply:
                self.assertEqual(guard.run(True),0)
            else:
                with self.assertRaises(KeyboardInterrupt):
                    guard.run(False)
            self.assertEqual([c.args for c in docker.call_args_list if c.args[0]=="restart"],
                             [("restart","--timeout","10","sample")] if apply else [])

    def test_apply(self):
        self.simulate(True)

    def test_dry_run(self):
        self.simulate(False)
