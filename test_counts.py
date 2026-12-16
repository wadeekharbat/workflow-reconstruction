import io
import unittest
from reconstruct import read_cases, reconstruct
from verify_workflow import COLUMNS, FMT, audit, sample

class CaseCounts(unittest.TestCase):
    def test_sqlite_cross_check(self):
        raw = sample()
        expected = {}
        audit(io.StringIO(raw), expected)
        cases = read_cases(io.StringIO(raw), *COLUMNS[:3], FMT, COLUMNS[3])
        report = reconstruct(cases, unknown_stages=['-100'])
        self.assertEqual(report['analyzed_cases'], 940)
        actual = {(t['from'],t['to']):(t['count'],t['distinct_cases'])
                  for t in report['transitions']}
        self.assertEqual(actual,expected)

    def test_loops_snapshots_and_exclusions(self):
        data = ['case,state,time']
        for case,seq in enumerate(['AABABAB','BA','C','AXAB','AB']):
            for i,state in enumerate(seq):
                minute = i if case!=4 else 0
                data.append(f'{case},{state},2026-01-01T00:{minute:02}:00Z')
        report = reconstruct(read_cases(io.StringIO('\n'.join(data)), 'case','state','time'),unknown_stages=['X'])
        self.assertEqual((report['analyzed_cases'],report['unknown_stage_cases'],report['ambiguous_cases']), (3,1,1))
        self.assertEqual({(t['from'],t['to']):(t['count'],t['distinct_cases']) for t in report['transitions']},
                         {('A','B'):(3,1),('B','A'):(3,2)})
