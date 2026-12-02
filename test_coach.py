import unittest,tempfile, pathlib, json
import coach
class FakeAPI:
    def get(self,path,params=None):
        if 'activitylist' in path:
            return [{'activityId':1,'startTimeLocal':'2026-12-01 03:11:00','activityType':{'typeKey':'running'},'activityName':'Test run','distance':42230,'duration':14893,'averageHR':140}]
        return {'test':True}
class TestCoach(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.original=coach.DB; coach.DB=pathlib.Path(self.tmp.name)/'test.sqlite'
    def tearDown(self): coach.DB=self.original; self.tmp.cleanup()
    def test_sync_repeat_and_metrics(self):
        for i in range(2): coach.sync('2026-12-01','2026-12-01',api=FakeAPI())
        self.assertEqual(coach.status()['activities']['count'],1)
        self.assertEqual(len(coach.status()['health']),6)
        r=coach.compact(coach.activity_rows('2026-12-01','2026-12-01',True)[0]); self.assertAlmostEqual(r['miles'],26.24,places=2)
        self.assertEqual(coach.weekly('2026-12-01','2026-12-01')[0]['runs'],1)
        self.assertEqual(coach.health_rows('hrv','2026-12-01','2026-12-01')[0]['data'],{'test':True})
        path=pathlib.Path(self.tmp.name)/'dashboard.html'; coach.dashboard(path); self.assertIn('Weekly running mileage',path.read_text())
    def test_invalid_dates(self):
        with self.assertRaises(ValueError): coach.bounds('2026-12-02','2026-12-01')
if __name__=='__main__': unittest.main()
