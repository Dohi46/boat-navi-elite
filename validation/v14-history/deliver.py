"""Publish one validated ledger commit from a disposable Actions checkout."""
import subprocess
import time

REF = 'refs/heads/research/result-v14-20261203'
LEDGER = 'data/research/v14-daily/'
INDEPENDENT = ('data/research/morning-observations/', 'data/research/v14-forward/',
               'validation/v14-forward/request.json')


def git(*args):
    return subprocess.check_output(['git', *args], text=True, timeout=90).strip()


def paths(base, tip):
    return git('diff', '--no-renames', '--name-only', base, tip).splitlines()


def publish():
    base = git('rev-parse', 'HEAD^')
    tip = git('rev-parse', 'HEAD')
    changes = paths(base, tip)
    if not changes or not all(p.startswith(LEDGER) for p in changes):
        raise RuntimeError('Unexpected staged paths')
    ledger = git('rev-parse', tip + ':' + LEDGER.rstrip('/'))
    for attempt in range(5):
        try:
            git('fetch', '--no-tags', 'origin', REF)
            remote = git('rev-parse', 'FETCH_HEAD')
            if git('merge-base', tip, remote) == tip:
                print('Verified', tip)
                return
            if git('merge-base', base, remote) != base:
                raise RuntimeError('Branch history diverged')
            if remote != base:
                if not all(p.startswith(INDEPENDENT) for p in paths(base, remote)):
                    raise RuntimeError('Request, ledger or code changed. Revalidate first.')
                git('rebase', '--onto', remote, base, tip)
                tip = git('rev-parse', 'HEAD')
                base = remote
                if git('rev-parse', 'HEAD^') != base or git('rev-parse', 'HEAD:' + LEDGER.rstrip('/')) != ledger:
                    raise RuntimeError('Replayed ledger changed')
            if attempt < 4:
                git('push', 'origin', tip + ':' + REF)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            if error.cmd[1] not in ('fetch', 'push'):
                raise
            print('Remote operation failed', error)
            time.sleep(2 ** attempt)
    raise RuntimeError('Delivery unconfirmed')


if __name__ == '__main__':
    publish()
