import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / "skills/algorithm-research-lifecycle"
sys.path.insert(0, str(ROOT/"scripts"))
from slurm_dependencies import plan, afterok, verify_afterok, verify_snapshot, read_snapshot
from unittest.mock import patch
from workflow_gate import validate


class NativeSlurm(unittest.TestCase):
    def snapshot(self):
        receipts = dict(zip(("anchor","array-0","audit-0","array-1","audit-1","final"),
                            ("10","11","12","13","14","15")))
        observed = {"10":"JobId=10 JobState=PENDING Reason=JobHeldUser Dependency=(null)"}
        for job in range(11,16):
            extra = f" ArrayJobId={job} ArrayTaskId=1-20%4" if job in (11,13) else ""
            suffix = "_*" if job in (12,14) else ""
            observed[str(job)] = (f"JobId={job} JobState=PENDING Reason=Dependency "
                                  f"Dependency=afterok:{job-1}{suffix}(unfulfilled){extra}")
        return dict(receipts=receipts, observed=observed)

    def test_capacity_includes_controls(self):
        graph = plan([13805,3600,400,150],20000,18000)
        self.assertEqual(graph["required_entries"],17961)
        self.assertTrue(graph["nodes"][0]["hold"])
        self.assertEqual(graph["nodes"][-1]["afterok"], "audit-3")
        self.assertEqual(sum(n["elements"] for n in graph["nodes"]),17961)
        for sizes,free in [([13805,13805],20000),([20,20],43),([20],0)]:
            with self.assertRaisesRegex(ValueError,"shortfall"):
                plan(sizes,20000,free)

    def test_live_snapshot_only_reads(self):
        snapshot = self.snapshot()
        graph = plan([20,20],20000,44)
        with patch("subprocess.check_output", side_effect=lambda args,**kw:snapshot["observed"][args[-1]]) as run:
            self.assertEqual(read_snapshot(graph,snapshot["receipts"]), snapshot)
            self.assertEqual(run.call_count,6)
            for call in run.call_args_list:
                self.assertEqual(call.args[0][:4],["scontrol","-o","show","job"])

    def test_delayed_reason_and_live_release(self):
        from workflow_gate import main
        import tempfile
        import contextlib
        import io
        snapshot = self.snapshot()
        records = snapshot["observed"]
        records["11"] = records["11"].replace("Reason=Dependency", "Reason=None")
        doc = json.loads((ROOT/"examples/experiment.example.json").read_bytes())
        row = doc["experiments"][0]
        row.update(stage="submitted",batch_count=2,continuation=dict(
            strategy="pre_submit",sizes=[20,20],max_array_size=20000,free_entries=44,
            dependency="afterok",whole_array=True,audit_required=True,fail_closed=True,
            resident_process=False,dependencies_verified=True,release_snapshot=snapshot))
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            record = Path(tmp)/"test.json"
            record.write_text(json.dumps(doc),encoding="utf-8")
            with patch("subprocess.check_output",side_effect=lambda args,**kw:records[args[-1]]):
                self.assertEqual(main([str(record),"--gate","release"]),0)
                records["10"] = records["10"].replace("PENDING","RUNNING")
                self.assertNotEqual(main([str(record),"--gate","release"]),0)
            with patch("subprocess.check_output",side_effect=OSError("scheduler timeout")):
                self.assertNotEqual(main([str(record),"--gate","release"]),0)

    def test_block_partial_or_wrong_chains(self):
        graph = plan([20,20],20000,44)
        for key,old,new in [("10","JobHeldUser","None"),("11","1-20","1-19"),
                            ("11","PENDING","RUNNING"),("12","11_*","11_3"),
                            ("13","afterok:12","afterok:11"),("14","unfulfilled","fulfilled"),
                            ("15","afterok","afterany")]:
            snapshot = self.snapshot()
            snapshot["observed"][key] = snapshot["observed"][key].replace(old,new)
            with self.assertRaises(ValueError):
                verify_snapshot(graph,snapshot)
        for field,key in [("receipts","audit-1"),("observed","15")]:
            snapshot = self.snapshot()
            del snapshot[field][key]
            with self.assertRaises(ValueError):
                verify_snapshot(graph,snapshot)
        snapshot = self.snapshot()
        snapshot["receipts"]["final"]="10"
        with self.assertRaises(ValueError):
            verify_snapshot(graph,snapshot)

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
        chain = dict(strategy="pre_submit",sizes=[20,20],max_array_size=20000,
                     free_entries=44,release_snapshot=self.snapshot(),dependency="afterok",whole_array=True,
                     audit_required=True,fail_closed=True,resident_process=False,
                     dependencies_verified=True,verified_batches=2)
        row["continuation"] = chain
        self.assertEqual(validate(doc,"pilot"),[])
        for k,v in dict(strategy="rolling",free_entries=43,release_snapshot=None,sizes=[19,20],dependency="afterany",whole_array=False,
                        audit_required=False,fail_closed=False,resident_process=True,
                        dependencies_verified=False,verified_batches=1).items():
            row["continuation"] = dict(chain,**{k:v})
            self.assertTrue(validate(doc,"pilot"),k)
