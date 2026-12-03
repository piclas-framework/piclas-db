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
"""NIST-JANAF thermochemical tables (M. W. Chase Jr., NIST-JANAF Thermochemical Tables, 4th ed., J. Phys. Chem. Ref. Data
Monograph 9, 1998) as tab-delimited text, https://janaf.nist.gov/tables/<ID>.txt (e.g. Fe-008: Fe, gas; Fe-009: Fe+, gas):

    Iron (Fe)	Fe1(g)
    T(K)	Cp	S	-[G-H(Tr)]/T	H-H(Tr)	delta-f H	delta-f G	log Kf
    298.15	25.675	180.488	180.488	0.	415.471	369.804	-64.788

Stored unchanged (provider 'nist-janaf', dataset = table ID in lower case, e.g. 'fe-008'). piclas-db takes delta-f H at 298.15 K
(kJ/mol); JANAF gives ions in the thermal electron convention (column dfH_298_electron, converted to the ion convention of ATcT and
PICLas). The revision date of a table ("March 1978") is on its HTML page, not in the text file.
"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.extract.web_pages import piclas_name
# ==================================================================================================================================

URL = 'https://janaf.nist.gov/tables/{table}.txt'
REFERENCE = 'M. W. Chase Jr., NIST-JANAF Thermochemical Tables, 4th ed., J. Phys. Chem. Ref. Data Monograph 9 (1998)'
PAUSE = 1.0  # s between requests: a public service
KNOWN = {'fe': 'Fe-008', 'feion1': 'Fe-009'}  # PICLas name (lower case) -> table of the gas (index: https://janaf.nist.gov/tables/Fe-index.html)


class JANAFError(Exception):
    """NIST-JANAF table cannot be read or downloaded"""


def is_janaf(text: str) -> bool:
    lines = text.lstrip('﻿').splitlines()
    return len(lines) > 2 and lines[1].split('\t')[:2] == ['T(K)', 'Cp'] and 'delta-f H' in lines[1]


@dataclass
class JANAFTable:
    name: str  # 'Iron, Ion (Fe+)'
    formula: str  # 'Fe1+(g)'
    heat_298: str  # delta-f H at 298.15 K in kJ/mol, as printed

    @property
    def species(self) -> str:
        return piclas_name(self.formula)

    @property
    def column(self) -> str:
        """dfH_298 (neutral) or dfH_298_electron (an ion: thermal electron convention of JANAF)"""
        return 'dfH_298_electron' if 'Ion' in self.species else 'dfH_298'


def parse_janaf(text: str) -> JANAFTable:
    lines = text.lstrip('﻿').splitlines()
    if not is_janaf(text):
        raise JANAFError('not a NIST-JANAF table (first line name and formula, second line T(K) Cp S ...)')
    name, _, formula = lines[0].rpartition('\t')
    header = lines[1].split('\t')
    column = header.index('delta-f H')
    for line in lines[2:]:
        cells = line.split('\t')
        if cells[0].strip() == '298.15' and len(cells) > column and re.fullmatch(r'-?\d+\.?\d*', cells[column].strip()):
            return JANAFTable(name.strip(), formula.strip(), cells[column].strip())
    raise JANAFError(f'{formula.strip()}: no delta-f H at 298.15 K')


def table_of(dataset: str) -> str:
    """'fe-008' -> 'Fe-008', 'feion1' -> 'Fe-009' (a known species)"""
    if dataset.lower() in KNOWN:
        return KNOWN[dataset.lower()]
    match = re.fullmatch(r'([a-z]{1,2})-(\d{3})', dataset.lower())
    if not match:
        raise JANAFError(f'{dataset}: a table ID such as fe-008 (index of an element: https://janaf.nist.gov/tables/Fe-index.html)')
    return f'{match.group(1).capitalize()}-{match.group(2)}'


def download(dataset: str) -> tuple[str, str]:
    """File name and text of a table"""
    table = table_of(dataset)
    url = URL.format(table=table)
    time.sleep(PAUSE)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'piclas-db'}), timeout=60) as response:  # noqa: S310  (fixed https URL)
            text = response.read().decode('utf-8', errors='replace')
    except (urllib.error.URLError, TimeoutError) as e:
        raise JANAFError(f'{url}: {e}') from e
    parse_janaf(text)  # a table with delta-f H at 298.15 K, else an error
    return f'janaf-{table.lower()}.txt', text
