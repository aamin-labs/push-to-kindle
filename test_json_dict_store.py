import tempfile
import unittest
from pathlib import Path

from json_dict_store import JsonDictStore


class JsonDictStoreTests(unittest.TestCase):
    def test_load_json_dict_returns_empty_for_missing_invalid_or_non_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            self.assertEqual({}, JsonDictStore().load_json_dict(path))
            for content in ("{broken", "[]", "null", '"text"'):
                with self.subTest(content=content):
                    path.write_text(content, encoding="utf-8")
                    self.assertEqual({}, JsonDictStore().load_json_dict(path))

    def test_update_json_dict_preserves_existing_keys(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            store = JsonDictStore()
            store.save_json_dict(path, {"existing": "value"})

            store.update_json_dict(path, "new", "value")

            self.assertEqual(
                {"existing": "value", "new": "value"},
                store.load_json_dict(path),
            )


if __name__ == "__main__":
    unittest.main()
