import copy
import json
from pathlib import Path
import unittest
import pandas as pd
from gold_silver_backtester.execution import simulate
from gold_silver_backtester.config import default_contract
C=default_contract()
def bars(times,values):
    f=pd.DataFrame(values,columns=['open','high','low','close'],index=pd.to_datetime(times,utc=True));f['volume']=1.;f['is_tradable']=True;return f
def order(t,stop=99,d=1,id='a',**kw):
    t=pd.Timestamp(t)
    return dict(setup_id=id,strategy_id='test',direction=d,release_at=t.isoformat(),expires_at=(t+pd.Timedelta(minutes=1)).isoformat(),stop=stop,target_r=2,**kw)
class Tests(unittest.TestCase):
    def sim(self,f,oo,w='all_available',c=None):return simulate(f,oo,'XAUUSD',w,'baseline',c)
    def test_size(self):
        for d,stop in [(1,99),(-1,101)]:
            f=bars(['2020-01-01T10:00Z'],[[100]*4]);r=self.sim(f,[order(f.index[0],stop,d)]);tr=r['trades'][0]
            self.assertAlmostEqual(tr['planned_risk'],250)
            entry=100.35 if d==1 else 99.95;exit=98.95 if d==1 else 101.35
            self.assertAlmostEqual(tr['quantity'],250/(d*(entry-exit)+(entry+exit)*.00005+entry*.1/365*3))
            self.assertEqual(tr['exit_at'],'2020-01-01T10:01:00+00:00');self.assertEqual(tr['exit_reason'],'end_of_data');json.dumps(r,allow_nan=False)
    def test_gaps(self):
        for d,stop,bid,reason in [(1,99,90,'gap_stop'),(-1,101,110,'gap_stop'),(1,99,110,'target'),(-1,101,90,'target')]:
            f=bars(['2020-01-01T10:00Z','2020-01-01T10:02Z'],[[100]*4,[bid]*4]);tr=self.sim(f,[order(f.index[0],stop,d)])['trades'][0]
            self.assertEqual(tr['exit_reason'],reason)
            if reason=='gap_stop':self.assertLess(tr['net_pnl'],-250)
            else:self.assertAlmostEqual(tr['exit_price'],103.0 if d==1 else 98.2)
    def test_ambiguity_extension(self):
        f=bars(['2020-01-01T10:00Z'],[[100,104,98,100]]);a=self.sim(f,[order(f.index[0])])['trades'][0]
        e=pd.concat([f,bars(['2020-01-01T10:01Z'],[[100]*4])]);b=self.sim(e,[order(f.index[0])])['trades'][0]
        self.assertEqual(a,b);self.assertEqual(a['exit_reason'],'stop')
    def test_expiry(self):
        f=bars(['2020-01-01T10:00Z','2020-01-01T10:01Z'],[[100]*4]*2);f.iloc[0,f.columns.get_loc('is_tradable')]=False
        r=self.sim(f,[order(f.index[0])]);self.assertFalse(r['trades']);self.assertEqual(r['order_log'][0]['status'],'expired')
    def test_funding(self):
        f=bars(['2020-01-01T21:59Z','2020-01-03T00:00Z'],[[100]*4]*2);tr=self.sim(f,[order(f.index[0],max_hold_minutes=240)])['trades'][0]
        self.assertAlmostEqual(tr['funding'],tr['quantity']*tr['entry_price']*.1/365*4);self.assertEqual(tr['exit_reason'],'max_hold');self.assertTrue(tr['delayed_exit'])
    def test_dst_session(self):
        for start,end in [('2020-03-29T06:00Z','2020-03-29T16:03Z'),('2020-10-25T07:00Z','2020-10-25T17:03Z')]:
            f=bars([start,end],[[100]*4]*2);tr=self.sim(f,[order(start,max_hold_minutes=1000)],'berlin_08_18')['trades'][0]
            self.assertEqual(tr['exit_reason'],'session_end');self.assertTrue(tr['delayed_exit'])
        f=bars(['2020-03-29T16:00Z'],[[100]*4]);self.assertFalse(self.sim(f,[order(f.index[0])],'berlin_08_18')['trades'])
    def test_limits(self):
        ts=pd.date_range('2020-01-01T10:00Z',periods=4,freq='min');oo=[order(t,id=str(i)) for i,t in enumerate(ts)]
        r=self.sim(bars(ts,[[100,104,100,100]]*4),oo);self.assertEqual(len(r['trades']),3);self.assertEqual(r['order_log'][-1]['status'],'entry_limit')
        c=copy.deepcopy(C);c['daily_loss_fraction']=.5;r=self.sim(bars(ts,[[100,100,98,100]]*4),oo,c=c)
        self.assertEqual(len(r['trades']),2);self.assertEqual(r['order_log'][-1]['status'],'loss_limit')
    def test_latch_reset(self):
        f=bars(['2020-01-01T10:00Z','2020-01-01T10:02Z','2020-01-01T10:03Z','2020-01-02T10:00Z'],[[100]*4,[90]*4,[100]*4,[100]*4])
        r=self.sim(f,[order(f.index[i],id=str(i)) for i in [0,2,3]])
        self.assertEqual([x['status'] for x in r['order_log']],['filled','daily_loss_gate','filled'])
    def test_ordering(self):
        f=bars(['2020-01-01T10:00Z'],[[100]*4]);t=f.index[0];r=self.sim(f,[order(t,id='z'),order(t,id='a')]);self.assertEqual(r['trades'][0]['setup_id'],'a')
    def test_overnight_reset_uses_last_known_mark(self):
        c=copy.deepcopy(C);c['risk_fraction']=.02
        f=bars(['2020-01-01T21:00Z','2020-01-02T00:00Z'],[[100]*4,[95]*4])
        r=self.sim(f,[order(f.index[0],stop=90,max_hold_minutes=10000)],c=c)
        self.assertTrue(r['equity'][-1]['daily_gate'])
        self.assertEqual(r['trades'][0]['exit_reason'],'end_of_data')
    def test_rollover_entry_excluded_and_exit_included(self):
        for entry,expected in [('2020-01-01T22:00Z',0),('2020-01-01T21:59Z',3)]:
            f=bars([entry],[[100]*4]);tr=self.sim(f,[order(entry)])['trades'][0]
            self.assertAlmostEqual(tr['funding'],tr['quantity']*tr['entry_price']*.1/365*expected)
    def test_close_event_precedes_same_timestamp_open(self):
        ts=pd.date_range('2020-01-01T10:00Z',periods=2,freq='min')
        f=bars(ts,[[100,104,100,100],[100]*4]);r=self.sim(f,[order(t,id=str(i)) for i,t in enumerate(ts)])
        self.assertEqual([x['status'] for x in r['order_log']],['filled','filled'])
        self.assertEqual(r['trades'][0]['exit_at'],r['trades'][1]['entry_at'])
    def test_nonpositive_equity_no_clipping(self):
        c=copy.deepcopy(C);c['risk_fraction']=1;c['max_notional_to_equity']=100
        f=bars(['2020-01-01T10:00Z','2020-01-01T10:01Z'],[[100]*4,[1]*4])
        r=self.sim(f,[order(t,stop=99 if i==0 else .5,id=str(i)) for i,t in enumerate(f.index)],c=c)
        self.assertLess(r['trades'][0]['equity_after'],0)
        self.assertEqual(r['order_log'][-1]['status'],'nonpositive_equity')
    def test_notional_cap_scenarios_and_independent_windows(self):
        f=bars(['2020-01-01T10:00Z'],[[100]*4]);oo=[order(f.index[0],stop=99.99)]
        c=copy.deepcopy(C);c['risk_fraction']=.9
        r=self.sim(f,oo,c=c);tr=r['trades'][0]
        self.assertAlmostEqual(tr['quantity']*tr['entry_price'],100000)
        base=self.sim(f,oo);stress=simulate(f,oo,'XAUUSD','all_available','stressed')
        self.assertLess(stress['trades'][0]['quantity'],base['trades'][0]['quantity'])
        daytime=self.sim(f,oo,'berlin_08_18')
        self.assertGreater(daytime['trades'][0]['quantity'],base['trades'][0]['quantity'])
        self.assertEqual(base,self.sim(f,oo))
    def test_delayed_max_hold_and_final_valid_bar(self):
        f=bars(['2020-01-01T10:00Z','2020-01-01T10:03Z','2020-01-01T10:04Z'],[[100]*4]*3)
        tr=self.sim(f,[order(f.index[0],max_hold_minutes=2)])['trades'][0]
        self.assertEqual(tr['exit_reason'],'max_hold');self.assertEqual(tr['exit_at'],'2020-01-01T10:03:00+00:00')
        f.iloc[1:,f.columns.get_loc('is_tradable')]=False
        tr=self.sim(f,[order(f.index[0])])['trades'][0]
        self.assertEqual(tr['exit_at'],'2020-01-01T10:01:00+00:00')
    def test_stop_does_not_latch_phantom_close_loss(self):
        f=bars(['2020-01-01T10:00Z','2020-01-01T10:01Z'],[[100,100,90,90],[100]*4])
        r=self.sim(f,[order(t,id=str(i)) for i,t in enumerate(f.index)])
        self.assertGreater(r['trades'][0]['net_pnl'],-250)
        self.assertFalse(r['equity'][0]['daily_gate'])
        self.assertEqual([o['status'] for o in r['order_log']],['filled','filled'])
    def test_midnight_stop_reset_uses_fill_not_later_close(self):
        f=bars(['2020-01-01T22:59Z','2020-01-01T23:00Z'],[[100,100,90,90],[100]*4])
        r=self.sim(f,[order(t,id=str(i)) for i,t in enumerate(f.index)])
        self.assertEqual(r['trades'][0]['exit_at'],'2020-01-01T23:00:00+00:00')
        self.assertFalse(r['equity'][0]['daily_gate'])
        self.assertEqual([o['status'] for o in r['order_log']],['filled','filled'])
    def test_ambiguity_is_reported(self):
        f=bars(['2020-01-01T10:00Z'],[[100,104,98,100]])
        r=self.sim(f,[order(f.index[0])])
        self.assertTrue(r['trades'][0]['ambiguous_stop_target'])
        self.assertEqual(r['ambiguous_stop_target_count'],1)
if __name__=='__main__':unittest.main()
