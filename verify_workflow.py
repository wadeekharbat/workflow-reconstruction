"""Local cross-check for Workflow Reconstruction. Python 3.11+, standard library only."""
import argparse, csv, io, random, sqlite3, sys
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

FMT = "%d/%m/%Y %H:%M"
COLUMNS = ["number", "incident_state", "sys_updated_at", "sys_mod_count"]
EDGE = ("Awaiting User Info", "Resolved")

def audit(stream, counts=None):
    db = sqlite3.connect(":memory:")
    db.execute("create table e(id text, stage text, t integer, seq integer)")
    def rows():
        for row in csv.DictReader(stream, strict=True):
            case, stage, ts, seq = (row[key].strip() for key in COLUMNS)
            if not case or not stage:
                raise ValueError("Empty incident or stage")
            yield case, stage, int((datetime.strptime(ts,FMT)-datetime(1970,1,1)).total_seconds()), int(seq)
    db.executemany("insert into e values(?,?,?,?)",rows())
    db.executescript("""
    create index ord on e(id,t,seq);
    create table omit as
      select distinct id from e where stage='-100'
      union select id from e group by id,t,seq having count(distinct stage)>1;
    create table changes as
      with ordered as (
       select *,lag(stage) over(partition by id order by t,seq) as prev
       from e where id not in (select id from omit))
      select id,stage,t,seq from ordered where stage is not prev;
    """)
    totals = db.execute("""select count(*),count(distinct id),
      (select count(distinct id) from changes),
      (select count(distinct id) from (select id,stage from changes group by id,stage having count(*)>1))
      from e""").fetchone()
    gaps = [x[0] for x in db.execute("""with steps as
      (select stage, lead(stage) over w as dest, lead(t) over w - t as gap
       from changes window w as (partition by id order by t,seq))
      select gap from steps where stage=? and dest=?""",EDGE)]
    if counts is not None:
        for start, end, total, cases in db.execute("""
            with edges as (
              select id, stage, lead(stage) over (partition by id order by t,seq) dest
              from changes
            )
            select stage,dest,count(*),count(distinct id) from edges
            where dest is not null group by stage,dest
        """):
            counts[start,end] = (total,cases)
    db.close()
    return (*totals,len(gaps),median(gaps) if gaps else None)

def sample():
    rng=random.Random(42)
    data=[]
    for i in range(1000):
        t=datetime(2026,1,1)
        for j in range(rng.randint(2,15)):
            t+=timedelta(minutes=rng.randrange(30))
            stage=rng.choice(['Active','New',*EDGE])
            if j==0 and i%31==0: stage='-100'
            data.append([i,stage,t.strftime(FMT),j])
            if j==1 and i%37==0: data.append([i,'Conflict',t.strftime(FMT),j])
    rng.shuffle(data)
    out=io.StringIO()
    csv.writer(out).writerows([COLUMNS,*data])
    return out.getvalue()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',nargs='?',type=Path,help='Extracted UCI incident_event_log.csv. Default is synthetic.')
    parser.add_argument('--compare',type=Path,help='Trusted local folder containing reconstruct.py')
    a=parser.parse_args()
    raw=a.csv.read_text(encoding='utf-8-sig') if a.csv else sample()
    counts = {}
    result=audit(io.StringIO(raw), counts)
    print('Local CSV' if a.csv else 'Synthetic sample', 'events, incidents, analyzed, revisited, direct transitions, median seconds', result)
    if a.compare:
        sys.path.insert(0,str(a.compare.resolve()))
        import reconstruct as wr
        cases=wr.read_cases(io.StringIO(raw),*COLUMNS[:3],FMT,COLUMNS[3])
        r=wr.reconstruct(cases,unknown_stages=['-100'])
        edge=next((v for v in r['transitions'] if (v['from'],v['to'])==EDGE),{})
        other=tuple(r[k] for k in ('records','cases','analyzed_cases','cases_with_stage_returns'))+(edge.get('count',0),edge.get('median_elapsed_seconds'))
        if other!=result: raise SystemExit(f'Analyzer differs: {other}')
        observed = {(t["from"],t["to"]):(t["count"],t["distinct_cases"]) for t in r["transitions"]}
        if observed != counts:
            raise SystemExit("Transition frequency or distinct case count differs from SQLite.")
        print(f"Six measures plus occurrence and case counts for {len(counts)} directed transitions agree.")
    if a.csv:
        if result!=(141712,24918,24916,1024,4657,351480):
            raise SystemExit('This input did not reproduce all six reported UCI figures.')
        print('All six reported UCI figures match.')
