import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import install
sys.path.insert(0, str(ROOT / 'skills' / install.NAME / 'scripts'))
import handoff


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'manifest.json'
        self.doc = dict(version=1, baseline='v1', audited=True, missing=[], files={})
        for name in handoff.ROLES:
            path = self.root / name
            path.write_text(name)
            self.doc['files'][name] = dict(path=name, sha256=handoff.digest(path))
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.doc))

    def test_start_once(self):
        self.assertTrue(handoff.route(self.path, 'v1', 'check'))
        self.assertEqual(handoff.route(self.path, 'v1', 'start')['skill'], 'paper-alchemist')
        with self.assertRaises(FileExistsError):
            handoff.route(self.path, 'v1', 'start')

    def test_supplement(self):
        self.doc['request'] = 'ablation-1'
        self.save()
        for action, request in [('start', None), ('resume', None), ('resume', 'other')]:
            with self.assertRaises(ValueError):
                handoff.route(self.path, 'v1', action, request)
        self.assertEqual(handoff.route(self.path, 'v1', 'resume', 'ablation-1')['action'], 'resume')

    def test_invalid(self):
        with self.assertRaises(ValueError):
            handoff.verify(self.path, 'stale')
        for key, value in [('audited', False), ('missing', ['data']), ('files', {})]:
            self.path.write_text(json.dumps({**self.doc, key: value}))
            with self.assertRaises(ValueError):
                handoff.verify(self.path, 'v1')
        self.save()
        (self.root / 'tables').write_text('changed')
        with self.assertRaises(ValueError):
            handoff.verify(self.path, 'v1')

    def test_escape(self):
        self.doc['files']['audit']['path'] = '../outside'
        self.save()
        with self.assertRaises(ValueError):
            handoff.verify(self.path, 'v1')

    def test_install(self):
        for host in ('kimi','antigravity','codex','claude','gemini','opencode'):
            project = self.root / host
            project.mkdir()
            dest = install.install(project, host)
            for name in ('SKILL.md','scripts/handoff.py','references/handoff.md','scripts/workflow_gate.py','scripts/research_schedule.py','scripts/slurm_dependencies.py','scripts/kimi_goal.py','references/kimi-recovery.md','scripts/failure_policy.py','scripts/host_policy.py','scripts/recovery_state.py','scripts/slurm_accounting.py','references/host-recovery.md'):
                self.assertTrue((dest / name).is_file())
            with self.assertRaises(FileExistsError):
                install.install(project, host)

    def test_packages(self):
        for path in ('.codex-plugin/plugin.json','.claude-plugin/plugin.json'):
            manifest = json.loads((ROOT / path).read_text())
            self.assertEqual(manifest['name'], install.NAME)
            self.assertEqual(manifest['version'], '1.4.0')
        self.assertTrue((ROOT / 'AGENTS.md').is_file())
        for path in ('.agents/plugins/marketplace.json','.claude-plugin/marketplace.json'):
            self.assertEqual(json.loads((ROOT / path).read_text())['plugins'][0]['name'], install.NAME)

    def test_docs(self):
        a,b = [(ROOT / name).read_text(encoding='utf8') for name in ('README.md','README.zh-CN.md')]
        for pattern in (r'^#+',r'```[\s\S]*?```',r'https://[^) ]*star-history[^) ]*'):
            self.assertEqual(re.findall(pattern,a,re.M),re.findall(pattern,b,re.M))
        for text in (a,b):
            self.assertIn('repos=Wang-Ruibin/algorithm-research-lifecycle&type=Date', text)
            self.assertLess(text.rindex('⭐'),text.index('api.star-history.com'))
