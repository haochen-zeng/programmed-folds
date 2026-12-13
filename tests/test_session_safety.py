import unittest

from tools.paths import CANONICAL, ROOT, SIMULATION_3DM
from tools.session_safety import validate_session_paths


class SessionSafetyTests(unittest.TestCase):
    def test_allows_unnamed_runtime_documents(self):
        validate_session_paths("", "")

    def test_allows_canonical_definition(self):
        validate_session_paths("", str(CANONICAL))

    def test_rejects_named_rhino_document(self):
        with self.assertRaisesRegex(RuntimeError, "source Rhino document"):
            validate_session_paths(str(SIMULATION_3DM), "")

    def test_rejects_unrelated_definition(self):
        with self.assertRaisesRegex(RuntimeError, "source Grasshopper definition"):
            validate_session_paths("", str(ROOT / "Example.gh"))

    def test_rejects_non_canonical_definition(self):
        with self.assertRaisesRegex(RuntimeError, "source Grasshopper definition"):
            validate_session_paths("", str(ROOT / "Other Definition.gh"))


if __name__ == "__main__":
    unittest.main()
