import unittest
from unittest import mock

import kindle_manager
from kindle_device import KindleDocument


class KindleManagerApiTests(unittest.TestCase):
    def test_documents_api_returns_named_kindle_documents(self):
        document = KindleDocument(
            "Useful Article", "Useful Article.epub", "Opening paragraph"
        )
        with (
            mock.patch.object(
                kindle_manager.kindle_device, "is_kindle_connected", return_value=True
            ),
            mock.patch.object(
                kindle_manager.kindle_device,
                "list_kindle_documents",
                return_value=[document],
            ),
        ):
            response = kindle_manager.KINDLE_MANAGER_APP.test_client().get(
                "/api/documents"
            )

        self.assertEqual(200, response.status_code)
        self.assertEqual(
            {
                "connected": True,
                "documents": [
                    {
                        "title": "Useful Article",
                        "filename": "Useful Article.epub",
                        "snippet": "Opening paragraph",
                    }
                ],
            },
            response.get_json(),
        )


if __name__ == "__main__":
    unittest.main()
