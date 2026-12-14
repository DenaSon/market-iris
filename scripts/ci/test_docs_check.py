import tempfile
import unittest
from pathlib import Path

from docs_check import check_document, targets


class DocsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / "docs").mkdir()
        (self.root / "docs" / "guide.md").write_text("# Guide", encoding="utf-8")
        (self.root / "file name.md").write_text("# File", encoding="utf-8")
        self.file = self.root / "docs" / "guide.md"

    def test_local_and_root_paths(self):
        self.assertEqual(check_document(self.root, self.file, "[a](guide.md) [b](/docs/guide.md)"), [])

    def test_relative_percent_encoded_path_and_fragment(self):
        self.assertEqual(check_document(self.root, self.file, "[x](../file%20name.md#title)"), [])

    def test_missing_file(self):
        self.assertTrue(check_document(self.root, self.file, "[missing](missing.md)"))

    def test_external_and_heading_links_not_crawled(self):
        self.assertEqual(check_document(self.root, self.file, "[a](https://example.invalid/x) [b](#heading) [c](mailto:a@example.invalid)"), [])

    def test_reference_definition(self):
        self.assertEqual(check_document(self.root, self.file, "[a][doc]\n[doc]: guide.md"), [])
        self.assertTrue(check_document(self.root, self.file, "[doc]: missing.md"))

    def test_fenced_code_and_inline_code_ignored(self):
        mark = chr(96)
        text = f"{mark * 3}\n[x](missing.md)\n{mark * 3}\n{mark}[x](missing.md){mark}\n[good](guide.md)"
        self.assertEqual(check_document(self.root, self.file, text), [])

    def test_angle_path(self):
        self.assertEqual(check_document(self.root, self.file, "[file](<../file name.md>)"), [])

    def test_outside_repository_rejected(self):
        self.assertTrue(check_document(self.root, self.file, "[bad](../../../outside)"))

    def test_empty_document(self):
        self.assertTrue(check_document(self.root, self.file, "  \n"))


if __name__ == "__main__":
    unittest.main()
