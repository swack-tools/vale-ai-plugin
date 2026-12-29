"""Hook-only policy and real-engine regressions. No test downloads assets."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1] / 'plugins/vale'
sys.path.insert(0, str(PACKAGE / 'scripts'))
import prose_lint as hook
import vale_runner

SAMPLE = 'SHELLS = ("zsh", "bash", "fish")\noptions = {"shell": None}\n'
ERROR = 'Use this, e.g. to test.\n'


class QuietHooks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / 'README.md'
        self.file.write_text('Use this.\n')
        self.user = self.root / '.codex/config/vale-plugin'
        self.user.mkdir(parents=True)
        env = patch.dict(os.environ, XDG_CONFIG_HOME=str(self.user.parent),
                         VALE_GRAMMARS_URL=str(self.root / 'offline'))
        env.start()
        self.addCleanup(env.stop)

    def event(self, event='PostToolUse', **kw):
        return hook.run_hook(dict(hook_event_name=event, session_id='s', cwd=str(self.root),
                                  tool_name='Edit', tool_input={'file_path': str(self.file)}) | kw)

    def start(self, settings=''):
        if settings:
            (self.root / '.vale-plugin.toml').write_text(settings)
        self.assertEqual(self.event('PreToolUse'), {})

    def test_grammar_inventory(self):
        names = 'bash c cpp css go java javascript python rust tsx typescript'.split()
        for config in (PACKAGE / '.vale.ini', PACKAGE / 'profiles/ste-inspired.ini'):
            self.assertIn('Grammars = ' + ', '.join(names), config.read_text())

    def test_missing_grammar_once_and_prose_continues(self):
        os.environ['VALE_GRAMMARS_PATH'] = str(self.root / 'empty')
        self.start('mode = "blocking"')
        for i in range(9):
            (self.root / f'{i}.py').write_text(SAMPLE)
        self.file.write_text('We use this file.\n')
        message = str(self.event())
        self.assertEqual(message.count('setup_grammars.py'), 1, message)
        self.assertNotIn('could not complete', message)
        self.assertNotIn('Google.Quotes', message)
        self.assertIn('Google.We', message)
        (self.root / 'a.py').write_text(SAMPLE)
        self.assertEqual(self.event(), {})
        self.assertEqual(self.event('Stop'), {})

    def test_python_grammar_and_source_rules(self):
        self.start()
        code = self.root / 'test.py'
        code.write_text(SAMPLE)
        self.assertEqual(self.event(), {})
        code.write_text('"""Use the CLI: Choose "shell". Use this, e.g. to test."""\n' + SAMPLE)
        message = str(self.event())
        self.assertIn('Google.Latin', message)
        for rule in ('Quotes', 'Colons', 'WordList', 'Headings'):
            self.assertNotIn('Google.' + rule, message)
        full = vale_runner.run_check(self.root, ['test.py'])
        self.assertLessEqual({'Google.Quotes', 'Google.Colons', 'Google.WordList'},
                             {f.rule for f in full.findings})

    def test_shell_comments(self):
        self.start()
        (self.root / 's.sh').write_text('echo "# Use this, e.g. to test."\n# ' + ERROR)
        output = str(self.event())
        self.assertIn('s.sh:2:', output)
        self.assertNotIn('s.sh:1:', output)

    def test_unchanged_direct_and_read_are_silent(self):
        self.file.write_text(ERROR)
        self.start()
        with patch.object(hook, 'run_check', side_effect=AssertionError('unexpected lint')):
            self.assertEqual(self.event(), {})
            self.assertEqual(self.event(tool_name='Read'), {})
            self.file.touch()
            self.assertEqual(self.event(), {})

    def test_line_scope_dedup_and_advisory_stop(self):
        self.file.write_text('Use the CLI.\n' + ERROR)
        self.start()
        self.file.write_text(self.file.read_text() + 'We use this.\n')
        first = str(self.event())
        self.assertIn('Google.We', first)
        self.assertNotIn('Google.Latin', first)
        self.assertNotIn('WordList', first)
        self.file.write_text('New paragraph.\n' + self.file.read_text())
        self.assertEqual(self.event(), {})
        self.assertEqual(self.event('Stop'), {})
        self.file.write_text(self.file.read_text() + ERROR)
        self.assertIn('Google.Latin', str(self.event('Stop')))
        self.assertEqual(self.event('Stop'), {})

    def test_stop_once_per_turn_only_errors(self):
        self.start('mode = "blocking"')
        self.file.write_text('We use this.\n')
        self.assertNotIn('decision', self.event('Stop', turn_id='a'))
        self.file.write_text(ERROR)
        self.assertIn('Google.Latin', str(self.event()))
        self.assertEqual(self.event('Stop', turn_id='b')['decision'], 'block')
        self.file.write_text(ERROR * 2)
        self.assertNotIn('decision', self.event('Stop', turn_id='b'))
        self.assertEqual(self.event('Stop', turn_id='c'), {})
        self.file.write_text(ERROR * 3)
        self.assertEqual(self.event('Stop', turn_id='c')['decision'], 'block')

    def test_fix_clears_pending_block(self):
        self.start('mode = "blocking"')
        self.file.write_text(ERROR)
        self.event()
        self.file.write_text('Use this.\n')
        self.assertEqual(self.event('Stop'), {})

    def test_cap_does_not_limit_manual_check(self):
        self.start()
        self.file.write_text(ERROR * 8)
        message = str(self.event())
        self.assertEqual(message.count('Google.Latin'), 5)
        self.assertIn('8 findings: 5 shown, 3 omitted', message)
        self.assertEqual(len(vale_runner.run_check(self.root, ['README.md']).findings), 8)

    def test_headings_and_literals(self):
        self.start()
        (self.root / 'tldr/pages/common').mkdir(parents=True)
        (self.root / 'tldr/pages/common/colab-g4.md').write_text('# colab-g4\n\n## an Odd Heading\n')
        self.file.write_text('# colab-g4\n\n# script.py\n\n# some_id\n\n# this Is a Heading\n\n'
                             'Use `kill` --kill ./kill /kill/kill $KILL_VAR {{kill}} https://a/kill.\n'
                             '\n```\nkill\n```\n\nUse kill.\n')
        message = str(self.event())
        self.assertEqual(message.count('Google.Headings'), 1, message)
        self.assertIn('README.md:7:', message)
        self.assertEqual(message.count('Google.WordListCase'), 1, message)
        self.assertIn('README.md:15:', message)

    def test_additive_literals_and_settings_survive_upgrade(self):
        (self.user / 'settings.toml').write_text('vocabulary = ["kill"]\nmax_findings = 1\n')
        self.start('vocabulary = ["wifi"]')
        self.file.write_text('Use CLI. Use kill. Use wifi.\n' + ERROR * 2)
        copy = self.root / '.codex/updated'
        shutil.copytree(PACKAGE, copy)
        with patch.object(vale_runner, 'PACKAGE', copy):
            message = str(self.event())
        self.assertNotIn('WordList', message)
        self.assertIn('2 findings: 1 shown', message)

    def test_off_does_not_disable_manual(self):
        self.start('mode = "off"')
        self.file.write_text(ERROR)
        self.assertEqual(self.event(), {})
        self.assertEqual(vale_runner.run_check(self.root, ['README.md']).status, 'findings')

    def test_minimum_and_source_toggle(self):
        self.start('min_severity = "error"\nsource_comments = false')
        (self.root / 'a.py').write_text('# ' + ERROR)
        self.file.write_text('We use this.\n')
        self.assertEqual(self.event(), {})
        self.file.write_text(ERROR)
        self.assertIn('Google.Latin', str(self.event()))

    def test_repeated_engine_warning_preserves_findings(self):
        fake = self.root / 'vale'
        fake.write_text('#!' + sys.executable + '\nimport json,sys\n'
                        'print("W101 example warning\\n"*9, file=sys.stderr)\n'
                        'print(json.dumps({"README.md":[dict(Check="Test.Rule",Severity="warning",'
                        'Message="Check this",Match="Use",Line=1)]}))\n')
        fake.chmod(0o755)
        with patch.object(vale_runner.shutil, 'which', return_value=str(fake)):
            result = vale_runner.run_check(self.root, ['README.md'])
        self.assertEqual(result.status, 'findings')
        self.assertEqual(len(result.warnings), 1)
        self.assertEqual(result.submitted_files, ['README.md'])

    def test_offline_setup_survives_upgrade(self):
        mirror = self.root / 'offline'
        from grammars import directory
        module = directory() / 'python.wasm'
        archive = mirror / 'grammar-python/styles/config/grammars'
        archive.mkdir(parents=True)
        shutil.copy(module, archive)
        os.environ['XDG_DATA_HOME'] = str(self.root / '.codex/data')
        os.environ.pop('VALE_GRAMMARS_PATH', None)
        subprocess.run([sys.executable, PACKAGE / 'scripts/setup_grammars.py', 'python'],
                       cwd=self.root, capture_output=True, check=True)
        updated = self.root / '.codex/another-version'
        shutil.copytree(PACKAGE, updated)
        (self.root / 'example.py').write_text('"""Use this, e.g. to test."""\n' + SAMPLE)
        result = subprocess.run([sys.executable, updated / 'scripts/prose_lint.py', '--check', 'example.py'],
                                cwd=self.root, capture_output=True, text=True)
        self.assertIn('Google.Latin', result.stdout)
        self.assertNotIn('Google.Quotes', result.stdout)
        self.assertNotIn('W101', result.stdout)

    def test_missing_grammar_does_not_poison_batch(self):
        os.environ['VALE_GRAMMARS_PATH'] = str(self.root / 'empty')
        self.start()
        for i in range(9):
            (self.root / f'{i}.py').write_text(SAMPLE)
        self.file.write_text(ERROR)
        message = str(self.event())
        self.assertNotIn('could not complete', message)
        self.assertEqual(message.count('setup_grammars.py'), 1)
        self.assertIn('Google.Latin', message)
        self.assertEqual(self.event('Stop'), {})

    def test_project_policy_wins_over_user_profile(self):
        (self.user / 'settings.toml').write_text('profile = "google"\n')
        (self.root / '.vale.ini').write_text('[*.md]\nBasedOnStyles = Vale\nVale.Spelling = NO\n')
        self.start()
        self.file.write_text(ERROR)
        self.assertEqual(self.event(), {})

    def test_all_source_formats_read_real_comments(self):
        from grammars import GRAMMARS
        paths = []
        for ext in GRAMMARS:
            name = 'code.' + ext
            paths.append(name)
            prefix = '# ' if ext in ('py', 'sh', 'pl') else '// '
            comment = '/* ' + ERROR.strip() + ' */' if ext == 'css' else prefix + ERROR
            (self.root / name).write_text(comment)
        result = vale_runner.run_check(self.root, paths)
        self.assertFalse(result.errors or result.warnings, result)
        self.assertEqual({Path(f.path).name for f in result.findings if f.rule == 'Google.Latin'}, set(paths))

    def test_duplicate_inserted_before_existing_occurrence(self):
        self.file.write_text('First.\n\nSecond.\n\n' + ERROR)
        self.start()
        self.file.write_text(ERROR + '\n' + self.file.read_text())
        self.assertIn('README.md:1:', str(self.event()))

    def test_large_duplicate_inserted_before_existing_occurrence(self):
        lines = [f'Line {i}.' for i in range(1001)] + [ERROR.strip()]
        original = hook.hook_filter.line_keys('\n'.join(lines))
        after = [ERROR.strip(), *lines]
        self.assertEqual(hook.hook_filter.changed_lines(original, after), {1})
        # When edits at both ends exceed the alignment budget, avoid guessing.
        after = ['New start.', *after, 'New end.']
        self.assertEqual(hook.hook_filter.changed_lines(original, after), {1, len(after)})

    def test_stop_retries_after_metadata_only_change(self):
        self.start()
        self.file.write_text(ERROR)
        with patch.object(vale_runner.shutil, 'which', return_value=None):
            self.assertIn('could not complete', str(self.event()))
        mtime = self.file.stat().st_mtime + 2
        os.utime(self.file, (mtime, mtime))
        self.assertIn('Google.Latin', str(self.event('Stop')))
        self.assertEqual(self.event('Stop'), {})

    def test_unavailable_line_baseline_is_visible(self):
        with patch.object(hook.hook_filter, 'capture', return_value={'README.md': None}):
            self.start('mode = "blocking"')
        self.file.write_text(ERROR)
        response = self.event('Stop')
        self.assertNotIn('decision', response)
        self.assertIn('baseline', str(response))

    def test_no_block_on_setup_error(self):
        self.start('mode = "blocking"')
        self.file.write_text(ERROR)
        with patch.object(vale_runner.shutil, 'which', return_value=None):
            response = self.event('Stop')
            self.assertIn('could not complete', str(response))
            self.assertNotIn('decision', response)
            self.assertEqual(self.event('Stop'), {})

    def test_plain_text_fence_and_tldr_repository(self):
        self.start()
        pages = self.root / 'pages/common'
        pages.mkdir(parents=True)
        (pages / 'example.md').write_text('# example\n\n## an Odd Heading\n')
        (self.root / 'example.txt').write_text('```sh\n' + ERROR + '```\n\n' + ERROR)
        message = str(self.event())
        self.assertNotIn('Google.Headings', message)
        self.assertNotIn('example.txt:2:', message)
        self.assertIn('example.txt:5:', message)

    def test_project_missing_grammar_filters_only_affected_language(self):
        os.environ['VALE_GRAMMARS_PATH'] = str(self.root / 'empty')
        (self.root / '.vale.ini').write_text(
            'StylesPath = ' + str(PACKAGE / 'styles') + '\n[*.{md,py}]\nBasedOnStyles = Google\n')
        self.start()
        (self.root / 'bad.py').write_text(SAMPLE)
        self.file.write_text(ERROR)
        message = str(self.event())
        self.assertIn('setup_grammars.py', message)
        self.assertNotIn('Google.Quotes', message)
        self.assertIn('Google.Latin', message)

    def test_new_error_after_active_stop_is_advisory(self):
        self.start('mode = "blocking"')
        self.file.write_text(ERROR)
        self.assertEqual(self.event('Stop')['decision'], 'block')
        self.file.write_text(ERROR * 2)
        self.assertNotIn('decision', self.event('Stop', stop_hook_active=True))
        self.assertEqual(self.event('Stop'), {})

    def test_warning_does_not_hide_block_reason(self):
        self.start('mode = "blocking"')
        self.file.write_text(ERROR)
        self.assertIn('Google.Latin', str(self.event()))
        self.file.write_text(ERROR + 'We use this.\n')
        response = self.event('Stop')
        self.assertEqual(response['decision'], 'block')
        self.assertIn('New Vale errors remain', response['reason'])
        self.assertIn('Google.We', response['reason'])
        self.assertNotIn('Google.Latin', response['reason'])

    def test_invalid_settings_wait_until_stop_and_diagnose_once(self):
        (self.user / 'settings.toml').write_text('mode = "unknown"')
        self.assertEqual(self.event('PreToolUse'), {})
        self.assertEqual(self.event(), {})
        self.assertIn('could not complete', self.event('Stop')['systemMessage'])
        self.assertEqual(self.event('Stop'), {})
