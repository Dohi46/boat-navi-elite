import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import daily
import integrity
import publish


class RecoveryTests(unittest.TestCase):
    def test_lost_ack(self):
        error=subprocess.TimeoutExpired('push',60)
        with patch.object(publish,'git',side_effect=['new','base','base',error,'new']) as git, \
                patch.object(publish.time,'sleep'):
            publish.publish()
            self.assertEqual(sum(c.args[0]=='push' for c in git.call_args_list),1)

    def test_conflict_and_outage(self):
        with patch.object(publish,'git',side_effect=['new','base','other']) as git:
            with self.assertRaisesRegex(RuntimeError,'Concurrent'):
                publish.publish()
            self.assertFalse(any(c.args[0]=='push' for c in git.call_args_list))
        with patch.object(publish,'git',side_effect=['new','base']+['base','']*4), \
                self.assertRaisesRegex(RuntimeError,'unconfirmed'):
            publish.publish()

    def test_retry_same_commit(self):
        with patch.object(publish,'git',side_effect=[
                'new','base','base',subprocess.CalledProcessError(1,'git'),
                'base','','new']) as git, patch.object(publish.time,'sleep'):
            publish.publish()
            pushes=[c.args for c in git.call_args_list if c.args[0]=='push']
            self.assertEqual(pushes,[('push','origin','new:'+publish.REF)]*2)

    def test_interrupted_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'summary.json'
            daily.write(p,{'count':1})
            with patch.object(daily.os,'replace',side_effect=OSError('disk full')), self.assertRaises(OSError):
                daily.write(p,{'count':2},replace=True)
            self.assertEqual(json.loads(p.read_bytes()),{'count':1})
            daily.write(p,{'count':2},replace=True)
            self.assertEqual(json.loads(p.read_bytes()),{'count':2})

    def test_bad_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source'
            source.write_text('original')
            archive=Path(tmp)/'backup.zip'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('source','corrupt')
            with self.assertRaisesRegex(ValueError,'content mismatch'):
                integrity.restore(archive,Path(tmp)/'restore',{'source':source})
            self.assertEqual(source.read_text(),'original')
            archive.write_bytes(b'interrupted')
            with self.assertRaises(zipfile.BadZipFile):
                integrity.restore(archive,Path(tmp)/'second',{'source':source})

    def test_settlement_tampering(self):
        name='2026-12-20.json'
        f=integrity.read(daily.FORECASTS/name)
        s=integrity.read(daily.RESULTS/name)
        stamp=daily.datetime.fromisoformat(s['committed_at'])
        integrity.reconcile(f,s,stamp)
        s['races'][0]['v13_net']+=1
        with self.assertRaisesRegex(ValueError,'settlement mismatch'):
            integrity.reconcile(f,s,stamp)
        s['races'].pop(0)
        with self.assertRaisesRegex(ValueError,'incomplete settlement'):
            integrity.reconcile(f,s,stamp)
