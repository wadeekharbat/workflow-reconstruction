"""Run with python -m unittest -v from the project root. No external services."""
import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from serve import Handler, ROOT

CSV = (ROOT / 'examples/ci.csv').read_bytes()
ANALYZE = '/api/analyze?case=run_id&stage=result&time=recorded_at'

class QuietHandler(Handler):
    def log_message(self, *args):
        pass

class WorkflowHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(('127.0.0.1',0), QuietHandler)
        cls.port = server.server_port
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(thread.join,2)
        cls.addClassCleanup(server.shutdown)

    def post(self,path,data=CSV,status=200,kind='application/octet-stream'):
        conn=HTTPConnection('127.0.0.1',self.port,timeout=5)
        try:
            conn.request('POST',path,data,{'Content-Type':kind})
            res=conn.getresponse()
            payload=json.loads(res.read())
            self.assertEqual(res.status,status,payload)
            self.assertEqual(res.getheader('Cache-Control'),'no-store')
            if status!=200:
                self.assertTrue(payload['error'])
            return payload
        finally:
            conn.close()

    def test_column_order(self):
        self.assertEqual(self.post('/api/columns')['columns'],['run_id','result','recorded_at'])

    def test_transition_evidence(self):
        report=self.post(ANALYZE)
        self.assertEqual((report['records'],report['analyzed_cases'],report['cases_with_stage_returns']),(9,2,1))
        edge=next(e for e in report['transitions'] if (e['from'],e['to'])==('Queued','Running'))
        self.assertEqual((edge['count'],edge['median_elapsed_seconds']),(3,300))
        self.assertEqual(edge['distinct_cases'],2)
        self.assertEqual(edge['example']['elapsed_seconds'],1200)
        self.assertEqual([r['record'] for r in edge['example']['records']],[2,3])

    def test_exclude_entire_case(self):
        report=self.post(ANALYZE+'&unknown=Failed')
        self.assertEqual((report['analyzed_cases'],report['unknown_stage_cases']),(1,1))
        self.assertEqual(report['cases_with_stage_returns'],0)

    def test_duplicate_headers(self):
        self.post('/api/columns',b'id,id,date\n',400)

    def test_missing_mapping(self):
        self.post('/api/analyze',status=400)

    def test_empty_export(self):
        self.post(ANALYZE,CSV.splitlines()[0],400)

    def test_wrong_media_type(self):
        self.post(ANALYZE,status=415,kind='text/plain')

    def test_recover_after_bad_timestamp(self):
        bad=self.post(ANALYZE,CSV.replace(b'08:20:00Z',b'bad'),400)
        self.assertIn('line 3',bad['error'])
        self.assertEqual(self.post(ANALYZE)['records'],9)
