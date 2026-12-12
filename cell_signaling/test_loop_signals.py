import json
import unittest

from cell_signaling.loop_signals import route


class OwnershipSignalTests(unittest.TestCase):
    def test_deviation_and_failure_assign_linked_work(self):
        for kind in ('deviation', 'failed'):
            with self.subTest(kind=kind):
                payload = {'subject': {'id': 'A'}}
                event, work = route(kind, payload)
                self.assertEqual(event['destination'], 'governance')
                self.assertIsNone(event['parent_signal_id'])
                self.assertEqual(work['signal_type'], 'work.assigned')
                self.assertEqual(work['parent_signal_id'], event['signal_id'])
                self.assertNotEqual(work['signal_id'], event['signal_id'])
                self.assertEqual(work['source'], 'governance')
                self.assertEqual(work['destination'], 'operations')
                payload['subject']['id'] = 'B'
                self.assertEqual(work['payload']['subject']['id'], 'A')

    def test_other_transitions_do_not_assign_work(self):
        for kind in ('baseline', 'monitored', 'reported', 'escalated', 'verified', 'closed'):
            with self.subTest(kind=kind):
                event, = json.loads(json.dumps(route(kind, {})))
                self.assertEqual(event['source'], 'operations' if kind == 'reported' else 'governance')
                expected = 'operations' if kind in ('escalated', 'closed') else 'governance'
                self.assertEqual(event['destination'], expected)
                self.assertNotEqual(event['signal_type'], 'work.assigned')

    def test_invalid_transition_or_payload_rejected(self):
        with self.assertRaises(ValueError):
            route('unknown', {})
        with self.assertRaises(ValueError):
            route('reported', None)
