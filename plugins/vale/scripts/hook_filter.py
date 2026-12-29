"""Restrict automatic feedback without weakening explicit Vale checks."""
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re

from baseline import safe_bytes
from grammars import grammar
from lint_result import Issue

KEY_LENGTH = 20
LEVELS = ('suggestion', 'warning', 'error')
SOURCE_EXCEPTIONS = {'Google.Quotes', 'Google.Colons', 'Google.Headings', 'Google.WordList'}
DEVELOPER_TERMS = frozenset('CLI API SSH GPU VRAM JSON TOML stdin stdout uv zsh tmux PyPI GitHub macOS vLLM SGLang llama.cpp'.split())
IDENTIFIER = re.compile(r'[\w./:+@-]+')
LITERAL = re.compile(
    r'(?<!`)`+[^`\n]+`+|\{\{[^{}\n]*\}\}|(?:https?|ftp)://\S+|'
    r'(?<!\w)(?:--?[a-zA-Z]|[~.]*[/\\]|[\w.-]+[/\\]|[A-Za-z]:\\)\S*|'
    r'\$\{?\w+\}?|\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b'
)


def key(value):
    return hashlib.blake2b(value.encode(), digest_size=KEY_LENGTH // 2).hexdigest()


def line_keys(text):
    return ''.join(key(line) for line in text.splitlines())


def capture(root, names, deadline):
    """Retain bounded line fingerprints, never a default copy of project text."""
    lines = {}
    budget = 8 * 1024 * 1024
    for name in names:
        deadline.check()
        try:
            text = safe_bytes(root / name).decode()
            if len(text.splitlines()) * KEY_LENGTH > budget:
                lines[name] = None
                continue
            lines[name] = line_keys(text)
            budget -= len(lines[name])
        except (OSError, ValueError):
            lines[name] = None
    return lines


def changed_lines(original, lines):
    # Align surrounding context first, so an inserted duplicate gets its own
    # location. Bound quadratic work as for complete-document comparison.
    before = [original[i:i+KEY_LENGTH] for i in range(0, len(original), KEY_LENGTH)]
    if not before:
        return range(1, len(lines) + 1)
    after = [key(line) for line in lines]
    # Strip unchanged edges in linear time before budgeting the alignment.
    limit = min(len(before), len(after))
    start = 0
    while start < limit and before[start] == after[start]:
        start += 1
    end = 0
    while end < limit - start and before[-1 - end] == after[-1 - end]:
        end += 1
    before = before[start:len(before) - end]
    after = after[start:len(after) - end]
    if max(len(before), len(after)) > 5000 or len(before) * len(after) > 1_000_000:
        # Don't guess which occurrence is new when the middle is too large.
        existing = set(before)
        return {i for i, token in enumerate(after, start + 1) if token not in existing}
    moved = Counter(before)
    aligned = set()
    for block in SequenceMatcher(None, before, after, autojunk=False).get_matching_blocks():
        aligned.update(range(block.b, block.b + block.size))
        moved.subtract(before[block.a:block.a + block.size])
    changed = set()
    for index, token in enumerate(after):
        if index in aligned:
            continue
        if moved[token]:
            moved[token] -= 1
        else:
            changed.add(start + index + 1)
    return changed


def tldr_page(name):
    path = Path(name.lower())
    if path.suffix != '.md':
        return False
    if {'tldr', 'tldr-pages'}.intersection(path.parts[:-1]):
        return True
    platforms = {'common', 'linux', 'osx', 'windows', 'android', 'freebsd', 'netbsd', 'openbsd', 'sunos'}
    return (path.parent.name in platforms and
            path.parent.parent.name.split('.')[0] == 'pages')


def fenced_lines(lines):
    """Plain text lacks Markdown's built-in code block handling."""
    fence = None
    for number, line in enumerate(lines, 1):
        if fence:
            yield number
            if fence.fullmatch(line):
                fence = None
        elif match := re.match(r'\s*(`{3,}|~{3,})', line):
            yield number
            fence = re.compile(r'\s*' + match[1] + r'+\s*')


def ignored(finding, name, line, policy, terms):
    if grammar(name, policy) and finding.rule in SOURCE_EXCEPTIONS:
        return True
    if finding.rule == 'Google.Headings':
        if tldr_page(name) or IDENTIFIER.fullmatch(finding.match.strip()):
            return True
    if finding.rule in ('Google.WordList', 'Google.WordListCase', 'Google.Spelling', 'Vale.Terms', 'Vale.Spelling'):
        if finding.match in terms:
            return True
    if finding.column and finding.end_column:
        return any(token.start() <= finding.column - 1 and finding.end_column <= token.end()
                   for token in LITERAL.finditer(line))
    return False


def select(root, data, result, documents, policy):
    """Track occurrences by diagnostic identity, independent of line shifts."""
    grouped = defaultdict(list)
    for finding in result.actionable_findings:
        grouped[finding.path].append(finding)
    terms = DEVELOPER_TERMS.union(policy.vocabulary)
    seen = data.setdefault('seen', {})
    pending = data.setdefault('blocking', {})
    fresh = []
    submitted = set(result.submitted_files)
    for name in result.requested_files:
        previous = Counter(seen.get(name, []))
        queued = Counter(pending.pop(name, []))
        original = data['lines'].get(name, '')
        if name not in submitted:
            continue
        if original is None or documents.get(name) is None:
            result.warnings.append(Issue('line_baseline',
                'Some edits lack a usable line baseline. Run an explicit file check for coverage.'))
            continue
        lines = documents[name].splitlines()
        changed = changed_lines(original, lines)
        if result.coverage.source == 'bundled' and name.lower().endswith('.txt'):
            changed = set(changed).difference(fenced_lines(lines))
        current, errors = [], []
        for f in grouped[str(root / name)]:
            if f.line not in changed or f.severity not in LEVELS or LEVELS.index(f.severity) < LEVELS.index(policy.min_severity):
                continue
            if result.coverage.source == 'bundled' and ignored(f, name, lines[f.line - 1], policy, terms):
                continue
            identity = key(json.dumps([f.rule, f.severity, f.message, f.match]))
            current.append(identity)
            if previous[identity]:
                previous[identity] -= 1
                if not queued[identity]:
                    continue
                queued[identity] -= 1
            else:
                fresh.append(f)
            if policy.mode == 'blocking' and f.severity == 'error':
                errors.append(identity)
        seen[name] = current
        if errors:
            pending[name] = errors
    result.findings = fresh
    if result.comparison is not None:
        result.comparison.update(actionable_indexes=list(range(len(fresh))), new=len(fresh))
    result.skipped_files.clear()
    deduplicate(data, result)
    result.finish()


def deduplicate(data, result):
    diagnosed = set(data.get('diagnosed', []))
    for items in (result.errors, result.warnings):
        new = []
        for item in items:
            token = key(item.code + item.message)
            if token not in diagnosed:
                diagnosed.add(token)
                new.append(item)
        items[:] = new
    data['diagnosed'] = sorted(diagnosed)
