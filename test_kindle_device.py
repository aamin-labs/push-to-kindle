import tempfile
import unittest
from pathlib import Path
from unittest import mock

import kindle_device


class KindleDeviceDocumentsTests(unittest.TestCase):
    def test_list_kindle_documents_excludes_books_and_adds_saved_snippets(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            documents_dir = Path(temp_dir) / "documents"
            documents_dir.mkdir()
            (
                documents_dir / "Useful Article_personal_ABCDEFGHIJKLMNOPQRSTUVWX.epub"
            ).touch()
            (documents_dir / "Purchased Book_B123456789.azw3").touch()
            snippets_path = Path(temp_dir) / "kindle-snippets.json"
            snippets_path.write_text(
                '{"Useful Article": "Opening paragraph"}', encoding="utf-8"
            )

            with (
                mock.patch.object(kindle_device, "DOCUMENTS_DIR", documents_dir),
                mock.patch.object(kindle_device, "SNIPPETS_PATH", snippets_path),
            ):
                documents = kindle_device.list_kindle_documents()

        self.assertEqual(
            documents,
            [
                kindle_device.KindleDocument(
                    title="Useful Article",
                    filename="Useful Article_personal_ABCDEFGHIJKLMNOPQRSTUVWX.epub",
                    snippet="Opening paragraph",
                )
            ],
        )


if __name__ == "__main__":
    unittest.main()
