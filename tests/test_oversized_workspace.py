"""Hooks keep checking edited files when a workspace exceeds the snapshot limit."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'plugins/vale/scripts'
sys.path.insert(0, str(SCRIPTS))
import prose_lint as hook

BAD = 'We will simply utilize this, e.g. for testing.\n'
GOOD = 'Use this file for testing.\n'


class OversizedWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        for i in range(4):
            (self.root / f'note{i}.md').write_text(GOOD)
        self.payload = dict(session_id='big', cwd=str(self.root), tool_name='Read')
        self.state = self.root / '.git/vale-state' / (hashlib.sha256(b'big').hexdigest() + '.json')
        limit = patch.object(hook, 'MAX_FILES', 2)
        limit.start()
        self.addCleanup(limit.stop)

    def event(self, event, **extra):
        return hook.run_hook(dict(self.payload, hook_event_name=event, **extra))

    def write_event(self, name, content):
        path = self.root / name
        path.write_text(content)
        return self.event('PostToolUse', tool_name='Write', tool_input={'file_path': str(path), 'content': content})

    def test_snapshot_reports_a_distinct_limit_error(self):
        with self.assertRaises(hook.WorkspaceTooLarge) as caught:
            hook.snapshot(self.root)
        self.assertIsInstance(caught.exception, RuntimeError)
        self.assertIn('More than 20,000 prose files', str(caught.exception))

    def test_first_event_notices_once_instead_of_failing(self):
        first = self.event('PreToolUse')
        self.assertEqual(first, {'systemMessage': hook.OVERSIZED_NOTICE})
        self.assertTrue(json.loads(self.state.read_text())['oversized'])
        self.assertEqual(self.event('PreToolUse'), {})
        self.assertEqual(self.event('PostToolUse'), {})
        self.assertEqual(self.event('Stop'), {})

    def test_later_events_skip_the_workspace_scan(self):
        self.event('PreToolUse')
        with patch.object(hook, 'snapshot', side_effect=AssertionError('rescanned')):
            self.assertEqual(self.event('PreToolUse'), {})
            self.assertEqual(self.event('PostToolUse'), {})
            self.assertEqual(self.event('Stop'), {})

    @unittest.skipUnless(shutil.which('vale'), 'Integration tests require Vale')
    def test_directly_edited_files_are_still_checked(self):
        self.event('PreToolUse')
        post = self.write_event('draft.md', BAD)
        context = post['hookSpecificOutput']['additionalContext']
        self.assertIn('draft.md', context)
        self.assertIn('Google.', context)
        stop = self.event('Stop')
        self.assertEqual(stop['decision'], 'block')
        self.assertIn('draft.md', stop['reason'])
        self.assertNotIn('More than 20,000', stop['reason'])

    @unittest.skipUnless(shutil.which('vale'), 'Integration tests require Vale')
    def test_clean_edit_and_deleted_file_do_not_block_stop(self):
        self.event('PreToolUse')
        self.assertEqual(self.write_event('clean.md', GOOD), {})
        self.write_event('gone.md', BAD)
        (self.root / 'gone.md').unlink()
        self.assertEqual(self.event('Stop'), {})

    @unittest.skipUnless(shutil.which('vale'), 'Integration tests require Vale')
    def test_notice_accompanies_findings_when_first_detected_after_an_edit(self):
        path = self.root / 'draft.md'
        path.write_text(BAD)
        post = self.event('PostToolUse', tool_name='Write', tool_input={'file_path': str(path), 'content': BAD})
        self.assertEqual(post['systemMessage'], hook.OVERSIZED_NOTICE)
        self.assertIn('draft.md', post['hookSpecificOutput']['additionalContext'])

    @unittest.skipUnless(shutil.which('vale'), 'Integration tests require Vale')
    def test_edit_reported_through_an_alias_of_the_root_is_checked(self):
        alias = Path(self.tmp.name + '-alias')
        alias.symlink_to(self.root)
        self.addCleanup(alias.unlink)
        self.payload['cwd'] = str(alias)
        self.event('PreToolUse')
        (self.root / 'draft.md').write_text(BAD)
        post = self.event('PostToolUse', tool_name='Write', tool_input={'file_path': str(alias / 'draft.md')})
        self.assertIn('draft.md', post['hookSpecificOutput']['additionalContext'])

    def test_symlinked_directory_inside_the_root_stays_excluded(self):
        (self.root / 'real').mkdir()
        (self.root / 'real/doc.md').write_text(BAD)
        (self.root / 'linked').symlink_to(self.root / 'real')
        selected = hook.direct_paths(dict(tool_name='Write', tool_input={'file_path': str(self.root / 'linked/doc.md')}),
                                     self.root, self.root)
        self.assertEqual(selected, set())

    def test_invalid_oversized_flag_is_rejected(self):
        self.event('PreToolUse')
        data = json.loads(self.state.read_text())
        data['oversized'] = 'yes'
        self.state.write_text(json.dumps(data))
        output = self.event('Stop')
        self.assertIn('workspace-size flag', json.dumps(output))

    def test_small_workspace_keeps_full_change_detection(self):
        with patch.object(hook, 'MAX_FILES', 20000):
            self.assertEqual(self.event('PreToolUse'), {})
            self.assertNotIn('oversized', json.loads(self.state.read_text()))


if __name__ == '__main__':
    unittest.main()
