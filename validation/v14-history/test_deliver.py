import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import deliver
from deliver import git, REF, LEDGER


class Delivery(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        git('init', '--bare', 'remote')
        git('init', 'local')
        os.chdir('local')
        git('config', 'user.name', 'test')
        git('config', 'user.email', 'test@example.org')
        git('remote', 'add', 'origin', '../remote')
        self.write('base')
        git('push', 'origin', 'HEAD:' + REF)
        git('checkout', '-b', 'writer')
        self.write('data/research/morning-observations/day/0715.json')
        git('checkout', '--detach', 'HEAD^')
        self.write(LEDGER + 'window.json')

    def write(self, name):
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
        git('add', name)
        git('commit', '-m', name)

    @patch('deliver.time.sleep')
    def test_race(self, sleep):
        def race(*args):
            if args[0] == 'push' and not sleep.called:
                git('push', 'origin', 'writer:' + REF)
            return git(*args)
        with patch('deliver.git', race):
            deliver.publish()
        self.assertEqual(git('rev-parse', 'FETCH_HEAD^'), git('rev-parse', 'writer'))
        self.assertEqual(git('show', 'FETCH_HEAD:' + LEDGER + 'window.json'), LEDGER + 'window.json')

    def test_stale_request(self):
        git('checkout', 'writer')
        self.write('validation/v14-history/request.json')
        git('push', 'origin', 'HEAD:' + REF)
        git('checkout', '--detach', 'HEAD@{2}')
        with self.assertRaisesRegex(RuntimeError, 'Revalidate'):
            deliver.publish()
