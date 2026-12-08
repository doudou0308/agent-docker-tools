import unittest
from unittest.mock import Mock

from scripts import analysis_smoke


class ReadinessTests(unittest.TestCase):
    def test_exited_entrypoint_reports_its_status_without_a_probe(self):
        server = Mock()
        server.poll.return_value = 7
        client = Mock()

        with self.assertRaisesRegex(RuntimeError, "exited before readiness with status 7"):
            analysis_smoke.wait_for_rest(server, client, 180)
        client.open.assert_not_called()
