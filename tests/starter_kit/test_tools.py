"""Offline regression tests for starter-kit validation and safe installation."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from validate_starter_kit import check, load_manifest, safe_path  # noqa: E402
from install_into_repo import apply_plan, plan_install  # noqa: E402


class KitTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.kit = self.base / 'kit'
        self.kit.mkdir()
        for relative in load_manifest(ROOT)['required_paths']:
            target = self.kit / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, target)

    def edit(self, relative: str, text: str) -> None:
        (self.kit / relative).write_text(text, encoding='utf-8')

    def assert_error(self, fragment: str) -> None:
        self.assertTrue(any(fragment in item for item in check(self.kit)), check(self.kit))

    def test_valid_kit(self) -> None:
        self.assertEqual(check(self.kit), [])

    def test_missing_required_file(self) -> None:
        (self.kit / 'docs/ARCHITECTURE.md').unlink()
        self.assert_error('required file missing')

    def test_invalid_json(self) -> None:
        self.edit('.claude/settings.json', '{invalid}\n')
        self.assert_error('invalid JSON')

    def test_broken_local_link(self) -> None:
        self.edit('README.md', '# Test\n\n[missing](does-not-exist.md)\n')
        self.assert_error('broken local file link')

    def test_external_links_not_fetched(self) -> None:
        self.edit('README.md', '# Test\n\n[external](https://example.invalid/no-network)\n')
        self.assertEqual(check(self.kit), [])

    def test_unknown_agent_skill(self) -> None:
        path = self.kit / '.claude/agents/backend-developer.md'
        self.edit(str(path.relative_to(self.kit)), path.read_text().replace('  - django-api', '  - nonexistent-skill'))
        self.assert_error('unknown skill')

    def test_bad_skill_name(self) -> None:
        path = self.kit / '.claude/skills/django-api/SKILL.md'
        self.edit(str(path.relative_to(self.kit)), path.read_text().replace('name: django-api', 'name: incorrect-name'))
        self.assert_error('skill name must match directory')

    def test_missing_frontmatter(self) -> None:
        self.edit('.claude/skills/django-api/SKILL.md', '# No frontmatter\n')
        self.assert_error('missing YAML frontmatter')

    def test_reviewer_is_read_only(self) -> None:
        path = self.kit / '.claude/agents/code-reviewer.md'
        self.edit(str(path.relative_to(self.kit)), path.read_text().replace('tools: Read,', 'tools: Bash, Read,'))
        self.assert_error('reviewer must remain read-only')

    def test_empty_secret_fields(self) -> None:
        path = self.kit / '.env.example'
        self.edit('.env.example', path.read_text().replace('DJANGO_SECRET_KEY=\n', 'DJANGO_SECRET_KEY=not-a-real-secret\n'))
        self.assert_error('must remain empty')

    def test_bypass_permissions_rejected(self) -> None:
        self.edit('.claude/settings.json', json.dumps({'permissions': {'defaultMode': 'bypassPermissions'}}) + '\n')
        self.assert_error('bypassPermissions is prohibited')

    def test_unpinned_action_rejected(self) -> None:
        path = self.kit / '.github/workflows/starter-kit.yml'
        # Match any pinned commit so that action updates do not break this test.
        text, count = re.subn(r'(uses:\s*[^\s@]+@)[0-9a-f]{40}\b', r'\g<1>v6', path.read_text())
        self.assertGreater(count, 0, 'workflow contains no commit-pinned action')
        self.edit(str(path.relative_to(self.kit)), text)
        self.assert_error('action is not commit-pinned')

    def test_traversal_rejected(self) -> None:
        for value in ('../secret', '/etc/passwd', '.git/config', '..\\secret'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                safe_path(self.kit, value)

    def test_duplicate_manifest_path(self) -> None:
        data = load_manifest(self.kit)
        data['required_paths'].append('README.md')
        self.edit('starter-kit.manifest.json', json.dumps(data) + '\n')
        self.assert_error('Duplicate manifest paths')


@unittest.skipUnless(shutil.which('git'), 'Git is required for local installer tests')
class InstallerTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / 'repo'
        subprocess.run(['git', 'init', '-b', 'main', str(self.repo)], check=True, capture_output=True)
        self.git('remote', 'add', 'origin', 'https://github.com/maikksmt/Datenstream.git')

    def git(self, *args: str) -> None:
        subprocess.run(['git', '-C', str(self.repo), *args], check=True, capture_output=True)

    def commit(self) -> None:
        self.git('add', '.')
        self.git('-c', 'user.name=Kit Test', '-c', 'user.email=kit-test@example.invalid', 'commit', '-m', 'test fixture')

    def test_dry_run_changes_nothing(self) -> None:
        plan = plan_install(ROOT, self.repo)
        self.assertGreater(len(plan), 0)
        self.assertFalse((self.repo / 'README.md').exists())
        self.assertEqual(list(self.repo.iterdir()), [self.repo / '.git'])

    def test_apply_and_repeat_on_clean_commit(self) -> None:
        plan = plan_install(ROOT, self.repo)
        apply_plan(plan)
        self.assertEqual(check(self.repo), [])
        self.commit()
        self.assertEqual(plan_install(ROOT, self.repo), [])

    def test_wrong_remote(self) -> None:
        self.git('remote', 'set-url', 'origin', 'https://github.com/example/other.git')
        with self.assertRaisesRegex(ValueError, 'origin must identify'):
            plan_install(ROOT, self.repo)
        self.assertFalse((self.repo / 'README.md').exists())

    def test_dirty_checkout(self) -> None:
        (self.repo / 'uncommitted.txt').write_text('keep me\n')
        with self.assertRaisesRegex(ValueError, 'not clean'):
            plan_install(ROOT, self.repo)
        self.assertEqual((self.repo / 'uncommitted.txt').read_text(), 'keep me\n')

    def test_existing_different_file(self) -> None:
        (self.repo / 'README.md').write_text('existing project\n')
        self.commit()
        with self.assertRaisesRegex(ValueError, 'Different existing files'):
            plan_install(ROOT, self.repo)
        self.assertEqual((self.repo / 'README.md').read_text(), 'existing project\n')

    def test_non_git_target(self) -> None:
        target = Path(self.temp.name) / 'empty'
        target.mkdir()
        with self.assertRaisesRegex(ValueError, 'existing Git checkout'):
            plan_install(ROOT, target)


if __name__ == '__main__':
    unittest.main()
