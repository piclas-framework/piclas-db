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
import dataclasses
import datetime
import pathlib
import re
import sys
import time
from collections.abc import Callable
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.literature import papers
from piclas_db.commands.paper_report import Paper, Reporter, classify
from piclas_db.commands.paper_review import review
from piclas_db.common.spinner import Progress, elapsed_text
from piclas_db.sources.doi import paper_citation
from piclas_db.sources.same_paper import SamePaper, pages
from piclas_db.sources.identify import IdentifyError, identify
from piclas_db import config, wanted
from piclas_db.git import GitError
from piclas_db.resolve import store_status
from piclas_db.lxcat_overlap import Overlap, ProcessIndex, against_store
from piclas_db.lxcat_overlap import name as process_name
from piclas_db.sources.lxcat import fingerprint, load_lxcat
from piclas_db.store import Store, sha256
from piclas_db.model import Database
# ==================================================================================================================================


def candidate_files(args: argparse.Namespace) -> list[tuple[pathlib.Path, bool]]:
    """Files to import and whether they were given explicitly (errors) or found in --source-dir (skipped if unknown)"""
    files = [(pathlib.Path(name), True) for name in args.files]
    if args.source_dir:
        directory = pathlib.Path(args.source_dir).expanduser()
        if not directory.is_dir():
            raise FileNotFoundError(f'source directory not found: {directory}')
        found = [path for path in directory.rglob('*') if path.is_file() and not any(part.startswith('.') for part in path.parts)]
        files += [(path, False) for path in sorted(found, key=lambda path: (path.suffix.lower() != '.zip', path))]  # ZIPs first: their unpacked copies are skipped
    return files


def parse_date(text: Optional[str]) -> Optional[datetime.date]:
    return datetime.date.fromisoformat(text) if text else None


DATABASES: dict[str, Database] = {}  # --compare database, read once per run


def draw_pictures(paths: list[pathlib.Path], compare: Optional[str], failed: int) -> None:
    """import -n, after all files were checked: the LXCat pictures, only when no file failed (the pictures of a failed dry run would
    show data that is not going to be imported)"""
    from piclas_db.common.style import marked, styled  # noqa: PLC0415

    print()
    if failed:
        print(marked(f'pictures not drawn: {failed} file(s) failed; they are drawn when all files pass (fix the errors and run the dry run again)', 'check'))
        return
    print(styled(f'Pictures of the {len(paths)} LXCat file(s) (all files passed):', 'heading'))
    for path in paths:
        print(lxcat_picture(path, compare))


def lxcat_picture(path: pathlib.Path, compare: Optional[str]) -> str:
    """import -n: the cross-sections of an LXCat download as a picture in the current directory (not in the download folder, which
    is imported), with the datasets of a database beside them; a progress bar on the terminal while the pages are drawn"""
    from piclas_db.build import lxcat_database  # noqa: PLC0415
    from piclas_db.check_plot import lxcat_pdf  # noqa: PLC0415
    from piclas_db.common.style import styled  # noqa: PLC0415
    from piclas_db.readers import read_database  # noqa: PLC0415

    progress = Progress(1)
    with progress.step(0, f'{path.name}: reading'):
        file = load_lxcat(path)
        names = list(dict.fromkeys(process.database for process in file.processes))  # in the order of the file
        download = [lxcat_database(dataclasses.replace(file, processes=[process for process in file.processes if process.database == name]), str(path)) for name in names]
        if compare and compare not in DATABASES:
            DATABASES[compare] = read_database(compare)
    database = DATABASES.get(compare) if compare else None
    started = time.monotonic()
    picture, count, shown = lxcat_pdf(pathlib.Path(f'{path.stem}.check.pdf').resolve(), download, database, progress)
    text = styled(f'  {path.name}: {picture} ({count} cross-section(s): all of a collision pair together on one page, then each on its own; drawn in {elapsed_text(time.monotonic() - started)}', 'quiet')
    if database is not None:
        text += styled(f', {shown} with the dataset of {compare} beside it)', 'quiet')
        if shown < count:
            text += '\n' + styled(f'      {count - shown} not in {compare}: titled "(not in the database)"', 'check')
    else:
        text += styled(', add --compare SpeciesDatabase.h5 to draw its datasets beside them)', 'quiet')
    return text


def overlap_lines(overlap: Overlap) -> str:
    """What an LXCat file adds to the store, the new and updated processes by name"""
    lines = [f'           {overlap.summary()}']
    lines += [f'             new:     {process_name(key)}' for key in overlap.new[:8]]
    if len(overlap.new) > 8:
        lines.append(f'             ... and {len(overlap.new) - 8} more')
    lines += [f'             updated: {process_name(key)} ({stored} -> {key[3]})' for key, stored in overlap.updated[:8]]
    return '\n'.join(lines)


def preference(path: pathlib.Path) -> tuple[bool, bool, bool, str]:
    """Which of several files with the same LXCat data is imported: a ZIP (TXT and XML, checked against each other), then a file
    named with its date (lxcat-...-YYYY-MM-DD.txt: the retrieval date), then TXT before XML"""
    return (path.suffix.lower() != '.zip', re.search(r'\d{4}-\d{2}-\d{2}', path.name) is None, path.suffix.lower() != '.txt', str(path))


def survey(files: list[tuple[pathlib.Path, bool]], args: argparse.Namespace) -> tuple[dict[pathlib.Path, str], int]:
    """All files considered for import, listed before anything is imported: LXCat files with the same processes (Download.zip,
    its unpacked Cross section.txt and .xml, a copy saved under another name) are imported once, the others marked as ignored.
    Returns the files to leave out (with the reason) and the number of LXCat files whose copies disagree (errors)"""
    from piclas_db.common.style import marked, styled  # noqa: PLC0415
    from piclas_db.sources.lxcat import compare  # noqa: PLC0415

    directory = pathlib.Path(args.source_dir).expanduser() if args.source_dir else None
    shown = {path: str(path.relative_to(directory)) if directory and path.is_relative_to(directory) else str(path) for path, _ in files}
    notes: dict[pathlib.Path, tuple[str, str]] = {}  # path -> (role, text)
    contents: dict[pathlib.Path, frozenset[tuple[str, str, str, str]]] = {}  # LXCat file -> its processes
    for path, explicit in files:
        if not path.is_file():
            notes[path] = ('error', 'file not found')
            continue
        if path.name.endswith('.check.pdf'):  # a picture of an earlier dry run, drawn in the current directory
            notes[path] = ('quiet', 'picture of a dry run (import -n): ignored')
            continue
        try:
            identified = identify(path, species=args.species, custom=args.custom)
        except IdentifyError as e:
            notes[path] = ('error', str(e)) if explicit else ('quiet', 'not LXCat, NIST ASD or a known format: ignored (--custom NAME to store other data)')
            continue
        if identified.provider == 'lxcat' and identified.kind == 'cross-sections':
            processes = load_lxcat(path).processes
            contents[path] = frozenset(fingerprint(process) for process in processes)
            notes[path] = ('ok', f'LXCat {identified.dataset}, {len(processes)} process(es)')
        else:
            notes[path] = ('ok', f'{identified.provider} {identified.kind}: {identified.dataset}')
    leave_out: dict[pathlib.Path, str] = {}
    conflicts = 0
    copies: dict[pathlib.Path, int] = {}  # chosen file -> files left out because their data are in it
    parts: dict[pathlib.Path, list[pathlib.Path]] = {}  # chosen file -> smaller files whose processes are all in it
    chosen: list[pathlib.Path] = []  # largest downloads first; a file whose processes are all in a chosen one is a copy or a part of it
    for path in sorted(contents, key=lambda path: (-len(contents[path]), preference(path))):
        container = next((other for other in chosen if contents[path] <= contents[other]), None)
        if container is None:
            chosen.append(path)
            continue
        shared = [difference for difference in compare(load_lxcat(container), load_lxcat(path)) if not difference.startswith('only in')]
        if shared:  # the same processes with other numbers: not a copy
            notes[path] = ('error', f'processes also in {shown[container]} but with other data: {shared[0]}')
            conflicts += 1
        elif contents[path] == contents[container]:
            notes[path] = ('check', f'the same data as {shown[container]}: ignored')
        else:
            notes[path] = ('check', f'all {len(contents[path])} process(es) are also in {shown[container]} (part of that download): ignored')
        leave_out[path] = notes[path][1]
        copies[container] = copies.get(container, 0) + 1
        if contents[path] != contents[container]:
            parts.setdefault(container, []).append(path)
    for path, number in copies.items():
        if number:
            notes[path] = ('ok', notes[path][1] + f' (this one; {number} other file(s) with its data ignored)')
    details: dict[pathlib.Path, list[str]] = {}  # processes of a download that none of its smaller parts has (e.g. not selected there)
    for path, smaller in parts.items():
        only = sorted(contents[path] - set().union(*(contents[part] for part in smaller)))
        if only:
            details[path] = [f'{len(only)} process(es) only in {shown[path]}, in none of the {len(smaller)} smaller file(s):'] + [f'  {process_name(key)}' for key in only]
    for path, _ in files:
        if notes.get(path, ('', ''))[0] == 'quiet':
            leave_out[path] = notes[path][1]
    print(styled(f'Files considered ({len(files)})' + (f' in {directory}' if directory else '') + ':', 'heading'))
    width = min(max((len(name) for name in shown.values()), default=0), 60)
    for path, _ in files:
        role, text = notes.get(path, ('quiet', ''))
        line = f'{shown[path]:<{width}}  {text}'
        print('  ' + (styled(f'- {line}', 'quiet') if role == 'quiet' else marked(line, role)))
        for detail in details.get(path, []):
            print(styled(f'      {detail}', 'quiet'))
    print()
    return leave_out, conflicts


def importer(store: Store, by: Optional[str], same_papers: Optional[SamePaper]) -> Callable[[pathlib.Path, Paper], str]:
    """Stores one paper of a review with the key, DOI and citation decided there"""

    def store_paper(path: pathlib.Path, paper: Paper) -> str:
        cited = paper.cited
        doi = paper.doi or (cited.doi if cited else None)
        reference = paper.reference or (cited.reference if cited else None)
        try:
            identified = identify(path, literature=paper.key, doi=doi, reference=reference)
            if cited is not None:
                identified.details.update({'doi_found_in': 'given' if paper.doi else cited.doi_found_in, 'reference_from': 'given' if paper.reference else cited.reference_from})
            entry = store.add(path, identified, by=by)
        except (IdentifyError, GitError) as e:
            raise ValueError(str(e)) from e
        if same_papers is not None:
            same_papers.papers.append(entry)
        for name in wanted.fulfilled(store, identified.dataset, doi):
            print(f'      wanted list: {name} no longer wanted')
        return str(entry.relative)

    return store_paper


def run(args: argparse.Namespace) -> int:
    """Identify downloaded files by their content, validate them and copy them into the local store"""
    store = Store(args.store)
    try:
        files = candidate_files(args)
        retrieved = parse_date(args.retrieved)
        by = None if args.dry_run else config.require_identity()
    except (FileNotFoundError, ValueError, config.ConfigError) as e:
        print(f'ERROR: {e}')
        return 1
    if not files:
        print('Nothing to import (give files or --source-dir)')
        return 1
    if args.literature and len(files) > 1:  # one key (and DOI, citation) for several papers would store them all as one paper
        print('ERROR: --literature KEY, --doi and --reference are for one paper; import several papers with --literature alone (keys from Crossref)')
        return 1
    if args.literature is not None and len(files) > 1 and (args.doi or args.reference):
        print('ERROR: --doi and --reference are for one paper; import several papers with --literature alone (keys from Crossref)')
        return 1

    papers_mode = args.literature is not None
    if (args.review or args.checklist) and not papers_mode:
        print('ERROR: --review and --checklist are for papers (--literature)')
        return 1
    if args.review and not sys.stdin.isatty():
        print('ERROR: --review asks questions: run it in a terminal (or use --dry-run and --checklist)')
        return 1
    dry_run = args.dry_run or args.review  # a review looks up all papers first and stores them one by one afterwards
    if args.review:
        mode = ' (review, dry run: decide now, the next review without --dry-run imports the approved papers)' if args.dry_run else ' (review: all papers are looked up first, then decided one by one)'
    else:
        mode = ' (dry run, nothing is copied)' if args.dry_run else ''
    print(f'Store: {store.root}{mode}')
    reporter = Reporter(total=len(files)) if papers_mode else None
    imported = existing = skipped = failed = same = 0
    same_papers: Optional[SamePaper] = None  # stored papers with their texts, read once per run
    taken: set[str] = set()  # keys given to papers of this run
    progress = Progress(len(files)) if papers_mode else None
    leave_out: dict[pathlib.Path, str] = {}
    if not papers_mode:
        leave_out, conflicts = survey(files, args)
        failed += conflicts
    process_index: Optional[ProcessIndex] = None  # LXCat processes in the store, read at the first LXCat file
    pictures: list[pathlib.Path] = []  # import -n: LXCat files to draw once all files have passed
    for number, (path, explicit) in enumerate(files):
        if path in leave_out:
            skipped += 1
            continue
        if not path.is_file():
            if reporter:
                reporter.add(Paper(file=str(path), status='error', message='file not found'), None)
            else:
                print(f'  ERROR    {path}: file not found')
            failed += 1
            continue
        stored = store.find(sha256(path)) if reporter else None
        if reporter and stored is not None:  # the same paper (same sha256) is in the store: no lookup, no key needed
            reporter.add(Paper(file=str(path), status='exists', key=str(stored.meta.get('dataset')), message=str(stored.relative)), path)
            existing += 1
            continue
        doi, reference, cited, key = args.doi, args.reference, None, args.literature
        if args.literature is not None and path.suffix.lower() == '.pdf':
            assert progress is not None
            with progress.step(number, f'{path.name}: DOI and citation (Crossref)'):
                cited = paper_citation(path, args.doi, args.reference, lookup=not args.no_lookup)
            doi, reference = cited.doi, cited.reference
            assert reporter is not None
            if same_papers is None:
                same_papers = SamePaper(store)
            with progress.step(number, f'{path.name}: compared with the papers in the store'):
                match = same_papers.find(path, doi)
            if match is not None and not args.new_version:
                info = f'same paper as {match.key} ({match.reason}), other file: {pages(path)} instead of {pages(match.entry.path)} pages'
                reporter.add(Paper(file=str(path), status='same', key=match.key, cited=cited, message=info), path)
                same += 1
                continue
            if match is not None:  # --new-version: another file of a stored paper, under its key, with its citation if none was found
                if args.literature and args.literature != match.key:
                    print(f'WARNING: {path} is the same paper as {match.key}: stored under {match.key}, not {args.literature}')
                key = match.key
                doi = doi or match.entry.meta.get('doi')
                reference = reference or match.entry.meta.get('reference')
            if not (doi or reference):
                reporter.add(Paper(file=str(path), status='error', cited=cited, message='DOI and citation not found: give --doi or --reference'), path)
                failed += 1
                continue
            if not key:
                key = cited.key(set(papers(store)) | taken)
                if key is None:
                    reporter.add(Paper(file=str(path), status='error', cited=cited, message='no key: first author and year unknown (no Crossref record); give --literature KEY'), path)
                    failed += 1
                    continue
                taken.add(key)
        elif args.literature == '':
            key = 'paper'  # not a PDF: identify reports it
        try:
            identified = identify(path, species=args.species, custom=args.custom, literature=key if args.literature is not None else None, doi=doi, reference=reference)
            if cited is not None:
                identified.details.update({'doi_found_in': cited.doi_found_in, 'reference_from': cited.reference_from})
        except IdentifyError as e:
            if reporter:
                reporter.add(Paper(file=str(path), status='error', key=key or None, cited=cited, message=str(e)), path)
                failed += 1
            elif explicit:
                print(f'  ERROR    {path}: {e}')
                failed += 1
            else:
                print(f'  skipped  {path}: {e}')
                skipped += 1
            continue

        duplicate = store.find(sha256(path))
        if duplicate is not None:
            if reporter:
                reporter.add(Paper(file=str(path), status='exists', key=str(duplicate.meta.get('dataset')), message=str(duplicate.relative)), path)
            else:
                print(f'  exists   {path} -> {duplicate.relative}')
            existing += 1
            continue
        overlap = None
        if identified.provider == 'lxcat' and identified.kind == 'cross-sections':  # per process against the store
            if process_index is None:
                process_index = ProcessIndex.of(store)
            overlap = against_store(process_index, load_lxcat(path))
            if overlap.conflicts:
                print(f'  ERROR    {path}: {len(overlap.conflicts)} process(es) already in the store with the same update time but other numbers:')
                for conflict in overlap.conflicts[:5]:
                    print(f'             {conflict}')
                print('           not imported: find out which download is right (LXCat time machine), remove the wrong one (piclas-db store --check)')
                failed += 1
                continue
            if overlap.nothing_new:
                print(f'  exists   {path}: nothing new, all {len(overlap.identical)} process(es) already in the store ({", ".join(sorted(overlap.files))})')
                existing += 1
                continue
        label = f'{identified.provider}' + (f' {identified.kind}' if identified.kind != identified.provider else '') + f': {identified.dataset}'
        file_retrieved = retrieved
        if identified.retrieved is None and retrieved is None and identified.provider != 'literature':  # papers: date means little
            named = re.search(r'(\d{4}-\d{2}-\d{2})', path.name)  # a copy saved from the browser, named with its date (guide)
            if named:
                file_retrieved = parse_date(named.group(1))
                label += f' (retrieved {named.group(1)}, from the file name)'
            else:
                label += ' (retrieval date unknown: name the file with its date, e.g. lxcat-phelps-e-co2-YYYY-MM-DD.txt, or use --retrieved YYYY-MM-DD)'
        if dry_run:
            if reporter and cited is not None:
                reporter.add(classify(str(path), identified.dataset, cited, automatic_key=not args.literature), path)
            else:
                print(f'  would import {path} ({label})')
                if overlap is not None:
                    print(overlap_lines(overlap))
                if identified.provider == 'lxcat' and identified.kind == 'cross-sections':
                    pictures.append(path)
        else:
            try:
                entry = store.add(path, identified, retrieved=file_retrieved, by=by)
            except GitError as e:
                print(f'  ERROR    {path}: copied into the store but not committed: {e}')
                failed += 1
                continue
            if reporter and cited is not None:
                reporter.add(classify(str(path), identified.dataset, cited, automatic_key=not args.literature), path)
                print(f'      stored {entry.relative}')
                if same_papers is not None:
                    same_papers.papers.append(entry)  # later files of this run are compared with it too
            else:
                print(f'  imported {path} -> {entry.relative} ({label})')
            if identified.provider == 'literature':
                found_doi = identified.details.get('doi')
                for name in wanted.fulfilled(store, identified.dataset, str(found_doi) if found_doi else None):
                    print(f'      wanted list: {name} no longer wanted')
            if overlap is not None:
                print(overlap_lines(overlap))
                assert process_index is not None
                process_index.add_file(load_lxcat(entry.path), entry)  # later files of this run are compared with it too
        imported += 1

    if reporter:
        reporter.finish(dry_run, steps=not args.review, checklist_file=args.checklist)
        if args.review:
            review(
                reporter.papers,
                reporter.paths,
                lambda path, doi, reference: paper_citation(path, doi, reference, lookup=not args.no_lookup),
                importer(store, by, same_papers),
                taken,
                reporter.color,
                dry_run=args.dry_run,
            )
            return 0
    else:
        print(f'{imported} {"would be imported" if args.dry_run else "imported"}, {existing} already in the store, {skipped} skipped, {failed} failed')
        if pictures:
            draw_pictures(pictures, args.compare, failed)
    if not args.dry_run and store.root.is_dir():
        print(f'Store: {store_status(store)}')
    return 1 if failed else 0
