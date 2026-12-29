"""Append one observation to the research branch only. Never dispatch Actions."""
import base64
import json
import subprocess

import time
from observe import SLOTS, now, observe, summary, LOG

REPO = 'Dohi46/boat-navi-elite'
BRANCH = 'research/result-v14-20261203'


def wait_seconds(t):
    for slot in SLOTS:
        h, m = map(int, slot.split(':'))
        delay = (t.replace(hour=h, minute=m, second=0, microsecond=0)-t).total_seconds()
        if 0 < delay <= 360:
            return delay
    return 0


def payload(row):
    data = (json.dumps(row, ensure_ascii=False, sort_keys=True)+'\n').encode()
    return dict(message='Record read-only morning observation '+row['started'],
                branch=BRANCH, content=base64.b64encode(data).decode())


def main():
    report = summary(json.loads(p.read_text()) for p in LOG.glob('*/*.json'))
    if sum(d['complete'] for d in report.values()) >= 7:
        print('seven complete days', report)
        return
    t = now()
    if not 7 <= t.hour <= 16:
        print('outside')
        return
    if t.hour >= 8 and report.get(str(t.date()), {}).get('first_visible'):
        print('already visible')
        return
    delay = wait_seconds(t)
    if delay:
        time.sleep(delay)
    row = observe()
    print(json.dumps(row, ensure_ascii=False), flush=True)
    name = row['started'][11:16].replace(':','')
    path = 'data/research/morning-observations/'+row['day']+'/'+name+'.json'
    # Contents API create only: no sha, no replacement even on concurrent runs.
    subprocess.run(['gh','api','--method','PUT',f'repos/{REPO}/contents/{path}',
                    '--input','-','--jq','.commit.sha'],input=json.dumps(payload(row)),
                   text=True,check=True,timeout=35)


if __name__ == '__main__':
    main()
