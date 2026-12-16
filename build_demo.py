"""Build the offline portfolio example from a fixed synthetic CSV."""
from pathlib import Path
import csv, json
from datetime import datetime, timedelta
from reconstruct import reconstruct, read_cases

root = Path(__file__).resolve().parent
path = root/'examples'/'service.csv'
with path.open('w', newline='') as stream:
    writer = csv.writer(stream)
    writer.writerow(['ticket','stage','time'])
    for case,sequence in enumerate(['ABABABABAB','BC','BC','BC'],101):
        for i,stage in enumerate(sequence):
            time = datetime(2026,1,1,9)+timedelta(minutes=i*5)
            writer.writerow([case,dict(A='Review',B='Waiting',C='Resolved')[stage],time.isoformat()+'Z'])
with path.open() as stream:
    report = reconstruct(read_cases(stream,'ticket','stage','time'),include_examples=True)
assert [(e['count'],e['distinct_cases']) for e in report['transitions']]==[(5,1),(4,1),(3,3)]
html = (root/'demo.template').read_text(encoding='utf8')
(root/'Workflow_Demo.html').write_text(html.replace('__DATA__',json.dumps(report).replace('<',r'\u003c')),encoding='utf8')
