import io
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from kindle_epub_conversion import convert_markdown_to_kindle_epub


@unittest.skipUnless(shutil.which("pandoc"), "pandoc is not installed")
class KindleEpubConversionTests(unittest.TestCase):
    def test_embedded_media_becomes_links_and_code_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "clip.mp4"
            clip.write_bytes(b"video-bytes")
            markdown = (
                f'Before\n\n<video src="{clip}" controls=""></video>\n\n'
                f'<video controls><source src="{clip}"></video>\n\n'
                f"![]({clip})\n\n"
                '```html\n<video src="sample.mp4"></video>\n```\n\nAfter\n'
            )
            payload = convert_markdown_to_kindle_epub("Clips", markdown)

        with zipfile.ZipFile(io.BytesIO(payload)) as epub:
            names = epub.namelist()
            text = "".join(
                epub.read(name).decode()
                for name in names
                if name.startswith("EPUB/text/ch")
            )
        self.assertFalse([name for name in names if "/media/" in name])
        self.assertEqual(3, text.count(">Watch video</a>"))
        self.assertEqual(3, text.count(f'href="{clip}"'))
        self.assertNotIn("<video", text)
        self.assertIn("sample.mp4", text)
        self.assertIn("After", text)


if __name__ == "__main__":
    unittest.main()
