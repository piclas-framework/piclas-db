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
"""LXCat data that is already in the store, per process (the smallest unit of an LXCat download): what a new file adds (import),
and stored files whose processes are all in other stored files (store --check). A process is identified by database, species,
process and update time (fingerprint); the same fingerprint with other numbers is a conflict."""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
from dataclasses import dataclass, field

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import numpy as np

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.build import lxcat_index
from piclas_db.sources.lxcat import LXCatFile, LXCatProcess, fingerprint
from piclas_db.store import Store, StoreEntry
# ==================================================================================================================================

Key = tuple[str, str, str, str]  # database, species, process, update time


def same_data(first: LXCatProcess, second: LXCatProcess) -> bool:
    return first.data.shape == second.data.shape and bool(np.array_equal(first.data, second.data))


def name(key: Key) -> str:
    """'Biagi-v7.1 e/Ar: E + Ar -> E + Ar*(11.5eV), Excitation'"""
    return f'{key[0]} {key[1]}: {key[2]}'


@dataclass
class ProcessIndex:
    """Every process of the LXCat cross-section downloads in the store, with the files it is in"""

    processes: dict[Key, list[tuple[LXCatProcess, StoreEntry]]] = field(default_factory=dict)

    @classmethod
    def of(cls, store: Store) -> 'ProcessIndex':
        index = cls()
        for process, _, entry in lxcat_index(store):
            index.add(process, entry)
        return index

    def add(self, process: LXCatProcess, entry: StoreEntry) -> None:
        self.processes.setdefault(fingerprint(process), []).append((process, entry))

    def add_file(self, file: LXCatFile, entry: StoreEntry) -> None:
        for process in file.processes:
            self.add(process, entry)

    def updates(self) -> dict[tuple[str, str, str], set[str]]:
        result: dict[tuple[str, str, str], set[str]] = {}
        for key in self.processes:
            result.setdefault(key[:3], set()).add(key[3])
        return result


@dataclass
class Overlap:
    """What a new LXCat file adds to the store"""

    new: list[Key] = field(default_factory=list)
    updated: list[tuple[Key, str]] = field(default_factory=list)  # process with a newer (or other) update time, and the stored one
    identical: list[Key] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    files: set[str] = field(default_factory=set)  # stored files that hold the identical processes

    @property
    def nothing_new(self) -> bool:
        return not (self.new or self.updated or self.conflicts)

    def summary(self) -> str:
        parts = [f'{len(self.new)} new process(es)']
        if self.updated:
            parts.append(f'{len(self.updated)} with another update time')
        parts.append(f'{len(self.identical)} already in the store (identical)')
        return ', '.join(parts)


def against_store(index: ProcessIndex, file: LXCatFile) -> Overlap:
    overlap = Overlap()
    updates = index.updates()
    for process in file.processes:
        key = fingerprint(process)
        stored = index.processes.get(key)
        if stored:
            differing = [entry for other, entry in stored if not same_data(process, other)]
            if differing:
                overlap.conflicts.append(f'{name(key)} (updated {key[3] or "?"}): other numbers than in {", ".join(sorted({str(entry.relative) for entry in differing}))}')
            else:
                overlap.identical.append(key)
                overlap.files.update(str(entry.relative) for _, entry in stored)
        elif key[:3] in updates:
            overlap.updated.append((key, ', '.join(sorted(updates[key[:3]]))))
        else:
            overlap.new.append(key)
    return overlap


@dataclass
class Redundant:
    entry: StoreEntry
    covered_by: list[str]  # stored files that hold all its processes


def redundant(store: Store) -> tuple[list[Redundant], list[str]]:
    """Stored LXCat files whose processes are all, with the same numbers, in other stored files (the largest downloads are kept),
    and conflicts (the same process and update time with other numbers in two files)"""
    index = ProcessIndex.of(store)
    by_entry: dict[str, tuple[StoreEntry, set[Key]]] = {}
    conflicts = []
    conflicting: set[Key] = set()
    for key, stored in index.processes.items():
        for _, entry in stored:
            by_entry.setdefault(str(entry.relative), (entry, set()))[1].add(key)
        first = stored[0][0]
        differing = sorted({str(entry.relative) for process, entry in stored if not same_data(first, process)})
        if differing:
            conflicting.add(key)
            conflicts.append(f'{name(key)} (updated {key[3] or "?"}): other numbers in {", ".join(sorted({str(stored[0][1].relative), *differing}))}')
    kept: dict[str, set[Key]] = {}
    result = []
    order = sorted(by_entry.values(), key=lambda item: (-len(item[1]), str(item[0].meta.get('retrieved') or ''), str(item[0].relative)))  # largest, then earliest stored, kept
    for entry, keys in order:
        covering = [relative for relative, other in kept.items() if keys & other]
        if covering and not keys & conflicting and keys <= set().union(*(kept[relative] for relative in covering)):
            result.append(Redundant(entry, covering))
        else:
            kept[str(entry.relative)] = keys
    return result, conflicts
