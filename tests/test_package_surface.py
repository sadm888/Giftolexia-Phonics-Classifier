from __future__ import annotations

import ast
import unittest
from pathlib import Path

import phonics_classifier
from phonics_classifier import alignment, providers


ROOT = Path(__file__).resolve().parents[1]


class PackageSurfaceTests(unittest.TestCase):
    def test_declared_public_exports_exist_and_are_unique(self) -> None:
        for module in (phonics_classifier, providers, alignment):
            with self.subTest(module=module.__name__):
                self.assertEqual(len(module.__all__), len(set(module.__all__)))
                self.assertTrue(all(hasattr(module, name) for name in module.__all__))

    def test_project_python_files_parse_with_python_310_grammar(self) -> None:
        directories = ("src", "examples", "planning", "tests")
        files = sorted(
            path
            for directory in directories
            for path in (ROOT / directory).rglob("*.py")
            if "__pycache__" not in path.parts
        )

        self.assertTrue(files)
        for path in files:
            with self.subTest(path=path.relative_to(ROOT)):
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))

    def test_project_metadata_declares_the_tested_python_floor(self) -> None:
        metadata = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('requires-python = ">=3.10"', metadata)


if __name__ == "__main__":
    unittest.main()
