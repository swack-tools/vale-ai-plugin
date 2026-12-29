# Configure style checks

## Defaults

If a project has no `.vale.ini`, the checker uses the bundled configuration and
Google rules. The bundle uses Google v0.7.1. Spelling is off,
and the minimum alert level is `warning`.

The checker runs with `--no-global`, so another global Vale configuration can't
silently change the result.

## Project configuration

A `.vale.ini` at the workspace root replaces the bundled configuration. This
preserves a project's existing policy, including any rules turned off. A custom
configuration can weaken or remove Google checks. Include Google explicitly if
that's your project's requirement.

For a manual Codex project installation, this configuration uses the installed rules:

```ini
StylesPath = .codex/vale/styles
MinAlertLevel = warning

[*.{md,rs,py,sh,pl}]
BasedOnStyles = Vale, Google
Vale.Spelling = NO
```

For a manual Claude Code installation, use `.claude/vale/styles` instead.
For marketplace or user installations, use project-managed rules:

```ini
StylesPath = .vale/styles
MinAlertLevel = warning
Packages = Google

[*.{md,rs,py,sh,pl}]
BasedOnStyles = Vale, Google
Vale.Spelling = NO
```

Run `vale sync` from the project root to download that configuration's packages.
Commit the configuration and add downloaded package directories to `.gitignore`.
Vale doesn't run package synchronization during a hook.

The configuration filename is `.vale.ini`.

## Tune the policy

Set `MinAlertLevel = error` if the project intentionally reports only errors.
The original OxiDex setup used this threshold, which omits warning-level rules.
Use `warning` for the default Vale policy.

Turn off a rule only when it conflicts with the project's writing requirements:

```ini
[*.md]
BasedOnStyles = Vale, Google
Vale.Spelling = NO
Google.We = NO
```

For a local exception in Markdown, use a Vale comment around the smallest
necessary passage:

```markdown
<!-- vale Google.Latin = NO -->
A verbatim quotation containing Latin abbreviations.
<!-- vale Google.Latin = YES -->
```

Prefer fixing the prose to suppressing a finding. Keep quotations, URLs,
identifiers, and technical meaning intact.

## Generated files

Keep generated output in an excluded directory or use Vale's file-specific
configuration to turn off checks for the generated files. Vale doesn't guess
whether a generator created a file from arbitrary text in its header.

For example, a project configuration can turn off checks for a generated
Markdown file:

```ini
[generated.md]
BasedOnStyles =
```

Review [Vale configuration](https://vale.sh/docs/vale-ini) for pattern precedence
and more detailed syntax settings.

## Project selection policy

Create `.vale-plugin.toml` at the workspace root to share wrapper settings across
Claude Code and Codex. Both project and user installations read this file.
For personal defaults, use `$XDG_CONFIG_HOME/vale-plugin/settings.toml` or
`~/.config/vale-plugin/settings.toml`. Both files use the same keys.
Keep personal settings outside the plugin cache so updates preserve them.

```toml
schema_version = 1
scope = "changed-files"
include = []
exclude = []
profile = "auto"
mode = "advisory"
min_severity = "warning"
source_comments = true
max_findings = 5
vocabulary = []
```

These are the defaults. Omit any setting to keep its default. Explicit command
options take precedence over project settings. Project settings override personal
settings, which override bundled defaults. Vocabulary entries add together. Unknown keys, invalid types, and unsupported values produce
an incomplete check. The policy file must be a regular file of at most 64 KiB.

| Setting | Effect |
| --- | --- |
| `schema_version` | Must be the integer `1`. |
| `mode` | `off` disables hooks. `advisory` gives feedback. `blocking` allows one Stop correction per turn for new errors. |
| `min_severity` | Hooks show `suggestion`, `warning`, or `error` and higher. Project rules can set a higher threshold. |
| `source_comments` | Set to `false` to skip source files in hooks. |
| `max_findings` | Show 1 to 1,000 findings per hook report, plus a count. |
| `vocabulary` | Add exact, case-sensitive terms to the bundled hook vocabulary. |
| `scope` | `changed-files` checks selected files in full for manual checks. Hooks always filter by edited line. `new-findings` enables conservative comparison. |
| `include` | An empty list preserves default selection. A nonempty list replaces it. |
| `exclude` | Removes matching paths after inclusion. |
| `profile` | `auto` uses root `.vale.ini` when present, otherwise bundled Google. `google` requires the bundled configuration. `ste-inspired` uses the same Google checks for the optional procedural workflow. |

A root `.vale.ini` takes precedence over a personal profile. It controls Vale
rules, vocabulary, and format mappings. Hook timing, file selection, severity,
and display settings still apply. The plugin leaves project rules intact.
Selecting `google` or `ste-inspired` while a root `.vale.ini` exists produces a conflict. Use
`auto` to keep the project configuration, or remove that configuration when
switching to bundled rules. The wrapper never merges the two configurations. The [profile guide](profiles.html) explains skill activation and rollback.

Patterns use Python's `fnmatchcase` on paths relative to the root, with `/` as
the separator. Matching is case-sensitive. `*` can cross `/`, so `docs/*.md`
also matches `docs/api/guide.md`. Patterns don't expand in a shell or use Git's
ignore syntax. Quote patterns on the command line. Each list accepts up to
64 patterns of at most 512 characters each. Absolute paths, backslashes, and
`.` or `..` components are invalid. Empty components, such as those in
`docs//*.md` or `docs/`, are also invalid. Use `docs/*` to match files below a
directory.

For example, select only documentation and exclude archived guides:

```toml
include = ["README.md", "docs/*.md"]
exclude = ["docs/archive/*"]
```

The entire `.git`, `.codex`, `.claude`, and `.agents` directory trees remain
excluded. Includes can't enable symlinks or paths outside the workspace.
A nonempty include list can select files under `.vale`, `.venv`, `node_modules`,
`target`, `dist`, `build`, `vendor`, and `__pycache__`. File size and execution
limits still apply. Automatic scans omit untracked Git-ignored files.
An explicit `--check` can name an ignored file, subject to the wrapper policy.
The wrapper reports policy-excluded operands as skipped.

Use `--include`, `--exclude`, `--profile`, or `--scope` for a command-specific
override. Repeat list options to supply multiple patterns. Each supplied list
replaces the corresponding project list. It doesn't append to it. Use
`--clear-include` to restore default selection or `--clear-exclude` to clear
project exclusions for one command. A clear option can't combine with its
corresponding list option. Clearing includes preserves generated-directory
exclusions, unlike `--include '*'`.

```sh
python3 plugins/vale/scripts/prose_lint.py --all \
  --include 'README.md' --include 'docs/*.md' --exclude 'docs/archive/*'
python3 plugins/vale/scripts/prose_lint.py --doctor --format json
```

Doctor reports effective values and an origin of `default`, `project`, or `cli`
for each setting. It also lists declared format aliases and parser readiness.

## Hook vocabulary

Bundled hooks recognize `CLI`, `API`, `SSH`, `GPU`, `VRAM`, `JSON`, `TOML`,
`stdin`, `stdout`, `uv`, `zsh`, `tmux`, `PyPI`, `GitHub`, `macOS`, `vLLM`,
`SGLang`, and `llama.cpp`. Add `vocabulary = ["MyTool"]` to either settings
file. The plugin never learns terms from a project.

These literal exceptions apply to matches from `Google.WordList`,
`Google.WordListCase`, `Google.Spelling`, `Vale.Terms`, and `Vale.Spelling`.
They leave other rules and manual checks intact. In tests with Vale 3.33.2,
native `Vocab` also suppresses matching substitutions in `Google.WordList`
and `Google.WordListCase`. Test each additional rule with your own terms.
For project rules and manual checks, use the native configuration below.

## Reviewed vocabulary

Use [Vale vocabularies](https://vale.sh/docs/keys/vocab) to maintain reviewed
terminology. Vocabulary files contain one regular expression per line. Keep
entries narrow and review changes as policy changes. The plugin doesn't learn
terms from agent output.

The integration tests verify this recipe with Vale 3.33.2. Start with the project-managed Google
package preceding configuration, run `vale sync`, and create these files:

```text
.vale/styles/config/vocabularies/Project/accept.txt
.vale/styles/config/vocabularies/Project/reject.txt
```

Put `OxiDex` in `accept.txt` and `Oxidexx` in `reject.txt`. Use this root
`.vale.ini`:

```ini
StylesPath = .vale/styles
MinAlertLevel = suggestion
Packages = Google
Vocab = Project

[*.md]
BasedOnStyles = Vale, Google
Vale.Spelling = YES
```

Commit the vocabulary files and configuration. If your ignore rules exclude `.vale`, adjust
your ignore rules to retain the reviewed vocabulary while excluding downloaded
Google rules. Don't store the vocabulary inside a generated package directory.

| Input | Verified result |
| --- | --- |
| `Use OxiDex.` | No terminology or spelling finding. |
| `Use Oxidex.` | `Vale.Terms` requests the accepted casing. |
| `Use Oxidexx.` | `Vale.Avoid` rejects the term. Spelling can also flag it. |
| `Use OxiDex, e.g. for testing.` | `Google.Latin` still reports the abbreviation. |

Accepted entries also become exceptions in other styles, so avoid broad
patterns. The bundled configuration disables `Vale.Spelling`. Enabling a
vocabulary doesn't imply that Vale runs spelling checks: the recipe explicitly
sets `Vale.Spelling = YES`. With spelling turned off, rejected terms still use
`Vale.Avoid`. Reviewed vocabulary doesn't establish factual accuracy.

With a project configuration, manual comparisons keep all findings because
the plugin can't verify every vocabulary dependency. Hooks still filter
findings by edited line. Wrapper policy changes
also invalidate session comparison. Git comparisons require matching policy
bytes at the base revision.

## Additional filename extensions

An include pattern alone doesn't enable an unsupported extension. Declare a
Vale format mapping and matching rule section as well. For example, Markdown
stored as `.prose` can use this project configuration:

```ini
StylesPath = .vale/styles
MinAlertLevel = warning

[formats]
prose = md
MD = md

[*.{prose,MD}]
BasedOnStyles = Google
```

```toml
include = ["*.prose", "*.MD"]
```

The `.prose` fixture reports prose findings at their original locations and
skips fenced code. `MD = md` provides the same parser behavior for uppercase
Markdown names. Add an alias for each additional case spelling you use.
A filename glob alone doesn't select the correct parser. The wrapper accepts
aliases only to its supported formats and retains project coverage as unknown.
It doesn't modify project `.vale.ini` files. When includes require format
discovery, the wrapper accepts project Vale configurations up to 8 MiB. This
bound is separate from the 64 KiB limit for `.vale-plugin.toml`.

## Select OpenAPI descriptions

[Vale Views](https://vale.sh/features/views) can extract prose from structured
data. The verified recipe uses Vale 3.33.2, its built-in `dasel` engine, and
Markdown parsing for description strings. It needs no separate parser service.

Create `.vale/styles/config/views/OpenAPI.yml`:

```yaml
engine: dasel
scopes:
  - name: description
    expr: search(has("description")).map(description)
    type: md
```

Declare the View in root `.vale.ini`, with your installed Google package:

```ini
StylesPath = .vale/styles
MinAlertLevel = warning

[*.yaml]
BasedOnStyles = Google
View = OpenAPI
```

Select the files in `.vale-plugin.toml`:

```toml
include = ["api/*.yaml"]
```

The wrapper recognizes explicit `*.yaml`, `*.yml`, and `*.json` sections with a
nonempty `View`. Use a separate section for each extension. Combined brace
sections don't enable additional data extensions in this wrapper. Don't combine
a data View with a format alias to plain text. That combination produces an
incomplete check.

The YAML integration fixture places the same Latin abbreviation in a
`description` and an `operationId`. The View returns exactly one `Google.Latin`
finding at the description's original line 5, columns 26–29. It ignores the
identifier. The wrapper passes paths and finding locations through unchanged.
Review selectors before adopting a View, and test representative source files.
Other extractors and data formats remain outside this verified recipe.
