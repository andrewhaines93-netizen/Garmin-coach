"""Personal Garmin store. Official read-only API; local SQLite; no credentials in DB."""
import argparse, csv, datetime as dt, getpass, hashlib, html, io, json, os, sqlite3, sys, time, urllib.request, urllib.parse, urllib.error, zipfile
from pathlib import Path
from collections import defaultdict
ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get('GARMIN_COACH_DB', ROOT / 'private' / 'garmin.sqlite3'))
BASE = 'https://personal.connectapi.garmin.com'
MILE = 1609.344

def connect():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript('''CREATE TABLE IF NOT EXISTS activities(id TEXT PRIMARY KEY, day TEXT NOT NULL, start TEXT, sport TEXT, name TEXT, metres REAL, seconds REAL, hr REAL, max_hr REAL, ascent REAL, source TEXT NOT NULL, raw TEXT NOT NULL); CREATE INDEX IF NOT EXISTS activity_day ON activities(day); CREATE TABLE IF NOT EXISTS health(metric TEXT, day TEXT, raw TEXT NOT NULL, PRIMARY KEY(metric,day)); CREATE TABLE IF NOT EXISTS laps(id TEXT PRIMARY KEY, raw TEXT NOT NULL); CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);''')
    return c

def iso(s): return dt.date.fromisoformat(s).isoformat()
def bounds(a,b):
    a,b=iso(a),iso(b)
    if a>b: raise ValueError('Start date must precede end date')
    return a,b

def dates(a,b):
    a,b=map(dt.date.fromisoformat,bounds(a,b))
    while a<=b:
        yield a.isoformat(); a+=dt.timedelta(days=1)

def pack(x): return json.dumps(x,default=str,ensure_ascii=False,allow_nan=False)
def num(x): return x if isinstance(x,(int,float)) and not isinstance(x,bool) else None

def save_activity(c, x):
    start=x.get('startTimeLocal') or x.get('startTimeGMT')
    if not start or x.get('activityId') is None: raise ValueError('Activity missing timestamp or ID')
    day=iso(start[:10]); typ=x.get('activityType') or {}
    sport=typ.get('typeKey','unknown') if isinstance(typ,dict) else str(typ)
    c.execute('INSERT OR REPLACE INTO activities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(str(x['activityId']),day,start,sport,x.get('activityName'),num(x.get('distance')),num(x.get('duration')),num(x.get('averageHR')),num(x.get('maxHR')),num(x.get('elevationGain')),'official_api',pack(x)))

class API:
    def __init__(self,key=None):
        self.key=key or os.environ.get('GARMIN_PERSONAL_API_KEY') or getpass.getpass('Garmin Personal API key (hidden): ')
        self.token=None
    def request(self,path,params=None,auth=False,binary=False):
        if not auth and not self.token: self.authenticate()
        url=BASE+path+('?' + urllib.parse.urlencode(params) if params else '')
        headers={'Authorization':('ApiKey '+self.key) if auth else ('Bearer '+self.token),'Accept':'*/*'}
        req=urllib.request.Request(url,headers=headers,method='POST' if auth else 'GET')
        try:
            with urllib.request.urlopen(req,timeout=60) as r: raw=r.read()
        except urllib.error.HTTPError as e:
            if e.code==429: raise RuntimeError('Garmin rate limited the request; stop and retry later.') from None
            raise RuntimeError(f'Garmin HTTP {e.code} on {path}') from None
        time.sleep(0.25)
        return raw if binary else (raw.decode().strip() if auth else (json.loads(raw) if raw else None))
    def authenticate(self):
        value=self.request('/personalapitoken-service/personal-api/personal-api-key/token',auth=True)
        if value.startswith('{'):
            obj=json.loads(value); value=obj.get('access_token') or obj.get('accessToken')
        elif value.startswith('"'): value=json.loads(value)
        if not value or value.count('.')!=2: raise RuntimeError('Unexpected token response; check official API documentation.')
        self.token=value
    def get(self,path,params=None): return self.request(path,params)

HEALTH={
 'daily':('/usersummary-service/v2/dailysummaries','range'),
 'sleep':('/sleep-service/sleep/dailySleep','date'),
 'hrv':('/hrv-service/hrv/{day}','path'),
 'heart_rate':('/wellness-service/wellness/dailyHeartRate','date'),
 'body_battery':('/wellness-service/wellness/bodyBattery/reports/daily','range'),
 'vo2max':('/metrics-service/metrics/maxmet/daily/{day}/{day}','path'),
}

def sync(a,b,health=True,api=None):
    a,b=bounds(a,b); api=api or API(); c=connect(); count=0
    offset=0; seen=set()
    while True:
        rows=api.get('/activitylist-service/activities/search/activities',{'start':offset,'limit':100,'startDate':a,'endDate':b})
        if not isinstance(rows,list): raise RuntimeError('Unexpected activity response; no assumption made about missing data')
        if not rows: break
        for x in rows:
            ident=str(x.get('activityId'))
            if ident in seen: raise RuntimeError('Repeated activity page; stopped to avoid infinite pagination')
            seen.add(ident); save_activity(c,x); count+=1
        c.commit(); offset+=len(rows)
        if len(rows)<100: break
    print(f'Saved {count} activities.',flush=True)
    errors=[]
    if health:
        for day in dates(a,b):
            for metric,(path,mode) in HEALTH.items():
                params={'date':day} if mode=='date' else ({'startDate':day,'endDate':day} if mode=='range' else None)
                try:
                    obj=api.get(path.format(day=day),params)
                    if obj is not None and obj!=[] and obj!={}: c.execute('INSERT OR REPLACE INTO health VALUES (?,?,?)',(metric,day,pack(obj)))
                except RuntimeError as e:
                    if 'HTTP 404' in str(e): errors.append((day,metric,'404 / not available')); continue
                    c.commit(); raise
            c.commit(); print('Health checked:',day,flush=True)
    c.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',('last_sync',dt.datetime.now(dt.timezone.utc).isoformat())); c.commit(); c.close()
    if errors: print(f'{len(errors)} unavailable health requests. Missing data was not converted to zero.')

def activity_rows(a,b, running=False):
    a,b=bounds(a,b)
    with connect() as c:
        rows=c.execute('SELECT id,day,start,sport,name,metres,seconds,hr,max_hr,ascent,source FROM activities WHERE day BETWEEN ? AND ? ORDER BY start',(a,b)).fetchall()
    return [dict(r) for r in rows if not running or 'running' in r['sport'].lower()]

def compact(r):
    mi=r['metres']/MILE if r['metres'] is not None else None
    return {**r,'miles':round(mi,3) if mi is not None else None,'pace_seconds_per_mile':round(r['seconds']/mi,1) if mi and r['seconds'] is not None else None}

def weekly(a,b):
    a,b=bounds(a,b); w=defaultdict(list)
    for r in activity_rows(a,b,True):
        d=dt.date.fromisoformat(r['day']); w[(d-dt.timedelta(days=d.weekday())).isoformat()].append(r)
    out=[]
    for week,rows in sorted(w.items()):
        miles=sum(r['metres']/MILE for r in rows if r['metres'] is not None)
        seconds=sum(r['seconds'] for r in rows if r['seconds'] is not None)
        comparable=[r for r in rows if r['hr'] and r['seconds'] and r['metres'] and r['hr']>0]
        out.append({'week_start':week,'runs':len(rows),'miles':round(miles,2),'hours':round(seconds/3600,2),'longest_miles':round(max([r['metres']/MILE for r in rows if r['metres'] is not None],default=0),2),'hr_covered_runs':len(comparable),'missing_distance_runs':sum(r['metres'] is None for r in rows),'missing_duration_runs':sum(r['seconds'] is None for r in rows)})
    return out

def health_rows(metric,a,b):
    a,b=bounds(a,b)
    if metric not in HEALTH: raise ValueError('Unknown metric')
    if (dt.date.fromisoformat(b)-dt.date.fromisoformat(a)).days>30: raise ValueError('Maximum 31 days per health query')
    with connect() as c:
        return [{'day':r['day'],'data':json.loads(r['raw'])} for r in c.execute('SELECT day,raw FROM health WHERE metric=? AND day BETWEEN ? AND ? ORDER BY day',(metric,a,b))]

def status():
    with connect() as c:
        activities=dict(c.execute('SELECT count(*) AS count,min(day) AS first_day,max(day) AS last_day FROM activities').fetchone())
        health=[dict(r) for r in c.execute('SELECT metric,count(*) AS days,min(day) AS first_day,max(day) AS last_day FROM health GROUP BY metric')]
        last=c.execute("SELECT value FROM meta WHERE key='last_sync'").fetchone()
    return {'activities':activities,'health':health,'last_sync':last[0] if last else None,'note':'Coverage is not proof every day/activity is present.'}

def fetch_laps(activity_id,api=None):
    from fitparse import FitFile
    aid=str(int(activity_id)); api=api or API()
    raw=api.request('/download-service/files/activity/'+aid,binary=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=[n for n in z.namelist() if n.lower().endswith('.fit')]
        if not names: raise RuntimeError('No FIT file in Garmin response')
        laps=[]
        keep={'total_timer_time','total_elapsed_time','total_distance','avg_heart_rate','max_heart_rate','avg_speed','enhanced_avg_speed','avg_running_cadence','avg_cadence','total_ascent','avg_power','avg_stance_time','avg_vertical_oscillation'}
        for name in names:
            for msg in FitFile(io.BytesIO(z.read(name))).get_messages('lap'):
                laps.append({k:v for k,v in msg.get_values().items() if k in keep})
    with connect() as c: c.execute('INSERT OR REPLACE INTO laps VALUES (?,?)',(aid,pack(laps)))
    return laps

def cached_laps(aid):
    with connect() as c: row=c.execute('SELECT raw FROM laps WHERE id=?',(str(aid),)).fetchone()
    return json.loads(row[0]) if row else None

def import_fit_archive(path):
    """Import session summaries from Garmin's archive. API and archive entries matched by local/GMT timestamp where possible; unmatched records remain separate source."""
    from fitparse import FitFile
    c=connect(); count=0; skipped=0; failures=0
    # Only read nested zip/FIT members, never extract files to disk.
    def visit(z,depth=0):
        for info in z.infolist():
            name=info.filename.lower()
            if info.file_size>100_000_000: continue
            if name.endswith('.zip') and depth<3:
                try:
                    with zipfile.ZipFile(io.BytesIO(z.read(info))) as inner: yield from visit(inner,depth+1)
                except zipfile.BadZipFile: continue
            elif name.endswith('.fit'): yield z.read(info)
    with zipfile.ZipFile(path) as z:
        for content in visit(z):
            try: sessions=list(FitFile(io.BytesIO(content)).get_messages('session'))
            except Exception: failures+=1; continue
            for i,msg in enumerate(sessions):
                x=msg.get_values(); start=x.get('start_time'); sport=x.get('sport')
                if not start or not sport: skipped+=1; continue
                start=start.isoformat(sep=' '); day=start[:10]
                # Match API UTC start, including different formatting. Prevent common duplicate imports.
                exists=False
                for r in c.execute("SELECT raw FROM activities WHERE day BETWEEN date(?,'-1 day') AND date(?,'+1 day') AND source='official_api'",(day,day)):
                    old=json.loads(r[0]); gmt=str(old.get('startTimeGMT','')).replace('T',' ')
                    if gmt[:19]==start[:19]: exists=True; break
                if exists: skipped+=1; continue
                aid='fit-'+hashlib.sha256(content).hexdigest()[:24]+'-'+str(i)
                c.execute('INSERT OR IGNORE INTO activities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(aid,day,start,str(sport),'Imported FIT',num(x.get('total_distance')),num(x.get('total_timer_time')),num(x.get('avg_heart_rate')),num(x.get('max_heart_rate')),num(x.get('total_ascent')),'archive_fit_utc',pack(x)))
                count+=1
        c.commit()
    c.close(); print(f'FIT sessions processed: {count}; skipped: {skipped}; unreadable files: {failures}. Review duplicates before combining API and archive totals.')

def dashboard(path):
    a=(dt.date.today()-dt.timedelta(days=83)).isoformat(); b=dt.date.today().isoformat(); rows=weekly(a,b); info=status()
    maxmi=max([r['miles'] for r in rows]+[1]); esc=lambda x:html.escape(str(x))
    table=''.join(f"<tr><td>{r['week_start']}</td><td>{r['runs']}</td><td>{r['miles']:.1f} <span class='bar' style='width:{int(180*r['miles']/maxmi)}px'></span></td><td>{r['hours']:.1f}</td><td>{r['longest_miles']:.1f}</td></tr>" for r in rows)
    coverage=''.join(f"<tr><td>{esc(r['metric'])}</td><td>{r['days']}</td><td>{r['first_day']}</td><td>{r['last_day']}</td></tr>" for r in info['health'])
    text=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Personal running dashboard</title><style>body{{font:16px system-ui;color:#18334b;background:#f4f7fa;max-width:900px;margin:30px auto;padding:16px}}section{{background:white;border:1px solid #d8e2ea;border-radius:12px;padding:20px;margin:20px 0;overflow:auto}}table{{border-collapse:collapse;width:100%}}td,th{{padding:10px;text-align:left;border-bottom:1px solid #e2e8ef}}.bar{{display:inline-block;height:9px;background:#177a91;border-radius:4px}}small{{color:#526475}}</style><h1>Personal running dashboard</h1><p>Data from Garmin • {a} to {b}</p><section><h2>Weekly running mileage</h2><p><small>Boundary weeks may be partial; missing weeks are not proof of rest.</small></p><table><tr><th>Week of</th><th>Runs</th><th>Miles</th><th>Hours</th><th>Longest (mi)</th></tr>{table}</table></section><section><h2>Data coverage</h2><p>{info['activities']['count']} stored activities • Last sync: {esc(info['last_sync'] or 'not yet synced')}</p><table><tr><th>Metric</th><th>Days stored</th><th>First</th><th>Last</th></tr>{coverage}</table></section><p><small>Local static report. Regenerate after syncing. Not medical advice.</small></p></html>'''
    Path(path).write_text(text,encoding='utf-8'); print('Dashboard written:',path)

def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('sync'); s.add_argument('--start'); s.add_argument('--end',default=dt.date.today().isoformat()); s.add_argument('--days',type=int,default=7); s.add_argument('--activities-only',action='store_true')
    s=sub.add_parser('laps'); s.add_argument('activity_id')
    s=sub.add_parser('import-fit'); s.add_argument('archive')
    s=sub.add_parser('dashboard'); s.add_argument('--output',default=str(ROOT/'private'/'dashboard.html'))
    sub.add_parser('status'); args=p.parse_args()
    if args.cmd=='sync':
        if args.days<1: p.error('--days must be positive')
        sync(args.start or (dt.date.fromisoformat(args.end)-dt.timedelta(days=args.days-1)).isoformat(),args.end,not args.activities_only)
    elif args.cmd=='laps': print(f'Saved {len(fetch_laps(args.activity_id))} laps.')
    elif args.cmd=='import-fit': import_fit_archive(args.archive)
    elif args.cmd=='dashboard': connect().close(); dashboard(args.output)
    else: print(json.dumps(status(),indent=2))

if __name__=='__main__':
    try: main()
    except Exception as e: print(f'Error: {e}',file=sys.stderr); sys.exit(1)
