"""Regression checks preventing Vice Custom from closing or restarting mid-edit (v1.1.22)."""
import inspect
import os
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app as sg_app


class MidEditStabilityTests(unittest.TestCase):
    def test_idle_watch_skipped_under_windows_desktop_shell(self):
        with mock.patch.dict(os.environ, {'SAVEGARAGE_SHELL': 'windows/1.1.22'}, clear=False):
            self.assertTrue(sg_app._owned_by_desktop_shell())
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('SAVEGARAGE_SHELL', None)
            self.assertFalse(sg_app._owned_by_desktop_shell())
        src = inspect.getsource(sg_app.main)
        self.assertIn('_owned_by_desktop_shell()', src)
        self.assertGreaterEqual(sg_app.IDLE_TIMEOUT, 1800)

    def test_last_seen_updated_on_get_and_post(self):
        self.assertIn("LAST_SEEN['t'] = time.time()", inspect.getsource(sg_app.H.do_GET))
        self.assertIn("LAST_SEEN['t'] = time.time()", inspect.getsource(sg_app.H.do_POST))

    def test_update_prompt_never_interrupts_editing(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        i = js.index('function updMaybePrompt(u)')
        block = js[i:i + 550]
        self.assertIn("viewFor(S.state) === 'edit'", block)
        self.assertIn('dirty(x)', block)

    def test_webview2_disables_background_throttling_and_handles_process_failed(self):
        cs = (ROOT / 'launcher' / 'ViceCustom.cs').read_text(encoding='utf-8')
        self.assertIn('--disable-background-timer-throttling', cs)
        self.assertIn('--disable-renderer-backgrounding', cs)
        self.assertIn('core.ProcessFailed +=', cs)
        self.assertNotIn('core.WindowCloseRequested += (s, args) => Close();', cs)


if __name__ == '__main__':
    unittest.main()
