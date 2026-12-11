"""Meaningful profile invariants; synthetic inputs never treated as teacher GT."""
import copy
import io
import unittest
import zipfile
from core.intent.profiles import (ProfileRange,ProfileManifest,trade_profile,trade_tpo,bar_profile,
    binance_daily_trades,stock_low_region,sha,TradeImportMetadata,import_stock_trades)


def spec(**kw):
    return ProfileRange(**(dict(start='2024-01-01T00:00:00Z',end_exclusive='2024-01-02T00:00:00Z',
        cutoff='2024-01-02T00:00:00Z',bin_anchor='0',bin_width='1') | kw))


def manifest(kind='trade_price_volume',**kw):
    return ProfileManifest(**(dict(algorithm_version='test-only',data_kind=kind,symbol='TEST',market='cn',provider='synthetic',
        venue='synthetic',feed_coverage='synthetic_test_only',range=spec(),raw_sha256='0'*64,input_sha256='0'*64,
        price_currency='CNY',quantity_unit='shares',adjustment='unadjusted',timestamp_semantics='event_utc',
        granularity='trade',sequence_status='unverified',completeness='unverified',provenance={}) | kw))


def trades():
    return [dict(id='1',time='2024-01-01T00:00:00Z',price='10.99',quantity='0.1'),
            dict(id='2',time='2024-01-01T00:01:00Z',price='11',quantity='0.1'),
            dict(id='3',time='2024-01-02T00:00:00Z',price='99',quantity='100')]


def archive(rows):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('BNBUSDT-trades-2024-01-01.csv',rows)
    raw=b.getvalue();return raw,(sha(raw)+'  BNBUSDT-trades-2024-01-01.zip').encode()


class ProfileTests(unittest.TestCase):
    def test_exact_boundary_ties_conservation_and_no_future(self):
        r=trade_profile(trades(),manifest())
        self.assertEqual(r['total'],'0.2');self.assertEqual(r['selected_records'],2)
        self.assertEqual([b['low'] for b in r['peaks']],['10','11'])
        self.assertFalse(r['trade_alert_eligible']);self.assertEqual(r['quality'],'unreviewed')
    def test_range_and_bin_changes_change_version(self):
        r=trade_profile(trades(),manifest());s=trade_profile(trades(),manifest(range=spec(bin_width='2')))
        self.assertNotEqual(r['profile_sha256'],s['profile_sha256'])
        s=trade_profile(trades(),manifest(range=spec(start='2024-01-01T00:00:30Z')))
        self.assertEqual(s['total'],'0.1');self.assertNotEqual(r['profile_sha256'],s['profile_sha256'])
    def test_duplicate_not_silently_deduplicated(self):
        r=trades();r[1]['id']='1'
        with self.assertRaises(ValueError):trade_profile(r,manifest())
    def test_time_order_even_outside_range(self):
        with self.assertRaises(ValueError):trade_profile(list(reversed(trades())),manifest())
    def test_nonfinite_negative_and_zero_rejected(self):
        for field,value in [('price','NaN'),('quantity','Infinity'),('quantity','-1'),('price','0'),('quantity','0')]:
            r=trades();r[0][field]=value
            with self.assertRaises(ValueError):trade_profile(r,manifest())
    def test_bounded_decimal_and_bin_span(self):
        r=trades();r[0]['price']='1e999999999'
        with self.assertRaises(ValueError):trade_profile(r,manifest())
        with self.assertRaises(ValueError):trade_profile(trades(),manifest(range=spec(bin_width='0.000001')))
    def test_explicit_timezone_range_and_no_future_cutoff(self):
        for kw in [dict(start='2024-01-01'),dict(end_exclusive='2024-01-01T00:00:00Z'),dict(cutoff='2099-01-01T00:00:00Z'),dict(bin_width='0')]:
            with self.assertRaises(ValueError):spec(**kw)
    def test_manifest_cannot_claim_trade_or_teacher_authority(self):
        for kw in [dict(teacher_gt=True),dict(trade_alert_eligible=True),dict(historical_tick_size_verified=True)]:
            with self.assertRaises(ValueError):manifest(**kw)
    def test_checksum_and_date_checked(self):
        b,c=archive('1,10,2,20,1704067200000,false,true\n')
        r=binance_daily_trades(b,c,'BNBUSDT','2024-01-01',spec());self.assertEqual(r['total'],'2')
        with self.assertRaises(ValueError):binance_daily_trades(b+b'x',c,'BNBUSDT','2024-01-01',spec())
        b,c=archive('1,10,2,20,1704153600000,false,true\n')
        with self.assertRaises(ValueError):binance_daily_trades(b,c,'BNBUSDT','2024-01-01',spec())
    def test_sequence_gap_retained_and_not_qualified(self):
        b,c=archive('1,10,2,20,1704067200000,false,true\n3,10,2,20,1704067200001,false,true\n')
        r=binance_daily_trades(b,c,'BNBUSDT','2024-01-01',spec())
        self.assertEqual(r['manifest']['provenance']['gaps'],[[2,2]])
        self.assertEqual(r['manifest']['sequence_status'],'gaps_detected');self.assertEqual(r['qualification'],'measurement_only')
    def test_microseconds_from_2025_not_guessed_by_length(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('BNBUSDT-trades-2025-01-01.csv','1,10,2,20,1735689600000000,false,true\n')
        raw=b.getvalue();check=(sha(raw)+'  BNBUSDT-trades-2025-01-01.zip').encode()
        s=spec(start='2025-01-01T00:00:00Z',end_exclusive='2025-01-02T00:00:00Z',cutoff='2025-01-02T00:00:00Z')
        r=binance_daily_trades(raw,check,'BNBUSDT','2025-01-01',s)
        self.assertEqual(r['manifest']['provenance']['timestamp_unit'],'microseconds')
    def test_quote_amount_mismatch(self):
        b,c=archive('1,10,2,99.00,1704067200000,false,true\n')
        with self.assertRaises(ValueError):binance_daily_trades(b,c,'BNBUSDT','2024-01-01',spec())
    def test_zip_structure_validation(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('../other.csv','bad')
        raw=b.getvalue();c=(sha(raw)+'  BNBUSDT-trades-2024-01-01.zip').encode()
        with self.assertRaises(ValueError):binance_daily_trades(raw,c,'BNBUSDT','2024-01-01',spec())
    def test_time_tpo_ignores_quantity_and_deduplicates_time_brackets(self):
        r=trades()[:2];r[1]['price']='10.99';r[1]['quantity']='999'
        a=trade_tpo(r,manifest(kind='time_tpo'),1800)
        self.assertEqual(a['total'],'1');self.assertEqual(a['manifest']['quantity_unit'],'price_bin_time_bracket_contacts')
        self.assertFalse(a['manifest']['provenance']['elapsed_dwell_seconds_measured'])
        b=trade_profile(r,manifest());self.assertEqual(b['total'],'999.1')
    def test_price_retracement_is_not_volume_fraction(self):
        r=stock_low_region('200','100','long');self.assertEqual(r['boundary'],'130.00')
        with self.assertRaises(ValueError):stock_low_region('200','100','short')
        self.assertEqual(r['volume_quality'],'unreviewed')
    def test_ohlcv_estimate_and_proxy_never_real_tpo(self):
        data=dict(symbol='TEST',market='cn',period='1h',bars=[dict(time='2024-01-01T00:00:00Z',Open=10,High=12,Low=10,Close=11,Volume=100)])
        r=bar_profile(data,spec(),'estimated_profile');self.assertEqual(r['total'],'100')
        r=bar_profile(data,spec(),'price_occupancy');self.assertEqual(r['total'],'3');self.assertEqual(r['manifest']['quantity_unit'],'bar_bin_contacts')
        with self.assertRaises(ValueError):bar_profile(data,spec(),'time_tpo')
    def test_empty_range_rejected(self):
        with self.assertRaises(ValueError):trade_profile([],manifest())

    def test_stock_import_declarations_never_self_qualify(self):
        m=TradeImportMetadata(symbol='AAPL',market='us',provider='engineering_only',venue='example',feed_coverage='declared sample',
            price_currency='USD',quantity_unit='shares',adjustment='unadjusted',entitlement_scope='test',corrections='none declared')
        raw=b'id,time,price,quantity\n1,2024-01-01T00:00:00Z,100,10\n'
        r=import_stock_trades(raw,m,spec(),'AAPL','us')
        self.assertEqual(r['total'],'10');self.assertEqual(r['manifest']['completeness'],'unverified')
        self.assertFalse(r['manifest']['provenance']['granularity_verified'])
        with self.assertRaises(ValueError):import_stock_trades(raw,m,spec(),'600211','cn')
        with self.assertRaises(ValueError):TradeImportMetadata(**(m.model_dump()|{'verified':True}))
        with self.assertRaises(ValueError):TradeImportMetadata(**(m.model_dump()|{'quantity_unit':'lots'}))
    def test_stock_import_rejects_ohlcv_dateless_and_duplicates(self):
        m=TradeImportMetadata(symbol='AAPL',market='us',provider='engineering_only',venue='example',feed_coverage='declared sample',
            price_currency='USD',quantity_unit='shares',adjustment='unadjusted',entitlement_scope='test',corrections='none declared')
        for raw in [b'time,Open,High,Low,Close,Volume\n',b'id,time,price,quantity\n1,09:30:00,100,10\n',
                    b'id,time,price,quantity\n1,2024-01-01T00:00:00Z,100,10\n1,2024-01-01T00:01:00Z,100,10\n']:
            with self.assertRaises(ValueError):import_stock_trades(raw,m,spec(),'AAPL','us')


if __name__=='__main__':unittest.main()
