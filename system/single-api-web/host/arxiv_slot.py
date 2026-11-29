"""Shared arXiv API pacing for ANY process on this host (2026-11-27). arXiv allows one request every 3 s per IP; this reserves the
next slot in the same file the Astra web proxy uses (web_proxy.reserve), so all users of the host's IP queue together.
usage (shell):  python3 arxiv_slot.py && curl ... export.arxiv.org ...      (blocks until the reserved slot; exit 3 if the queue > 120 s)
usage (python): from arxiv_slot import wait_slot; wait_slot()"""
import fcntl, sys, time
from pathlib import Path
F = Path('/tmp/astra-s11-web-ratelimit-20261127/export.arxiv.org.next'); GAP = 3.5


def wait_slot(max_wait=120.0):
    F.parent.mkdir(mode=0o777, exist_ok=True)
    with open(F, 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX); f.seek(0)
        try: nxt = float(f.read().strip() or 0)
        except ValueError: nxt = 0.0
        now = time.time(); slot = max(now, nxt)
        if slot - now > max_wait: return False
        f.seek(0); f.truncate(); f.write('%.3f' % (slot + GAP)); f.flush()
    time.sleep(slot - now); return True


if __name__ == '__main__':
    sys.exit(0 if wait_slot() else 3)
