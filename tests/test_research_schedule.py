from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/algorithm-research-lifecycle/scripts"))
from research_schedule import exploration, next_step


class ScheduleTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.d = dict(key='project/study/array', state='running', independent_work=False,
                      scheduler_available=True, effective_slots=4, remaining_cpu_seconds=400,
                      longest_remaining_seconds=150, overhead_seconds=30)

    def step(self, **changes):
        return next_step(dict(self.d, **changes), self.now)

    def test_direction_consent(self):
        self.assertEqual(exploration(2, available=True), 'ask_once')
        self.assertEqual(exploration(2, available=True, asked=True), 'single')
        self.assertEqual(exploration(2, False, True), 'single')
        self.assertEqual(exploration(2, True, True), 'delegate')
        self.assertEqual(exploration(2, True, False), 'single')
        self.assertEqual(exploration(1, True, True), 'single')
        with self.assertRaises(ValueError):
            exploration(3, 'false', True)

    def test_useful_work_first(self):
        self.assertEqual(self.step(independent_work=True), {'action':'work'})
        self.assertEqual(self.step(state='failed')['action'], 'inspect')
        self.assertEqual(self.step(scheduler_available=False)['action'], 'report_no_timer')

    def test_eta(self):
        self.assertEqual(self.step()['due'], '2026-01-01T00:03:00+00:00')
        self.assertEqual(self.step(effective_slots=1)['due'], '2026-01-01T00:07:10+00:00')
        self.assertEqual(self.step(history_remaining_seconds=30)['due'], '2026-01-01T00:01:00+00:00')
        self.assertEqual(self.step(project_check_seconds=0)['action'], 'inspect')
        self.assertEqual(self.step(state='pending',capacity_seconds=600)['due'], '2026-01-01T00:10:00+00:00')
        with self.assertRaises(ValueError):
            self.step(effective_slots=0)

    def test_timer_and_authorization(self):
        self.d.update(pause_supported=True,goal_active=True,explicit_pause_for_current_goal=True)
        planned = self.step()
        self.assertEqual(planned['action'], 'upsert_one_check')
        r = dict(id='test', key=self.d['key'], verified=True, due=planned['due'])
        self.assertTrue(self.step(receipt=r)['pause_goal'])
        kimi = self.step(receipt=r, host='kimi')
        self.assertFalse(kimi['pause_goal'])
        self.assertTrue(kimi['block_goal'])
        self.assertFalse(self.step(receipt=r, host='kimi', goal_active=False)['block_goal'])
        self.assertNotIn('block_goal', self.step(host='kimi'))
        for key in ('pause_supported','goal_active','explicit_pause_for_current_goal'):
            self.assertFalse(self.step(receipt=r, **{key:False})['pause_goal'])
        for bad in (dict(verified=False),dict(key='other'),dict(id='')):
            self.assertEqual(self.step(receipt=dict(r,**bad))['action'],'upsert_one_check')
        self.assertEqual(self.step(receipt=dict(r,due=self.now.isoformat()))['action'],'inspect')
