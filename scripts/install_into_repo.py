#!/usr/bin/env python3
"""Safely copy this kit into the exact clean Datenstream checkout.

Default: dry run. No network, commits, pushes, credential lookup or deployment.
Existing different files are never overwritten. Python 3.11+ and Git required.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

from validate_starter_kit import check, load_manifest, safe_path

EXPECTED_REPOSITORY = 'maikksmt/Datenstream'
ALLOWED_ORIGINS = {
    f'https://github.com/{EXPECTED_REPOSITORY}.git',
    f'https://github.com/{EXPECTED_REPOSITORY}',
    f'git@github.com:{EXPECTED_REPOSITORY}.git',
    f'ssh://git@github.com/{EXPECTED_REPOSITORY}.git',
}


def git(target: Path, *args: str) -> str:
    result = subprocess.run(
        ['git', '-C', str(target), *args],
        capture_output=True, text=True, timeout=15, check=False,
    )
    if result.returncode:
        # Do not echo repository URLs or config output that might contain credentials.
        raise ValueError(f'Git check failed: {args[0]} (exit {result.returncode})')
    return result.stdout.strip()


def plan_install(source: Path, target: Path) -> list[tuple[Path, Path]]:
    source, target = source.resolve(), target.resolve()
    errors = check(source)
    if errors:
        raise ValueError('Source kit validation failed:\n' + '\n'.join(errors))
    if not target.is_dir() or not (target / '.git').exists():
        raise ValueError('Target must be the root of an existing Git checkout')
    if Path(git(target, 'rev-parse', '--show-toplevel')).resolve() != target:
        raise ValueError('Target is not the Git repository root')
    if git(target, 'config', '--get', 'remote.origin.url').rstrip('/') not in ALLOWED_ORIGINS:
        raise ValueError(f'origin must identify {EXPECTED_REPOSITORY}; no files copied')
    if git(target, 'status', '--porcelain', '--untracked-files=all'):
        raise ValueError('Target working tree is not clean; inspect changes first')

    manifest = load_manifest(source)
    if manifest.get('repository') != EXPECTED_REPOSITORY:
        raise ValueError('Source kit targets a different repository')
    plan: list[tuple[Path, Path]] = []
    conflicts: list[str] = []
    for relative in manifest['required_paths']:
        src, dst = safe_path(source, relative), safe_path(target, relative)
        current = dst
        while current != target:
            if current.is_symlink():
                raise ValueError(f'Symlink in destination path: {relative}')
            current = current.parent
        if dst.exists():
            if not dst.is_file() or dst.read_bytes() != src.read_bytes():
                conflicts.append(relative)
        else:
            plan.append((src, dst))
    if conflicts:
        raise ValueError('Different existing files; merge manually:\n' + '\n'.join(conflicts))
    return plan


def apply_plan(plan: list[tuple[Path, Path]]) -> None:
    for src, dst in plan:
        dst.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive create avoids overwriting a file created since preflight.
        with dst.open('xb') as handle:
            handle.write(src.read_bytes())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path, help='Root of the clean Datenstream Git checkout')
    parser.add_argument('--apply', action='store_true', help='Copy files; default is dry run')
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    try:
        plan = plan_install(source, args.target)
        for _, dst in plan:
            print(dst.relative_to(args.target.resolve()))
        if not args.apply:
            print(f'DRY RUN: {len(plan)} files would be copied. Nothing changed.')
            print('Review the list, then repeat with --apply.')
            return 0
        apply_plan(plan)
        print(f'Copied {len(plan)} files. No commit or push was performed.')
        print('Review git status, run kit checks, then commit/push explicitly.')
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'Install stopped: {exc}', file=sys.stderr)
        print('No automatic commit, push or rollback was performed.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
