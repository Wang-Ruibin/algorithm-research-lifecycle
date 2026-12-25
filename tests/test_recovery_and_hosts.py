import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/algorithm-research-lifecycle/scripts'
sys.path.insert(0, str(SCRIPTS))

from failure_policy import decide
from host_policy import profile, goal_wait_action
from recovery_state import put, prompt
from slurm_accounting import verify_array
from slurm_dependencies import plan, read_snapshot, verify_snapshot
from kimi_goal import identity, plan as kimi_plan
from research_schedule import next_step
from datetime import datetime, timezone


class FailurePolicyTest(unittest.TestCase):
    def setUp(self):
        self.base = dict(category='script_error', evidence_saved=True, root_cause_known=True,
                         algorithm_and_protocol_unchanged=True, duplicates_checked=True,
                         targeted_scope_known=True, authorization_covers_rerun=True)

    def test_targeted_auto_fix(self):
        result = decide(self.base)
        self.assertTrue(result['rerun'])
        self.assertEqual(result['scope'], 'affected_only')
        self.assertFalse(result['blind_retry'])

    def test_fail_closed_on_each_missing_gate(self):
        for key in ('root_cause_known', 'algorithm_and_protocol_unchanged', 'duplicates_checked',
                    'targeted_scope_known', 'authorization_covers_rerun', 'evidence_saved'):
            case = dict(self.base, **{key: False})
            result = decide(case)
            self.assertFalse(result['rerun'], key)
            self.assertNotEqual(result['action'], 'repair_and_rerun_affected')

    def test_platform_and_terminal_state(self):
        case = dict(self.base, category='platform_transient')
        self.assertFalse(decide(case)['rerun'])
        case['terminal_state_verified'] = True
        self.assertTrue(decide(case)['rerun'])

    def test_scientific_and_model_cases_never_auto_rerun(self):
        for category, action in [('performance_regression', 'record_negative'),
                                 ('model_or_constraint_error', 'stop_and_report'),
                                 ('invalid_solution', 'stop_and_report'),
                                 ('unclear_failure', 'stop_and_report'),
                                 ('capacity_wait', 'wait_capacity')]:
            result = decide(dict(self.base, category=category))
            self.assertEqual(result['action'], action)
            self.assertFalse(result['rerun'])
        with self.assertRaises(ValueError):
            decide(dict(self.base, category='mystery'))


class HostPolicyTest(unittest.TestCase):
    def test_kimi_block_and_resume(self):
        action = goal_wait_action(host='kimi', goal_status='active', only_external_wait=True, timer_verified=True)
        self.assertEqual((action['tool'], action['status']), ('UpdateGoal', 'blocked'))
        resumed = goal_wait_action(host='kimi', goal_status='blocked', cause_cleared=True, user_explicit_resume=True)
        self.assertEqual(resumed, {'action': 'update_goal', 'tool': 'UpdateGoal', 'status': 'active'})

    def test_kimi_missing_tool_fails_closed(self):
        action = goal_wait_action(host='kimi', goal_status='active', only_external_wait=True,
                                  timer_verified=True, capabilities=set())
        self.assertEqual(action['action'], 'keep_status')

    def test_codex_real_goal_semantics(self):
        p = profile('codex')
        self.assertEqual(p['goal']['settable_statuses'], ['complete', 'blocked', 'paused'])
        self.assertFalse(p['goal']['resume_via_update_active'])
        external = goal_wait_action(host='codex', goal_status='active', only_external_wait=True, timer_verified=True)
        self.assertEqual(external['action'], 'keep_status')
        paused = goal_wait_action(host='codex', goal_status='active', user_explicit_pause=True)
        self.assertEqual((paused['tool'], paused['status']), ('goals__update_goal', 'paused'))
        blocked = goal_wait_action(host='codex', goal_status='active', repeated_impasse=True)
        self.assertEqual(blocked['status'], 'blocked')
        resumed = goal_wait_action(host='codex', goal_status='blocked', cause_cleared=True, user_explicit_resume=True)
        self.assertFalse(resumed['resume_via_tool'])
        self.assertNotIn('active', json.dumps(resumed['action']))

    def test_other_hosts_capability_driven(self):
        for host in ('claude', 'gemini', 'opencode', 'antigravity', 'unknown-host'):
            p = profile(host)
            self.assertFalse(p['verified_goal_and_schedule_rules'])
            action = goal_wait_action(host=host, goal_status='active', only_external_wait=True)
            self.assertNotIn('tool', action)
        p = profile('gemini', capabilities={'schedule_once'})
        self.assertTrue(p['capabilities']['schedule_once'])
        self.assertFalse(p['capabilities']['goal_resume'])


class RecoveryStateTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
        self.state = dict(key='study/b1', plan_path='PLAN.md', reason='external Slurm wait',
                          goal_status='blocked', next_check_due='2026-12-25T12:30:00+00:00',
                          jobs={'array-0': '123'}, updated_at=self.now.isoformat(), timer_id='timer-1')

    def test_only_existing_record_is_modified(self):
        with TemporaryDirectory() as tmp:
            record = Path(tmp) / 'record.json'
            record.write_text(json.dumps({'schema_version': 1, 'keep': {'x': 1}}), encoding='utf-8')
            result = put(record, self.state)
            self.assertEqual(result['timer_id'], 'timer-1')
            loaded = json.loads(record.read_text())
            self.assertEqual(loaded['keep'], {'x': 1})
            self.assertEqual(loaded['recovery'], self.state)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ['record.json'])
            self.assertIn('Do not create recovery_point.json', prompt(record))
            self.assertIn(str(record.resolve()), prompt(record))

    def test_invalid_state_preserves_record(self):
        with TemporaryDirectory() as tmp:
            record = Path(tmp) / 'record.json'
            original = '{"schema_version": 1}'
            record.write_text(original)
            bad = dict(self.state, next_check_due='2026-12-25T12:30:00')
            with self.assertRaises(ValueError):
                put(record, bad)
            self.assertEqual(record.read_text(), original)

    def test_schedule_paths_optional_and_validated(self):
        goal = dict(objective='study', status='blocked', budget=dict(
            remainingTokens=None, remainingTurns=None, remainingWallClockMs=None, overBudget=False,
            tokenBudgetReached=False, turnBudgetReached=False, wallClockBudgetReached=False))
        request = kimi_plan(dict(operation='schedule', goal=goal, key='a/b',
                                 due='2027-01-01T12:00:00+08:00', record_path='records/main.json'),
                            datetime(2026, 1, 1, tzinfo=timezone.utc))
        self.assertIn('records/main.json', request['arguments']['prompt'])
        with self.assertRaises(ValueError):
            kimi_plan(dict(operation='schedule', goal=goal, key='a/b',
                           due='2027-01-01T12:00:00+08:00', record_path='a\nb'))
        data = dict(key='a/b', state='running', independent_work=False, scheduler_available=True,
                    effective_slots=4, remaining_cpu_seconds=100, longest_remaining_seconds=30,
                    record_path='records/main.json')
        planned = next_step(data, self.now)
        self.assertEqual(planned['record_path'], 'records/main.json')


class SlurmCompatibilityTest(unittest.TestCase):
    def test_accounting_uses_portable_fields(self):
        raw = '\n'.join([
            '50_1|COMPLETED|0:0|node-a', '50_2|COMPLETED|0:0|node-a',
            '50_1.batch|COMPLETED|0:0|node-a',
        ])
        with patch('subprocess.check_output', return_value=raw) as run:
            result = verify_array('50', 2, 'node-a')
        self.assertTrue(result['verified'])
        self.assertNotIn('ArrayJobID', run.call_args[0][0][-1])
        for changed, text in [('bad_state', '50_2|FAILED|1:0|node-a'),
                              ('wrong_node', '50_2|COMPLETED|0:0|node-b')]:
            variant = raw.replace('50_2|COMPLETED|0:0|node-a', text)
            with patch('subprocess.check_output', return_value=variant):
                with self.assertRaises(ValueError):
                    verify_array('50', 2, 'node-a')
        with patch('subprocess.check_output', return_value='50_1|COMPLETED|0:0|node-a'):
            with self.assertRaises(ValueError):
                verify_array('50', 2, 'node-a')

    def graph_receipts(self):
        graph = plan([3, 2], 20000, 100)
        ids = {step['name']: str(100 + i) for i, step in enumerate(graph['nodes'])}
        return graph, dict(receipts=ids)

    def test_aggregate_and_numeric_arrays_and_zero_array_fields(self):
        graph, data = self.graph_receipts()
        receipts = data['receipts']

        step_by_id = {receipts[step['name']]: step for step in graph['nodes']}

        def controller(args, **kwargs):
            job = args[-1]
            step = step_by_id[job]
            name = step['name']
            dependency = f"afterok:{receipts[step['afterok']]}(unfulfilled)" if step['afterok'] else '(null)'
            if name == 'anchor':
                return f'JobId={job} ArrayJobId=0 JobState=PENDING Reason=JobHeldUser Dependency=(null)\n'
            if name == 'array-0':
                return '\n'.join(
                    f'JobId=99{task} ArrayJobId={job} ArrayTaskId={task} JobState=PENDING Reason=Dependency Dependency={dependency}'
                    for task in (3, 1, 2))
            if name == 'array-1':
                return (f'JobId={job} ArrayJobId={job} ArrayTaskId=1-2%4 JobState=PENDING '
                        f'Reason=Dependency Dependency={dependency}')
            return f'JobId={job} JobState=PENDING Reason=Dependency Dependency={dependency}'
        with patch('subprocess.check_output', side_effect=controller):
            snapshot = read_snapshot(graph, receipts)
        self.assertIn('ArrayTaskId=1-3', snapshot['observed'][receipts['array-0']])
        self.assertNotIn('ArrayJobId', snapshot['observed'][receipts['anchor']])
        self.assertTrue(verify_snapshot(graph, snapshot))

    def test_numeric_array_missing_index_rejected(self):
        graph, data = self.graph_receipts()
        receipts = data['receipts']
        job = receipts['array-0']

        def controller(args, **kwargs):
            current = args[-1]
            if current == job:
                return '\n'.join([
                    f'JobId=991 ArrayJobId={job} ArrayTaskId=1 JobState=PENDING Reason=Dependency Dependency=afterok:100(unfulfilled)',
                    f'JobId=993 ArrayJobId={job} ArrayTaskId=3 JobState=PENDING Reason=Dependency Dependency=afterok:100(unfulfilled)',
                ])
            return f'JobId={current} JobState=PENDING Reason=Dependency Dependency=(null)'

        with patch('subprocess.check_output', side_effect=controller):
            with self.assertRaisesRegex(ValueError, 'coverage mismatch'):
                read_snapshot(graph, receipts)


if __name__ == '__main__':
    unittest.main()
