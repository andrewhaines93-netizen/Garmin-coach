"""Read-only MCP server. stdio only: use a private secure tunnel, never public ingress."""
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
import coach
mcp=FastMCP('Personal Garmin Coach')
READ=ToolAnnotations(readOnlyHint=True,destructiveHint=False,openWorldHint=False)

@mcp.tool(annotations=READ)
def data_coverage()->dict:
    """Check local Garmin data coverage and last successful sync first."""
    return coach.status()

@mcp.tool(annotations=READ)
def running_activities(start_date:str,end_date:str,offset:int=0,limit:int=50)->dict:
    """Running summary. ISO dates, miles, seconds per mile, HR bpm, ascent metres. Paginate. No GPS."""
    rows=coach.activity_rows(start_date,end_date,True); offset=max(0,offset); limit=max(1,min(100,limit))
    return {'total':len(rows),'offset':offset,'activities':[coach.compact(r) for r in rows[offset:offset+limit]]}

@mcp.tool(annotations=READ)
def weekly_running(start_date:str,end_date:str)->list[dict]:
    """Weekly running totals for a date range, Monday start. Missing weeks are not assumed rest."""
    return coach.weekly(start_date,end_date)

@mcp.tool(annotations=READ)
def recovery_data(metric:str,start_date:str,end_date:str)->list[dict]:
    """Stored Garmin health data for up to 31 days. Metrics: daily, sleep, hrv, heart_rate, body_battery, vo2max. Missing dates are unknown."""
    # Reduce high-frequency data, keep summaries; no identifiers or locations.
    def clean(x):
        if isinstance(x,list): return [clean(v) for v in x[:100]]
        if isinstance(x,dict):
            return {k:clean(v) for k,v in x.items() if not any(s in k.lower() for s in ('userid','userprofile','displayname','email','latitude','longitude','deviceid','profileid','uuid','username','fullname','timezone','timeoffset')) and not (isinstance(v,list) and len(v)>100)}
        return x
    return clean(coach.health_rows(metric,start_date,end_date))

@mcp.tool(annotations=READ)
def run_laps(activity_id:str)->dict:
    """Cached lap metrics for an activity. If not present, user can run coach.py laps ID locally."""
    rows=coach.cached_laps(activity_id)
    return {'activity_id':activity_id,'laps':rows,'note':'Distances in metres, times in seconds; null means not cached.'}

if __name__=='__main__': mcp.run(transport='stdio')
