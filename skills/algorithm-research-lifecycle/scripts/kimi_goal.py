"""Generate Kimi main-agent tool requests. Never edit session files or run a job."""
from datetime import datetime
import hashlib
import json
import re
import sys
from pathlib import Path


def identity(goal):
    if not isinstance(goal, dict) or not isinstance(goal.get('objective'), str) or not goal['objective'].strip():
        raise ValueError('GetGoal did not return an objective')
    key = [goal['objective'], goal.get('completionCriterion')]
    return hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()


def request(tool, **args):
    return dict(tool=tool, arguments=args)


def plan(data, now=None):
    op = data['operation']
    if op == 'schedule':
        due = datetime.fromisoformat(data['due'])
        now = now or datetime.now().astimezone()
        if due.tzinfo is None or due <= now or due.second or due.microsecond:
            raise ValueError('use a future local minute with UTC offset')
        local = due.astimezone()
        key = data['key']
        if not re.fullmatch(r'[A-Za-z0-9._/-]{1,120}', key):
            raise ValueError('invalid checkpoint key')
        marker = identity(data['goal'])
        prompt = (f'Recheck research checkpoint {key} in this session. Goal fingerprint {marker}. '
                  'Use the installed algorithm-research-lifecycle Kimi recovery procedure. '
                  'Verify the original user authorization, current goal, budget, scheduler evidence '
                  'and any newer instructions. This timer does not grant permission.')
        record_path = data.get('record_path')
        if record_path is not None:
            if not isinstance(record_path, str) or not record_path.strip() or any(c in record_path for c in '\r\n'):
                raise ValueError('record_path must be non-empty single-line text')
            prompt += f' Read existing experiment record {record_path}; never create a separate recovery-point file.'
        return request('CronCreate', cron=f'{local.minute} {local.hour} {local.day} {local.month} *',
                       prompt=prompt, recurring=False)
    if op not in ('block', 'recover', 'resume'):
        raise ValueError('unknown operation')
    goal = data.get('goal')
    if not goal or identity(goal) != data.get('fingerprint'):
        return {'action':'stop_changed_goal'}
    if op == 'block':
        checks = ('main_agent', 'same_session', 'same_checkpoint', 'no_new_stop',
                  'verified_timer', 'only_external_wait')
        if goal.get('status') != 'active' or any(data.get(k) is not True for k in checks):
            return {'action':'keep_status'}
        return request('UpdateGoal', status='blocked')
    if goal.get('status') not in ('paused','blocked','active'):
        return {'action':'stop_terminal'}
    checks = ('main_agent','same_session','same_checkpoint','verified_fire',
              'user_requested_resume','no_new_stop','cause_cleared')
    if any(data.get(k) is not True for k in checks):
        return {'action':'keep_status'}
    if goal['status'] == 'blocked' and data.get('verified_external_block') is not True:
        return {'action':'keep_status'}
    budget = goal.get('budget') or {}
    if any(budget.get(k) is not False for k in
           ('overBudget','tokenBudgetReached','turnBudgetReached','wallClockBudgetReached')):
        return {'action':'check_budget'}
    for field in ('remainingTokens','remainingTurns','remainingWallClockMs'):
        value = budget.get(field)
        if field not in budget or (value is not None and (type(value) not in (int,float) or not value > 0)):
            return {'action':'check_budget'}
    if goal['status']=='active':
        return {'action':'continue'}
    return request('UpdateGoal',status='active')


if __name__ == '__main__':
    raw = Path(sys.argv[1]).read_text(encoding='utf-8-sig') if len(sys.argv)>1 else sys.stdin.read()
    print(json.dumps(plan(json.loads(raw)), ensure_ascii=False))
