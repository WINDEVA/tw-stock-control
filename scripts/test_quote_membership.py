import json, unittest
from pathlib import Path
from datetime import timedelta
import import_daily as new

class TestMembership(unittest.TestCase):
    def sample(self,market):
        if market=='TWSE':
            fields=('Code','Name','OpeningPrice','HighestPrice','LowestPrice','ClosingPrice','TradeVolume','TradeValue')
        else:
            fields=('SecuritiesCompanyCode','CompanyName','Open','High','Low','Close','TradingShares','TransactionAmount')
        date=(new.TODAY-timedelta(days=1)).strftime('%Y%m%d')
        def rec(code,ohlc):
            return dict(zip(('Date',*fields),(date,code,'Fixture',*ohlc,'3','30')))
        return [rec(str(2000+i),(10,11,9,10)) for i in range(100)],rec,fields
    def test_both_markets_no_fake_bars_and_bad_rows_stay_out(self):
        for market in ('TWSE','TPEx'):
            base,rec,f=self.sample(market)
            missing=rec('3003',('',None,'---','--'))
            mixed=rec('3004',(10,11,9,'-'))
            broken=rec('3005',(11,9,12,10))
            no_column=rec('3006',('',None,'---','--')); del no_column[f[2]]
            ignored=rec('ABC',('',None,'---','--'))
            m,p,_=new.quotes(base+[missing,mixed,broken,no_column,ignored],'fixture',market)
            self.assertEqual({r['symbol'] for r in m}-{r['symbol'] for r in p},{'3003'})
            self.assertEqual(len(p),100)
    def test_duplicate_conflict_fails_closed(self):
        base,rec,_=self.sample('TPEx')
        for pair in [(('',None,'---','--'),(10,11,9,10)), ((10,11,9,10),('',None,'---','--'))]:
            with self.assertRaisesRegex(ValueError,'Duplicate security'):
                new.quotes(base+[rec('3003',p) for p in pair],'fixture','TPEx')
    def test_valid_price_minimum_not_met_by_metadata(self):
        base,rec,_=self.sample('TWSE')
        with self.assertRaisesRegex(ValueError,'Too few valid records'):
            new.quotes(base[:99]+[rec('3003',('',None,'---','--'))],'fixture','TWSE')
    def test_mixed_dates_fail_even_on_identity_only(self):
        base,rec,_=self.sample('TWSE')
        row=rec('3003',('',None,'---','--'))
        row['Date']=(new.TODAY-timedelta(days=2)).strftime('%Y%m%d')
        with self.assertRaisesRegex(ValueError,'Mixed source dates'):
            new.quotes(base+[row],'fixture','TWSE')

if __name__=='__main__':
    unittest.main()
