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
"""Reaction rate tables (literature template --rates) and their comparison with the reactions of a database (rebuild --explain);
invented species (Tx, Qq) and values, no content of real papers"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import csv
import os
import pathlib
import re
import shutil

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import numpy as np
import pytest
import yaml

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db import rates
from piclas_db.common import table
from piclas_db.model import Database, Reaction
from piclas_db.piclas_db import main
from piclas_db.schema import Schema
from piclas_db.store import Store
# ==================================================================================================================================

PDF = b'%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n'
ROWS = """1,Tx2 + M -> Tx + Tx + M,"Tx, Qq",3.0e22,-1.6,100000,Ta
1,Tx2 + M -> Tx + Tx + M,molecules,7.0e21,-1.6,100000,Ta
1,Tx2 + M -> Tx + Tx + M,e-,1.2^25,-1.6,100000,Ta
2,Tx2 + Qq -> TxQq + Tx,,6.4e17,-1.0,38000,T
3,Tx + Qq -> TxQq+ + e-,,8.8e8,1.0,31000,T
4,Tx + e- -> Tx+ + e- + e-,,3.9e33,-3.78,150000,Te
5,Tx + Tx + M -> Tx2 + M,all,1.0e15,-0.5,,T
"""
TO_SI = 1.0e-6 / rates.AVOGADRO


def test_species_and_reactions() -> None:
    assert [rates.species_name(s) for s in ('N2+', 'C+6', 'CO2+', 'O++', 'e-', 'NO+', 'Ar')] == ['N2Ion1', 'CIon6', 'CO2Ion1', 'OIon2', 'electron', 'NOIon1', 'Ar']
    key, body = rates.canonical(*rates.split_reaction('Tx2 + Ar -> Tx + Tx + Ar'))
    assert (key.reactants, key.products, body) == (('Tx2',), ('Tx', 'Tx'), 'Ar')
    key, body = rates.canonical(*rates.split_reaction('Tx + Qq → TxQq+ + e-'))
    assert (key.products, body) == (('TxQqIon1', 'electron'), None)
    assert rates.parse_number('1.2^25') == pytest.approx(1.2e25) and rates.parse_number('3.0x10^-3') == pytest.approx(3.0e-3)
    rows = rates.read_rate_table('row,reaction,third_body,C,n,Td,Tx\n' + ROWS)
    assert len(rows) == 7 and rows[0].third_bodies == ('Tx', 'Qq') and rows[6].order == 3 and rows[6].Td == pytest.approx(0.0, abs=0)
    assert rows[6].prefactor('cm^3/(mol s)') == pytest.approx(1.0e15 * TO_SI**2)
    with pytest.raises(rates.RateError, match='row 2: Tx'):
        rates.read_rate_table('row,reaction,third_body,C,n,Td,Tx\n1,Tx + Qq -> TxQq,,1,0,0,Tq\n')
    with pytest.raises(rates.RateError, match='columns missing'):
        rates.read_rate_table('row,reaction,C\n1,Tx + Qq -> TxQq,1\n')


def reaction(name: str, reactants: list[str], products: list[str], C: float, n: float, Td: float, models: list) -> Reaction:
    return Reaction(name, {'Reactants': reactants, 'Products': products, 'Arrhenius-Prefactor': C, 'Arrhenius-Powerfactor': n, 'Activation-Energy_K': Td, 'ChemistryModel': models, 'ReactionModel': ['TCE']})


def test_explain_reactions() -> None:
    table = rates.Table('literature/test-2008/rates', 'Test2008', 'cm^3/(mol s)', rates.read_rate_table('row,reaction,third_body,C,n,Td,Tx\n' + ROWS))
    db = Database(path='old.h5', schema=Schema.SPECIES_DATABASE)
    for item in (
        reaction('Tx2+M_Tx+M+Tx#1', ['Tx2'], ['Tx', 'Tx'], 1.16e-8, -1.6, 100000, [['Set_Test2008', 'Tx2,TxQq'], ['Other_Unknown2000', 'Tx2']]),  # molecules: 7.0e21
        reaction('Tx2+A_Tx+A+Tx#1', ['Tx2'], ['Tx', 'Tx'], 4.98e-8, -1.6, 100000, [['Set_Test2008', 'Tx,Qq,TxIon1,Zz']]),  # Zz is no species of the table
        reaction('Tx2+Qq_TxQq+Tx#1', ['Tx2', 'Qq'], ['TxQq', 'Tx'], 1.063e-12, -1.0, 38370, [['Set_Test2008']]),  # T_d differs
        reaction('Tx2+electron_Tx+Tx+electron#1', ['Tx2', 'electron'], ['Tx', 'Tx', 'electron'], 1.993e-5, -1.6, 100000, [['Set_Test2008']]),
        reaction('Tx+Tx_Tx2#1', ['Tx', 'Tx'], ['Tx2'], 1.0e15 * TO_SI**2, -0.5, 0.0, [['Set_Test2008']]),  # no third body in the database
    ):
        db.reactions[item.name] = item
    results = {result.name: result for result in rates.explain_reactions(db, [table])}
    checks = {name: [(c.model, c.status, c.details) for c in result.checks] for name, result in results.items()}
    assert checks['Tx2+M_Tx+M+Tx#1'] == [('Set_Test2008', 'match', []), ('Other_Unknown2000', 'no table', [])]
    assert checks['Tx2+A_Tx+A+Tx#1'][0][1:] == ('missing', ['TxIon1, Zz: not in the table'])  # rows only for Tx, Qq, molecules, e-
    assert checks['Tx2+Qq_TxQq+Tx#1'][0][1:] == ('differs', ['T_d: h5 38370, table 38000 [table = test-2008/rates row 2]'])
    assert checks['Tx2+electron_Tx+Tx+electron#1'][0][1] == 'match'
    assert results['Tx2+M_Tx+M+Tx#1'].found_in == ['literature/test-2008/rates row 1 (molecules)']
    assert 'reactions in no table' in rates.summary(list(results.values()))


def test_literature_add_and_rebuild_explain(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    (tmp_path / 'paper.pdf').write_bytes(PDF)
    assert main(['import', str(tmp_path / 'paper.pdf'), '--literature', 'Test 2008', '--doi', '10.0000/test', '--reference', 'A. Author, J. Test 1, 1 (2008)']) == 0
    assert main(['literature', 'template', 'test-2008', 'rates', '--page', '3 (11)', '--table', '2', '--rates', '-o', str(tmp_path / 'work')]) == 0
    record_file, data_file = tmp_path / 'work' / 'rates.extraction.yaml', tmp_path / 'work' / 'rates.csv'
    record = yaml.safe_load(record_file.read_text())
    assert record['rate_table'] and record['columns']['rate']['unit'] == 'cm^3/(mol s)'
    record['quantity']['assignment']['chemistry_model'] = 'Test2008'
    record['created']['by'] = 'tester'
    record_file.write_text(yaml.safe_dump(record))
    data_file.write_text(data_file.read_text() + ROWS)
    capsys.readouterr()
    assert main(['literature', 'add', str(record_file)]) == 0
    assert '(7 rows, review pending)' in capsys.readouterr().out
    tables = rates.stored_tables(Store(tmp_path / 'store'))
    assert len(tables) == 1 and tables[0].chemistry_model == 'Test2008' and not tables[0].approved
    data_file.write_text(data_file.read_text() + '9,Tx + Qq -> TxQq,,-1,0,0,T\n')
    record_file.write_text(yaml.safe_dump({**record, 'name': 'rates-bad'}))
    assert main(['literature', 'add', str(record_file)]) == 1
    assert 'C must be positive' in capsys.readouterr().out


def test_build_reactions_from_rate_tables(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """recipe reactions: from a rate table (third body by row), with own Arrhenius parameters, QK; then derived back (rebuild)"""
    from piclas_db.readers import read_database  # noqa: PLC0415

    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    (tmp_path / 'paper.pdf').write_bytes(PDF)
    assert main(['import', str(tmp_path / 'paper.pdf'), '--literature', 'test-2008', '--doi', '10.0000/test', '--reference', 'A. Author, J. Test 1, 1 (2008)']) == 0
    assert main(['literature', 'template', 'test-2008', 'rates', '--page', '3', '--table', '2', '--rates', '-o', str(tmp_path / 'work')]) == 0
    record_file = tmp_path / 'work' / 'rates.extraction.yaml'
    record = yaml.safe_load(record_file.read_text())
    record['quantity']['assignment']['chemistry_model'] = 'Test2008'
    record['created']['by'] = 'tester'
    record_file.write_text(yaml.safe_dump(record))
    (tmp_path / 'work' / 'rates.csv').write_text((tmp_path / 'work' / 'rates.csv').read_text() + ROWS)
    assert main(['literature', 'add', str(record_file)]) == 0
    recipe = {
        'chemistry_models': {'Set_7Spec_3Reac_Test2008': 'A. Author, J. Test 1, 1 (2008)'},
        'reactions': {
            'Tx2+M_Tx+M+Tx#1': {'reaction': 'Tx2 + M -> Tx + Tx + M', 'rates': 'literature/test-2008/rates', 'row': '1', 'third_body': 'molecules', 'models': {'Set_7Spec_3Reac_Test2008': 'Tx2,TxQq'}},
            'Tx2+Qq_TxQq+Tx#1': {'reactants': ['Tx2', 'Qq'], 'products': ['TxQq', 'Tx'], 'rates': 'literature/test-2008/rates', 'models': {'Set_7Spec_3Reac_Test2008': None}},
            'Qq+electron_QqIon1+electron+electron#1': {
                'reaction': 'Qq + e- -> Qq+ + e- + e-',
                'arrhenius': {'C': 1.0e-14, 'n': 0.0, 'Td': 1.0e5},
                'reference': 'own estimate',
                'models': {'Set_7Spec_3Reac_Test2008': None},
            },
            'Tx+electron_TxIon1+electron+electron#1': {'reaction': 'Tx + e- -> Tx+ + e- + e-', 'model': 'QK', 'models': {'Set_7Spec_3Reac_Test2008': None}},
        },
    }
    (tmp_path / 'recipe.yaml').write_text(yaml.safe_dump(recipe))
    assert main(['build', str(tmp_path / 'recipe.yaml'), '-o', str(tmp_path / 'out.h5')]) == 1  # the table is not reviewed
    assert 'rate table is pending' in capsys.readouterr().out
    assert main(['build', str(tmp_path / 'recipe.yaml'), '-o', str(tmp_path / 'out.h5'), '--allow-unreviewed']) == 0
    db = read_database(tmp_path / 'out.h5')
    dissociation = db.reactions['Tx2+M_Tx+M+Tx#1']
    assert dissociation.attributes['Arrhenius-Prefactor'] == pytest.approx(7.0e21 * TO_SI)
    assert dissociation.attributes['Reactants'] == ['Tx2'] and dissociation.attributes['ChemistryModel'] == [['Set_7Spec_3Reac_Test2008', 'Tx2,TxQq']]
    assert 'row 1 (molecules)' in str(dissociation.provenance.reference)
    assert db.reactions['Tx2+Qq_TxQq+Tx#1'].attributes['Activation-Energy_K'] == pytest.approx(38000.0)
    assert db.reactions['Qq+electron_QqIon1+electron+electron#1'].provenance.reference == 'own estimate'
    assert 'Arrhenius-Prefactor' not in db.reactions['Tx+electron_TxIon1+electron+electron#1'].attributes
    assert db.attributes['Reactions@AvailableChemistryModels,Reference'] == [['Set_7Spec_3Reac_Test2008', 'A. Author, J. Test 1, 1 (2008)']]

    capsys.readouterr()
    # dry run of the same record: checked and shown row by row, compared with the database just built, nothing stored
    assert main(['literature', 'add', '-n', str(record_file), '--compare', str(tmp_path / 'out.h5')]) == 0
    out = capsys.readouterr().out
    assert 'valid: literature/test-2008/rates (p. 3, table 2): 7 rows' in out and '(dry run, nothing stored)' in out
    assert '= Tx2+M_Tx+M+Tx#1' in out and '≠ Tx2+Qq_TxQq+Tx#1' not in out and 'T_d' in out
    assert 'Legend:' in out and 'a value that differs' in out and 'Tx is not compared' in out
    assert '  next: store it' in out and f'piclas-db literature add {record_file}' in out and out.rstrip().endswith('piclas-db push')
    picture = record_file.parent / record_file.name.replace('.extraction.yaml', '.check.pdf')
    assert 'picture: ' in out and picture.read_bytes().startswith(b'%PDF')  # k(T) per reaction, database dashed, ratio below
    elsewhere = tmp_path / 'elsewhere'  # a model the database does not have: all its models compared
    shutil.copytree(record_file.parent, elsewhere)
    assert main(['literature', 'set', str(elsewhere / record_file.name), 'chemistry_model=Paper1990']) == 0
    assert main(['literature', 'add', '-n', str(elsewhere / record_file.name), '--compare', str(tmp_path / 'out.h5')]) == 0
    out = capsys.readouterr().out
    assert 'no chemistry model Paper1990 in' in out and '= Tx2+M_Tx+M+Tx#1' in out  # found among all models
    from piclas_db.readers import read_database  # noqa: PLC0415

    built = read_database(str(tmp_path / 'out.h5'))
    rows = rates.read_rate_table((record_file.parent / str(yaml.safe_load(record_file.read_text())['data'])).read_text())
    _, all_lines, _ = rates.preview(rows, 'cm^3/(mol s)', built)
    _, model_lines, counts = rates.preview(rows, 'cm^3/(mol s)', built, 'NoSuchModel')
    assert any(line[-1].startswith('=') for line in all_lines) and counts['same'] == 0  # another model: nothing of it compared
    assert all(line[-1].endswith(')') for line in all_lines if line[-1].startswith('='))  # no model of its own: = names the models
    assert all(line[-1].startswith('– not in NoSuchModel (in: ') or line[-1] == '–' for line in model_lines)
    assert 'row(s) with the same values' in out and len(rates.stored_tables(Store(tmp_path / 'store'))) == 1
    assert main(['literature', 'add', '-n', str(record_file), '--compare', str(tmp_path / 'out.h5'), '--color', 'always']) == 0
    out = capsys.readouterr().out
    assert '\x1b[32m= Tx2+M_Tx+M+Tx#1' in out  # same values green (other values: the whole row red; no such reaction gray)
    assert '\x1b[2m' not in out  # the faint attribute is not used (not shown by every terminal)
    other = tmp_path / 'other'  # one value changed: that row is red as a whole, from its first cell on
    shutil.copytree(record_file.parent, other)
    data = other / str(yaml.safe_load(record_file.read_text())['data'])
    rows = list(csv.DictReader(line for line in data.read_text().splitlines() if not line.startswith('#')))
    changed = next(row for row in rows if row['third_body'] == 'molecules')  # the row the database has a reaction for
    changed['C'] = '9.9e9'
    with data.open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    cells = [changed['row']]
    os.environ['COLUMNS'] = '250'  # a usual terminal: the comparison cell in one line
    try:
        assert main(['literature', 'add', '-n', str(other / record_file.name), '--compare', str(tmp_path / 'out.h5'), '--color', 'always']) == 0
    finally:
        del os.environ['COLUMNS']
    out = capsys.readouterr().out
    line = next(line for line in out.splitlines() if '\x1b[31m≠ ' in line and '│' in line)  # a row of the table, not the legend
    assert f'\x1b[33m{cells[0]}' in line and '\x1b[31m≠ ' in line  # the row's name yellow, the comparison red
    # red: the changed C (as printed and converted), the comparison (in two parts around the highlighted values); green: n and T_d
    assert line.count('\x1b[31m') == 4 and line.count('\x1b[32m') == 2
    assert line.count('\x1b[97;41m') == 1 and re.search(r'\x1b\[97;41m[^\x1b]+ vs\. [^\x1b]+\x1b\[0m', line)  # 'X vs. Y' on red
    table.COLOR_MODE['mode'] = 'auto'
    specs, models, notes = rates.specs_from_database(db, rates.stored_tables(Store(tmp_path / 'store')))
    assert (specs['Tx2+M_Tx+M+Tx#1'].rates is not None, specs['Tx2+M_Tx+M+Tx#1'].row, specs['Tx2+M_Tx+M+Tx#1'].third_body) == (True, '1', 'molecules')
    assert specs['Qq+electron_QqIon1+electron+electron#1'].arrhenius == {'C': 1.0e-14, 'n': 0.0, 'Td': 1.0e5}
    assert specs['Tx+electron_TxIon1+electron+electron#1'].model == 'QK' and models == {'Set_7Spec_3Reac_Test2008': 'A. Author, J. Test 1, 1 (2008)'} and not notes
    again = rates.parse_reaction_spec('Tx2+M_Tx+M+Tx#1', rates.spec_yaml(specs['Tx2+M_Tx+M+Tx#1']))
    assert again == specs['Tx2+M_Tx+M+Tx#1']
    with pytest.raises(rates.RateError, match='either "rates"'):
        rates.parse_reaction_spec('X', {'reaction': 'Tx + Qq -> TxQq', 'models': {'M1': None}})


def test_compare_readings(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """literature compare: two readings of one table (double entry); grouped third bodies count per species"""
    header = 'row,reaction,third_body,C,n,Td,Tx\n'
    first = header + '1,Tx2 + M -> Tx + Tx + M,"Tx, Qq",3.0^22,-1.6,113200,Ta\n1,Tx2 + M -> Tx + Tx + M,Tx2,7.0^21,-1.6,113200,Ta\n2,Tx + Qq -> TxQq+ + e-,,5.3^12,0,31900,T\n'
    second = header + '1,Tx2 + M -> Tx + Tx + M,Tx,3.0e22,-1.6,113200,Ta\n1,Tx2 + M -> Tx + Tx + M,Qq,3.0e22,-1.6,113200,Ta\n1,Tx2 + M -> Tx + Tx + M,Tx2,7.0e21,-1.6,113200,Ta\n'
    (tmp_path / 'a.csv').write_text(first)
    (tmp_path / 'b.csv').write_text(second)
    (tmp_path / 'c.csv').write_text(second.replace('7.0e21', '7.0e22') + '2,Tx + Qq -> TxQq+ + e-,,5.3^12,0,31900,T\n')
    (tmp_path / 'd.csv').write_text(first)
    assert main(['literature', 'compare', str(tmp_path / 'a.csv'), str(tmp_path / 'd.csv')]) == 0
    assert '4 row(s) agree, the two readings agree' in capsys.readouterr().out
    assert main(['literature', 'compare', str(tmp_path / 'a.csv'), str(tmp_path / 'b.csv')]) == 1
    out = capsys.readouterr().out
    assert '3 row(s) agree, 1 difference(s)' in out and 'only in the first:  Tx + Qq -> TxQq+ + e- (row 2)' in out
    assert main(['literature', 'compare', str(tmp_path / 'a.csv'), str(tmp_path / 'c.csv')]) == 1
    out = capsys.readouterr().out
    assert 'differs:            Tx2 + M -> Tx + Tx + M [Tx2]: C 7e+21 vs. 7e+22' in out  # the exponent read differently
    assert 'literature row <the record (.extraction.yaml) of the first reading> set 1@Tx2 C=7e+22' in out  # the command for either outcome
    assert 'second reading wrong in row 1 (C 7e+21 vs. 7e+22)' in out and 'literature compare' in out.splitlines()[-1]


def test_row_and_note(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """literature row (add, set, delete, keep) and literature note: changes checked, reasons in the record's notes"""
    from piclas_db.rate_edit import edit_rows  # noqa: PLC0415

    record = {'format': 'piclas-db extraction record', 'format_version': 1, 'name': 'rates', 'data': 'rates.csv', 'rate_table': True, 'notes': []}
    (tmp_path / 'rates.extraction.yaml').write_text(yaml.safe_dump(record))
    (tmp_path / 'rates.csv').write_text(
        '# converted\nrow,reaction,third_body,C,n,Td,Tx\n1,N2 + M -> N + N + M,molecules,1.0e-8,-1.6,113200,T\n2,O2 + e- -> O + O + e-,,1.0e-9,0,59400,T\n'
        "# not converted: 3: digit groups '77 2000' irregular (misprint?)\n"
    )
    path = str(tmp_path / 'rates.extraction.yaml')
    assert main(['literature', 'row', path, 'add', '3,O + NO+ -> O2 + N+,,1.66e-18,0.5,77200,T', '--note', 'row 3: printed "77 2000"']) == 0
    text = (tmp_path / 'rates.csv').read_text()
    assert '3,O + NO+ -> O2 + N+,,1.66e-18,0.5,77200,T' in text and '# not converted: 3' not in text and text.startswith('# converted')
    assert main(['literature', 'row', path, 'set', '2', 'n=-0.5', 'Td=59500', '--note', 'row 2: read again']) == 0
    assert '2,O2 + e- -> O + O + e-,,1.0e-9,-0.5,59500,T' in (tmp_path / 'rates.csv').read_text()
    assert main(['literature', 'row', path, 'set', '2', 'reaction=O2 + e- -> O + e-']) == 0
    assert 'not balanced' in capsys.readouterr().out  # written (misprints may be kept), but flagged
    assert main(['literature', 'row', path, 'set', '2', 'reaction=O2 + e- -> O + O + e-']) == 0
    assert main(['literature', 'row', path, 'add', '4,X;;,,1,0,0,T']) == 1  # unreadable: nothing written
    assert main(['literature', 'row', path, 'set', '9', 'n=1']) == 1 and main(['literature', 'row', path, 'set', '2', 'bogus=1']) == 1
    assert main(['literature', 'row', path, 'keep', '1', '3']) == 0
    assert edit_rows(tmp_path / 'rates.extraction.yaml', 'delete', ['3'])[0].startswith('deleted  3,')
    assert '\n3,' not in (tmp_path / 'rates.csv').read_text() and '\n1,' in (tmp_path / 'rates.csv').read_text()
    assert main(['literature', 'note', path, 'M taken as molecules']) == 0
    notes = yaml.safe_load((tmp_path / 'rates.extraction.yaml').read_text())['notes']
    assert notes == ['row 3: printed "77 2000"', 'row 2: read again', 'M taken as molecules']


def test_row_of_a_block(tmp_path: pathlib.Path) -> None:
    """ROW@SPECIES: one third body of a block, also out of a grouped row ("N2, O2, NO"), changed or deleted alone"""
    from piclas_db.rate_edit import edit_rows  # noqa: PLC0415

    record = {'format': 'piclas-db extraction record', 'format_version': 1, 'name': 'rates', 'data': 'rates.csv', 'rate_table': True, 'notes': []}
    (tmp_path / 'r.extraction.yaml').write_text(yaml.safe_dump(record))
    (tmp_path / 'rates.csv').write_text('row,reaction,third_body,C,n,Td,Tx\n1,N2 + M -> N + N + M,"N, O",3.0^22,-1.6,113200,Ta\n1,N2 + M -> N + N + M,"N2, O2, NO",7.0^21,-1.6,113200,Ta\n')
    edit_rows(tmp_path / 'r.extraction.yaml', 'set', ['1@O2', 'C=7.0^22'])
    edit_rows(tmp_path / 'r.extraction.yaml', 'delete', ['1@O'])
    rows = (tmp_path / 'rates.csv').read_text().splitlines()[1:]
    assert rows == ['1,N2 + M -> N + N + M,N,3.0^22,-1.6,113200,Ta', '1,N2 + M -> N + N + M,"N2, NO",7.0^21,-1.6,113200,Ta', '1,N2 + M -> N + N + M,O2,7.0^22,-1.6,113200,Ta']


def test_third_body_of_the_model() -> None:
    """A row is compared with the reaction the model uses for its third body: O2 + N with O2 + A (non-reactive species of the model's
    entry), O2 + e- with the explicit electron reaction, not the other way round"""
    db = Database(path='test.h5', schema=Schema.SPECIES_DATABASE)
    model = 'Air_5Spec_8Reac_Test1993'
    db.reactions['O2+A_O+A+O#1'] = Reaction(
        'O2+A_O+A+O#1', {'Reactants': ['O2'], 'Products': ['O', 'O'], 'Arrhenius-Prefactor': 1.66e-8, 'Arrhenius-Powerfactor': -1.5, 'Activation-Energy_K': 59360.0, 'ChemistryModel': [[model, 'N,O']]}
    )
    db.reactions['O2+electron_O+O+electron#1'] = Reaction(
        'O2+electron_O+O+electron#1',
        {'Reactants': ['O2', 'electron'], 'Products': ['O', 'electron', 'O'], 'Arrhenius-Prefactor': 1.661e-8, 'Arrhenius-Powerfactor': -1.5, 'Activation-Energy_K': 59500.0, 'ChemistryModel': [[model, '']]},
    )
    rows = rates.read_rate_table('row,reaction,third_body,C,n,Td,Tx\n1,O2 + M -> O + O + M,N,1.0^22,-1.5,59500,Ta\n2,O2 + M -> O + O + M,e-,1.0^22,-1.5,59500,Ta\n')
    _, lines, _ = rates.preview(rows, 'cm^3/(mol s)', db, 'Test1993')
    assert lines[0][-1].startswith('≠ O2+A_O+A+O#1: T_d 59360 vs. 59500') and lines[1][-1] == '= O2+electron_O+O+electron#1'


def test_reaction_written_differently(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A misprint corrected in one reading: the rows are paired as one item (not 'only in the first' and 'only in the second'); once
    the decision is in the first reading's notes, the readings agree"""
    record = {'format': 'piclas-db extraction record', 'format_version': 1, 'name': 'r', 'data': 'r.csv', 'rate_table': True, 'notes': []}
    header = 'row,reaction,third_body,C,n,Td,Tx\n'
    for name, reaction in (('a', 'NO + M -> N + O + M'), ('b', 'NO + M -> O + O + M')):
        (tmp_path / name).mkdir()
        (tmp_path / name / 'r.extraction.yaml').write_text(yaml.safe_dump(record))
        (tmp_path / name / 'r.csv').write_text(header + f'3,{reaction},"N, O",1.1^17,0,75500,Ta\n3,{reaction},N2,5.0^15,0,75500,Ta\n4,N2 + O -> NO + N,,6.4^17,-1,38400,T\n')
    first, second = str(tmp_path / 'a' / 'r.extraction.yaml'), str(tmp_path / 'b' / 'r.extraction.yaml')
    assert main(['literature', 'compare', first, second]) == 1
    out = capsys.readouterr().out
    assert '1 row(s) agree, 1 difference(s)' in out and 'reaction differs:   NO + M -> N + O + M vs. NO + M -> O + O + M [N, N2, O] (3 row(s), same values)' in out
    assert 'only in the' not in out
    assert main(['literature', 'note', first, 'rows 3: printed NO + M -> O + O + M (misprint), entered as N + O + M']) == 0
    assert main(['literature', 'compare', first, second]) == 0
    out = capsys.readouterr().out
    assert '✓ decided (in the notes)' in out and '4 row(s) agree, the two readings agree (with the decisions above)' in out


def test_set_record_fields(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """literature set: the fields of a record by short names, without editing the YAML (here a fresh rate-table template)"""
    record = {
        'format': 'piclas-db extraction record',
        'format_version': 1,
        'name': 'r',
        'data': 'r.csv',
        'rate_table': True,
        'columns': {'rate': {'unit': None}},
        'quantity': {'assignment': {'chemistry_model': None}, 'mixture': None},
    }
    path = tmp_path / 'r.extraction.yaml'
    path.write_text(yaml.safe_dump(record))
    assert main(['literature', 'set', str(path), 'chemistry_model=Park1994', 'unit=cm^3/(mol s)', 'mixture=mars', 'method=manual']) == 0
    assert 'quantity.assignment.chemistry_model: None -> Park1994' in capsys.readouterr().out
    stored = yaml.safe_load(path.read_text())
    assert stored['quantity']['assignment']['chemistry_model'] == 'Park1994' and stored['columns']['rate']['unit'] == 'cm^3/(mol s)'
    assert stored['quantity']['mixture'] == 'mars' and stored['method'] == 'manual'
    assert main(['literature', 'set', str(path), 'bogus=1']) == 1 and main(['literature', 'set', str(path), 'nothing']) == 1
    assert main(['literature', 'set', str(path), 'frame=lab', 'mass_amu=2.01533', 'target_mass_amu=2.01588']) == 0
    energy = yaml.safe_load(path.read_text())['columns']['energy']
    assert energy == {'frame': 'lab', 'mass_amu': 2.01533, 'target_mass_amu': 2.01588}  # numbers, not strings
    assert main(['literature', 'set', str(path), 'mass_amu=heavy']) == 1


def test_labelled_points() -> None:
    """The points labelled in the picture of a series: first, maximum, last and a few in between, none next to another"""
    from piclas_db.check_plot import labelled  # noqa: PLC0415

    values = np.array([1.0, 3, 5, 9, 7, 6, 5, 4, 3, 2, 1.5, 1.2, 1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3])
    chosen = labelled(values)
    extra = [index for index in chosen if index not in {0, 3, 19}]
    assert {0, 3, 19} <= set(chosen) and extra and all(abs(index - other) > 3 for index in extra for other in chosen if other != index)
    assert labelled(np.array([])) == [] and labelled(np.array([2.0])) == [0]
    assert labelled(np.array([0.0, 0.0, 1.0, 2.0, 1.0]))[0] == 2  # the first point above zero (a threshold)
