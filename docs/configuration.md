# Configuration

Settings that would otherwise be repeated on every command line go into a configuration file:

```bash
piclas-db config --init     # writes a commented template
piclas-db config            # shows the file and the settings in effect (and where they come from)
```

Location: `~/.config/piclas-db/config.yaml` (`$XDG_CONFIG_HOME/piclas-db/config.yaml`), or the file named by `$PICLAS_DB_CONFIG`.

```yaml
user:                        # who adds data: required for import, extract and literature add/review (like git config user.*)
  name: Your Name
  email: stephen@example.org
store: ~/piclas-db-store                                        # local store of original files
mirror: git@github.com:<org>/<private-repo>.git   # private source repository
extract:                     # defaults for the options of a command: option names as on the command line ('-' or '_')
  by: Your Name
literature:
  reviewer: Your Name
reservoir:
  collision-probability: 0.01
  tolerance: 0.05
```

Set values without editing the file: `piclas-db config --set user.name "Your Name"`, `--set user.email ...`, `--set store ...`,
`--set extract.by ...`; remove them with `--unset KEY`. Instead of `user.*`, `$PICLAS_DB_USER_NAME` and `$PICLAS_DB_USER_EMAIL`
can be set. The user is recorded as `imported_by`, `created.by` and reviewer, and is the author of the commits in a store that
is a clone of the private repository.

Order of precedence: command line, then environment variables (`$PICLAS_DB_STORE`, `$PICLAS_DB_MIRROR`), then the configuration
file, then the built-in defaults. A command section may set any option of that command (`piclas-db <command> --help`); unknown
entries and options are reported as warnings and ignored. The configuration never contains credentials: access to the private
repository is through SSH keys.

## Colors

Output uses one color scheme in every command, so that a line can be read at a glance:

| Role | Color | Meaning | Examples |
| --- | --- | --- | --- |
| ok | green, `✓` | done, valid, the same values | `✓ 34 row(s) converted`, `=` in `literature add -n --compare` |
| check | yellow, `!` | to look at: a decision, a flagged row | `! M taken as molecules`, papers to check in `import --literature`, the row's name in a comparison |
| error | red, `✗` | failed, not converted, differing values | `✗ row 15F … (not converted)`, `≠` values, failed imports |
| command | cyan | a command to run next | the correction commands of `extract --rates`, next steps |
| heading | bold | the subject of a block | a table, a paper |
| quiet | gray | details | file names, counts, table borders, papers already in the store |
| alert | white on red | the values that differ | `2.1e-14 vs. 1.001e-16` in `literature add -n --compare` and `literature compare` |

Colors appear only on a terminal and not when `NO_COLOR` is set. `--color always` (also through a pipe, e.g. `| less -R`) or
`--color never` decide otherwise for `import`, `diff`, `extract` and `literature`; `FORCE_COLOR=1` or `CLICOLOR_FORCE=1` force them
for every command. Gray is bright black, not the faint attribute, which some terminals do not show.
