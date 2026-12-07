"""Standard-library tests for history write semantics; never contact Supabase."""
import unittest
from unittest.mock import patch
import import_daily as daily

class ImportContract(unittest.TestCase):
    @patch('import_daily.urllib.request.urlopen')
    def test_historical_insert_never_merges(self, send):
        send.return_value.__enter__.return_value.status=201
        daily.upsert('stock_daily',[{'symbol':'2330','trading_date':'2026-06-03'}],
                     'symbol,trading_date','https://unit.example','test',ignore_duplicates=True)
        request=send.call_args.args[0]
        self.assertEqual(request.get_header('Prefer'),'resolution=ignore-duplicates,return=minimal')
        self.assertIn('on_conflict=symbol%2Ctrading_date', request.full_url)

    @patch('import_daily.urllib.request.urlopen')
    def test_other_existing_callers_keep_merge_behavior(self, send):
        send.return_value.__enter__.return_value.status=201
        daily.upsert('stocks',[{'symbol':'2330'}],'symbol','https://unit.example','test')
        self.assertEqual(send.call_args.args[0].get_header('Prefer'),'resolution=merge-duplicates,return=minimal')

    @patch('import_daily.urllib.request.urlopen')
    def test_empty_payload_does_not_write(self, send):
        daily.upsert('stock_daily',[],'symbol,trading_date','https://unit.example','test',ignore_duplicates=True)
        send.assert_not_called()

if __name__=='__main__':unittest.main()
