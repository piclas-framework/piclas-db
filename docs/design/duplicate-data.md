# Design: keeping the same data out of the store twice

Status: LXCat implemented in piclas-db 0.80.0; literature extractions, NIST ASD levels and custom data open (see the table at the
end). Topic for the next hand-off.

## Rule

The store keeps every original file byte for byte (provenance: sha256; LXCat's terms do not allow modified copies). So a file is
stored whole or not at all; whether it is stored depends on whether it adds anything. The unit of comparison is the smallest thing
a source delivers on its own: for LXCat a single process (database, species, process, update time), since nobody adds part of an
LXCat table.

## LXCat (done)

| Where | What happens |
|---|---|
| One import run (`--source-dir`) | all files are listed first; files with the same processes (Download.zip, its unpacked `Cross section.txt` and `.xml`, a copy under its own name) or whose processes are all in a larger file of the run (Biagi-v7.1 alone next to the Biagi-v7.1 + Phelps ZIP) are ignored; kept: the largest, then ZIP, then a file named with its date, then TXT |
| Against the store (import) | every process is looked up in the process index of the store: all identical → "nothing new", not stored; some new or with a newer update time → stored, the new and updated processes listed by name; same process and update time with other numbers → refused with both files named |
| Already in the store | `piclas-db store --check` lists files whose processes are all in other stored files (redundant) and conflicts; `piclas-db store --remove FILE` removes redundant files only, committed in the private repository |
| Build | the same process from several files is taken once (newest download); a newer update replaces the older; a conflict between stored files stops the build (pin a file with `@sha256`) |

Code: `piclas_db/lxcat_overlap.py` (process index, `against_store`, `redundant`), `piclas_db/commands/import_.py` (`survey`,
the check before storing), `piclas_db/commands/store.py` (`--check`, `--remove`).

## Open

| Kind | Unit | Idea |
|---|---|---|
| Literature extractions | a table of a paper (key, page, table) | a new version identical to the stored one (rows, unit, assignment) is refused; a different one stays a new version (corrections are wanted) |
| Literature papers | the paper | done by sha256 and by the same-paper check (DOI, text); another file of a stored paper needs `--new-version` |
| NIST ASD levels | a spectrum | the same spectrum with identical levels → nothing new; other levels → stored and reported (NIST updates) |
| Custom data | the file | sha256 only (no structure to compare) |
| CI | the store | `piclas-db store --check` as a job of the scheduled pipeline in piclas-db-store, so a redundant import by a colleague shows up |

## Related open item: command hints

Every command the output suggests goes on a line of its own, in the command color, with a comment of what it does
(`common/style.py: command_line`). Done for guide, fetch, store and the store update warning (0.87.0); the other commands
(extract, literature, import, rebuild, check, export, migrate, reservoir, config) still have hints inside sentences: converted
whenever such a command is changed, and in one sweep before 1.0.0.
