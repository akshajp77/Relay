import unittest
from unittest.mock import patch,call
import phase5 as p

UP = dict(id="abc", state="running", health="healthy", started="old")
DOWN = dict(UP,state="exited",health="unhealthy")
NEW = dict(UP,started="new")


class Tests(unittest.TestCase):
    def setUp(self):
        for name in ("docker","inspect_service","probe","log","time"):
            context = patch.object(p,name)
            setattr(self,name,context.start())
            self.addCleanup(context.stop)
        self.time.monotonic.return_value = 0

    def run_watch(self,apply=True):
        self.inspect_service.side_effect = [DOWN]*4+[NEW]*2
        self.probe.side_effect = [{"status":"ok"},{"status":"probe failed"}]*3+[{"status":"ok"}]*4
        return p.watch(UP,apply)

    def test_recover(self):
        self.assertEqual(self.run_watch(),0)
        self.docker.assert_called_once_with("start","abc")
        self.assertEqual(self.log.call_args.args[0],"RECOVERED")

    def test_dry(self):
        self.assertEqual(self.run_watch(False),0)
        self.docker.assert_not_called()

    def test_replaced(self):
        self.inspect_service.return_value = dict(DOWN,id="other")
        with self.assertRaises(RuntimeError):
            p.watch(UP,True)
        self.docker.assert_not_called()

    def test_healthy(self):
        self.time.monotonic.side_effect=[0,1,2,3,121]
        self.inspect_service.return_value=UP
        self.probe.return_value={"status":"ok"}
        self.assertEqual(p.watch(UP,True),2)
        self.docker.assert_not_called()

    def test_external(self):
        self.inspect_service.side_effect=[DOWN,NEW]
        self.docker.side_effect=["","running"]
        self.assertEqual(p.inject(UP),0)
        self.assertEqual([c.args[0] for c in self.docker.call_args_list],["stop","inspect"])

    def test_fallback(self):
        self.time.monotonic.side_effect=[0,46]
        self.docker.side_effect=["","exited",""]
        self.assertEqual(p.inject(UP),2)
        self.assertEqual(self.docker.call_args,call("start","abc"))
