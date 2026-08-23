import tempfile
import unittest
from pathlib import Path

from bear_callback_client import BearNoteId
from json_dict_store import JsonDictStore
from kindle_highlight_sync import (
    KindleClippingHighlight,
    KindleHighlightSyncService,
    apply_kindle_highlights_to_bear_note,
    match_bear_note_id_for_kindle_title,
    parse_kindle_clippings,
)


class FakeBearClient:
    def __init__(self, note_body="Alpha Beta Gamma Delta"):
        self.note_body = note_body
        self.opened = []
        self.replaced = []
        self.created = []

    def open_bear_note(self, note_id: BearNoteId):
        self.opened.append(note_id)
        return {"note": self.note_body}

    def replace_bear_note_text(self, note_id: BearNoteId, *, text: str):
        self.replaced.append((note_id, text))

    def create_bear_note(self, *, title: str, text: str, tags: str):
        self.created.append((title, text, tags))
        return {"identifier": f"note-{len(self.created)}"}


class FailingBearClient(FakeBearClient):
    def open_bear_note(self, note_id: BearNoteId):
        raise OSError("Bear unavailable")


class KindleHighlightSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.json_store = JsonDictStore()
        self.bear_map_path = Path(self.tmpdir.name) / "bear-map.json"
        self.seen_log_path = Path(self.tmpdir.name) / "seen.json"

    def write_clippings(self, text: str) -> Path:
        path = Path(self.tmpdir.name) / "My Clippings.txt"
        path.write_text(text, encoding="utf-8")
        return path

    def test_parse_match_and_apply_have_domain_specific_results(self):
        clippings_path = self.write_clippings(
            "My &amp; Article\n"
            "- Your Highlight | Location 42 | Added on Tuesday, April 1, 2026\n"
            "\n"
            "Alpha   Beta\n"
            "==========\n"
        )

        parsed = parse_kindle_clippings(clippings_path)
        note_id = match_bear_note_id_for_kindle_title(
            kindle_title="my & article",
            bear_note_ids_by_title={"My &amp; Article": BearNoteId("note-1")},
        )
        updated_text, unmatched = apply_kindle_highlights_to_bear_note(
            note_text="Intro Alpha\nBeta Outro",
            highlights=parsed["My &amp; Article"],
        )

        self.assertEqual(BearNoteId("note-1"), note_id)
        self.assertIn("==Alpha\nBeta==", updated_text)
        self.assertEqual([], unmatched)
        self.assertIsInstance(parsed["My &amp; Article"][0], KindleClippingHighlight)

    def test_clipping_read_errors_have_searchable_prefix(self):
        missing_path = Path(self.tmpdir.name) / "missing.txt"

        with self.assertRaisesRegex(RuntimeError, "^Kindle clipping parse failed:"):
            parse_kindle_clippings(missing_path)

    def test_bear_failures_have_searchable_sync_prefix(self):
        self.json_store.save_json_dict(self.bear_map_path, {"My Article": "note-1"})
        service = KindleHighlightSyncService(
            bear_client=FailingBearClient(),
            json_store=self.json_store,
            bear_map_path=self.bear_map_path,
            seen_log_path=self.seen_log_path,
        )
        clippings_path = self.write_clippings(
            "My Article\n"
            "- Your Highlight | Location 42 | Added on Tuesday, April 1, 2026\n"
            "\n"
            "Alpha Beta\n"
            "==========\n"
        )

        with self.assertRaisesRegex(
            RuntimeError, "^Kindle highlight sync Bear note fetch failed:"
        ):
            service.synchronize_kindle_highlights(clippings_path)

    def test_sync_updates_existing_note_and_persists_seen_hashes(self):
        self.json_store.save_json_dict(self.bear_map_path, {"My Article": "note-1"})
        bear = FakeBearClient(note_body="Intro Alpha Beta Gamma Delta Outro")
        service = KindleHighlightSyncService(
            bear_client=bear,
            json_store=self.json_store,
            bear_map_path=self.bear_map_path,
            seen_log_path=self.seen_log_path,
        )
        clippings_path = self.write_clippings(
            "My Article\n"
            "- Your Highlight on page 1 | Location 42-43 | Added on Tuesday, April 1, 2026 10:00:00 AM\n"
            "\n"
            "Alpha Beta Gamma Delta\n"
            "==========\n"
        )

        result = service.synchronize_kindle_highlights(clippings_path, dry_run=False)

        self.assertEqual(1, result.total_new)
        self.assertEqual(1, result.updated_notes)
        self.assertEqual(0, result.created_notes)
        self.assertEqual(["note-1"], bear.opened)
        self.assertEqual(1, len(bear.replaced))
        self.assertIn("==Alpha Beta Gamma Delta==", bear.replaced[0][1])
        self.assertEqual(1, len(self.json_store.load_json_dict(self.seen_log_path)))

    def test_sync_creates_fallback_note_for_unmatched_title(self):
        bear = FakeBearClient()
        service = KindleHighlightSyncService(
            bear_client=bear,
            json_store=self.json_store,
            bear_map_path=self.bear_map_path,
            seen_log_path=self.seen_log_path,
        )
        clippings_path = self.write_clippings(
            "Unknown Article\n"
            "- Your Highlight on page 1 | Location 9 | Added on Tuesday, April 1, 2026 10:00:00 AM\n"
            "\n"
            "Standalone quote\n"
            "==========\n"
        )

        result = service.synchronize_kindle_highlights(clippings_path, dry_run=False)

        self.assertEqual(1, result.created_notes)
        self.assertEqual(0, result.updated_notes)
        self.assertEqual(1, len(bear.created))
        self.assertIn("Standalone quote", bear.created[0][1])

    def test_dry_run_reports_without_mutating(self):
        self.json_store.save_json_dict(self.bear_map_path, {"My Article": "note-1"})
        bear = FakeBearClient()
        service = KindleHighlightSyncService(
            bear_client=bear,
            json_store=self.json_store,
            bear_map_path=self.bear_map_path,
            seen_log_path=self.seen_log_path,
        )
        clippings_path = self.write_clippings(
            "My Article\n"
            "- Your Highlight on page 1 | Location 42 | Added on Tuesday, April 1, 2026 10:00:00 AM\n"
            "\n"
            "Preview text\n"
            "==========\n"
        )

        result = service.synchronize_kindle_highlights(clippings_path, dry_run=True)

        self.assertEqual(1, result.total_new)
        self.assertEqual([], bear.replaced)
        self.assertEqual([], bear.created)
        self.assertEqual({}, self.json_store.load_json_dict(self.seen_log_path))
        self.assertTrue(any("Dry run:" in message for message in result.messages))


if __name__ == "__main__":
    unittest.main()
