import copy
import json
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1] / "skills" / "algorithm-research-lifecycle"
sys.path.insert(0, str(ROOT / "scripts"))

from workflow_gate import main, validate


class WorkflowGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads((ROOT / "examples/experiment.example.json").read_text(encoding="utf-8"))

    def changed(self):
        return copy.deepcopy(self.document)

    def completed(self):
        document = self.changed()
        full = copy.deepcopy(document["experiments"][0])
        full.update(id="full-demo-001", kind="full")
        document["experiments"] = [full]
        document["decisions"].update(quality_gate_passed=True, innovation_review_passed=True, adopted=True)
        document["claims"].update(literature_reviewed=True, same_budget_ablation=True, bounded_scope=True)
        document["closure"].update(raw_results_archived=True, terminal_states_verified=True,
                                   cleanup_evidence=True, pointer_and_losses_synchronized=True,
                                   current_validation_passed=True, git_synced=True)
        return document

    def test_audited_pilot_example_passes(self):
        self.assertEqual(validate(self.document, "pilot"), [])

    def test_example_does_not_imply_full_or_publication_readiness(self):
        self.assertTrue(any("audited full" in error for error in validate(self.document, "full")))
        self.assertTrue(validate(self.document, "publish"))

    def test_internal_reference_cannot_define_formal_performance(self):
        document = self.changed()
        document["experiments"][0]["reference"] = "in_house_parent"
        self.assertTrue(any("frozen external reference" in error for error in validate(document, "pilot")))

    def test_certified_external_reference_is_supported(self):
        document = self.changed()
        document["policy"]["formal_opponent"] = "certified_external_reference"
        document["policy"]["external_reference_sha256"] = "e" * 64
        document["experiments"][0]["reference"] = "certified_external_reference"
        document["claims"]["ablation_reference"] = "certified_external_reference"
        self.assertEqual(validate(document, "pilot"), [])

    def test_slurm_visibility(self):
        for field, invalid in (("slurm_layout", "pool"), ("scheduler_entries", 1),
                               ("solves_per_entry", 40), ("solves_per_entry", True),
                               ("queue_verified", False)):
            document = self.changed()
            document["experiments"][0][field] = invalid
            self.assertTrue(validate(document, "pilot"), field)
        document = self.changed()
        document["experiments"][0]["slurm_layout"] = "individual"
        self.assertEqual(validate(document, "pilot"), [])

    def test_seed_and_task_coverage_are_required(self):
        document = self.changed()
        document["experiments"][0]["seeds"] = list(range(9))
        document["experiments"][0]["unique_seed_keys"] = 39
        errors = validate(document, "pilot")
        self.assertTrue(any("seed set differs" in error for error in errors))
        self.assertTrue(any("unique configuration/seed keys" in error for error in errors))

    def test_group_conservation_and_negative_table_are_enforced(self):
        document = self.changed()
        document["experiments"][0]["groups"]["beta"]["loss"] = 2
        errors = validate(document, "pilot")
        self.assertTrue(any("win + tie + loss" in error for error in errors))
        self.assertTrue(any("negative-case table" in error for error in errors))

    def test_cross_version_best_merging_is_rejected(self):
        document = self.changed()
        document["experiments"][0]["cross_version_best_merged"] = True
        self.assertTrue(any("best merging" in error for error in validate(document, "pilot")))

    def test_replays_and_legal_publication_are_mandatory(self):
        document = self.changed()
        document["experiments"][0]["independent_replays"] = 39
        document["experiments"][0]["invalid_published"] = 1
        errors = validate(document, "pilot")
        self.assertTrue(any("independent replay count" in error for error in errors))
        self.assertTrue(any("invalid published" in error for error in errors))

    def test_exploration_and_full_may_exceed_final_limit_but_adoption_cannot(self):
        pilot = self.changed()
        pilot["controls"]["entries"].extend(
            {"name": f"extra_{index}", "value": index + 1, "class": "other", "active": True}
            for index in range(7)
        )
        self.assertEqual(validate(pilot, "pilot"), [])

        document = self.completed()
        document["controls"]["entries"].extend(
            {"name": f"extra_{index}", "value": index + 1, "class": "other", "active": True}
            for index in range(7)
        )
        self.assertEqual(validate(document, "full"), [])
        self.assertTrue(any("nonexempt controls" in error for error in validate(document, "adopt")))

    def test_explicit_all_gates_cap_still_rejects_an_oversized_pilot(self):
        document = self.changed()
        document["policy"]["parameter_cap_scope"] = "all_gates"
        document["controls"]["entries"].extend(
            {"name": f"extra_{index}", "value": index + 1, "class": "other", "active": True}
            for index in range(7)
        )
        self.assertTrue(any("nonexempt controls" in error for error in validate(document, "pilot")))

    def test_exemption_requires_authorization_and_reason(self):
        document = self.completed()
        document["policy"]["exemptions"][0]["authorized"] = False
        document["policy"]["max_nonexempt_controls"] = 0
        errors = validate(document, "adopt")
        self.assertTrue(any("not explicitly authorized" in error for error in errors))
        self.assertTrue(any("nonexempt controls" in error for error in errors))

    def test_full_plan_requires_explicit_authorization(self):
        document = self.changed()
        full = copy.deepcopy(document["experiments"][0])
        full.update(id="full-demo-001", kind="full", stage="prepared", full_scale_authorized=False)
        document["experiments"].append(full)
        self.assertTrue(any("full-scale authorization" in error for error in validate(document, "full-plan")))

    def test_single_node_rule_is_enforced(self):
        document = self.changed()
        document["experiments"][0]["nodes_used"] = ["authorized-node-a", "authorized-node-b"]
        self.assertTrue(any("exactly one declared node" in error for error in validate(document, "pilot")))

    def test_full_plan_can_pass_with_an_audited_pilot_and_explicit_authorization(self):
        document = self.changed()
        full = copy.deepcopy(document["experiments"][0])
        full.update(id="full-demo-001", kind="full", stage="prepared", full_scale_authorized=True)
        document["experiments"].append(full)
        self.assertEqual(validate(document, "full-plan"), [])

    def test_completed_record_passes_full_adoption_publication_and_closure(self):
        document = self.completed()
        for gate in ("full", "adopt", "publish", "close"):
            with self.subTest(gate=gate):
                self.assertEqual(validate(document, gate), [])

    def test_full_run_cannot_use_an_unauthorized_node(self):
        document = self.completed()
        document["experiments"][0]["node"] = "unauthorized-node"
        document["experiments"][0]["nodes_used"] = ["unauthorized-node"]
        self.assertTrue(any("not authorized for full runs" in error for error in validate(document, "full")))

    def test_adopted_candidate_must_match_the_full_candidate(self):
        document = self.completed()
        document["decisions"]["candidate"] = "another-version"
        self.assertTrue(any("does not match" in error for error in validate(document, "adopt")))

    def test_publication_rejects_global_first_claims(self):
        document = self.completed()
        document["claims"]["global_first_claim"] = True
        self.assertTrue(any("global-first" in error for error in validate(document, "publish")))

    def test_closure_rejects_active_jobs(self):
        document = self.completed()
        document["closure"]["active_jobs"] = 1
        self.assertTrue(any("active jobs remain" in error for error in validate(document, "close")))

    def test_protocol_must_be_frozen_before_results(self):
        document = self.changed()
        document["experiments"][0]["protocol_frozen_before_results"] = False
        self.assertTrue(any("protocol_frozen_before_results" in error for error in validate(document, "pilot")))

    def test_malformed_nested_records_return_errors_instead_of_crashing(self):
        document = self.changed()
        for key in ("policy", "controls", "experiments", "decisions", "claims", "closure"):
            document[key] = None
        for gate in ("pilot", "publish", "close"):
            with self.subTest(gate=gate):
                self.assertTrue(validate(document, gate))

    def test_cli_returns_one_for_a_failed_gate(self):
        self.assertEqual(main([str(ROOT / "examples/experiment.example.json"), "--gate", "full"]), 1)


if __name__ == "__main__":
    unittest.main()
