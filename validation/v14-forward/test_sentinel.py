from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
import json
import sentinel as s


class SentinelTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.state=self.root/'state.json'
        self.now=datetime(2026,12,27,15,tzinfo=s.JST)

    def test_transition_only(self):
        messages=[]
        for issues in [{'timeout'},{'timeout'},set(),set(),{'timeout'}]:
            s.notify(self.state,issues,self.now,messages.append)
        self.assertEqual(messages,['ALERT timeout','RECOVERED timeout','ALERT timeout'])

    def test_no_false_recovery_on_outage(self):
        s.notify(self.state,{'history-stale'},self.now,lambda _:None)
        with patch.object(s,'fetch',side_effect=OSError):
            self.assertFalse(s.cycle(self.root,self.state,self.now))
        self.assertEqual(set(s.read(self.state)['active']),{'history-stale','communication'})

    def test_timeout_and_retry(self):
        with patch.object(s,'git',side_effect=[s.subprocess.TimeoutExpired('git',1),'','abc']), \
             patch.object(s.time,'sleep'):
            self.assertEqual(s.fetch(),'abc')

    def test_stale(self):
        def put(path,data):
            p=self.root/path
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(json.dumps(data))
        put(s.HISTORY/'window.json',{'end':'2026-12-25'})
        put(s.HISTORY/'pending.json',{'2026-12-26':'missing'})
        put(s.REQUEST,{'day':'2026-12-26'})
        put(s.FORWARD/'summary.json',{'pending':{'2026-12-27':'404'}})
        issues=s.health(self.root,self.now)
        self.assertTrue({'history-pending','history-stale','trigger-stale','collection-error',
                         'forecast-missing/2026-12-27'}<=issues)
        self.assertNotIn('collection-error',s.health(self.root,self.now.replace(hour=9)))

    def test_corruption_kept(self):
        folder=self.root/('a'*40)
        folder.mkdir()
        (folder/'manifest.json').write_text('{"digest":"bad"}')
        path=folder/'archive.zip'
        path.write_bytes(b'damaged')
        with self.assertRaisesRegex(ValueError,'corrupt archive'):
            s.snapshot(self.root,folder.name,self.now)
        self.assertEqual(path.read_bytes(),b'damaged')
