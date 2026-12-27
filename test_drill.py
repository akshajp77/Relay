from unittest import TestCase, mock
import drill


class DrillTests(TestCase):
    def simulate(self, execute, responses):
        up = dict(id="abc", state="running", health="healthy", started="old")
        down = dict(up, state="exited")
        ok = {"status":"ok"}
        with mock.patch.dict("os.environ", DOCKER_HOST="unix:///dummy"), \
             mock.patch.object(drill,"docker") as docker, \
             mock.patch.object(drill,"emit"), mock.patch.object(drill.time,"sleep"), \
             mock.patch.object(drill,"inspect_service",side_effect=[up]+[down]*(len(responses)+1)+[dict(up,started="new")]), \
             mock.patch.object(drill,"probe",side_effect=[ok,ok]+responses+[ok,ok]):
            try:
                return drill.drill(execute)
            finally:
                self.assertEqual(docker.call_args_list, [
                    mock.call("stop","--timeout","5","abc"), mock.call("start","abc")
                ] if execute else [])

    def test_preflight(self):
        self.assertEqual(self.simulate(False,[]),0)

    def test_recovery(self):
        self.assertEqual(self.simulate(True,[{"status":"probe failed"}]*3),0)

    def test_interrupt(self):
        with self.assertRaises(KeyboardInterrupt):
            self.simulate(True,[KeyboardInterrupt()])

    def test_inconclusive(self):
        self.assertEqual(self.simulate(True,[{"status":"ok"}]*4),2)
