import copy
import unittest

from tools.verify_definitions import (
    EXPECTED_GROUPS,
    REQUIRED_REPORT_KEYS,
    validate_report,
)


class VerificationContractTests(unittest.TestCase):
    def valid_report(self):
        return {
            "mountain_count": 16,
            "valley_count": 7,
            "mountain_length_mm": 724.0773439350247,
            "valley_length_mm": 448.0,
            "bounds_mm": [0.0, 0.0, 64.0, 64.0],
            "solver_errors": [],
            "has_crane": False,
            "groups": list(EXPECTED_GROUPS),
            "nicknames": ["Pattern", "Registration Style"],
            "selector_names": ["Yoshimura", "Waterbomb", "Miura", "Kresling"],
            "selector_values": ["{0}", "{1}", "{2}", "{3}"],
            "sequence_options": ["Off", "Fold order"],
            "registration_options": ["Corner L", "Cross", "Circle"],
            "simulation": {},
            "fabrication": {},
            "distribution": {},
            "validation": {},
            "sheet_preparation": {
                "report": "SHEET PREPARATION\nFold IDs: 1 (1 M, 0 V)",
            },
            "material_profiles": {},
            "nesting": {},
            "two_sided": {},
        }

    def test_canonical_group_contract_is_exact(self):
        self.assertEqual(
            EXPECTED_GROUPS,
            [
                "A Pattern Library",
                "B Pattern Selection",
                "C Pattern Transformation",
                "D Pattern Distribution",
                "F Geometric Validation",
                "G Intersection Processing",
                "J Sheet Layout",
                "H Simulation Output",
                "I Fabrication Output",
                "K Sheet Preparation",
                "M Material Profiles",
                "N Border Nesting",
                "Q Two-Sided Fabrication",
                "USER SETTINGS",
                "TWO-SIDED OUTPUT",
                "RENDERING",
            ],
        )

    def test_required_report_keys_are_enforced(self):
        report = self.valid_report()
        self.assertTrue(REQUIRED_REPORT_KEYS.issubset(report))
        validate_report(report)

        broken = copy.deepcopy(report)
        del broken["valley_length_mm"]
        with self.assertRaisesRegex(AssertionError, "valley_length_mm"):
            validate_report(broken)

    def test_mismatched_group_contract_fails(self):
        report = self.valid_report()
        report["groups"] = report["groups"][:-1]
        with self.assertRaisesRegex(AssertionError, "group"):
            validate_report(report)

    def test_crane_or_solver_errors_fail_validation(self):
        report = self.valid_report()
        report["has_crane"] = True
        with self.assertRaisesRegex(AssertionError, "Crane"):
            validate_report(report)

        report = self.valid_report()
        report["solver_errors"] = ["Component failed"]
        with self.assertRaisesRegex(AssertionError, "solver"):
            validate_report(report)

    def test_section_objects_are_rejected(self):
        report = self.valid_report()
        report["nicknames"].append("Section Mode")
        with self.assertRaisesRegex(AssertionError, "Section Mode"):
            validate_report(report)

    def test_sequence_options_must_be_off_or_fold(self):
        report = self.valid_report()
        report["sequence_options"] = ["Off", "Section order", "Fold order"]
        with self.assertRaisesRegex(AssertionError, "Sequence options"):
            validate_report(report)

    def test_preparation_report_must_not_contain_sections(self):
        report = self.valid_report()
        report["sheet_preparation"]["report"] += "\nSections: 1 (1 x 1)"
        with self.assertRaisesRegex(AssertionError, "section output"):
            validate_report(report)


if __name__ == "__main__":
    unittest.main()
