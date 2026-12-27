"""Confirm delivery even when a push acknowledgement is lost."""
import subprocess
import time

REF='refs/heads/research/result-v14-20261203'


def git(*args):
    return subprocess.check_output(['git',*args], text=True, timeout=60).strip()


def publish():
    head=git('rev-parse','HEAD')
    parent=git('rev-parse','HEAD^')
    for attempt in range(4):
        try:
            remote=git('ls-remote','--exit-code','origin',REF).split()[0]
            if remote==head:
                print('Verified remote',head)
                return
            if remote!=parent:
                raise RuntimeError('Concurrent update: refusing to replace remote history')
            if attempt<3:
                git('push','origin',head+':'+REF)
                continue
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
            print('::warning::Transport failure',exc)
            if attempt<3:
                time.sleep(2**attempt)
    raise RuntimeError('Remote archive delivery unconfirmed')


if __name__=='__main__':
    publish()
