import unittest
from unittest.mock import patch

from ci_scope import scope


class ComponentSelection(unittest.TestCase):
    def assert_jobs(self, paths, expected, *, clients=True, manual=False):
        with patch("ci_scope.Path.is_dir", return_value=clients):
            selected = scope(paths, manual=manual)
        self.assertEqual({job for job, active in selected.items() if active}, set(expected))

    def test_changed_components(self):
        candidate = {"test", "infrastructure", "studio", "iphone", "candidate"}
        release = candidate | {"release"}
        for paths, expected in [
            (["README.md", "backend/cases/app/README.MD", "deploy/README.md", "frontend/README.md"], set()),
            (["frontend/src/main.tsx", "ios/README.md"], {"studio"}),
            (["frontend-case-studio/src/app/page.tsx"], release),
            (["deploy/Caddyfile"], release),
            (["deploy/production-live.env"], release),
            (["deploy/studio-candidate-smoke.sh"], candidate),
            (["frontend-case-studio/tests/service/lesson.spec.ts"], candidate),
            (["frontend-case-studio/tests/e2e/navigation.spec.ts"], {"studio"}),
            (["ios/Avelius.xcodeproj/project.pbxproj"], {"iphone"}),
            (["design/assets/icon.png"], {"studio", "iphone"}),
            (["backend/contracts/avelius_contracts/models.py"], release | {"studio", "iphone"}),
            (["backend/encounters/uv.lock", "frontend/src/main.tsx"], release | {"studio"}),
            (["backend/cases/tests/test_access.py"], {"test"}),
            (["backend/postgres/init.sql"], release),
            (["deploy/verify_serving.py"], release),
            (["deploy/fixture.compose.yaml"], release),
            (["deploy/budget.yaml", "deploy/publish-api.sh"], {"infrastructure"}),
            (["deploy/initialize_database.py"], {"infrastructure", "test"}),
            (["deploy/activate-api.sh"], release),
            ([".github/workflows/ci.yml"], candidate),
        ]:
            with self.subTest(paths=paths):
                self.assert_jobs(paths, expected)

    def test_manual_and_projects_present_in_revision(self):
        self.assert_jobs([], {"test", "infrastructure", "release", "studio", "iphone", "candidate"}, manual=True)
        self.assert_jobs([], {"test", "infrastructure", "release"}, manual=True, clients=False)
        self.assert_jobs(["backend/contracts/pyproject.toml"], {"test", "infrastructure", "release"}, clients=False)
