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
             mock.patch.object(drill,"inspect_service",side_effect=[up]+[down]*(len(responses))+[dict(up,started="new")]), \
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

    def test_real_service_validation(self):
        ident = "a" * 64
        states = iter(["running healthy 0 old", "exited unhealthy 0 old",
                       "exited unhealthy 0 old", "exited unhealthy 0 old",
                       "running healthy 0 new"])
        def inspect(*args):
            self.assertEqual(args[-1], "product-catalog")
            return ident + " relaylab product-catalog " + next(states)
        ok = {"status":"ok"}
        with mock.patch.dict("os.environ", DOCKER_HOST="unix:///dummy"), \
             mock.patch("guard.docker",side_effect=inspect), \
             mock.patch.object(drill,"docker") as commands, \
             mock.patch.object(drill,"emit"), mock.patch.object(drill.time,"sleep"), \
             mock.patch.object(drill,"probe",side_effect=[ok,ok]+[{"status":"probe failed"}]*3+[ok,ok]):
            self.assertEqual(drill.drill(True),0)
            commands.assert_called_with("start",ident)

    def test_inspection_failure_restores_original(self):
        up = dict(id="abc",state="running",health="healthy",started="old")
        with mock.patch.dict("os.environ", DOCKER_HOST="unix:///dummy"), \
             mock.patch.object(drill,"docker") as commands, mock.patch.object(drill,"emit"), \
             mock.patch.object(drill,"probe",return_value={"status":"ok"}), \
             mock.patch.object(drill,"inspect_service",side_effect=[up,ValueError("inspection failed")]):
            with self.assertRaises(ValueError):
                drill.drill(True)
            commands.assert_called_with("start","abc")
