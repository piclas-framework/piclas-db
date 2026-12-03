# ==================================================================================================================================
# Copyright (c) 2026 Stephen Copplestone and the piclas-db contributors (see CONTRIBUTORS.md)
#
# This file is part of piclas-db (github.com/piclas-framework/piclas-db). piclas-db is free software: you can redistribute it and/or
# modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version.
#
# piclas-db is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty
# of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License v3.0 for more details.
#
# You should have received a copy of the GNU General Public License along with piclas-db. If not, see <https://www.gnu.org/licenses/>.
# ==================================================================================================================================
# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import argparse
from typing import Optional
import pathlib

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db import git, wanted
from piclas_db.common.style import command_line
from piclas_db.store import META_SUFFIX, Store
# ==================================================================================================================================


def commit_pending(store: Store) -> int:
    """Commit store files that are not committed yet (e.g. an import whose commit failed), only verified files and their meta, and
    changed or new files under notes/ (the runbook fill-store.md, findings.md)"""
    if not store.is_repository:
        print('ERROR: the store is not a clone of a private repository')
        return 1
    changed = {line.split(maxsplit=1)[1].strip('"') for line in git.changes(store.root)}  # 'XY path' (the first line may lose its blank)
    if not changed:
        print('Nothing to commit: the clone has no uncommitted changes')
        return 0
    files: list[pathlib.Path] = []
    problems = {problem.split(':', 1)[0] for problem in store.verify()}  # changed or missing originals are never committed
    for entry in store.entries():
        meta = entry.path.with_name(entry.path.name + META_SUFFIX)
        pending = [path for path in (entry.path, meta) if str(path.relative_to(store.root)) in changed or any(str(path.relative_to(store.root)).startswith(item.rstrip('/') + '/') for item in changed)]
        if pending and entry.relative not in problems:
            files.extend(pending)
    notes = sorted(
        str(path.relative_to(store.root))
        for item in changed
        if item.startswith('notes/')
        for path in ([store.root / item] if (store.root / item).is_file() else sorted((store.root / item).rglob('*')))  # a new notes/: a directory
        if path.is_file()
    )  # the runbook fill-store.md, findings.md
    files.extend(store.root / item for item in notes)
    if not files:
        print('No store files among the uncommitted changes; they are not from piclas-db (git -C <store> status):')
        for item in sorted(changed)[:10]:
            print(f'    {item}')
        return 1
    message = f'Add {len(files) - len(notes)} file(s) of the store that were not committed' if len(files) > len(notes) else 'Update notes'
    if notes and len(files) > len(notes):
        message += f'; update {", ".join(notes)}'
    elif notes:
        message += f': {", ".join(notes)}'
    git.commit(store.root, files, message)
    print(f'Committed {len(files)} file(s)' + (f' (notes: {", ".join(notes)})' if notes else ''))
    print(command_line('piclas-db push', 'the commits into the private repository', indent=2))
    rest = git.changes(store.root)
    if rest:
        print(f'Still uncommitted (not store files): {len(rest)}; see git -C {store.root} status')
    return 0


def check(store: Store, remove: Optional[list[str]]) -> int:
    """store --check: redundant LXCat files and conflicts; store --remove: remove files that are redundant (and only those)"""
    from piclas_db.common.style import marked, styled  # noqa: PLC0415
    from piclas_db.lxcat_overlap import redundant  # noqa: PLC0415

    files, conflicts = redundant(store)
    if remove:
        removable = {str(item.entry.relative): item for item in files}
        unknown = [name for name in remove if name not in removable]
        if unknown:
            print(marked(f'not removed: {", ".join(unknown)}: not a redundant file (piclas-db store --check lists them)', 'error'))
            return 1
        paths = []
        for name in remove:
            entry = removable[name].entry
            meta = entry.path.with_name(entry.path.name + META_SUFFIX)
            entry.path.unlink()
            meta.unlink()
            paths += [entry.path, meta]
            print(marked(f'removed {name} (all its processes are in {", ".join(removable[name].covered_by)})', 'ok'))
        store.write_index()
        if store.is_repository:
            git.commit(store.root, paths, f'Remove redundant LXCat download(s): {", ".join(remove)}')
            print(command_line('piclas-db push', 'the removal into the private repository', indent=2))
        return 0
    for item in files:
        print(marked(f'redundant  {item.entry.relative}: all processes also in {", ".join(item.covered_by)}', 'check'))
    for conflict in conflicts:
        print(marked(f'conflict   {conflict}', 'error'))
    if not files and not conflicts:
        print(marked('no redundant LXCat files, no conflicts', 'ok'))
    if files:
        print(styled('  remove them (the files they are in stay; builds use each process once anyway):', 'quiet'))
        print(command_line(f'piclas-db store --remove {" ".join(str(item.entry.relative) for item in files)}', 'removes these files (only redundant ones can be removed)'))
    if conflicts:
        print(styled('  a conflict stops every build that uses the process: find out which download is right (LXCat time machine), and', 'quiet'))
        print(styled('  pin the right file in the recipe with @sha256', 'quiet'))
    return 1 if conflicts else 0


def run(args: argparse.Namespace) -> int:
    """List the local store, or verify that every file still matches its sha256"""
    store = Store(args.store)
    entries = store.entries()
    if store.is_repository and entries:
        store.write_index()  # also stops tracking an index.yaml that was committed by hand
    print(f'Store: {store.root} ({len(entries)} file(s))' + ('' if store.root.is_dir() else ': does not exist yet (created by the first import)'))
    if args.commit:
        return commit_pending(store)
    if store.is_repository:
        changed = git.changes(store.root)
        if changed:
            # e.g. a file copied into the store whose commit failed, or a file changed by hand: git pull refuses to work then
            print(f'  {len(changed)} uncommitted change(s) in the clone of the private repository:')
            for line in changed[:10]:
                print(f'    {line}')
            print(command_line('piclas-db store --commit', 'commits files that belong in the store and your notes (notes/)'))
            print(command_line('git -C <store> status', 'anything else: look at it and remove it'))
    if args.check or args.remove:
        return check(store, args.remove)
    if args.verify:
        problems = store.verify()
        for problem in problems:
            print(f'  ERROR {problem}')
        print(f'{len(entries) - len(problems)} of {len(entries)} file(s) verified')
        return 1 if problems else 0
    for entry in entries:
        meta = entry.meta
        species = ', '.join(meta.get('species') or [])
        print(f'  {meta.get("provider", "?"):9s} {meta.get("kind", "?"):15s} {meta.get("retrieved") or "undated":10s} {species:12s} {entry.relative}')
    try:
        missing = wanted.load(store)
    except wanted.WantedError as e:
        print(f'  ERROR {e}')
        return 1
    if missing:
        print(f'{len(missing)} paper(s) wanted: {", ".join(sorted(missing))} (piclas-db literature wanted)')
    return 0
