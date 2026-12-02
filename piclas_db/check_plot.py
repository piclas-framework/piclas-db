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
"""The picture of a dry run (literature add -n): what was extracted, drawn the way it will be used, next to the record as
<name>.check.pdf, so that a misread value (a spike), a wrong unit (the whole curve off by a power of ten) or a difference to a
database is seen at a glance. Series: sigma(E) in PICLas units, with the database's dataset of the same assignment. Rate tables:
k(T_x) per reaction (one page each), every third-body row a curve, the database's reaction dashed, and below the ratio database/paper
(where a small difference in T_d, invisible in k, shows as a curve away from 1)."""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pathlib
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import numpy as np

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.model import Database
# ==================================================================================================================================

TEMPERATURES = np.geomspace(1000.0, 30000.0, 200)  # K: the range of entry flows


def pdf_path(record_path: pathlib.Path) -> pathlib.Path:
    return record_path.parent / record_path.name.replace('.extraction.yaml', '.check.pdf')


def labelled(values: np.ndarray, extra: int = 3) -> list[int]:
    """Indices of the points to label: first (the first above zero), maximum, last and a few in between (evenly spread over the
    index), each once"""
    n = len(values)
    if not n:
        return []
    positive = np.flatnonzero(values > 0)
    first = int(positive[0]) if len(positive) else 0
    must = [first, int(np.argmax(values)), n - 1]
    chosen = list(must)
    for index in (round(n * (i + 1) / (extra + 1)) for i in range(extra)):
        if all(abs(index - other) > max(3, n // 20) for other in chosen):  # not next to a point already labelled
            chosen.append(min(max(index, 0), n - 1))
    return sorted(set(chosen))


def short(value: float) -> str:
    return f'{value:.4g}'


def series_pdf(record_path: pathlib.Path, record: dict, data: np.ndarray, database: Optional[Database] = None, printed: Optional[tuple[np.ndarray, np.ndarray]] = None) -> tuple[pathlib.Path, Optional[str]]:
    """sigma(E) of a series (eV, m^2) as a PDF; with a database its dataset of the same pair, kind and key, dashed. Returns the file
    and the name of the database dataset drawn (None if none)"""
    from piclas_db.plot import plt  # noqa: PLC0415  (Agg backend: files only)

    assignment = (record.get('quantity') or {}).get('assignment') or {}
    figure, axis = plt.subplots(figsize=(7, 4.5))
    axis.loglog(data[:, 0], data[:, 1], 'o-', markersize=3, zorder=2, label=f'{record["source"]["paper"]}/{record["name"]} ({len(data)} points)')
    shown = None
    if database is not None and assignment.get('pair') in database.collision_pairs:
        for xsec in database.collision_pairs[assignment['pair']].cross_sections:
            if xsec.kind.name == assignment.get('kind') and (xsec.key == assignment.get('key') or not assignment.get('key')):
                shown = f'{assignment["pair"]}/{xsec.kind.name}/{xsec.key}'
                # wide and pale underneath, so that the extraction stays visible where both agree
                axis.loglog(xsec.data[:, 0], xsec.data[:, 1], '-', color='tab:orange', linewidth=4, alpha=0.45, zorder=1, label=f'{pathlib.Path(str(database.path)).name}: {shown}')
                break
    if printed is not None:  # labels with the values as printed, in the paper's units, to find them on the page
        energy, sigma = printed
        columns = record.get('columns') or {}
        units = (str((columns.get('energy') or {}).get('unit') or ''), str((columns.get('cross_section') or {}).get('unit') or ''))
        positive = data[data[:, 1] > 0, 1]
        middle = float(np.sqrt(positive.min() * positive.max())) if len(positive) else 0.0  # the middle of the log axis
        placed: list[tuple[float, bool]] = []  # (energy, high) of the labels so far
        for index in labelled(sigma):
            role = 'first' if index == labelled(sigma)[0] else 'last' if index == len(sigma) - 1 else 'max' if index == int(np.argmax(sigma)) else 'row'
            right = index > len(sigma) / 2  # labels point inwards, away from the axes
            high = data[index, 1] > middle
            near = sum(1 for x, side in placed if side == high and abs(np.log10(data[index, 0] / x)) < 1.3)  # labels close by: stacked
            placed.append((data[index, 0], high))
            axis.annotate(
                f'{role} {index + 1}: {short(energy[index])} {units[0]}\n{short(sigma[index])} {units[1]}',
                (data[index, 0], data[index, 1]),
                xytext=(-10 if right else 10, (-30 - 28 * near) if high else (14 + 28 * near)),
                textcoords='offset points',
                ha='right' if right else 'left',
                fontsize=7,
                arrowprops={'arrowstyle': '-', 'color': '0.5', 'linewidth': 0.6},
                bbox={'boxstyle': 'round,pad=0.2', 'facecolor': 'white', 'edgecolor': '0.7', 'alpha': 0.85},
            )
            axis.plot(data[index, 0], data[index, 1], 'o', markersize=5, markerfacecolor='none', markeredgecolor='black', zorder=3)
    positive = data[data[:, 1] > 0, 1]
    if len(positive):  # a steep onset (fit formulas) would stretch the axis over many decades: six below the maximum are enough
        axis.set_ylim(bottom=max(float(positive.min()), float(positive.max()) * 1e-6) / 2, top=float(positive.max()) * 3)
    axis.set_xlabel('collision energy (eV)')
    axis.set_ylabel('cross section (m$^2$)')
    title = ' / '.join(str(assignment[key]) for key in ('pair', 'kind', 'key') if assignment.get(key)) or 'no assignment yet'
    axis.set_title(f'{title}\n{(record.get("quantity") or {}).get("description") or ""}'[:120], fontsize=9)
    axis.grid(True, which='both', alpha=0.3)
    axis.legend(fontsize=8)
    figure.tight_layout()
    path = pdf_path(record_path)
    figure.savefig(path)
    plt.close(figure)
    return path, shown


def rates_pdf(record_path: pathlib.Path, record: dict, rows: list, unit: str, database: Optional[Database] = None, model: Optional[str] = None) -> pathlib.Path:
    """k(T_x) of a rate table in PICLas units, one page per reaction (all its third-body rows); with a database the reaction the
    comparison found for each row, dashed (other values in red)"""
    from matplotlib.backends.backend_pdf import PdfPages  # noqa: PLC0415

    from piclas_db import rates  # noqa: PLC0415
    from piclas_db.plot import plt  # noqa: PLC0415

    reactions: dict[str, list] = {}
    for row in rows:
        reactions.setdefault(str(row.key), []).append(row)
    path = pdf_path(record_path)
    with PdfPages(path) as pdf:
        for block in reactions.values():
            figure, (axis, ratio) = plt.subplots(2, 1, figsize=(7, 6), sharex=True, gridspec_kw={'height_ratios': [3, 1.3]})
            compared = False
            for index, row in enumerate(block):
                color = f'C{index % 10}'
                k = row.prefactor(unit) * TEMPERATURES**row.n * np.exp(-row.Td / TEMPERATURES)
                bodies = ', '.join(row.third_bodies) or '-'
                axis.loglog(TEMPERATURES, k, '-', color=color, linewidth=2, label=f'row {row.row} [{bodies}]')
                if database is None:
                    continue
                found, closest = rates.database_matches(database, row, unit, model)
                name = found[0] if found else closest[0] if closest else None
                if name:
                    attributes = database.reactions[name].attributes
                    C, n, Td = (rates.as_float(attributes.get(item)) for item in ('Arrhenius-Prefactor', 'Arrhenius-Powerfactor', 'Activation-Energy_K'))
                    k_db = C * TEMPERATURES**n * np.exp(-Td / TEMPERATURES)
                    axis.loglog(TEMPERATURES, k_db, '--', color='red' if not found else color, linewidth=1, label=f'{"=" if found else "≠"} {name}')
                    quotient = k_db / k
                    ratio.semilogx(TEMPERATURES, quotient, '-', color=color, label=f'row {row.row}')
                    if not found:  # the ratio at both ends, to read the size of the difference
                        for end, align in ((0, 'left'), (-1, 'right')):
                            ratio.annotate(f'{quotient[end]:.3g}', (TEMPERATURES[end], quotient[end]), xytext=(0, 4), textcoords='offset points', ha=align, fontsize=7, color=color)
                    compared = True
            axis.set_ylabel('k (m$^3$/s; m$^6$/s, three bodies)')
            axis.set_title(f'{record["source"]["paper"]}/{record["name"]}: {block[0].reaction}', fontsize=9)
            axis.grid(True, which='both', alpha=0.3)
            axis.legend(fontsize=7, ncol=2)
            ratio.axhline(1.0, color='0.5', linewidth=0.8)
            ratio.set_ylabel('database / paper', fontsize=8)
            if not compared:
                ratio.text(0.5, 0.5, 'not compared (no database, or no such reaction in it)', transform=ratio.transAxes, ha='center', va='center', fontsize=8, color='0.4')
            ratio.set_xlabel('controlling temperature T$_x$ (K)')
            ratio.grid(True, which='both', alpha=0.3)
            figure.tight_layout()
            pdf.savefig(figure)
            plt.close(figure)
    return path
