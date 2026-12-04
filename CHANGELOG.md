# Changelog

piclas-db starts with version 0.1.0. The minor version (0.x.0) is incremented with each development step until the tool is
feature complete, which will be released as version 1.0.0. The version is defined in `pyproject.toml` only.

## 0.107.1

* tests: independent of a BOLSIG+ installed on the computer running them (tests/conftest.py: an empty data directory per test and
  no bolsigminus on the PATH; the BOLSIG+ tests install their own). With BOLSIG+ installed, test_guide_bolsig_menu went to "Run
  now?" instead of the guide and failed

## 0.107.0

* BOLSIG+ results are reviewed before they are committed: a run adds the result to the store without a commit and draws the four
  quantities over E/N into `bolsig-<database>-<target>.check.pdf` (current directory); `fetch` (and `rebuild`, when it ran BOLSIG+)
  ends with "Review before committing": the pictures, the files added, and the commands (`xdg-open …`, `piclas-db store --commit`,
  `piclas-db push`). `Store.add(commit=False)`
* the same result twice (BOLSIG+ is deterministic) is not stored again, and says so; `fetch` says "already in the store (not
  downloaded or computed again)" for what is there, and "computed (BOLSIG+)" for a run
* `piclas-db guide` → BOLSIG+: the list offers, besides the sets of the store, common LXCat sets to download (suggestions in
  guides.yaml: Biagi-v7.1 He, Ne, Kr, Xe, N2, O2, CO2, CH4; Phelps O2, CO, Ne; Hayashi Ar, Kr, CH4), columns "cross-sections" and
  "BOLSIG+ result" with an explanation above the list; selected sets with a result are skipped (said so), sets whose cross-sections
  are not in the store get the LXCat guide command

## 0.106.1

* diffusion comparison: values below 1e-6 of the largest are counted as the tail (column `Tail`) and not compared: at the onset of
  the ionization coefficient (20 orders of magnitude) BOLSIG+ versions differ by factors that have no practical weight, and they
  dominated `Largest` (+10134 % for He at 4.3 Td, where α/N is far below 1e-6 of its maximum)

## 0.106.0

* `compare` (diff, rebuild): diffusion datasets (E/N -> coefficient) compared as curves: on the same grid value by value, else the
  second interpolated (log-log) onto the first one's E/N; the median and the largest relative deviation and the E/N of the largest
  (values below 1e-12 of the largest left out: the ionization coefficient below threshold). Before: only "values differ"
  (`CurveDifference`; `diff --json`: `curve`)
* `rebuild`: the diffusion datasets that differ in a table of their own (set, dataset, points, median, largest, at E/N, source of
  the rebuilt set), with a legend

## 0.105.1

* BOLSIG+: the downloaded ZIP is looked for in ~/Downloads, ~/Desktop and the current directory (the newest of all)

## 0.105.0

* BOLSIG+, semi-automatic (sources/bolsig.py): you download the Linux ZIP once (bolsigplus<date>-linux.zip, BOLSIG+ may not be
  redistributed); `piclas-db guide` → BOLSIG+ finds it in ~/Downloads (or waits until it is there), installs `bolsigminus` into
  piclas-db's data directory ($XDG_DATA_HOME/piclas-db/bolsig, not the store), and runs it for the selected sets
* `fetch --need bolsig/<database>/<target>` (also from `rebuild` when BOLSIG+ is installed): the input written from the stored LXCat
  download (one database, electron impact on the target, the complete set), the script with the settings of SpeciesDatabase.h5
  (guide presets) or defaults, the result (E/N format: conditions, input cross-sections, transport coefficients) stored as
  `bolsig/<database>/<target>`, version, settings, script and source download in its meta data
* recipe section `diffusion:` (`source: bolsig/biagi-v7.1/ar`, `pair`, `database`, `datasets`): /Diffusion-Coefficients built from
  the result (MOBILITY, DIFFUSION, IONIZATION, ENERGY; `* Parameters` as in SpeciesDatabase.h5); `rebuild` derives it for every
  set of the old file whose result is in the store or that BOLSIG+ can compute, the others are copied (note with the guide)
* fix: `rebuild` replaced /Diffusion-Coefficients by the old file's sets as a whole; now only the sets not rebuilt are copied
* rebuild output: a /Diffusion-Coefficients table (set, source, rebuilt or copied)

## 0.104.0

* `piclas-db guide` → BOLSIG+: a selection list of the electron cross-section sets in the store (one per database of an LXCat
  download: `biagi-v7.1+phelps/ar` gives biagi-v7.1/ar and phelps/ar), with the settings of SpeciesDatabase.h5 where it has a set
  and whether a BOLSIG+ result is in the store; the old file's sets without a result are preselected. Enter: the guide once, then
  per further set its settings and file name
* guide `bolsig/...`: the settings of the chosen set only (presets in guides.yaml, from the attribute `* Parameters` of the old
  file); a set the old file does not use: what to choose

## 0.103.0

* `guide bolsig/<databases>/<target>` (e.g. `bolsig/biagi-v7.1/ar`): the transport data of /Diffusion-Coefficients are BOLSIG+
  results computed from a cross-section set; the guide names the settings of the old file (Tgas, E/N range, points, EEDF, point
  distribution per set), the run online at LXCat or with the local bolsigminus on the stored cross-section file, the file name and
  the citation (Hagelaar and Pitchford 2005). The reader of the result follows with the first output file
* `rebuild`: a note per copied diffusion set with the guide command that would rebuild it

## 0.102.1

* `rebuild`, /Species: the sources (ATcT 1.228, NIST ASD, name, formula, ...) grey, only the attributes in the colour of their
  origin (green from the store, cyan derived, yellow copied); `Row.mark_colors` in common/table.py gives the matches of a cell's
  pattern their own colour

## 0.102.0

* `structure: formula` derives also `InteractionID` (1 atom, 2 molecule, 4 electron, 10 atomic ion, 20 molecular ion; PICLas
  particle_init.f90) and `PreviousState` of every ion (CIon4: CIon3, N2Ion1: N2; read by PICLas as a species name)
* `rebuild`: the derived recipe sets `charges: name` (ChargeIC = charge × e, exact SI; the electron −e) and names every species of
  the old file in `species:` (an empty entry `electron:` is allowed), so that the derivations reach species no source creates
* species tables: `B_e` gives `MomentOfInertia` = h / (8π² c Bₑ) too (diatomic molecules; PICLas computes CharaTRot from it in
  the quantized rotational model), compared and taken like the other table values
* `ChargeIC: from the name (+1 e)` in the reference; the rebuild report shows it as derived (`name`)

## 0.101.2

* `rebuild`: the electronic levels that differ in a table of their own, one row per species, in aligned columns: levels in A and
  B, energies only in A and only in B, sums of the degeneracies in A and B, the energies (a common factor B/A, or how many differ
  and the largest relative deviation), degeneracies that differ (how many, the first one), the source of the rebuilt levels; with
  a legend. `compare` keeps these numbers with the difference (`LevelDifference`; `diff --json`: `levels`); the message is unchanged

## 0.101.1

* `rebuild`: the comparison names the sources of the values that differ: the attribute table has two more columns, the source of
  the old value (what the old file's reference names for the attribute, e.g. `ATcT 1.130`, `NIST CCCBDB`, `own data`) and of the
  rebuilt value (as in the /Species table: `ATcT 1.228`, `Huber 1979`, `formula`, a rate table such as `Johnston 2014`, or `old
  file (copied)`); the table of changed datasets has a column `Source (old → rebuilt)`
* fix: the /Species table took sources from the old file's reference that the copy appends to a rebuilt species (`old file
  (...): ...`), e.g. `Own` for CH4 `Ediss_eV` instead of `ATcT D0`

## 0.101.0

* `rebuild`: `Ediss_eV` of a polyatomic molecule whose value in the old file no ATcT channel reproduces: the weakest bond (lowest
  D0 into two species of the file), noted in yellow with all channels; another bond is a choice in the recipe
  (`dissociation: <A> + <B>`). PICLas uses this value for polyatomic molecules only as a required value, as the upper bound of the
  temperature search of the analysis (5 Ediss) and for QK dissociation of the molecule (`dsmc_polyatomic_model.f90`,
  `particle_analyze_tools.f90`, `dsmc_chemical_reactions.f90`); Bird's relaxation model (VibRelaxProb 3) is for diatomic ones

## 0.100.2

* `rebuild`: a legend below every table (overview, /Species, /Cross-Sections, /Reactions, notes, both comparison tables): the
  colours (store, derived, copied; added, removed, other values; size of a relative difference), the marks of the notes and what
  the columns count (`legend()` in rebuild_report.py)

## 0.100.1

* `rebuild`: the comparison with the old file in two tables: changes of datasets (only in A or B, numerically different, renamed)
  with their message; the attribute differences with the old value, the rebuilt value and the relative difference in aligned
  columns (right-aligned; the path once per entry; the relative difference dim below 0.1 %, yellow below 1 %, red above; values
  new in the rebuilt file green)

## 0.100.0

* `rebuild`: new terminal output. An overview per top-level group (/Species, /Cross-Sections, /Reactions, /Diffusion,
  /Surface-Chemistry, all): the items (species attributes and level datasets, cross-sections, reactions, ...) taken from the
  store, derived by piclas-db (formula, composition, ATcT D0, QK) and copied from the old file, with a coloured bar and the
  percentages; then per group where each item comes from (species: one row per species, source: attributes; cross-sections:
  one row per collision pair; reactions: one row per source); the notes (identified, dissociation, regrouped, note) as marked
  lines; the differences to the old file as a table grouped by kind of change. The original files in one line (count per
  provider). The last two lines (`Rebuilt …`, `Comparison with the old file: …`) as before
* fix: `rebuild` copied an old reaction cross-section that it had rebuilt with the products in another order (old files:
  `REACTION/electron-electron-ArIon1`, rebuilt `ArIon1-electron-electron`): the reaction was in the new file twice. Not copied
  any more; listed as `regrouped … (the same products in another order) (not copied)`

## 0.99.0

* `Ediss_eV` of polyatomic molecules from ATcT (task 3 of the hand-off): `species: {CH4: {atct: …, dissociation: CH3 + H}}` gives
  D0 = ΔfH(0 K) of the fragments − ΔfH(0 K) of the molecule (each fragment with `atct:`), named in the reference
* `rebuild`: for every polyatomic molecule with an ATcT record, the derived recipe lists the channels into two species of the file
  with their D0; the one channel that reproduces the file's `Ediss_eV` (within 0.01 eV) is taken, otherwise the channels are printed
  in yellow (`dissociation … choose one with dissociation: <A> + <B> in the recipe`) and the old value is kept

## 0.98.0

* `rebuild`: the derived recipe uses the ATcT records in the store: every species that one of them matches (formula, charge, heat
  of formation within the tolerance of `atct map`) gets `atct: <ID>` in `species:`, so `HeatOfFormation_K` and `MassIC` come from
  the record (TN 1.228) instead of the old file. Before, the records stored in step 7.2 were not used by `rebuild` at all (only
  by a hand-written recipe with the entries of `atct map --recipe-out`). Species with several close records or none are listed in
  the recipe comments. The derived recipe now writes its `species:` section

## 0.97.1

* `structure: formula`: diatomic molecules get only `SymmetryFactor` (0.97.0 added `NumOfAtoms`, `PolyatomicMol`, `LinearMolec`
  too, which SpeciesDatabase.h5 does not have for them: 43 attributes only in the rebuilt file)

## 0.97.0

* structure attributes derived (task 2 of the hand-off): recipe option `structure: formula` (a derived recipe of `rebuild` sets
  it): `SymmetryFactor` of diatomic molecules and molecular ions, 2 (homonuclear) or 1 (heteronuclear); `NumOfAtoms` and
  `PolyatomicMol` 1 of polyatomic ones (as SpeciesDatabase.h5 has them: PICLas reads them only for polyatomic molecules); the
  reference names it (`SymmetryFactor: from the formula (homonuclear)`)
* CCCBDB pages: the point group of the ground state (column "Conformation" next to the state: TD, C2V, DINFH) gives two new species
  table columns, `symmetry_number` → `SymmetryFactor` (σ: Td 12, D3h 6, C2v 2, D∞h 2, C∞v 1, Dnh 2n, ...) and `linear` →
  `LinearMolec` (C∞v, D∞h); compared in `rebuild --explain --section species` and taken by the rebuild where they match the file,
  like the other CCCBDB values; polyatomic molecules without a point group are named in a note

## 0.96.5

* `build`/`rebuild`: an LXCat process name that a database has twice (Phelps N2: `E + N2 -> E + N2(rot), Excitation`, once in the
  complete set) no longer gives the note `ROTATION/0.02 exists already, … skipped`, which read like a lost process; the note says
  that the name is there twice, which one is used (the complete set's) and which is skipped, each with update time and points

## 0.96.4

* fix: `regrouped (not copied)` compared the LXCat process with its type, so N2(W3) (old header `…, Vibrational Excitation`, download
  `…, Excitation`) was rebuilt as `ELECTRONIC/7.36` and its old `VIBRATION/7.36` copied too; now compared without the type after the
  last comma, as the identification does

## 0.96.3

* fix: `rebuild` copied an old excitation that it had rebuilt under another group, so the new file had both (Phelps N2:
  `VIBRATION/7.35` and `ELECTRONIC/7.35`; PICLas would count the excitation twice). An old ROTATION/VIBRATION/ELECTRONIC dataset
  whose LXCat process (species and process of the header) is rebuilt under another group is no longer copied; listed in yellow as
  `regrouped (not copied)  old path -> new group/key (process)`
* `rebuild`: an old dataset whose LXCat header names no process of the store (LXCat changed the text, e.g. `…, Vibrational
  Excitation` → `…, Excitation`, or the update time since) is identified by species and threshold (of several, the one with the
  same state); printed in yellow as `identified …` and noted in the recipe. Before, such a dataset was left out of `processes:`
  and copied with its old kind (N2(W3) at 7.36 eV stayed VIBRATION, A33)

## 0.96.2

* `rebuild --explain --report`: the Markdown report has the `/Species` comparison too (one table, without colors)

## 0.96.1

* fix: LXCat excitations with the state and the energy in two brackets (Phelps H2: `H2(j0-2)(0.044eV)`, `H2(B3SIG)(8.9eV)`,
  `H(n=2)(15.0eV)`) came out as VIBRATION (only the energy bracket was read): the state bracket decides first (`j0-2`: rotation,
  `V1`: vibration, `B3SIG`, `C1PI`, `n=2`, `RYDBERG_SUM`: electronic), the energy bracket only without a state

## 0.96.0

* LXCat excitations: the kind from the excited state as Phelps and Biagi write it: `N2(rot)`; `N2(v1)`, `N2(v1res)`: vibration;
  an electronic state label `N2(A3,v0-4)`, `N2(B'3)`, `N2(a''1)`, `N2(SUM)`: electronic (also with a vibrational range); Phelps'
  `CO2(0.083eV)` (no asterisk): vibration, `CO2*(7.0eV)`, `Ar*(11.55eV)`: electronic; then the comments
* `rebuild`: where the LXCat text does not say the kind (`E + CO2, Excitation`, 3.85 eV), the derived recipe gives the old file's
  (`kinds:` per process, also usable in recipes by hand) and notes it
* LXCat: of two processes with the same name (Phelps N2: `N2(rot)` twice), the one of the complete set is taken

## 0.95.0

* `rebuild`: the derived recipe takes from each LXCat download only the processes the old file has (identified by their LXCat
  header; `processes:` in the recipe), not all processes of the download (before: ionizations and other processes the old file did
  not have came out as "only in B")
* `rebuild`: vibrational levels (`VibrationalLevel`, e.g. N2) not rebuilt are copied from the old file (before: lost)
* LXCat excitations: vibrational states as LXCat writes them (`N2(v1)`, `H2(v2)`) and, if the reaction text does not say it
  (`CO2(0.083eV)`), from the comments of the process ("vibrational", "rotational"); before they came out as ELECTRONIC
* LXCat ionization without products in the text (`E + Xe, Ionization`, Hayashi XML): single ionization of the target
  (`XeIon1-electron-electron`), with a note
* species tables: a value matches within 0.1 % (before 0.5 %, which let Bird 1994's CO diameter 4.19 match the file's 4.17); a
  value that is the table's rounded to the file's digits stays `≈`

## 0.94.1

* fix: `rebuild`/`build` stopped in the writer (`TypeError: expected bytes, str found`) on a cross-section without a dataset name:
  an LXCat process whose products could not be read from the reaction text; such a process is now skipped with a note naming
  it, the products are also read after `→` and `<=>` (XML downloads), and the writer refuses an unnamed cross-section with a message

## 0.94.0

* `rebuild`: the derived recipe takes the species values that the species tables in the store give (the ✓ and ≈ of `rebuild
  --explain`) with `species_parameters` (source, attributes, species; literature tables first, then CCCBDB, NIST-JANAF); a value
  several tables give: from the first, the others in the recipe notes; values no table gives are copied from the old file
  (attribute by attribute, listed as copied, the old reference kept for them)
* build: a species named in a `species_parameters` selection is created if the database does not have it yet

## 0.93.1

* species tables: large values without exponent (`HeatOfFormation_K` 49970 instead of 4.997e+04) in `rebuild --explain` and
  `literature add -n --compare`

## 0.93.0

* NIST-JANAF as a source piclas-db downloads itself (`sources/janaf.py`): `piclas-db fetch --need nist-janaf/fe-008` stores the
  table as tab-delimited text (tables/Fe-008.txt) unchanged; a downloaded file named with its table ID is recognized by `import`
* the JANAF tables in the store are one species table `nist-janaf/tables` for `rebuild --explain` (delta-f H at 298.15 K →
  `HeatOfFormation_K`; ions from the thermal electron convention to the ion convention); recipes take them with
  `species_parameters: - source: nist-janaf/fe-008`
* `guide nist-janaf`: a selection list (fe-008, fe-009), automatic download

## 0.92.0

* NIST CCCBDB as a source piclas-db downloads itself (`sources/cccbdb.py`): `piclas-db fetch --need cccbdb/ch4` stores the page
  of experimental data (exp2x.asp?casno=<CAS>&charge=<charge>; an ion has the CAS number of its neutral species, the charge
  selects it) unchanged; known: ch2, ch3, ch4, co2, hcn, h3ion1; a page saved by hand (HTML) is recognized by `import`
* the CCCBDB pages in the store are one species table `cccbdb/experimental` for `rebuild --explain` (vib_modes, rot_constants:
  `CharaTempVib`, `CharaTempRot`, `MomentOfInertia`); recipes take them with `species_parameters: - source: cccbdb/ch4` (a database
  page: no review)
* `guide cccbdb`: a selection list of the known species (automatic download)

## 0.91.0

* `literature template ... --species-parameters ... --fill`: the CSV filled from the text of web pages saved as PDF
  (`extract/web_pages.py`): CCCBDB experimental vibrational frequencies (column Fundamental, degeneracy from the symmetry: E, Π ×2,
  T ×3) and rotational constants (the first row of a formula, the others named in a note; only B of a non-linear molecule: a
  spherical top, B ×3), NIST-JANAF tables (delta-f H at 298.15 K; ions into `dfH_298_electron`); the rows are shown as a table,
  the choices as notes (also in the record): a reading to compare with one by hand (`literature compare`)
* `guide`: providers `cccbdb` and `nist-janaf` (save the pages as PDF, import, `--fill`, check, store)

## 0.90.0

* species tables, polyatomic molecules: columns with several values (`vib_modes`: fundamentals in cm⁻¹, `1534x2` for degenerate
  modes → `CharaTempVib` array; `rot_constants`: A B C in cm⁻¹ → `CharaTempRot` and `MomentOfInertia` = h/(8π²cB)); compared with
  the file sorted, value by value; shown with degeneracies counted (`4195 2206×2 4342×3`)
* species tables, heats of formation: `dfH_298` (kJ/mol, ion convention as ATcT) and `dfH_298_electron` (thermal electron
  convention of NIST-JANAF; converted with −5/2 R·298.15 K per charge) → `HeatOfFormation_K` = ΔfH/R
* units of wavenumber, energy and molar energy columns default to cm⁻¹, eV and kJ/mol

## 0.89.2

* fix: `rebuild --explain`, `/Species` stopped with `KeyError: 'CharaTempVib'` as soon as a table of molecular constants was in the
  store (the units of the new attributes were missing)
* species tables: a value of the file that is the table's value rounded to the file's digits (2.6 from 2.618; at least two digits,
  at most 2 % apart, not Tref) is shown as yellow `≈ value` instead of a red `✗`, in `rebuild --explain` and in `literature add -n
  --compare`; the summaries count them (`… 8 rounded`); the legend has two lines

## 0.89.1

* `rebuild --explain`, `/Species`: three lines above the table say what is compared; the column headers name each table in full
  (paper / table, e.g. `bird-1994` over `tablea2-vhs`) and the h5 column with its unit (`h5 [10⁻¹⁰ m]`), so the legend only
  explains the colours
* tables (`common/table.py`): headers with several lines (`\n`)

## 0.89.0

* species tables: molecular constants of diatomic molecules (Huber & Herzberg 1979): columns `omega_e` and `B_e` (cm⁻¹) become
  `CharaTempVib` and `CharaTempRot` (× hc/k = 1.438777 cm K), `D0` (eV, cm⁻¹ or kJ/mol) becomes `Ediss_eV`
* species tables: the column `alpha` becomes PICLas's `alphaVSS` (before: an attribute `alpha` that PICLas does not read; tables
  in the store need no change); `rebuild --explain` skips attributes with several values (polyatomic `CharaTempVib`)

## 0.88.6

* `rebuild --explain`, `/Species`: the legend shows each colour of the table with an example (species cyan, h5 value yellow,
  ✓ green, ✗ red, ~ grey) and names the tables on its own line

## 0.88.5

* `rebuild --explain`, `/Species`: a diameter compared with a table at another Tref than the file's is shown dim as `~ value`
  (not comparable) instead of a red `✗`; the summary counts these separately (`… differ, 3 at another Tref`)

## 0.88.4

* `rebuild --explain`, `/Species`: one row per species as a bordered table; per attribute the h5 value and one column per species
  table (✓ or ✗ with the value of the table), short table labels (A2, 1987 1) with a legend, dref in 10⁻¹⁰ m; attributes that do
  not fit the terminal width beside each other go into a second table below
* `rebuild --explain --section cross-sections|species|reactions`: only these sections (a `sed` on `/Species` also matched a file
  name such as `SpeciesDatabase.h5`)

## 0.88.3

* tables (`common/table.py: render(joined=...)`): columns that belong together without a vertical line between them; the species
  table dry run shows each attribute as one block `omega table  h5`

## 0.88.2

* `literature add -n` of a species table: one bordered table, a column pair per attribute (table value with ✓/✗, file value),
  numbers right-aligned, a count of matches, differences and values the file does not have

## 0.88.1

* species tables: a constant may be Bird's `viscosity_index` too (Bird 1987: μ ∝ T^0.7 for every species, stated in the text),
  converted to PICLas's omega like a column

## 0.88.0

* species parameter tables (`species_tables.py`): values per species for `dref`, `Tref`, `omega`, `alpha` and Bird's
  `viscosity_index` (PICLas's omega = index − 0.5), e.g. Bird 1994, Tables A1–A3; `literature template --species-parameters
  ATTRIBUTES --constant Tref=273`, checked and stored with `literature add`
* `rebuild --explain`: a section `/Species`: every species attribute with a value in a stored table, ✓ match or ✗ differs (h5 and
  table value, table and row)
* recipes: `species_parameters` (source, optional attributes and species); the build writes the values with the citation per
  attribute into the species' reference; pending tables need `--allow-unreviewed`
* `literature add -n` of a species table: every row in SI units, with `--compare` each value against the database; `literature
  compare` of two readings of a species table (double entry of scanned tables such as Bird 1994)

## 0.87.1

* `atct map --species`: `all` for every species but the electron; a list in one argument (zsh passes an unquoted `$species` as one
  word) is split at blanks and commas

## 0.87.0

* ATcT IDs: an ID typed with `*` (`atct/630-08-0*0`) was turned into `630-08*0*0` (HTTP 404); now IDs are accepted as typed and
  stored under the store's name (`630-08-0-0`)
* `guide` menu, ATcT: a check list of known IDs (symbol, PICLas name, ATcT ID, store: Ar, Ar⁺, C, C⁶⁺, CO, N₂, H₃⁺ as found by
  `atct map` for SpeciesDatabase.h5), further IDs typed with e
* commands in the output on a line of their own, in the command color, with a gray comment of what they do
  (`piclas-db push   # the new files into the private repository`): guide, fetch (files not downloaded automatically: the guide
  command), the store update warning (`piclas-db store --commit`), store --commit/--check/--remove (`common/style.py: command_line`)

## 0.86.2

* `guide` menu, ATcT: no empty check list (it looked as if the menu hung); the way to the IDs (`atct map`, `atct search`) and a
  question for them instead; Ctrl+C or Ctrl+D in the menu ends it without a traceback

## 0.86.1

* `guide` menu, NIST ASD check list: columns with a header, `symbol` (Ar⁺, C²⁺, ...), `piclas` (ar, arion1), `NIST` (Ar I, Ar II)
  and `store`; names entered by hand get the same columns

## 0.86.0

* `guide` menu: a column "download" (automatic or, in gray, by hand); for a source piclas-db downloads itself (NIST ASD, ATcT)
  a check list follows: the default list (NIST: the 19 atoms and atomic ions of SpeciesDatabase.h5, with their spectra), those
  already in the store unselected; Space selects, a all/none, e enters further names by hand; the selection as one line below the
  list; then the command `piclas-db fetch --need ...` (one line, for scripts and CI) and "Download now?"
* guides.yaml: `automatic` per source (dataset pattern, question, default list); the overview names the automatic download

## 0.85.0

* `rebuild`: the electronic levels of every atom and atomic ion come from NIST ASD, also without a NIST reference in the old file
  (before: only with the reference or `--levels-from-nist`); bare nuclei (no electrons: HIon1, HeIon2, CIon6) are named as such
  (no NIST spectrum, one level); molecules are listed as "not in NIST ASD (molecular constants: not implemented yet)"

## 0.84.1

* `extract --table`: a red ✗ when a series' values with their unit are no cross sections (outside 1e-28 to 1e-14 m^2), e.g. 140
  "cm^2" from a header whose 10^-18 the text layer garbled, with the command to set the unit; the label of a column that carried
  the shared unit drops the garbled unit text (`u(x IO-'' Xe+` -> `Xe+`)

## 0.84.0

* `extract --table`: a table across the page whose middle is free (Krishnakumar and Srivastava 1988, Table 6: Kr on the left,
  Xe on the right) is read over the whole width, not as the caption's column of a two-column page (whole width wins when it has
  as many data rows and more columns); '—' cells (an ion not formed) count as cells, so such rows are data rows
* energies printed from high to low: the series in increasing order (the raw copy as printed), no longer a "parameter table"
* a unit printed once over all value columns (`σ(×10−18 cm2)`) applies to every column; before, it went to one column and the
  others got the default 1e-16 cm^2

## 0.83.3

* `guide nifs/...`: the terms name the page of the NIFS regulations (https://dbshino.nifs.ac.jp/help/help2e.html)

## 0.83.2

* `guide nifs/...`: the way into the database: "ENTER" under "NIFS Database Entrance" (https://dbshino.nifs.ac.jp/nifsdb/), log
  in, choose AMDIS ION (or EXC, REC, DIO, CHART, AMOL, CMOL), search by element, initial and final ionic state, data type, source
  type, and note the reference of the matching record

## 0.83.1

* `guide` menu: three aligned columns, name, URL and description (with a header line); after the choice the direct command
  (`piclas-db guide <source>/<dataset>`); guides.yaml: `name`, `url`, `description` per source
* tests: type of the menu's result checked (ty over the tests)

## 0.83.0

* `guide` without arguments: in a terminal a selection list of the guided sources (arrows or j/k, Enter, q), then what the
  source offers and a question for the dataset (with an example as default); not in a terminal: the overview of all sources
* every guide lists what piclas-db reads of the source (✓) and what is not implemented yet (– not yet), e.g. LXCat swarm data
* new guides: `literature` (papers and books: import, extract, check, store), `atct` (heats of formation, usually fetched), `nifs`
  (NIFS AMDIS: registered users only, copies may be kept for four weeks, so NIFS files are not stored; the data reach the store
  through the papers NIFS cites)

## 0.82.1

* `literature list`: the paper key and extraction names are never cut or wrapped (grep, copy); on a narrow terminal the
  citation, then the DOI are left out (with a note) instead of squeezing all columns; `literature list KEY` also takes the start
  of a key (`park-199`: all Park papers of the 1990s)

## 0.82.0

* `rebuild --explain`: zeros are a category of their own. A point with σ = 0 that the source has at the same energy counts for
  the source (also its threshold point); a σ = 0 point that no source has is a zero set by hand (a barrier PICLas should set
  itself): listed in yellow as `σ = 0 added: 7, 11 eV` and no longer as "not explained", so the status follows the points with
  σ > 0 only (the example with zeros at 7 and 11 eV around a two-point source: complete, 2 zeros added). Summary: "N with σ = 0
  added in no source"; report and recipe draft name them (a zero before the first point stays the recipe's `zero_at`, others are
  noted as not rebuilt)

## 0.81.3

* `rebuild --explain`: section lines across the terminal: `══ /Cross-Sections ═══`, `══ /Reactions ═══` for the groups of the
  file, `── Ar-electron ───` for each collision pair; reactions: rows fitted to the terminal width like the cross-sections (long
  lists of chemistry models continue at the same column)

## 0.81.2

* `rebuild --explain`: in the groups of the file: `/Cross-Sections` (collision pair, dataset group ELECTRONIC, VIBRATION,
  REACTION, ...) and `/Reactions`; each dataset on one line with its sources as far as the terminal is wide, the rest on the next
  line at the same column (wrapped at blanks); on a narrow terminal (less than 70 columns left for the sources) the sources go
  below the dataset, further left

## 0.81.1

* `rebuild --explain`, reactions: every difference names the side of each value, `C: h5 2e+21, table 1e+21 (×2)`, and the table
  and row (`[table = farbar-2008/table2-rates-air row 9]`), with a legend line (h5 = the database explained, table = the rate table
  in the store); compact: the chemistry models with the same outcome on one line, the first on the line of the reaction (most
  reactions: one line), differs first and "no table" last; `same values in` only when not every model matches
* cross-sections: σ = 0 at the threshold on the dataset's line; no "not explained" line for unknown datasets (all points)

## 0.81.0

* `rebuild --explain`: new terminal layout with colors: grouped by collision pair, one row per dataset with ✓/!/✗ and its status
  (complete, combined green; partial yellow; unknown red) and number of points; below it its sources in aligned columns: energy
  range, points, lxcat/paper, database (highlighted), species, process; notes such as "over the laboratory energy" in yellow;
  reactions: name and Arrhenius values aligned, one colored row per chemistry model (match, missing, differs); `--color`

## 0.80.4

* `store --commit`: also commits changed or new files under `notes/` of the private store (runbook `fill-store.md`, `findings.md`);
  the hint for uncommitted changes says so

## 0.80.3

* `import`: under a download whose smaller parts are ignored, the processes that none of the parts has are listed by name (e.g.
  the Ar+ / Ar processes of Phelps when the separate Phelps file was downloaded for e / Ar only)

## 0.80.2

* LXCat overview: the headings of the legend parts (database and collision pair) on a gray box

## 0.80.1

* LXCat pictures: one overview at the beginning with everything the download contains (all databases and collision pairs),
  numbered through the file; the legend in parts, one per database and pair, each headed in bold with the pair's line style;
  colors by kind, a symbol per process across the file; the single pages numbered "7 of 10" through the file

## 0.80.0

* `import`: every LXCat process is compared with the processes in the store: a file whose processes are all there with the same
  numbers is not stored ("nothing new"); otherwise the new and updated processes are listed by name; the same process and update
  time with other numbers is refused at import (before: only the build stopped)
* `store --check`: LXCat files whose processes are all in other stored files (redundant), and conflicts; `store --remove FILE`
  removes redundant files only (committed in the private repository)
* LXCat pictures: legend entries and titles carry the LXCat database (`3 Biagi-v7.1 electronic 11.5`); a download with several
  databases gets an overview and pages per database (before, the processes of the second database with the same key as one of
  the first were not drawn)
* `docs/design/duplicate-data.md`: the rule (the unit is a single LXCat process), what is done, what is open

## 0.79.1

* `import`: a LXCat file whose processes are all in another file of the run (one database of a combined download, e.g.
  Biagi-v7.1 alone next to the Biagi-v7.1 + Phelps ZIP) is ignored ("part of that download"), the largest download is kept;
  pictures of earlier dry runs (`*.check.pdf`) in the folder are listed as such and ignored
* LXCat pictures: matplotlib warnings no longer break the progress bar line; the y range is set only when it is a valid range

## 0.79.0

* `import` (data files): first a list of all files considered, each with what it is; LXCat files with the same data (Download.zip,
  its unpacked `Cross section.txt` and `.xml`, a copy saved under its own name) are imported once, preferring the ZIP (TXT and XML
  checked against each other), then a file named with its date, then TXT; the others are marked "the same data as ...: ignored".
  The same processes with other numbers are an error. Files that are not data (the PNG of the ZIP) are listed as ignored
* `import -n`: the pictures are drawn after all files were checked, and only when none failed ("pictures not drawn: N file(s)
  failed"); each result line gives the time it took
* progress bar of the pictures: counts finished pages, so it ends at 100 %

## 0.78.2

* `build`: `database:` takes the database of exactly that name first (`Biagi` and `Biagi-v7.1` are two LXCat databases), the start
  of a name only when no name matches exactly; before, both matched `Biagi` and the build stopped
* `recipes/gec-argon.yaml`: `source: lxcat` with `database: Biagi-v7.1` and `Phelps`: works with one download of both databases,
  one file per database, or files imported at different times (test: the three builds are identical)

## 0.78.1

* `guide` (LXCat): LXCat lists two Biagi databases, "Biagi" (transcription of Magboltz) and "Biagi-v7.1" (Magboltz 7.1): the
  guide says which one to select exactly and how to ask for the other; database names keep their case after the first letter
  (`Biagi-v7.1`); with Phelps for Ar, He, Xe the ion projectile (Ar+) is selected too (Phelps' ion data, e.g. Ar+ / Ar of the GEC
  recipe)

## 0.78.0

* `import`: an LXCat file with the same processes as another file of the run is skipped ("unpacked copy of the ZIP?"), so
  LXCat's `Download.zip` and its unpacked `Download/Cross section.txt`, `.xml` are stored once; in `--source-dir` ZIPs come first
* `guide` (LXCat): three ways to save the data, the first that works: a) "Download data" (`Download.zip`, imported as it is, nothing
  to rename or unpack), b) right-click, "Save link as..." with the proposed name, c) select all and copy from the browser

## 0.77.4

* `guide` (LXCat): starts at the data center https://nl.lxcat.net/data/set_type.php; the database links www.lxcat.net/<name> are
  no longer printed (they redirect to LXCat's news page)

## 0.77.3

* LXCat picture, single pages: the color, symbol, line style and legend entry of the process on the overview page ("7 electronic
  8.9"), the database's dataset wide and pale in the same color
* `import -n`: progress bar while the pictures are drawn (pages done, elapsed time, time left); the `--compare` database is read once
  per run, not once per download

## 0.77.2

* LXCat picture, overview page: drawn as LXCat does, every process numbered with its own symbol and line style, and the colors
  of 0.77.1 by kind; the database's dataset wide and pale underneath in the same color; legend beside the plot, the counts per
  kind in the title. Overview and pages ordered by kind (elastic, rotation, vibration, electronic, ionization) and threshold;
  each page titled with its number ("7 of 19") as in the legend

## 0.77.1

* `import -n`, LXCat picture: first an overview page per collision pair with all cross-sections, as LXCat draws them (one color
  per kind, excitations thin, the database's datasets thin and dashed in the same color, legend with kinds and counts), then each
  cross-section on its own page as before

## 0.77.0

* `import -n`: every LXCat download is also drawn, `<file>.check.pdf` in the current directory (not in the download folder), one
  page per cross-section as converted for PICLas, first/maximum/last point labelled; `--compare DATABASE` draws the dataset of the
  same pair, kind and key beside it and names the cross-sections the database does not have
* `import`: a file without a retrieval date in its content takes it from a `YYYY-MM-DD` in its name (printed as "from the file
  name"); the hint for a missing date proposes such a name
* `guide` (LXCat): download into an empty folder (~/Downloads/lxcat); if the zip download fails, copy the data from the browser
  into a file with the proposed name `lxcat-<databases>-e-<target>-<today>.txt` (`.xml` for XML); the import hint names that
  folder and the dry run first

## 0.76.3

* `guide`: the LXCat species step names the projectile first (e, then the target; LXCat lists ion data such as Ar+, He+, Xe+ beside
  it); species as LXCat writes them (CO2, N2, not co2); the parts that differ per dataset (database, species, links) highlighted
  in bold yellow (color role `value`); `--color` for `guide`

## 0.76.2

* `literature list`: DOI and citation in two columns (DOI gray); the citation gives way first in a narrow terminal (cut with …), so the
  other columns keep their width

## 0.76.1

* `literature list`: below the table, when something is pending, the four review commands (checklist, as a GitLab issue, for every
  pending extraction, approve), each with a gray comment saying what it does

## 0.76.0

* `literature checklist PAPER/NAME`: the steps of a review, explained, for the kind of extraction (rate table, by hand or from the
  text layer; raw copy; data series; fit formula), with the commands and check boxes; `--markdown` as a GitLab issue body,
  `--pending` for every pending extraction (`-o DIR`: one file each)
* `literature checkout PAPER/NAME -o DIR`: a stored extraction (data and record) into a working folder, with the path of the paper;
  nothing in the store changes

## 0.75.0

* `literature set`: `mass_amu`, `target_mass_amu` (as numbers) and `energy_unit`; a laboratory energy frame (`frame=lab`) needs the
  masses, so a formula in the laboratory frame (Janev et al. 2003) can be completed by command
* Docs: Janev Eq. 209 is on PDF page 87 (was 85)
* Picture of a dry run: the y axis spans at most six decades below the maximum (a fit formula's steep onset stretched it over
  fifty); the first label is the first point above zero; labels within 1.3 decades are stacked

## 0.74.1

* Picture of a dry run: a series has its first point, maximum, last point and a few in between labelled with row number and values as
  printed (paper units), placed inwards and stacked when close; a rate table's ratio panel is labelled with the ratio at 1000 and
  30000 K for rows with other values

## 0.74.0

* `literature add -n` draws what it checked into `<name>.check.pdf` next to the record: a series as sigma(E) in PICLas units, with
  `--compare` the database's dataset of the same assignment underneath (`--compare` now works for series too); a rate table as
  k(T_x) per reaction, one page each, with `--compare` the database's reaction dashed and the ratio database/paper below

## 0.73.0

* `extract --table` for data tables: the table as printed is the raw copy `<table>-raw.csv` with its record (was `<table>-table.csv`
  without one), named and stored like the raw copy of a rate table; each series records `derived_from` it, and `next:` lists it
  first; its dry run counts its rows (said 0). Tables of fit parameters keep `<table>-table.csv` (they are the dataset)

## 0.72.0

* `extract --table` for data tables: colored output like the rate tables; per series the header, what to check (an error
  column, flagged with the command to delete it; a power of ten the text layer garbled in the unit; the missing assignment), each
  with its command, and under `next:` the commands to check and store the series to keep

## 0.71.1

* `literature add -n --compare`: a record whose chemistry model the database does not have (Park 1990) is compared with all models,
  with a note; before, every row was `– not in <model>`, which said nothing about the values

## 0.71.0

* `literature set RECORD FIELD=VALUE ...`: fields of a record by short names (chemistry_model, unit, mixture, method, pair, kind, key,
  frame), without editing the YAML; `literature compare` suggests it for a differing unit or chemistry model

## 0.70.1

* Scans read cell by cell (`extract --ocr --columns ...`): a progress bar with the cells done, the elapsed time and the time left
  (a spinner while the whole page is read); the cells are read in parallel (one Tesseract process each, up to 16 at a time,
  as many as there are CPUs); the page-wide OCR no longer re-reads exponents the cells read anyway
* Hints name page ranges as `--page` takes them (`6-7`, not `6, 7`)

## 0.70.0

* `literature compare`: rows that differ only in how the reaction is written (a misprint corrected in one reading, the same third
  body and values) are paired, and rows with the same pair of reactions shown as one item (Park 1993: 1 item instead of 20); a
  decision recorded in the first reading's notes makes them agree (`✓ decided (in the notes)`, exit code 0)

## 0.69.0

* `literature add -n --compare`: a row with a third body is compared with the reaction the model uses for that third body (the
  explicit one, or the M reaction whose non-reactive species of the model include it); before, any reaction with the same
  reactants and products was taken (Park 1993: O2 + N matched O2 + e-, NO + NO matched NO + A, hiding findings A16 and A19)

## 0.68.0

* `extract --rates --rows R18,R19`: only these rows of a table are converted and checked, the record notes it (Plane et al. 2015:
  2 of 31 reactions, before 19 "not converted" messages for rows nobody needs); an unknown row label is an error naming the
  table's rows

## 0.67.6

* `literature add -n`: ends with `next: store it` and the commands in the command color: the raw copy first if it lies next to
  the record, the record, `piclas-db push` (was a plain "Store it with: ...")

## 0.67.5

* The two values that differ (`X vs. Y`) are highlighted white on red in `literature add -n --compare` (rows with a chemistry
  model) and `literature compare`; tables can mark parts of a cell (`Row.marks`, `paint_marked`); color role `alert`

## 0.67.4

* `literature add -n`: C also as in the paper (its unit in the column header) next to the converted C, to find the value on the
  page; in a row with other values both are colored alike
* `--color` applies to its own call only (it stayed in effect for later calls in the same process, e.g. in tests)

## 0.67.3

* `extract --rates`, option c) for an unbalanced row: the check before deleting is written out (the database comparison must show
  `–` in the row's last column), with its command

## 0.67.2

* `extract --rates`: for a reaction that does not balance, the three options written out with what each does and its command:
  a) keep as printed (`literature note`), b) correct it (`literature row ... set`), c) leave it out (`literature row ... delete`)

## 0.67.1

* `literature add -n --compare` without a chemistry model in the record: `=` names the models that take the paper's values
  (`= N2+C_CN+N#2 (Johnston2014, Park1994)`); `≠` is gray (another paper's reaction, other values expected), not red

## 0.67.0

* `literature list`: one bordered table, a line per paper (key, DOI and citation cut to the terminal's width; DjVu books as
  `book scan`) followed by its extractions (page, table, kind, rows, method, review status: green approved, yellow pending, red
  rejected); a colored summary with the counts and the review command when something is pending; `literature list KEY ...` shows
  only those papers

## 0.66.1

* `literature add -n --compare`: with a chemistry model in the record, only that model's reactions are compared; a row the model
  does not have is `– not in <model> (in: <other models>)` instead of a difference with another paper's values (Laux 1995 rows 17,
  18: the reverse exchange reactions, which PICLas computes from the forward rate)

## 0.66.0

* `literature compare`: colored (green agree, red differing values, yellow a row in one reading only) and, for every difference,
  the command for either outcome: correct the first reading (`literature row ... set/add/delete`, pre-filled with the second's
  values) or record that the second is wrong (`literature note`); when the readings agree, the note for the double entry and the
  next check
* `literature row`: `ROW@SPECIES` selects the row of one third body (`set 1@O2 C=7.0^22`, `delete 1@O`); a row listing several
  species is split so that only that one changes

## 0.65.0

* `literature row RECORD add|set|delete|keep ... [--note]` and `literature note RECORD TEXT`: corrections of a rate table and its record
  by command; written only if the table stays readable; a row that does not balance is flagged; the reason goes into the notes
* `extract --rates` output: marks and colors, and for each item to check the command that corrects it (pre-filled with the
  reaction where it could be read); the record keeps facts and decisions, the to-dos stay in the output
* A color scheme for the whole tool (`piclas_db/common/style.py`, documented in `docs/configuration.md`): green ok, yellow check,
  red error, cyan commands, bold headings, gray details; `--color` for `extract` too
* Column tables: lines below a table (page numbers, sentences) are no longer taken as third-body rows (false "not converted" rows
  in Laux 1995 and Johnston 2014); a reaction set in two words (`N+N→N+2` `+e−`, reaction 24 of Park 2001 and Gökçen 2007) is read
  whole again

## 0.64.1

* `extract --table`: a data table printed in two halves side by side (repeated header) is read as one table, the right half
  below the left (Man et al. 1987, Table 4: 103 points of e + Xe+ ionization instead of a series per column)

## 0.64.0

Ported from rename-papers 0.12.0, and DjVu for piclas-db:

* Open Library as the last fallback for books without DOI (`openlibrary_search`, `from_openlibrary`, `family_of`): title lines of
  the first page, or the file name words of a scan; the same checks as other search hits; the citation gets the ISBN
  (`reference_from: openlibrary`). Park 1990 (Wiley), which Crossref and OpenAlex know only by its reviews, is found
* Scans without text: fitting search hits are ranked by their title differences against the file name (two titles of a paper
  series both fit the name's words; the one running along the name wins)
* DjVu book scans as papers: `import --literature` accepts them (text layer by `djvutxt`, page count by `djvused`, stored with their
  extension); `import` without `--literature` names the right command; `extract` explains how to enter a book table by hand
* Fixed: the paper overview crashed when a column had no text at all (width 0)

## 0.63.5

* `literature add -n --compare`: a legend below the summary explains the marks and colours (=, ≠ with yellow, green and red, –),
  that Tx is not compared and that C is in PICLas units

## 0.63.4

* `literature add -n --compare`: in a row with other values the row's name is yellow and each compared value (C, n, T_d) green
  where it matches the database, red where it differs (instead of the whole row red)

## 0.63.3

* `literature add -n --compare`: a row with other values (`≠`) is red as a whole, not only its last cell
* Gray (bright black) instead of the faint attribute for dimmed text everywhere (table borders, marks); some terminals do not show
  the faint attribute

## 0.63.2

* `literature add -n --compare`: the database column is coloured, `≠` (other values, the closest reaction) red, `=` green, `–` dim;
  the summary line likewise; `--color` for `literature` as for `import` and `diff`

## 0.63.1

* `extract --table --ocr --columns reaction,M,...` without `--rates` (the OCR copy of a scan as a reading aid) uses the cell reader;
  before, the old table reader was used and reported `table 2 not found`. The hint after it points to entering the table by
  hand (tutorial T6) instead of storing or converting the OCR copy

## 0.63.0

* `literature compare FIRST SECOND`: two readings of one rate table (double entry) row by row per third body; differences named
  with the reaction as written in the table, differing units or chemistry models of the records reported; exit code 1 if they
  differ
* Documentation: the two ways to a rate table (from the text layer; by hand with double entry for scans) in `docs/literature.md`
* Tutorial T6: rate tables from papers, with Farbar 2008 (text layer) and Park 1993 (scan, double entry) as worked examples

## 0.62.0

* Scanned reaction tables cell by cell: `extract --table --rates --ocr --columns reaction,M,Tx,C,n,Td,skip` (roles from left to
  right) reads every cell on its own with the characters of its column, the exponents of C again from an enlarged crop; systematic
  OCR errors are translated and marked (`N,` → N2, `O*` → O+, `—>` → →, a lost subscript of Tₐ), uncertain cells noted per row.
  Measured on Park 1993 and 1994: not usable as a draft (exponents and controlling temperatures mostly wrong); the raw copy is an
  aid for entering scans by hand
* A reaction read as one word (a scanned cell, or set without spaces) is no longer joined with the words of the next columns
* Fixed: a crash when a marked reaction (`?`) had third-body rows

## 0.61.0

Ported from rename-papers 0.10.0:

* Ranking of fitting search hits: the page count of the PDF against the record's page range comes after the title differences and
  before journal and year (`page_range`, `page_fit`, `pdf_pages`): the whole book of Huber and Herzberg 1979 (about 730 pages) is
  no longer taken for its chapter 2 (pages 8-689), a journal article (pages 76-90) wins against its conference version by its
  page count alone

## 0.60.2

* `import` of a PDF without `--literature`: the error names the commands to use (`import FILE --literature -n`, then without `-n`)
  instead of "binary file, not an LXCat or NIST ASD download"

## 0.60.1

* `literature add` (and `add -n`) of a PDF instead of an extraction record: an error naming `piclas-db import FILE --literature` instead
  of a traceback; files that are not text or not a record are reported as errors too

## 0.60.0

Ported from rename-papers 0.9.1:

* Search hits (Crossref, OpenAlex): the whole-title check tolerates up to 5 % differing letters and digits in titles of 20 or more
  (approximate substring matching, Myers' bit-parallel algorithm: `edits`, `title_errors`, `title_share`), for OCR text layers of
  old scans (Man et al. 1987: `Ar+` read as `AI+`); shorter titles must match exactly
* Fitting hits are ranked by fewest differing title characters first (siblings of a paper series), then journal and year on the
  page, then the search order; the journal is also looked for in its abbreviated form (`short-container-title`)
* Without any hit taken, the notes name the closest rejected Crossref hit with the share of its title on the page

## 0.59.0

* Reaction tables with columns (`piclas_db/extract/reactions.py`): `extract --table --rates` reads them character by character from
  the text layer (baselines from the text matrix, exponents by size and position, sub- and superscripts joined, rotated margin text
  ignored, Type 3 characters without height grouped by baseline; `char_words` in `extract/table.py`) and converts them column by
  column: roles from the headers (`--columns` to set them), third-body sub-rows with inherited values, two halves side by side,
  a second table on the same page (`--table 4,5`), continuation pages; whichever of this and the formula reading converts more rows
  is used. Laux 1995 (34 rows), Johnston 2014 Tables 4 and 5 (54 per third body), Park et al. 2001 (118) and Gökçen 2007 (76)
  convert like the hand-made drafts
* Math glyphs without Unicode mapped by font (AIAA, Elsevier, Realpage, TeX); `--glyphs` for others
* Every converted reaction is checked for element and charge balance; reactions without reactants or products are rejected
* Scans (`--ocr`): decimal commas and minus signs repaired, exponents re-read enlarged; species are still misread, so scans give
  only a raw copy to work from and few rows
* Names without dots (`tablea1-raw` for Table A.1)

## 0.58.0

* `extract --table` of a reaction table writes the raw copy as `<table>-raw.csv` with a record (`raw_table`, stored with
  `literature add`, not used by builds)
* `extract --table --rates [MIXTURE]` also converts the raw copy into a rate table `<table>-rates[-MIXTURE].csv` with its record:
  reactions in rate-table notation (`N+2` → `N2+`, `E−` → `e-`, stoichiometric factors, M/A as molecules/atoms with a note), C, n
  and T_d from the printed coefficient, the unit of C from the caption (`--rate-unit` otherwise), `--chemistry-model`, the mixture
  (`quantity.mixture`) and `derived_from` the raw copy; rows that cannot be read (misprints, irregular digit groups, unknown
  species, other formula shapes) and third bodies on one side only are listed for the user. Farbar 2008 gives the draft table
  except the misprinted row 15F, which is flagged
* `literature list`: one line per extraction with page, table, kind (raw copy, rate table with mixture and chemistry model, ...),
  rows, method and review status; `literature add -n` names page and table
* Rate tables are named `<table>-rates-<mixture>`, raw copies `<table>-raw`

## 0.57.0

* `literature add -n RECORD.yaml`: checks an extraction without storing it; a rate table is shown row by row as understood
  (reaction, third bodies, C in PICLas units, n, T_d, Tx); `--compare DATABASE.h5` looks every row up among the database's
  reactions (same values, closest with differences, absent)
* Positional words after options are accepted (`literature add -n RECORD.yaml`)

## 0.56.0

* `extract --table` reads reaction tables (rows with a reaction arrow and a rate coefficient): cells row by row (label, reaction,
  rate coefficient as printed), tables across the page with a free middle (the caption's column first, then the whole width),
  sub- and superscripts set lower or higher joined to their line, exponents on a line of their own joined to their row, section
  headings inside the table and page numbers below it skipped, TeX font positions cleaned (`!`, `(cid:0)`, `(cid:2)`, `1:6`); the
  raw CSV is written with a hint to `literature template --rates`. Farbar 2008 (47 rows), Boyd 2007 (37) and Plane 2015 (31) are
  read; before, `table 2 not found`
* Captions also `Tabelle A.1:` (German theses)

## 0.55.1

* The tests run before every push (pre-commit hook `pytest` at stage `pre-push`; `prek install` installs the pre-commit and the pre-push
  hook); the other hooks stay on commit

## 0.55.0

Ported from rename-papers 0.8.1:

* Of several fitting search hits (Crossref and OpenAlex), the one whose journal or book title and year are on the first pages is
  taken, else the first in search order (`evidence`, `best_hit`); Crossref is asked for 5 hits instead of 3. Fixes Park et al. 2001,
  which a search matched to its conference version (AIAA paper 2000-210, same title and first author, 2000)
* The optional pdfplumber import is marked for ty (`import-not-found` where it is not installed, e.g. in CI)

## 0.54.2

* Year of a paper (key, citation): the printed issue (`published-print`) before Crossref's `issued`, which is the earliest date
  and often the online-first year (Park et al. 2001 got `park-2000`)

## 0.54.1

* Warnings of pdfminer (under pdfplumber) about incomplete font descriptions of older PDFs ("Could not get FontBBox ...") are no
  longer printed; they broke through the progress bar of `import --literature`, the text was extracted anyway

## 0.54.0

Ported from rename-papers 0.7.1:

* Search hits (Crossref and OpenAlex) are taken only if their whole title is in the text, in order (`title_in_text`: letters and
  digits only, so line breaks, hyphenation, accents and formula spacing do not matter), and the first author's family name is on the
  page (`author_found`, now on letter runs: `Janev1,2`). Replaces the 90 % word count, which still accepted a report's page for a
  chapter of its author whose two long title words were on it. DOIs found in the PDF or its name keep the 60 % word check; scans
  compare 60 % of the title words and the author with the file name
* OpenAlex fallback after the Crossref search, for reports, theses and books without DOI: query with the title lines of the first
  page (`title_lines`, up to the byline), at most one request per paper, `mailto` from the configured user, `$OPENALEX_API_KEY`;
  errors (unreachable, HTTP 429) in the notes without marking the run offline; papers found there may have no DOI (stored with the
  citation, `reference_from: openalex`)
* `fetch_json` (whole answer, service named in errors) under `get_json`; `ẞ` → `SS` in keys

## 0.53.2

* `--review`: links and PDFs are opened with `xdg-open` (`open` on macOS) detached from the terminal and without its output, so browser
  log lines no longer appear in the review

## 0.53.1

* `--review`: `o` on a paper without DOI opens a Google Scholar search for its file name instead of nothing; `p` opens the PDF

## 0.53.0

* `import -n --review`: decide now, import later: nothing is stored, `y` approves a paper with its key, DOI and citation; the next
  `--review` without `-n` imports the approved papers first without asking, then asks for the rest
* `-n` as short form of `--dry-run` (the only command with a dry run is `import`)

## 0.52.0

* DOI by Crossref search (ported from rename-papers 0.5): a search hit needs at least 90 % of its title words in the text (was 60 %)
  and the first author's family name there, compared with umlauts spelled out and with accents dropped (`author_found`); DOIs found
  in the PDF or its name keep 60 %; for scans the file name is compared (60 %, with the author). Fixes a real false match: a
  dissertation whose title page names the author of a chapter with a similar title (7 of 10 title words)
* Keys from authors: umlauts are spelled out (`ä ö ü ß` → `ae oe ue ss`, all-caps names stay all caps, decomposed umlauts included),
  other accents dropped: Müller → `mueller-1990`, Gökçen → `goekcen-2007` (was `muller-1990`, `gokcen-2007`). Keys of papers already
  in the store do not change; a new automatic key may differ from an older one of the same author

## 0.51.0

* `import --literature`: numbered blocks (`[7/18]`) with separator lines and, after the last one, an overview table with one line per
  paper; `--checklist FILE` writes it as a Markdown checklist with the DOI links
* `import --literature --review`: after the overview, the papers still to decide one at a time: open the DOI link, import, change
  key, DOI or citation (looked up again), skip, stop; skipped papers are remembered in `.piclas-db-review.yaml` of the current
  directory, so the same command continues later (`piclas_db/commands/paper_review.py`)

## 0.50.0

* `import --literature` recognizes a paper that is in the store as another file (cover page added or removed, watermark, other
  download): same DOI, or for papers without DOI at least 70 % of the word sequences of the first 8 pages
  (`piclas_db/sources/same_paper.py`); marked `≈` with the reason and the page counts, not imported; `--new-version` keeps the file as a
  further version under the paper's key; suffixed keys are only given to different papers

## 0.49.1

* `import --literature`: a paper already in the store (same sha256) is reported as such (`= key`) before any lookup; before, it
  failed with "needs --doi or --reference" when imported again without them

## 0.49.0

* `import --literature`: progress bar with counter, percentage and spinner on the terminal while the papers are looked up at
  Crossref (stderr, cleared before each paper's block; nothing when redirected) (`piclas_db/common/spinner.py`)
* `--color auto|always|never` for `import` and `diff`; `FORCE_COLOR`/`CLICOLOR_FORCE` force colors into a pipe (e.g. `tee`),
  `NO_COLOR` switches them off

## 0.48.0

* `import --literature` output: one block per paper with a status mark (green ✓ fine, yellow ! to check, red ✗ failed, = already in
  the store; colors only on a terminal and without `NO_COLOR`), key, DOI with its origin and link, citation and the reasons to
  check; a summary and numbered next steps with commands to copy (check, import failed papers one by one with a suggested key and the
  DOI found, import the rest); keys that got a suffix are marked for checking

## 0.47.1

* `import` of several PDFs with `--literature KEY`, `--doi` or `--reference` is refused (it would store them as one paper); several
  papers are imported with `--literature` alone (keys from Crossref)

## 0.47.0

* A store set explicitly (`--store`, `$PICLAS_DB_STORE`, configuration) that does not exist is no longer treated as empty: commands
  that only read it stop with instructions (restore with `fetch --mirror`, `mkdir -p`, or another store); commands that add data
  (`import`, `extract`, `atct`, `literature add`/`want`) create it with a warning; dry runs create nothing. `piclas-db store` notes a
  default store that does not exist yet

## 0.46.1

* Configuration examples use placeholders for the private repository (`git@github.com:<org>/<private-repo>.git`) and the user
  name (`Your Name`)

## 0.46.0

* Wanted papers (`piclas_db/wanted.py`): `literature want KEY --reference ... [--doi] [--needed-for] [--note]`, `literature wanted`,
  `literature unwant KEY`; kept as `literature/wanted.yaml` in the private store (committed in a git store); `piclas-db store`
  reports the wanted papers; importing a paper with a matching key or DOI removes its entry

## 0.45.0

* Reactions in recipes from rate tables: an entry with `rates` (rate table in the store, optional `row` and `third_body`) takes C, n
  and T_d from the table (C converted to m³/s per molecule); `arrhenius` (PICLas units, with `reference`) where no table has the
  value; `model: QK`; `models` lists the chemistry models with their non-reactive species; `chemistry_models` writes
  `AvailableChemistryModels,Reference`. Each reaction's reference names paper, table, page and row. Unreviewed tables need
  `--allow-unreviewed`; third bodies whose rate in the model's own paper differs from the one used are noted
* `import --literature`: a DOI given with `--doi` is kept when Crossref does not know it (note only); the tests never ask Crossref
  (they behaved differently with and without network)
* `rebuild` derives the reactions instead of copying them: per reaction the rate table row with the same values (closest C,
  preferably from the paper of one of its chemistry models), else `arrhenius` with "source unknown"; `rebuild --allow-unreviewed`

## 0.44.1

* Citations from Crossref: markup removed from titles and subscripts of formulas joined ("CO 2 –N 2" and CO<sub>2</sub> become
  CO2–N2)
* `import --dry-run` reports "would be imported"; no retrieval-date hint for papers

## 0.44.0

* `import --literature` without KEY: the key is the first author's family name and the year from the Crossref record
  (`gokcen-2007`, accents removed), with `b`, `c`, ... if taken in the store or in the same run; printed with the import
* Papers are stored as `literature/<key>/<key>_<sha256[:8]>.pdf` instead of `undated_<sha>.pdf` (existing files keep their names)

## 0.43.0

* `import --literature` finds DOI and citation itself (`piclas_db/sources/doi.py`): DOI from the PDF metadata, the first two pages
  or the file name of the download (IOP, APS, AIAA, AIP, Academic Press patterns, URL-encoded DOIs); checked at Crossref (title on the
  first pages, which catches a download with another article); otherwise a Crossref search for the first lines; citation formatted
  from the Crossref record. The import prints the DOI, where it was found, the link https://doi.org/... to check it, the citation
  and warnings; `--doi` and `--reference` override, `--no-lookup` (or no network) takes the DOI unchecked
* The paper's record keeps `doi_found_in` and `reference_from`

## 0.42.0

* Reaction rate tables from papers (`piclas_db/rates.py`): `literature template --rates` and `literature add` for Arrhenius tables
  (one CSV row per reaction and third body, as printed; species as printed, third bodies as species, lists, `molecules`, `atoms`,
  `others`, `all`; unit of C generalized to the reaction order; the chemistry models that cite the paper in the record)
* `rebuild --explain` also compares every Arrhenius reaction with the rate tables in the store: per chemistry model and third body
  match, differs (with the differing values and the table row), missing or no table, plus every table row with the same values;
  plain rounding of the converted prefactor is not reported; in the Markdown report as section "Reactions"
* The overview of the sources of `SpeciesDatabase.h5` and the comparison results are kept in the private source repository for now

## 0.41.0

Decisions of the PICLas maintainers (2026-11-20): NIST ASD levels in brackets are used by default; the degeneracy 2S+1 of the
molecular levels in `SpeciesDatabase.h5` is a mistake, g = (2S+1)(2 − δ₀,Λ) is correct.

* NIST ASD levels with energies in brackets (theoretical or derived) are included by default; `estimated: false` in a level
  selection leaves them out (with the warning when most bound levels are theoretical); `rebuild` writes `estimated: false` only
  where it was set
* `docs/build.md`: degeneracy of molecular levels for the planned Huber and Herzberg extraction; energy reference (Tₑ or T₀) open

## 0.40.0

* `CITATION.cff`: version 0.40.0 (was still 0.30.2, the release workflow stopped); a test now checks `CITATION.cff` and
  `CHANGELOG.md` against the version in `pyproject.toml`, so CI fails before a tag is pushed
* NIST ASD levels with energies in brackets (theoretical or derived) stay in the store but are left out of the database; a level
  selection with `estimated: true` keeps them; `build` warns when most bound levels are theoretical (He I, H-like ions)
* Own data holds levels: `ElectronicLevel` (`[[degeneracy, K], ...]`) and `VibrationalLevel` (`[K, ...]`), checked on import and
  written by `build`; levels of a recipe `levels` entry take precedence (noted)
* `export --own-data --levels`: levels no level source provides (molecules, dummy levels of bare nuclei, vibrational levels) into
  the own data, Reference `source unknown`; `SpeciesDatabase.h5`: 23 species, reproduced exactly by `build`
* Finding: the molecular levels of `SpeciesDatabase.h5` are Huber and Herzberg (1979) values converted with 1.439585 K per cm⁻¹
  (5.6e-4 too high), N2 with ν00, CO and O2 with Te; degeneracies 2S+1 only (Π and Δ states without the factor 2)

## 0.39.1

* `diff` of electronic levels: both sets sorted by energy first (PICLas sorts after reading; `SpeciesDatabase.h5` holds the
  multiplet order of the former script), degeneracies compared per energy (the order of levels with equal energy is arbitrary),
  energies of sets with different numbers of levels matched within 2e-5 (NIST ASD revises energies by up to about 1e-5 between
  versions); before, H, O, OIon1, CIon2, CIon3 and HeIon1 showed up to 78 "degeneracies differ" that were only order
* Finding: ArIon1 levels of `SpeciesDatabase.h5` converted with 100 × 1.986e-25 / 1.38065e-23 = 1.4384529 K per cm⁻¹ (the last
  version of the former script; all energies 2.25e-4 too low), Ar with 1.43873021

## 0.39.0

From the former `maintain_database.py` scripts (`edit_species.py`): NIST ASD is queried as a URL, and the levels end with the
ionization limit (degeneracy 1), which PICLas uses as ionization energy.

* NIST ASD levels are downloaded automatically by `build` and `fetch` (`energy1.pl`, whole table as CSV in cm⁻¹; spectrum from the
  dataset, `levels/arion1` → `Ar II`); an unknown spectrum gives the message of the NIST page
* Levels: bound levels plus the ionization limit as last level with degeneracy 1 (PICLas convention, as in `SpeciesDatabase.h5`);
  levels at or above the limit are always left out (`above_limit` of 0.38.0 removed: PICLas would take the highest autoionizing
  level as ionization energy); levels with relative (`+x`) or doubtful (`?`) energies are left out and counted (before, `+x` was
  stripped and the relative value used as absolute energy)
* `check`: rule `levels-ionization-limit`, last level not the ionization limit; `SpeciesDatabase.h5`: Ar (last level 182830 K,
  a bound level, instead of the limit 182883 K)
* Findings: the old script forced the ground level to degeneracy 1 (explains ArIon1, A4) and converted with
  100 × 1.986e-25 / 1.38065e-23 K per cm⁻¹ in its last version

## 0.38.0

Checked with the two formats of the NIST ASD levels form for Ar I ("CSV (text)", "ASCII (text)"): identical 503 levels, species
from the file name, the `Ar II ... Limit` row not taken as species or level.

* NIST ASD levels: the ionization limit (`Limit` row) is read; `build` leaves out the levels above it (Ar I: 77 autoionizing levels
  `3s.3p6.np`), `above_limit: true` in a level selection keeps them; the number of bracketed (theoretical or derived) energies is
  noted, also from the separate Prefix column of the CSV; `import` shows the limit
* `guide nist-asd`: the format names of the current form ("CSV (text)", "ASCII (text)")
* Finding: `SpeciesDatabase.h5` Ar levels are the bound levels of an older ASD version (421; now 426) converted with 1.43873021 K per
  cm⁻¹ instead of 1.438776877 (all energies 3.24e-5 too low)

## 0.37.0

* `diff` on a terminal: one table per section (name, item, change, A, B, relative difference), rows grouped by species, pair or
  reaction, fitted to the terminal width with wrapped cells, colors unless `NO_COLOR` is set; redirected output (file, pipe) stays
  one plain line per difference (`piclas_db/common/table.py`, reusable for other commands)
* Differences carry item, A and B values and the relative difference (`--json`: `item`, `a`, `b`, `relative`)

## 0.36.1

* `diff` compares vibrational levels (present in one file only, number, energies); before, they were not compared at all
  (`SpeciesDatabase.h5` against a build without levels: `/Species/N2/VibrationalLevel: 67 levels in A, no levels in B`)

## 0.36.0

* Recipe option `masses: composition` (`piclas_db/derive.py`): `MassIC` of molecules and ions = sum of the atom masses minus
  charge × electron mass, so that every reaction conserves mass exactly (ATcT masses are rounded to about four decimals in u);
  atoms keep their record masses, the reference of each species says `MassIC: by composition, C + 2 O` and the ATcT reference no
  longer names the mass; `build` notes the number of species and the largest change
* Recipe option `charges: name`: `ChargeIC` = charge from the name × 1.602176634e-19 C (exact, SI 2019), electron −e
* Values written in the recipe take precedence over both; `rebuild` keeps the options in derived recipes
* CODATA 2022 electron mass and the elementary charge in one place (`derive.py`), used by `check` as well
* On the species of `SpeciesDatabase.h5` both options remove all 23 `reaction-mass` and 7 `species-ion-mass` warnings

## 0.35.0

* `check`: rule `species-ion-mass`, the mass of `<X>Ion<n>` against `<X>` minus n electron masses, given in electron masses.
  `SpeciesDatabase.h5`: CIon2 to CIon5 are carbon minus n+1 electron masses (one too many, relative -4.6e-5); ArIon1, CIon6 and
  XeIon1 come from another source than their neutral (Ar minus 2.162, C minus 1.346, Xe minus 0.911 electron masses)
* `atct map` on the 8 species without ATcT credit: HeIon1, HeIon2, CIon2 to CIon5 match by formula and charge; Fe and FeIon1 are not
  in ATcT (TN 1.228) and stay own data

## 0.34.0

Decision: heats of formation and masses from ATcT for every species with an ATcT record (`docs/atct.md`, "Masses: one source").

* `atct map`: species without a heat of formation in the file (HeIon1, CIon2, ...) are mapped by formula and charge; only states of
  one species give a match (the record `*0`), the line says that no file value was compared
* `export --own-data --atct-from RECIPE`: heat of formation and mass also left out for the species with an ATcT ID in the recipe
* `build` notes every heat of formation or mass of the own data or recipe that replaces the value of the ATcT record

## 0.33.1

* `docs/atct.md`: real output of `atct map SpeciesDatabase.h5` (TN 1.228): all 35 species match, heats of formation within
  0.66 kJ/mol of the file (CIon6), most within 0.1 kJ/mol; run time about six minutes

## 0.33.0

First run of `atct map` on `SpeciesDatabase.h5` (TN 1.228): 17 match, 10 check, 8 not found.

* `atct map`: states of one species within the tolerance (same ATcT ID before `*`: `C (g)` and `C (g, triplet)`, the ground state
  listed twice; normal, ortho and para H₃⁺) give the record `*0` instead of check; isomers (different IDs) are still checked. With
  the first run: C, CH, CO, H2Ion1, H3Ion1, He, N, NH, O, O2 become matches
* ATcT searches read all pages (50 records each, at most 10 per term): the 8 species not found (CH2, CH3, CN, CNIon1, HIon1, NIon1,
  NOIon1, OIon1) have short formulas that match hundreds of records, and only the first 50 were read; `atct search` still shows the
  first page
* Singly charged species are searched as `Ar+` and `[Ar]+`, `[CN]+` and `CN+` (ATcT writes both forms); `atct map` shows how many
  records the searches returned for species without a match

## 0.32.0

* `piclas-db atct map SOURCE` (`piclas_db/atct_map.py`, documented in `docs/atct.md`): ATcT IDs for the species of a database whose
  reference credits ATcT; formula and charge from the PICLas name, ATcT searched by formula and name, gas-phase records with the
  same composition and charge as candidates, the heat of formation of the file decides (tolerance 1 kJ/mol, `--tolerance`); status
  match, check or not found per species, with the deviations of heat of formation and mass; `--recipe-out` writes recipe entries
  (matched species with `atct:`, the others as comments with candidates), `--get` downloads the matched records, `--species` selects
* Tests with invented ATcT records: states and phases, isomers within the tolerance, missing charge states, cached searches, `--get`

## 0.31.0

* `piclas-db export SOURCE --own-data FILE`: the species attributes of a database as an own-data file, every species with a
  `Reference` (origin, sources named per value, values without a named source); heats of formation and masses credited to ATcT are
  left out (a recipe takes them from ATcT), `--keep-atct` keeps them; `--origin`, `--name`, `--force`. Round trip with `--keep-atct`,
  import and build: every species attribute of the old file again (values and integer/float types). `SpeciesDatabase.h5`: 44 species,
  35 credited to ATcT (the 34 with `HeatOfFormation: ATcT 1.130` and CIon6 with a tabular ATcT reference)
* Tabular references (`[['HeatOfFormation', ' ATcT 1.130'], ...]`) read as `HeatOfFormation: ATcT 1.130; ...` instead of joined with
  spaces, and kept as (label, text) rows (`Provenance.reference_parts`)
* Recipes and own-data files: species names read by YAML as something else (`NO` as false) are rejected with a hint to quote them;
  before, a recipe species `NO` became a species `False`
* `diff`: electronic levels present in one file and missing in the other are reported (`421 levels in A, no levels in B`); before,
  such species counted as identical

## 0.30.2

* Progress of slow steps (`piclas_db/common/progress.py`): spinner with elapsed time on a terminal, one line with the time otherwise,
  for ATcT downloads and searches, cloning, updating and pushing the private repository; `atct get` reports the total time

## 0.30.1

* A committed `index.yaml` (store repository set up by hand) is removed from the repository automatically (it stays on disk): it
  changes with every import and blocked `git pull`

## 0.30.0

* Own data in the store (`piclas_db/sources/own.py`): YAML files with PICLas parameters of species (`format: piclas-db own data`),
  every species with a `Reference`; imported like every original (into the private repository); recipes use them with `own_data:`;
  values written in a recipe are noted by `build`; precedence recipe, own data, ATcT
* Data sources: overview table in `README.md`, chapter `docs/sources.md` (websites, access, APIs, what piclas-db reads, own data)
* Tutorial T5: species from own data and ATcT

## 0.29.1

* A clone of the private repository with uncommitted changes no longer stops `atct get`, `build` and `fetch --need` with a git
  traceback: the store is used without the update, with a warning that says why
* `piclas-db store` lists uncommitted changes in the clone; `piclas-db store --commit` commits store files that were not committed
  (e.g. after a failed import), never originals whose sha256 no longer matches
* `atct` reports git errors as messages

## 0.29.0

* ATcT provider (`piclas_db/sources/atct.py`, documented in `docs/atct.md`), the first with automatic download: `piclas-db atct
  search` (ATcT ID by name or formula, gas phase), `piclas-db atct get ID...`; `build` and `fetch` download missing records through
  the ATcT API (pause, time limit, retries); every response stored unchanged with retrieval date, TN version and user
* Recipes: `species: {CO: {atct: 630-08-0*0}}` sets `HeatOfFormation_K` (ΔfH 298.15 K / R, ion convention) and `MassIC` from ATcT,
  values in the recipe take precedence; charge and phase are checked
* Checked with API responses for CO (TN 1.228): the 298.15 K values and the ion convention are those of `SpeciesDatabase.h5`; the
  CO mass of `SpeciesDatabase.h5` differs from ATcT by 1.2e-5 (cause of the mass non-conservation of CO/CO2 reactions, finding A7)

## 0.28.2

* Tutorial T5 Writing recipes and building a database (LXCat selections and types, species with own data, NIST levels, provenance
  and rebuild, pinning, `source: lxcat`, papers, layouts, error messages, checklist), with real outputs from an LXCat ZIP
* `build`: a missing original names the `guide` command for it

## 0.28.1

* Tutorial T2 Checking and comparing existing databases (check, repair, diff, plot, export, sources), with the real outputs

## 0.28.0

* `piclas-db rebuild FILE --explain [--report report.md] [--recipe-out draft.yaml]` (`piclas_db/explain.py`, documented in
  `docs/rebuild.md`): every cross-section compared point by point with all LXCat processes, extractions and formulas in the store;
  status complete / combined / partial / unknown; detects data tabulated over the laboratory energy; Markdown report and a draft
  recipe for the explained datasets
* `SpeciesDatabase.h5` against the test store: 4 complete, 1 combined, 3 partial (Ar effective and ionization extended beyond the
  Phelps data, H dissociation beyond Yoon Table 11), 74 without source yet; Janev H2+ + H2 found over the laboratory energy

## 0.27.0

* Combined datasets made visible: `build --plot-parts DIR`, `plot --parts` (parts, ranges, full source data from the store, seams,
  zero point) and `plot --explain SOURCE ...` (which source every point of an existing dataset comes from, with the recipe entry that
  rebuilds it; `SpeciesDatabase.h5` H2Ion1-electron-electron: Yoon Table 12 16–25 eV, Table 13 30–1000 eV, σ = 0 at 15.4 eV)
* Seams compared between the sources (same energy, or extrapolation), not as the rise between neighbouring points (Yoon: −1.4 % at
  30 eV instead of +22.5 %)
* `docs/literature.md`: why total and partial ionization are combined

## 0.26.0

* LXCat XML and ZIP downloads (`docs/design/lxcat-downloads.md`): XML parser into the same model as the TXT, canonical forms for
  process and parameters; a ZIP with TXT and XML is checked process by process on import (any difference stops the import) and
  stored as one original file; XML-only and ZIP files can be built from, plotted and compared; builds from TXT, XML and ZIP are
  identical (checked with a ZIP from LXCat, Biagi-v7.1 + Phelps, Ar)
* Growing downloads: `source: lxcat` with `database` and `species` uses the processes of all LXCat downloads in the store (union;
  duplicates once; newest update time wins; conflicting data stop the build); `processes:` must all be found; `import` reports what
  a download adds
* `LXCat` provenance: process and parameters in canonical form (`Ar+` for `Ar^+`, numbers with %g)

## 0.25.0

* User identity like git: `user.name` and `user.email` (configuration or `$PICLAS_DB_USER_NAME`/`$PICLAS_DB_USER_EMAIL`) are required
  for `import`, `extract` and `literature add/review`; recorded as `imported_by`, `created.by` and reviewer, and as author of the
  commits in the private repository; `piclas-db config --set KEY VALUE` / `--unset KEY`
* `build --layout xsec`: cross-sections only, collision pairs at the root, for `Particles-CollXSec-Database` (species from
  `parameter.ini`, as in the GEC tutorial)
* Tutorials (`docs/tutorials`): T1 Getting started, T3 Adding data, T4 The private source repository
* Design proposal `docs/design/lxcat-downloads.md`: LXCat TXT and XML (ZIP) giving identical datasets, several databases in one
  file, growing downloads with a process index
* Output piped into programs that stop reading (`| head`) no longer ends with an error; the `store` setting no longer clashes with
  the `store` command

## 0.24.0

* Combined datasets (`docs/literature.md`): recipe entries with `parts` (several extractions, each in an energy range) and `zero_at`
  (sigma = 0 at the threshold); overlapping ranges and empty parts are refused, the jump at every seam is reported; provenance with
  all citations, `* Parts`, `* Zero at` and the review of every part
* Reproduces `H2Ion1-electron-electron` of `SpeciesDatabase.h5` from Yoon et al. 2008 Tables 12 and 13 (database zero point 15.4 eV)

## 0.23.0

* Parameter tables: `extract --table` stores tables without energy column (fit parameters, first column: row labels) as parameter
  tables, `literature add` accepts them
* Formulas with `parameters_from` (table, column, row mapping): parameters read from a stored parameter table and frozen into the
  record with the table's sha256; `literature template --formula --parameters-from TABLE --column C`
* Janev et al. 2003, Eq. (14) with Table 3: H(1s) ionization

## 0.22.0

* Configuration file (`piclas_db/config.py`, documented in `docs/configuration.md`): `~/.config/piclas-db/config.yaml` or
  `$PICLAS_DB_CONFIG` with `store`, `mirror` and defaults for the options of every command; command line and environment variables
  take precedence; unknown entries are reported
* `piclas-db config` shows the file and the settings in effect, `--init` writes a commented template
* Tests run independently of the configuration of the person running them

## 0.21.0

* `piclas-db extract --redo PAPER/DATASET[@SHA]` runs a stored extraction again with the current version and compares it point by
  point with the stored one; the new record keeps the entries made by hand, names the old version under `supersedes` and says what is
  missing for the rules of the current version
* Records of `extract` store their options (`parameters.command`); for older records the options are taken from the record
* `docs/literature.md`: automatic extraction first, typing only for formulas and data `extract` does not find

## 0.20.1

* `extract`: without Tesseract, the error for figures with labels drawn as outlines says so and how to give the labels
* Installation hints point to the clone (`python -m pip install -e ".[extract]"`): piclas-db is not on PyPI
* `docs/extract.md`: Sant'Anna example with `--target-mass-amu` and with the labels given
* `--x-points`/`--y-points`: clear error for entries that are not of the form `pt=value`

## 0.20.0

* Scanned figures: open symbols (filled before the opening, named `<shape>-open`, linked apart from filled symbols, short open
  tracks from letters dropped); `--seeds` follows one curve per seed (one or two points, keeps filled/open, no symbol skipped) for
  crossing curves; `--frame-box`, `--x-points`, `--y-points` for scans whose axes are not found, read from the grid image that
  `extract --list` writes; symbols outside the calibrated range are ignored
* Matić and Čobić 1971, Fig. 1: the three C- + N2 curves with seeds agree with the prototype within 1 %; the small open symbols of
  this scan are not detected reliably (documented, entered by hand)

## 0.19.0

* Fit formulas from papers (`piclas_db/formula.py`, documented in `docs/literature.md`): `literature template --formula --equation`
  writes a formula file (expression as printed, parameters, threshold, validity range, grid); the expression is parsed with a whitelist
  (arithmetic, exp, log, log10, sqrt, abs) and never executed; `literature add` checks it on its range; formulas are evaluated on a
  logarithmic grid when used
* Energy frame of extracted data: `columns.energy.frame` `collision` (default for energies) or `lab` (default for velocities, needs
  `mass_amu` and `target_mass_amu`); laboratory energies are converted to the collision energy PICLas uses; `extract` options
  `--energy-frame` and `--target-mass-amu`
* Finding: the Janev et al. (2003) H2+ + H2 cross-sections in `SpeciesDatabase.h5` (Eqs. 207, 209) are tabulated over the laboratory
  energy, while PICLas uses the collision energy (half of it for H2+ + H2)

## 0.18.0

* `piclas-db extract` reads scanned figures with filled symbols (`piclas_db/extract/raster.py`, documented in `docs/extract.md`):
  frames from joined line pieces, ticks also at the corners, OCR of the labels beyond the tick marks, symbols by morphological
  opening, touching symbols split, series by continuity and majority of the shapes, flags for split symbols and shape mismatches in
  the record and the review image; scans are recognized automatically (`--raster`, `--symbol-radius`)
* Axis calibration: tolerance from the step between labels, so misread labels are rejected; OCR combines two Tesseract modes with
  a character whitelist; labels given on the command line count from the origin (y bottom to top)
* Optional dependency group `extract`: scikit-image

## 0.17.0

* `piclas-db extract PAPER --page 14-15 --table 12` reads tables (`piclas_db/extract/table.py`, documented in `docs/extract.md`):
  text layer or OCR (Tesseract) for scans, caption above or below, two-column pages, continuation pages joined, columns from the
  gaps between words, numbers in paper notations (`9.70E−07`, `9.5185(-4)`, digit groups), units from the column headers; raw
  table CSV, and for tables with an energy column one series with extraction record per column
* Checked with all twelve data tables of Yoon et al. 2008 and parameter tables of Janev et al. 2003; the `SpeciesDatabase.h5`
  datasets citing Yoon et al. are Tables 11 and 13
* `extract --page` accepts page ranges

## 0.16.0

* `piclas-db extract PAPER --page N` reads the data series of vector figures (`piclas_db/extract/vector.py`, documented in
  `docs/extract.md`): plot frame, ticks, axis labels from the text (superscripts as powers of ten) or by OCR or from the command line,
  linear or logarithmic scale, robust calibration with residual, markers grouped by shape, fill and colour, lines, error bars; writes
  CSV files and extraction records (`method: vector`) and a review image
* Literature: velocity axes (`m/s`, `cm/s`, `a.u.`) converted to energy with `mass_amu`; values below zero that are zero within their
  uncertainty are used as zero
* Optional dependency group `extract` (pdfplumber)

## 0.15.0

* `literature` provider (`piclas_db/literature.py`, documented in `docs/literature.md`): papers (PDF) into the store with
  `import --literature KEY --doi … --reference …`; `piclas-db literature template | add | review | list` to enter tables as printed
  with an extraction record (source with paper sha256, page, table/figure; method; units; accuracy; piclas-db version and
  environment; review status); checks against typing errors, unknown units and a wrong paper
* Recipes: section `literature` (pair, kind, key or threshold); `build` uses approved extractions only (`--allow-unreviewed`),
  datasets carry citation with DOI, table and page, extraction and review; new check rule `literature-unreviewed`
* Store: meta files can be updated (reviews), committed in a private-repository store

* Documentation: outdated "planned" statements removed (`guide` exists since 0.9.0, no automatic download yet), `reservoir
  --regressioncheck` in the command table of `README.md`; `fetch --need` names the `guide` command for missing files

## 0.14.1

* Concept DOI 10.5281/zenodo.24324389 (all versions) in `CITATION.cff` and as badge in `README.md`; first release 0.14.0 archived
  on Zenodo (10.5281/zenodo.24324390)
* Release workflow builds with Python 3.14 (no h5py wheels for Python 3.15 yet)
* `.gitignore`: store directories anchored to the repository root (`piclas_db/sources/` was ignored)

## 0.14.0

* Release workflow (`.github/workflows/release.yml`): on a tag `v<version>` it checks that tag, `pyproject.toml` and `CHANGELOG.md`
  agree, builds and tests the wheel (including `guides.yaml` and the CLI), creates the GitHub release with the changelog section as
  release notes; Zenodo archives every release with a DOI; optional PyPI publishing (repository variable `PUBLISH_PYPI`)
* `CONTRIBUTING.md` with development setup, versioning and release checklist

## 0.13.0

* `piclas-db reservoir --regressioncheck DIRECTORY` compares the reference results of the PICLas `NIG_Reservoir` regression checks
  with the database of each check or with any other database (`piclas_db/regressioncheck.py`); the expected rates take into account
  the thermal motion of the background, the rotational energy of molecular reactants (PICLas evaluates reaction cross-sections at
  the collision energy including internal energy), the zero point at the heat of reaction and the collision probability per time
  step; all 61 comparisons of the six XSec chemistry checks agree within 4.2 %
* `rebuild` identifies cross-sections with an LXCat header but without database name by species, process and update time in the
  LXCat downloads of the store

## 0.12.0

* Provenance in every written database (`piclas_db/provenance.py`, documented in `docs/layout.md`): root attributes with layout
  format version, piclas-db version and commit, UTC creation time, command, embedded recipe with sha256, every original file with
  its store path, sha256 and retrieval date, and the input file of `migrate`/`rebuild` with its sha256
* `piclas-db check` shows the provenance; new rules `provenance-file`, `provenance-format`, `provenance-recipe`
* `piclas-db rebuild` uses the embedded recipe of files built by piclas-db (`--derive` for the old behaviour)
* String metadata lists are written as UTF-8 string arrays

## 0.11.1

* `reservoir`: first study with PICLas (Ar-electron, 16-100 eV) passes, with a systematic deviation of -1.7 % to -2.5 %, consistent
  with the collision probability 1 - exp(-n sigma g dt) at 0.05 per time step; default lowered to 0.01, new option
  `--collision-probability`; repeated with 0.01: -0.7 % to -1.9 %, all within the counting statistics (validation with PICLas done)
* `reservoir --evaluate` marks points beyond three standard deviations as `(systematic?)` and reports deviations in the same direction
* Row count in shapes written as `n_rows` instead of `N` (polynomial degree in PICLas)

## 0.11.0

* `piclas-db reservoir` (WP4, `piclas_db/reservoir.py`, documented in `docs/reservoir.md`) generates PICLas reservoir studies after
  the `NIG_Reservoir` regression checks: monoenergetic beam (`--energies`) or Maxwell distribution (`--temperatures`), one
  `parameter.ini` per point, single-cell `hopr.ini`, run script and `study.yaml` with the expected rate coefficients; time step and
  number of steps from the collision probability and the aimed number of counted reactions
* `piclas-db reservoir --evaluate` compares the rate coefficients in `PartAnalyze.csv` with the database (tolerance or three
  standard deviations of the counting statistics), writes a table and `rates.png`
* Expected rates take into account that PICLas prepends σ = 0 at the heat of reaction
* New check rule `xsec-products-missing` (e.g. XeIon2 cross-sections in `SpeciesDatabase.h5` without the species XeIon2)
* All planned commands are implemented; the placeholder for planned commands is removed

## 0.10.0

* `piclas-db plot` (WP3, `piclas_db/plot.py`, documented in `docs/plot.md`): cross-sections σ(E), Maxwellian rate coefficients k(T)
  (`--rate`) and electronic levels (`--species`) from any combination of database files, table directories and original LXCat /
  NIST ASD downloads; same cross-section in the same color in every source, `--compare` adds the relative deviation from the first
  source; output as PNG, PDF or SVG
* Original downloads can be read directly (`piclas_db/sources/any.py`), also by `piclas-db diff`
* Rate coefficient integral tested against the analytic solutions for a constant and a step cross-section
* New dependency: matplotlib

## 0.9.0

* `piclas-db guide` prints step-by-step download instructions per provider (from `piclas_db/guides.yaml`), for given files or for
  the files of a recipe missing in the store (`--recipe`)
* `piclas-db rebuild OLD -o NEW` derives a recipe from the provenance of an old file (LXCat references and headers, NIST levels),
  locates the original files (guide for missing ones), builds the database, copies what cannot be rebuilt and compares with the
  old file (`piclas_db/rebuild.py`, documented in `docs/rebuild.md`)
* Readers: references stored on a cross-section group (e.g. `ELECTRONIC`) apply to its datasets
* Recipes may contain `notes`

## 0.8.0

* `piclas-db build RECIPE -o OUTPUT.h5` builds a database from the original files in the store (`piclas_db/build.py`, documented in
  `docs/build.md`); missing files are located in the private repository or listed for a manual download; the result is checked
* Recipes (`piclas_db/recipe.py`): selection of LXCat databases, species, processes and type mappings per collision pair, NIST ASD
  levels per species, own species and reaction attributes; files can be pinned by sha256
* LXCat mapping fixes the classification of the former `create_xsec_db_lxcat.py` (rotational, vibrational and electronic excitation,
  several ionization channels, ion-neutral data); reference, LXCat header, threshold and source file with sha256 on every dataset
* NIST ASD levels converted to K with exact constants and sorted
* Example recipe `recipes/gec-argon.yaml`: reproduces the electron data of the GEC tutorial file exactly

## 0.7.0

* The local store can be a clone of the private repository (`piclas_db/git.py`, `piclas_db/resolve.py`, documented in
  `docs/store.md`): access with the user's own SSH key, git runs non-interactively
* `piclas-db fetch --mirror URL` clones the private repository (also when it is still empty) or updates the store; an existing local
  store is adopted, its files are added and the old directory is kept as a backup
* Every import is committed separately with its provenance in the message; `index.yaml` is excluded from git
* `piclas-db push` backs up the store, refuses changed files
* `piclas-db fetch --need PROVIDER/DATASET[@SHA]` locates required files: local store, private repository, automatic download
  (none yet), manual download

## 0.6.0

* Local store of original files (`piclas_db/store.py`, documented in `docs/store.md`): files kept byte for byte under
  `<provider>/<dataset>/<retrieved>_<sha8>`, `meta.yaml` with provenance and sha256, generated `index.yaml`; location from
  `--store`, `$PICLAS_DB_STORE` or `~/.local/share/piclas-db/store`
* `piclas-db import` identifies files by their content and validates them: LXCat cross-sections (including ion-neutral blocks) and
  swarm data, NIST ASD level exports (CSV, tab or text), own data with `--custom`; duplicates (same sha256) are detected
* `piclas-db store` lists the store, `--verify` checks all files against their sha256
* Parsers for LXCat downloads (`piclas_db/sources/lxcat.py`) and NIST ASD levels (`piclas_db/sources/nist.py`)

## 0.5.0

* Writer for the current layout (`piclas_db/writer.py`): strings read by PICLas as fixed-length, null-padded ASCII (255
  characters), logicals as integers, all data as float64, one metadata scheme
* `piclas-db migrate SOURCE -o OUTPUT.h5` converts any layout or ASCII tables into the current layout; `--fix` renames typos in
  group and attribute names and sorts electronic levels, `--canonical-products` renames reaction cross-sections to the conventional
  product order; colliding renames are skipped and reported; the result is checked
* `piclas-db export SOURCE -o DIRECTORY` writes ASCII tables (YAML and CSV, `piclas_db/tables.py`); tables are read by all commands
* Round trip h5 -> tables -> h5 reproduces values, attributes and data types exactly
* `diff`: entries with coinciding keys (e.g. thresholds `14` and `14.0`) are matched by their exact names
* New dependency: PyYAML

## 0.4.0

* `piclas-db diff A.h5 B.h5` compares two databases of any layout (`piclas_db/compare.py`, documented in `docs/diff.md`):
  species, electronic levels, attributes, reactions, cross-sections, diffusion and surface data
* Matching across layouts: collision pairs independent of their order, thresholds as numbers, reaction products independent of their
  order, group names with typos; renamed entries are reported
* Result classes identical, numerically different, scaled, different structure, attributes differ, renamed, only in A/B; references
  naming different sources are marked; float32-aware tolerance (`--rtol`); only shared categories unless `--all`; `--json`

## 0.3.0

* `piclas-db check` applies content rules to all layouts (`piclas_db/rules.py`, documented in `docs/checks.md`): species attributes,
  electronic levels (ground state, NIST ground-state degeneracies, cm⁻¹/K units, ionization energy), reaction attributes and
  conservation, cross-section names, thresholds, product order and ambiguous channels, data values, duplicates, float32 storage
  and provenance
* Severities ERROR, WARNING and INFO; exit code 1 on errors; options `--info` and `--json`
* Reference values from NIST ASD (ionization energies, ground-state degeneracies) in `piclas_db/reference.py`

## 0.2.0

* Specification of the PICLas database layout derived from the PICLas read paths (`docs/layout.md`)
* Layout-independent data model (`piclas_db/model.py`): species, reactions, collision pairs and cross-sections, diffusion and
  surface data, provenance collected from all attribute variants found in existing files
* Readers for the current species database, legacy XSec and legacy electronic state databases (`piclas_db/readers.py`); quirks of
  old files (unknown group names, empty groups, placeholders, float32 data, 2D string attributes) are preserved for the checks
* `piclas-db check` reads the complete file into the data model and prints a summary

## 0.1.0

* Repository setup: license, contributors, citation file, pre-commit hooks (ruff, ty, vulture, gitleaks), GitHub Actions CI
* Command-line interface `piclas-db` with all planned sub-commands (`-v/--version`, `-h/--help`)
* `piclas-db check`: file integrity (all datasets readable) and layout detection (current species database, legacy XSec and
  legacy electronic state databases)
