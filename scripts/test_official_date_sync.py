
import unittest, import_sbl_short as s
from unittest.mock import patch
class DateSync(unittest.TestCase):
 def test_borrowing_recovers(self):
  switches={s.TWSE:iter(["2026-12-16"]),s.TPEX:iter(["2026-12-15","2026-12-16"])}
  margin=[{"symbol":str(i),"short_balance":1} for i in range(100)]
  with patch.object(s,'fetch',side_effect=lambda u:next(switches[u])),patch.object(s,'quotes',side_effect=lambda raw,*args:([{"symbol":"fixture"}],[],raw)),patch.object(s,'calendar',return_value=["2026-12-16"]) as cal,patch.object(s,'request',return_value={}),patch.object(s,'margin_parse',return_value=margin),patch.object(s,'parse',return_value=({"fixture":{"trading_date":"2026-12-16"}},{str(i):1000 for i in range(100)},[])),patch.object(s,'upsert') as write,patch('time.sleep'),patch.dict('os.environ',{"DRY_RUN":"1","SBL_COUNT":"1"}):
   s.main()
   cal.assert_called_once_with("2026-12-16",1)
   write.assert_not_called()
 def test_two_initial_dates_never_regress(self):
  old=iter(["2026-12-15","2026-12-14"]); fresh=iter(["2026-12-16"])
  with patch('time.sleep') as wait:
   with self.assertRaisesRegex(ValueError, "Initial=.*12-15.*12-16.*retry=.*12-14"):
    s.synchronize_source_dates({"TWSE":(lambda:next(old),str),"TPEx":(lambda:next(fresh),str)},ValueError)
   wait.assert_called_once_with(15)
