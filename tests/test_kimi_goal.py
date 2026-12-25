import unittest
from datetime import datetime, timezone
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/algorithm-research-lifecycle/scripts'))
from kimi_goal import identity, plan


class KimiGoalTest(unittest.TestCase):
    def setUp(self):
        self.goal = dict(objective='study', status='paused', budget=dict(
            remainingTokens=None, remainingTurns=5, remainingWallClockMs=80000, overBudget=False,
            tokenBudgetReached=False,turnBudgetReached=False,wallClockBudgetReached=False))
        self.r = dict(operation='recover', goal=self.goal, fingerprint=identity(self.goal),
                      main_agent=True, same_session=True, same_checkpoint=True, verified_fire=True,
                      user_requested_resume=True, no_new_stop=True, cause_cleared=True,
                      verified_external_block=True)

    def test_one_shot(self):
        d = dict(operation='schedule', goal=self.goal, key='study/b1', due='2027-01-01T12:05:00+08:00')
        result = plan(d, datetime(2026,1,1,tzinfo=timezone.utc))
        self.assertEqual(result['tool'],'CronCreate')
        self.assertIs(result['arguments']['recurring'],False)
        self.assertIn(self.r['fingerprint'],result['arguments']['prompt'])
        self.assertEqual(len(result['arguments']['cron'].split()),5)
        with self.assertRaises(ValueError):
            plan(d, datetime(2028,1,1,tzinfo=timezone.utc))

    def test_resume_and_recheck(self):
        for state in ('paused','blocked'):
            self.goal['status']=state
            self.assertEqual(plan(self.r),{'tool':'UpdateGoal','arguments':{'status':'active'}})
        self.goal['status']='active'
        self.assertEqual(plan(self.r),{'action':'continue'})

    def test_reject_stale_or_unapproved(self):
        self.goal['status']='blocked'
        for k in self.r:
            if self.r[k] is True:
                self.assertNotIn('tool',plan(dict(self.r,**{k:False})),k)
        for change in (dict(objective='different'),dict(status='complete'),dict(budget={}),
                       dict(budget=dict(self.goal['budget'],remainingTurns=0)),
                       dict(budget=dict(self.goal['budget'],overBudget=True))):
            self.assertNotIn('tool',plan(dict(self.r,goal=dict(self.goal,**change))))

    def test_block_then_resume(self):
        self.goal['status'] = 'active'
        data = dict(operation='block', goal=self.goal, fingerprint=identity(self.goal),
                    main_agent=True, same_session=True, same_checkpoint=True,
                    no_new_stop=True, verified_timer=True, only_external_wait=True)
        self.assertEqual(plan(data), {'tool':'UpdateGoal','arguments':{'status':'blocked'}})
        for key in data:
            if data[key] is True:
                self.assertNotIn('tool', plan(dict(data, **{key:False})))
        for state in ('blocked', 'paused', 'complete'):
            self.goal['status'] = state
            self.assertNotIn('tool', plan(data))
        self.goal['status'] = 'blocked'
        self.assertEqual(plan(dict(self.r, operation='resume'))['arguments'], {'status':'active'})
