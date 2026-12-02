"""Non-interactive sync for a private Linux VM. Run as a dedicated user."""
import datetime as dt
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo
import fcntl
import coach

def main():
    if not os.environ.get('GARMIN_PERSONAL_API_KEY'):
        raise SystemExit('GARMIN_PERSONAL_API_KEY missing; configure the private service secret.')
    coach.DB.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (coach.DB.parent / 'sync.lock').open('a') as lock:
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: raise SystemExit('Sync already running; try later.')
        end = dt.datetime.now(ZoneInfo('Europe/London')).date()
        start = end - dt.timedelta(days=2)
        if len(sys.argv)>1: start=dt.date.fromisoformat(sys.argv[1])
        coach.sync(start.isoformat(),end.isoformat(),health='--activities-only' not in sys.argv)
        coach.dashboard(coach.DB.parent / 'dashboard.html')
if __name__=='__main__': main()
