"""Monitor only dispatches scheduled work through the public tick API."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import call, patch

from cell_signaling import fleet_monitor


class FleetMonitorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / 'test #1.sqlite'
        fleet_monitor.Fleet(self.db).close()
        opener = patch.object(fleet_monitor, 'Fleet')
        self.open = opener.start()
        self.addCleanup(opener.stop)
        self.fleet = self.open.return_value
        self.fleet.tick.return_value = {'scheduled': 2}

    def run_cli(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            code = fleet_monitor.main([str(self.db), *args])
        return code, [json.loads(line) for line in out.getvalue().splitlines()]

    def test_fixed_clock_single_pass(self):
        code, lines = self.run_cli('--at', '2026-12-10T15:00:00+03:00')
        utc = '2026-12-10T12:00:00Z'
        self.assertEqual(code, 0)
        self.assertEqual(lines, [dict(at=utc, result={'scheduled': 2})])
        self.assertEqual(self.fleet.method_calls, [call.tick(utc), call.close()])

    def test_restarts_open_same_database(self):
        for _ in range(2):
            code, lines = self.run_cli('--once')
            self.assertEqual(code, 0)
            self.assertTrue(lines[0]['at'].endswith('Z'))
        self.assertEqual(self.open.call_args_list, [call(self.db)] * 2)
        self.assertEqual(self.fleet.close.call_count, 2)

    def test_poll_until_interrupted(self):
        with patch.object(fleet_monitor.time, 'sleep', side_effect=[None, KeyboardInterrupt]) as sleep:
            code, lines = self.run_cli('--interval', '4')
        self.assertEqual(code, 130)
        self.assertEqual(len(lines), 2)
        self.assertEqual(sleep.call_args_list, [call(4), call(4)])
        self.fleet.close.assert_called_once()

    def test_close_on_tick_failure(self):
        self.fleet.tick.side_effect = ValueError('Invalid journal')
        with self.assertRaises(ValueError):
            self.run_cli('--once')
        self.fleet.close.assert_called_once()

    def test_no_invalid_poll_or_naive_timestamp(self):
        for args in (('--interval', '0'), ('--interval', '-1'), ('--at', '2026-12-01')):
            with self.assertRaises(SystemExit):
                self.run_cli(*args)
        self.open.assert_not_called()

    def test_missing_or_unrelated_database_never_initialized(self):
        self.db.unlink()
        with self.assertRaises(SystemExit):
            self.run_cli('--once')
        self.assertFalse(self.db.exists())
        self.db.touch()
        with self.assertRaises(SystemExit):
            self.run_cli('--once')
        self.assertEqual(self.db.stat().st_size, 0)
        self.open.assert_not_called()
