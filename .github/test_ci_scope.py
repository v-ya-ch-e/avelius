import unittest
from unittest.mock import patch

from ci_scope import image_key, scope


class ComponentSelection(unittest.TestCase):
    def test_changed_components(self):
        for paths, expected in (
            (["README.md", "backend/contracts/README.MD", "deploy/README.md"], set()),
            (["backend/cases/app/main.py"], {"test", "release"}),
            (["backend/encounters/tests/test_path_activity.py"], {"test"}),
            (["backend/contracts/avelius_contracts/v2.py"], {"test", "studio", "release"}),
            (["deploy/compose.yaml", "deploy/production-live.env"], {"test", "release"}),
            (["frontend-case-studio/src/app/layout.tsx"], {"test", "studio", "release"}),
            (["frontend-case-studio/src/app/layout.test.tsx"], {"studio"}),
            (["ios/Avelius/Session.swift"], {"iphone"}),
            (["frontend-case-studio/public/design/portraits/avatar-01-v1.webp"], {"test", "studio", "iphone", "release"}),
            (["deploy/activate-api.sh", ".github/workflows/ci.yml"], {"test"}),
        ):
            with self.subTest(paths=paths):
                self.assertEqual({k for k, enabled in scope(paths).items() if enabled}, expected)

    def test_image_keys_ignore_documentation_and_separate_changed_inputs(self):
        def key(entries):
            with patch("ci_scope.subprocess.check_output", return_value=b"\0".join(entries)):
                return image_key("frontend", "HEAD")
        file = b"100644 blob a\tfrontend-case-studio/src/page.tsx"
        self.assertEqual(key([file]), key([file, b"100644 blob b\tfrontend-case-studio/README.md"]))
        self.assertNotEqual(key([file]), key([file.replace(b"blob a", b"blob c")]))

    def test_manual(self):
        self.assertTrue(all(scope([], manual=True).values()))
