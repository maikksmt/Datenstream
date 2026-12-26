#!/usr/bin/env python3
"""Validate this starter kit using only Python's standard library.

This is a repository-convention check, not a complete Claude Code/YAML schema
validator. It performs no network, application, or deployment operations.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import unquote, urlsplit

MANIFEST = 'starter-kit.manifest.json'
FRONTMATTER = re.compile(r'\A---\n(.*?)\n---(?:\n|$)', re.S)
FENCE = re.compile(r'^(```|~~~)[^\n]*\n.*?^\1[ \t]*$', re.M | re.S)
LINK = re.compile(r'(?<!!)\[[^\]\n]+\]\(([^)\n]+)\)')
NAME = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')


def safe_path(root: Path, relative: str) -> Path:
    """Resolve a manifest path without allowing traversal or .git access."""
    if not isinstance(relative, str) or not relative or '\\' in relative:
        raise ValueError(f'Invalid manifest path: {relative!r}')
    p = PurePosixPath(relative)
    if p.is_absolute() or any(part in ('..', '.git') for part in p.parts):
        raise ValueError(f'Unsafe manifest path: {relative!r}')
    result = root.joinpath(*p.parts)
    if not result.resolve().is_relative_to(root.resolve()):
        raise ValueError(f'Path escapes repository: {relative!r}')
    return result


def load_manifest(root: Path) -> dict:
    data = json.loads((root / MANIFEST).read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('schema_version') != 1:
        raise ValueError('Unsupported or invalid manifest schema')
    paths = data.get('required_paths')
    if not isinstance(paths, list) or not paths:
        raise ValueError('Manifest required_paths must be a non-empty list')
    if not all(isinstance(item, str) for item in paths):
        raise ValueError('All manifest paths must be strings')
    if len(paths) != len(set(paths)):
        raise ValueError('Duplicate manifest paths')
    if MANIFEST not in paths:
        raise ValueError('Manifest must include itself in required_paths')
    for item in paths:
        safe_path(root, item)
    return data


def frontmatter(text: str, relative: str, errors: list[str]) -> str | None:
    match = FRONTMATTER.match(text)
    if not match:
        errors.append(f'{relative}: missing YAML frontmatter')
        return None
    return match.group(1)


def check(root: Path) -> list[str]:
    root = root.resolve()
    errors: list[str] = []
    try:
        manifest = load_manifest(root)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [f'{MANIFEST}: {exc}']

    content: dict[str, str] = {}
    for relative in manifest['required_paths']:
        path = safe_path(root, relative)
        if not path.is_file():
            errors.append(f'{relative}: required file missing')
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except (OSError, UnicodeError) as exc:
            errors.append(f'{relative}: unreadable UTF-8 text: {exc}')
            continue
        content[relative] = text
        if not text.strip():
            errors.append(f'{relative}: empty file')
        if not text.endswith('\n'):
            errors.append(f'{relative}: final newline missing')
        if '\r' in text:
            errors.append(f'{relative}: CRLF/CR line endings; expected LF')
        if relative.endswith('.json'):
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                errors.append(f'{relative}: invalid JSON: {exc}')

    # File links only; headings, external links and code snippets are not checked.
    for relative, text in content.items():
        if not relative.endswith('.md'):
            continue
        for target in LINK.findall(FENCE.sub('', text)):
            target = target.strip().strip('<>').split(' ', 1)[0]
            parts = urlsplit(target)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            resolved = (root / relative).parent / unquote(parts.path)
            if not resolved.resolve().is_relative_to(root):
                errors.append(f'{relative}: local link escapes repository: {target}')
            elif not resolved.exists():
                errors.append(f'{relative}: broken local file link: {target}')

    skills: set[str] = set()
    for relative, text in content.items():
        if not relative.startswith('.claude/skills/') or not relative.endswith('/SKILL.md'):
            continue
        block = frontmatter(text, relative, errors)
        if block is None:
            continue
        match = re.search(r'^name:\s*([a-z0-9-]+)\s*$', block, re.M)
        expected = Path(relative).parent.name
        if not match or match.group(1) != expected or not NAME.fullmatch(expected):
            errors.append(f'{relative}: skill name must match directory')
        else:
            skills.add(match.group(1))
        if not re.search(r'^description:\s*\S.+$', block, re.M):
            errors.append(f'{relative}: one-line description required by kit convention')

    expected_skills = manifest.get('skills', [])
    if not isinstance(expected_skills, list) or set(expected_skills) != skills:
        errors.append('Manifest skills do not match available skill definitions')

    for relative, text in content.items():
        if not relative.startswith('.claude/agents/') or not relative.endswith('.md'):
            continue
        block = frontmatter(text, relative, errors)
        if block is None:
            continue
        expected = Path(relative).stem
        match = re.search(r'^name:\s*([a-z0-9-]+)\s*$', block, re.M)
        if not match or match.group(1) != expected:
            errors.append(f'{relative}: agent name must match filename')
        for skill in re.findall(r'^  - ([a-z0-9-]+)\s*$', block, re.M):
            if skill not in skills:
                errors.append(f'{relative}: unknown skill: {skill}')
        if not re.search(r'^tools:\s*\S.+$', block, re.M):
            errors.append(f'{relative}: explicit tools required')
        if expected == 'code-reviewer':
            tools = re.search(r'^tools:\s*(.+)$', block, re.M)
            if tools and set(map(str.strip, tools.group(1).split(','))) - {
                'Read', 'Glob', 'Grep', 'WebFetch', 'WebSearch'
            }:
                errors.append(f'{relative}: reviewer must remain read-only')

    settings_text = content.get('.claude/settings.json')
    if settings_text:
        try:
            settings = json.loads(settings_text)
            if not isinstance(settings, dict):
                errors.append('.claude/settings.json: object required')
            else:
                permissions = settings.get('permissions', {})
                if not isinstance(permissions, dict):
                    errors.append('.claude/settings.json: permissions must be an object')
                elif permissions.get('defaultMode') == 'bypassPermissions':
                    errors.append('.claude/settings.json: bypassPermissions is prohibited')
                elif any(rule in {'Bash', 'Bash(*)', 'Bash(* *)'} for rule in permissions.get('allow', [])):
                    errors.append('.claude/settings.json: unrestricted Bash allow is prohibited')
        except json.JSONDecodeError:
            pass  # The JSON failure has already been reported above.

    for line in content.get('.env.example', '').splitlines():
        if not line or line.lstrip().startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        if re.search(r'SECRET|PASSWORD|TOKEN|API_KEY', key) and value.strip():
            errors.append(f'.env.example: secret-like field {key} must remain empty')

    for relative, text in content.items():
        if relative.startswith('.github/workflows/'):
            for version in re.findall(r'uses:\s*[^\s@]+@([^\s#]+)', text):
                if not re.fullmatch(r'[0-9a-f]{40}', version):
                    errors.append(f'{relative}: action is not commit-pinned: {version}')
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = check(args.root)
    if errors:
        print('Starter-kit validation FAILED', file=sys.stderr)
        for error in errors:
            print(f'- {error}', file=sys.stderr)
        return 1
    count = len(load_manifest(args.root)['required_paths'])
    print(f'Starter-kit validation passed: {count} required files. Application not tested.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
