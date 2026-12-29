# How the hook works

## Hook lifecycle

Hooks give advice by default. A successful event with no feedback returns
empty JSON. Hooks leave files and tool results unchanged.

### Concrete hook examples

| Event | Example | Result |
| --- | --- | --- |
| `PreToolUse` | A shell tool starts. | Record the initial workspace state once. Skip known read-only tools. |
| `PostToolUse` | A patch changes `docs/setup.md`. | Send new findings on edited lines to the agent. A read or an unchanged write gives no feedback. |
| `Stop` | The client missed an edit or a check timed out. | Check outstanding changes. In `blocking` mode, recheck new errors and request at most one correction pass per turn if they remain. |

Hooks track occurrences by rule, severity, message, and matched text.
Moving a finding to another line doesn't repeat it. Fix real problems in text
you wrote. Leave false positives, unrelated text, and identifiers alone.
Use an explicit `--check FILE --scope changed-files` for a full audit.

## File selection

The checker uses Git to list tracked and untracked files in a repository. The checker
omits untracked files that match Git ignore rules. Tracked files remain eligible
even if a later ignore rule matches them. Outside Git, Vale walks the session
directory and uses its built-in directory exclusions.

The snapshot compares modification time, change time, size, and inode. It doesn't
read every file's contents after every tool. A per-session lock serializes
state updates so overlapping tool calls don't reset the baseline. Findings
apply to changes observed in the workspace. Vale doesn't claim which concurrent
process caused an edit.

Files already present at the first snapshot form the session baseline.
A first event without a baseline records current state silently. Restart
the session after installation. Stop can detect missed edits after that
snapshot. Deletions need no check.

## Supported files

Documentation extensions: `.md`, `.mdx`, `.txt`, `.rst`, `.adoc`, and `.html`.
Source extensions: `.rs`, `.py`, `.sh`, `.pl`, `.js`, `.jsx`, `.ts`, `.tsx`, `.go`,
`.c`, `.h`, `.cpp`, `.hpp`, `.java`, and `.css`.

The bundled configuration accepts uppercase and mixed-case extensions. The
checker uses a canonical logical filename for those checks and reports the
original path. It doesn't rename files. Project configurations remain
responsible for their own patterns and format mappings. See the
[format and OpenAPI recipes](configuration.html#additional-filename-extensions).

AsciiDoc requires `asciidoctor`, and reStructuredText requires `rst2html`.
Refer to [installation requirements](installation.html) for setup.

Install [source grammars](installation.html#source-grammars) before checking comments.
For bundled hooks, `Google.Quotes` and `Google.Colons` can misread quoted
examples and field labels in comments. `Google.Headings` and `Google.WordList`
can flag section labels and technical terms in docstrings. Hooks omit those
four rules in source files and keep prose errors such as `Google.Latin`.
In documentation, hooks skip `Google.Headings` for single identifiers,
commands, filenames, and pages under `tldr` or `tldr-pages`. Vale parses
Markdown code spans and blocks. Hooks also filter matches inside URLs, paths,
flags, environment variables, and `{{placeholders}}`.

Vale controls syntax parsing. Comment and docstring coverage varies by language.
Check a representative file when adding a language to your workflow. Vale doesn't
apply a code formatter or rewrite executable statements.

## Scope and limits

- The scope is the session's Git root, or its current directory outside Git.
- Edits outside that root, including a shell command's hidden external working
  directory, are outside coverage. Start an agent session in that workspace.
- The checker excludes symlinked files and directories.
- Default exclusions include `.git`, `.codex`, `.claude`, `.agents`, `.vale`, `.venv`, `node_modules`,
  `target`, `dist`, `build`, `vendor`, and `__pycache__`.
- Each eligible file must be at most 1 MiB. A workspace can contain at most
  20,000 eligible files. Exceeding a limit reports an incomplete check.
- Vale receives batches of at most 50 files, with a 20-second timeout per batch.
  The plugin limits each hook to 60 seconds.
- The hook performs no network requests and never runs `vale sync` automatically.
- The checker covers local file changes only, including changes from remote tools.

A tool failure can still change files. Claude Code emits `PostToolUse` only for
successful tools. The next post-tool event or Stop catches failed-tool changes.
A failed command can still edit files.

## State storage

Git workspaces store snapshots in their own Git directory under `vale-state`.
Linked worktrees have separate state. Non-Git workspaces use `.codex/vale-state`.
Default snapshots contain relative file paths and stat metadata, line hashes,
and hashes of reported findings. They omit document text and shell commands. Opt-in comparison also stores initial source text
in separate baseline directories. The checker hashes session IDs for filenames. Locks and snapshots use
private file permissions.

To discard old state, close the relevant agent sessions and remove only the
`vale-state` directory. Restarting a session then establishes a new baseline.

## Coverage is explicit

Vale enforces the installed rules. The Google style guide also includes advice
that needs editorial judgment, such as audience, structure, and clarity. A clean
check doesn't certify full compliance. Read the
[Google developer documentation style guide](https://developers.google.com/style)
when reviewing prose beyond the automated rules.

## Reports and incomplete checks

A missing executable, broken configuration, or timeout makes a check
incomplete. Warnings such as `W101` preserve findings from other files.
Hooks collapse duplicate diagnostics. Setup issues and warnings never
request a correction pass. A client decides how to display advisory Stop
messages. See [feedback delivery](development.html#feedback-delivery).

Hook feedback contains up to five findings by default and a count of shown and omitted
findings within a 16,000-character budget. When a report is too large, the hook
saves its complete JSON beside the session state in `<session>.report.json`
and includes the path. This private file has mode `0600` and replaces the
previous report for that session. It contains matched snippets, paths, and
messages, not complete document bodies. Manual JSON checks write to standard
output and don't create session reports.

## Performance and state lifecycle

The first pre-tool event establishes the baseline. Later pre-tool events skip
the workspace scan. Unchanged events don't rewrite session state. Post-tool
and Stop events still scan metadata to detect shell and unknown-tool edits.

Each hook has a 50-second work budget covering discovery, lock waits, and
checks. Individual engine calls have a maximum of 20 seconds within that
budget. The runtime limits subprocess output to 8 MiB. Timeout cleanup terminates
the process group, including parser children. If macOS briefly denies a signal
while an owned child exits, cleanup waits 100 ms and retries the group signal. A
persistent denial kills and reaps the owned direct child, then returns an
incomplete result because descendants may still run. This
exceptional cleanup path can add up to 1.1 seconds beyond the work budget.
Report finalization has a separate
5-second subprocess allowance before the client's 60-second outer timeout.
Uninterruptible filesystem operations remain subject to operating-system
behavior. Filesystem operations can exceed the work budget.

Files whose checks didn't complete remain pending. Stop retries
them even when their metadata stays the same. Deleted files leave
the pending set. Findings from completed batches survive a later batch failure.

State schema `1` preserves the session's touched files and pending checks.
Existing state migrates on access. An unknown or malformed schema produces an
incomplete check instead of silently discarding its baseline. No automatic
age-based cleanup removes another session's files. Stop sessions before
manually removing their state, lock, and report files from the documented state
directory. Restarting establishes a new baseline.

## Initial document baselines

Default hooks read eligible files once to store up to 8 MiB of line hashes.
A missing line baseline prevents automatic feedback on that file. Use a
manual audit for full coverage. New files start with an empty baseline.
Hooks first set aside unchanged lines at the start and end of a file.
If the remaining sections are too large to align, hooks report only lines
whose text is absent from the original section. An explicit check also
covers ambiguous duplicates.

The optional `new-findings` comparison also copies initial eligible documents,
up to 1 MiB per file and 16 MiB per session. If comparison fails, hooks
still filter by edited line. Manual comparisons retain full-file feedback
on fallback.

The state directory contains `<session-hash>.baseline/`. It contains a separate
manifest and hashed filenames for captured documents. Directories use mode
`0700`, and files use `0600`. The reader refuses symbolic links and verifies
stored document hashes. These files contain source text, which can include
secrets already present in eligible files. They remain local and persist until
you remove them. The default mode never creates these document copies.

Close the corresponding sessions before removing their baseline directories,
metadata, locks, and reports. Removing all of `vale-state` removes every saved
session in that workspace. There is no automatic expiry or eviction. Starting
a new session establishes a new initial baseline. An update or a policy change
can invalidate an old baseline without deleting it.

## Comparison limits

The following limits apply to the optional comparison step. Automatic
feedback always applies the edited-line filter afterward.

Both sides use complete-document linting. The matcher aligns unchanged lines
and complete paragraphs, then matches rule, location, severity, message, and
matched text. It preserves occurrence counts. A newly added duplicate can't
consume the same old occurrence twice. Reordered unique paragraphs trigger
full-file feedback. Changed paragraph context remains actionable.

The bounded alignment accepts at most 5,000 lines in either document and a
line-count product of 1,000,000. Exceeding either limit produces a fallback.
These limits bound comparison work independently of the file-size limit.
Current comparison text also has a 16 MiB memory cap. Files beyond that cap
retain full-file feedback.

For changed documents, suppression supports six bundled local rules:
`Google.Latin`, `Google.We`, `Google.FirstPerson`, `Google.Will`,
`Google.WordList`, and `Google.WordListCase`. Other rules remain actionable
because their context may extend beyond a paragraph. For identical complete
documents under the same verified policy, matching can include other rules.
This is conservative occurrence matching, not a semantic equivalence test.

Comparison fingerprints the sealed bundled configuration, local style and
vocabulary bytes, and Vale's executable path and version. A reviewed policy digest verifies the complete bundled style tree. A rule
locality allowlist also verifies the six rule files. Changed inputs invalidate
suppression. Project configurations always produce full-file feedback because
the checker can't prove their include and parser dependencies. AsciiDoc and
reStructuredText also fall back because they use external parsers. This
restriction affects comparison only: full-file checks still use your policy
and installed parsers.

Manual comparisons reject an earlier project policy or a changed tracked
bundled policy. Untracked and ignored policy inputs inside the checked Git
workspace also cause fallback because they have no verified historical identity. For an installed package outside the checked repository, the
current verified package checks both Git text and current text. It doesn't
reconstruct historical plugin installations. Changes to the reviewed bundled
style tree require a locality review and updated trusted digest before comparison
can resume. This includes added rules and vocabulary files.

A missing or corrupt baseline, uncertain alignment, or failed baseline lint
keeps current findings actionable and reports the reason. Current lint errors
remain incomplete checks. A fallback with no current findings reports its
limitation without blocking Stop. There is no successful-result cache. An
opt-in comparison can run Vale once per current document and once per baseline
document, within the shared work budget.

## Policy changes during a session

Hooks reload settings before checking for edits. If settings are invalid,
Stop reports each distinct configuration problem once per session. It lets
the turn finish.
An include list can opt into generated directories, but it can't override
Git internals, agent configuration trees, containment, or symlink protection.
See [selection rules](configuration.html#project-selection-policy).

Changing policy doesn't reconstruct a session's original source text. Wrapper
policy changes invalidate comparison against the initial policy. Start a new
session after changing scope or coverage. Manual comparisons keep all findings for projects
with a `.vale.ini` because the plugin can't verify every dependency. Automatic
feedback still covers only edited lines.
