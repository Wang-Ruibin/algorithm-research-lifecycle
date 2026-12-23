import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / "skills/algorithm-research-lifecycle"
sys.path.insert(0, str(ROOT/"scripts"))
from slurm_dependencies import plan, afterok, verify_afterok
from workflow_gate import validate


class NativeSlurm(unittest.TestCase):
    def test_rolling_or_pre_submit(self):
        for sizes, strategy, parent in [([13805,13805],"rolling","dispatch-0"),
                                        ([30,50],"pre_submit","audit-0")]:
            graph = plan(sizes,20000,18000)
            self.assertEqual(graph["strategy"],strategy)
            nodes = {r["name"]:r["afterok"] for r in graph["nodes"]}
            self.assertEqual(nodes["audit-0"],"array-0")
            self.assertEqual(nodes["array-1"],parent)
            self.assertEqual(nodes["audit-1"],"array-1")
            if strategy == "rolling":
                self.assertEqual(nodes["dispatch-0"],"audit-0")

    def test_limits_and_element_ids(self):
        self.assertEqual(afterok("15"), ["--dependency=afterok:15","--kill-on-invalid-dep=yes"])
        for bad in ("15_7","", "0", "1:2"):
            with self.assertRaises(ValueError):
                afterok(bad)
        for args in [([20],20,30),([5,4],20,6),([0],20,30)]:
            with self.assertRaises(ValueError):
                plan(*args)

    def test_scheduler_readback(self):
        for value in ("afterok:15", "afterok:15_*(unfulfilled)", "afterok:15(unfulfilled)"):
            self.assertTrue(verify_afterok("15", value))
        for value in ("afterok:15_3", "afterok:150", "afterany:15", "afterok:15(failed)",
                      "afterok:15?afterok:16"):
            with self.assertRaises(ValueError):
                verify_afterok("15", value)

    def test_no_watchers_or_partial_audits(self):
        doc = json.loads((ROOT/"examples/experiment.example.json").read_bytes())
        row = doc["experiments"][0]
        row["batch_count"] = 2
        self.assertTrue(validate(doc,"pilot"))
        chain = dict(strategy="rolling",dependency="afterok",whole_array=True,
                     audit_required=True,fail_closed=True,resident_process=False,
                     dependencies_verified=True,verified_batches=2)
        row["continuation"] = chain
        self.assertEqual(validate(doc,"pilot"),[])
        for k,v in dict(strategy="nohup",dependency="afterany",whole_array=False,
                        audit_required=False,fail_closed=False,resident_process=True,
                        dependencies_verified=False,verified_batches=1).items():
            row["continuation"] = dict(chain,**{k:v})
            self.assertTrue(validate(doc,"pilot"),k)
