"""Reproducible fixed-range profiles. Peaks are measurements, not trade verdicts.

The archive adapter proves file integrity and interior sequence continuity only.
Neither a checksum nor consecutive trade IDs proves consolidated market coverage.
"""
import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, localcontext
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


VERSION = 'fixed-range-profile-v1'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(value) -> str:
    return sha(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode())


def number(value) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError('价格和数量必须是有限十进制数') from None
    if not result.is_finite():
        raise ValueError('价格和数量必须是有限十进制数')
    if result.adjusted() > 18 or result.as_tuple().exponent < -24:
        raise ValueError('十进制精度或数量级超过计算上限')
    return result


def instant(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, TypeError):
        raise ValueError('时间格式无效') from None
    if result.tzinfo is None:
        raise ValueError('分布时间必须含时区')
    return result.astimezone(timezone.utc)


class ProfileRange(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    start: str
    end_exclusive: str
    cutoff: str
    bin_anchor: str
    bin_width: str
    max_bins: int = Field(default=4096, ge=1, le=4096)

    @model_validator(mode='after')
    def valid(self):
        start, end, cutoff = map(instant, (self.start, self.end_exclusive, self.cutoff))
        if not start < end <= cutoff:
            raise ValueError('固定范围须满足起点 < 终点 <= 截止，终点不包含')
        if cutoff > datetime.now(timezone.utc):
            raise ValueError('截止不能晚于实际记录时刻')
        if number(self.bin_width) <= 0:
            raise ValueError('分箱宽度必须为正数')
        number(self.bin_anchor)
        return self


class ProfileManifest(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    schema_version: Literal[1] = 1
    algorithm_version: str
    data_kind: Literal['trade_price_volume', 'estimated_profile', 'time_tpo', 'price_occupancy']
    symbol: str
    market: str
    provider: str
    venue: str
    feed_coverage: str
    range: ProfileRange
    raw_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    input_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    price_currency: str
    quantity_unit: str
    adjustment: str
    timestamp_semantics: str
    granularity: str
    sequence_status: str
    completeness: str
    provenance: dict
    closure: Literal['left_closed_right_open'] = 'left_closed_right_open'
    tie_rule: Literal['preserve_all_maxima'] = 'preserve_all_maxima'
    deduplication: Literal['reject_duplicate_ids_no_silent_merge'] = 'reject_duplicate_ids_no_silent_merge'
    market_tick_size: None = None
    historical_tick_size_verified: Literal[False] = False
    teacher_gt: Literal[False] = False
    trade_alert_eligible: Literal[False] = False


def _bin(price, spec):
    return int(((number(price) - number(spec.bin_anchor)) / number(spec.bin_width)).to_integral_value(rounding=ROUND_FLOOR))


def _output(values, manifest, selected_count, total):
    if not values:
        raise ValueError('固定范围内没有可用记录')
    if max(values) - min(values) + 1 > manifest.range.max_bins:
        raise ValueError('分箱跨度过大，请增大宽度或缩小固定范围')
    anchor, width = number(manifest.range.bin_anchor), number(manifest.range.bin_width)
    bins = [dict(index=i, low=str(anchor + i * width), high_exclusive=str(anchor + (i + 1) * width), value=str(values.get(i, Decimal(0)))) for i in range(min(values), max(values) + 1)]
    measured = sum(values.values(), Decimal(0))
    if measured != total:
        raise ValueError('分布总量不守恒')
    maximum = max(values.values())
    result = dict(manifest=manifest.model_dump(), bins=bins, total=str(total), selected_records=selected_count,
                  peaks=[b for b in bins if number(b['value']) == maximum],
                  quality='unreviewed', qualification='measurement_only', trade_alert_eligible=False)
    result['profile_sha256'] = digest(result)
    return result


def trade_profile(records, manifest: ProfileManifest):
    """Reject bad records even outside the selected interval; never silently drop gaps."""
    if manifest.data_kind != 'trade_price_volume':
        raise ValueError('逐笔计算必须使用真实价量类型')
    start, end = instant(manifest.range.start), instant(manifest.range.end_exclusive)
    values, ids, previous, count, total = {}, set(), None, 0, Decimal(0)
    with localcontext() as ctx:
        ctx.prec = 50
        for row in records:
            tid, timestamp = row['id'], instant(row['time'])
            if not isinstance(tid, str) or not tid or tid in ids:
                raise ValueError('逐笔ID缺失或重复；不自动去重')
            ids.add(tid)
            if previous is not None and timestamp < previous:
                raise ValueError('逐笔时间顺序无效')
            previous = timestamp
            price, quantity = number(row['price']), number(row['quantity'])
            if price <= 0 or quantity <= 0:
                raise ValueError('成交价格和数量必须为正数')
            if start <= timestamp < end:
                i = _bin(price, manifest.range)
                values[i] = values.get(i, Decimal(0)) + quantity
                total += quantity
                count += 1
        return _output(values, manifest, count, total)


def trade_tpo(records, manifest: ProfileManifest, period_seconds: int):
    """One contact per price bin per time bracket, from executed observations.

    This is observed TPO, not continuous elapsed dwell time or executed volume.
    Time brackets are anchored at range.start; empty brackets are not invented.
    """
    if manifest.data_kind != 'time_tpo' or type(period_seconds) is not int or not 1 <= period_seconds <= 86400:
        raise ValueError('时间TPO需要独立类型和明确的时间段长度')
    start, end = instant(manifest.range.start), instant(manifest.range.end_exclusive)
    seen, ids, previous, count = set(), set(), None, 0
    with localcontext() as ctx:
        ctx.prec = 50
        for r in records:
            t = instant(r['time'])
            if not isinstance(r['id'],str) or not r['id'] or r['id'] in ids or (previous is not None and t < previous):
                raise ValueError('观测序列ID重复或时间倒序')
            ids.add(r['id']); previous = t
            if number(r['price']) <= 0:
                raise ValueError('观测价格必须为正数')
            if start <= t < end:
                count += 1
                bracket = (t - start) // timedelta(seconds=period_seconds)
                seen.add((_bin(r['price'],manifest.range),bracket))
        values = {}
        for index, _ in seen:
            values[index] = values.get(index,Decimal(0)) + 1
        m = manifest.model_copy(update={'algorithm_version':'observed_trade_tpo_v1', 'quantity_unit':'price_bin_time_bracket_contacts',
            'provenance':manifest.provenance | {'period_seconds':period_seconds,'time_bracket_anchor':manifest.range.start,
                'elapsed_dwell_seconds_measured':False,'quantity_ignored':True}})
        return _output(values,m,count,Decimal(len(seen)))


def bar_profile(dataset, spec: ProfileRange, kind: Literal['estimated_profile', 'price_occupancy']):
    """Close allocation or bar-range contact count. Neither is measured time TPO."""
    if kind not in ('estimated_profile', 'price_occupancy'):
        raise ValueError('OHLCV不能计算真实逐笔价量或时间TPO')
    start, end = instant(spec.start), instant(spec.end_exclusive)
    values, total, count, previous = {}, Decimal(0), 0, None
    with localcontext() as ctx:
        ctx.prec = 50
        for b in dataset['bars']:
            timestamp = instant(b['time'])
            if previous is not None and timestamp <= previous:
                raise ValueError('K线时间顺序无效')
            previous = timestamp
            o, h, l, c, v = [number(b[k]) for k in ('Open','High','Low','Close','Volume')]
            if min(o, h, l, c) <= 0 or l > min(o,c) or h < max(o,c) or l > h or v < 0:
                raise ValueError('OHLCV边界无效')
            if not start <= timestamp < end:
                continue
            count += 1
            if kind == 'estimated_profile':
                i = _bin(c, spec)
                values[i] = values.get(i, Decimal(0)) + v
                total += v
            else:
                lo, hi = _bin(l, spec), _bin(h, spec)
                if hi - lo + 1 > spec.max_bins:
                    raise ValueError('单根K线跨度超过分箱限制')
                for i in range(lo, hi + 1):
                    values[i] = values.get(i, Decimal(0)) + 1
                    total += 1
        raw = digest(dataset)
        manifest = ProfileManifest(algorithm_version='close_allocation_v1' if kind=='estimated_profile' else 'bar_contact_count_v1',
            data_kind=kind, symbol=dataset['symbol'], market=dataset['market'], provider='frozen_ohlcv', venue='unknown',
            feed_coverage='legacy_provider_coverage_unverified', range=spec, raw_sha256=raw, input_sha256=raw,
            price_currency='unknown', quantity_unit='provider_bar_volume_unit_unverified' if kind=='estimated_profile' else 'bar_bin_contacts',
            adjustment=dataset.get('adjustment','unknown'), timestamp_semantics=dataset.get('bar_time_convention','unknown'),
            granularity=dataset['period'], sequence_status='strictly_increasing_bar_times', completeness='unverified',
            provenance={'volume_allocation':'all_to_close_estimate' if kind=='estimated_profile' else 'no_volume_used',
                        'elapsed_time_measured':False, 'tpo':False})
        return _output(values, manifest, count, total)


def binance_daily_trades(archive: bytes, checksum: bytes, symbol: str, day: str, spec: ProfileRange):
    """Specific official daily archive adapter, no network or caller authority flags.

    Caller must retain the public HTTPS request receipt separately. A checksum
    supplied by a caller establishes matching bytes, not trusted download origin.
    """
    if not re.fullmatch(r'[A-Z0-9]{3,30}', symbol):
        raise ValueError('交易对格式无效')
    beginning = instant(day + 'T00:00:00+00:00')
    following = beginning + timedelta(days=1)
    if instant(spec.start) < beginning or instant(spec.end_exclusive) > following:
        raise ValueError('固定范围超出日归档范围')
    filename = f'{symbol}-trades-{day}.zip'
    expected = checksum.decode('ascii').strip().split()
    if len(expected) != 2 or expected[1].lstrip('*') != filename or expected[0] != sha(archive):
        raise ValueError('官方归档校验文件不匹配')
    if len(archive) > 30_000_000:
        raise ValueError('归档超过30MB限制')
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        names = z.infolist()
        if len(names) != 1 or names[0].filename != filename.removesuffix('.zip') + '.csv' or names[0].file_size > 150_000_000:
            raise ValueError('归档结构或解压大小无效')
        raw = z.read(names[0])
    micros = beginning.year >= 2025
    unit = 1_000_000 if micros else 1000
    records, previous_id, gaps = [], None, []
    with localcontext() as ctx:
        ctx.prec = 50
        for r in csv.reader(io.StringIO(raw.decode('utf-8'))):
            if len(r) != 7 or not r[0].isdigit() or not r[4].isdigit() or r[5].lower() not in ('true','false') or r[6].lower() not in ('true','false'):
                raise ValueError('归档逐笔字段格式无效')
            tid = int(r[0])
            if previous_id is not None:
                if tid <= previous_id:
                    raise ValueError('交易序列重复或倒序')
                if tid != previous_id + 1:
                    if len(gaps) >= 100:
                        raise ValueError('交易序列缺口过多')
                    gaps.append([previous_id + 1, tid - 1])
            previous_id = tid
            ticks = int(r[4])
            time = datetime(1970,1,1,tzinfo=timezone.utc) + timedelta(microseconds=ticks if micros else ticks*1000)
            if not beginning <= time < following:
                raise ValueError('成交时间不属于归档日期或时间单位错误')
            price, qty, quote = map(number, r[1:4])
            # Quote quantity has provider decimal rounding. Preserve and bound it.
            quantum = Decimal(1).scaleb(quote.as_tuple().exponent)
            if abs(price * qty - quote) > quantum:
                raise ValueError('成交金额与价量关系无法核验')
            records.append(dict(id=r[0], time=time.isoformat(), price=r[1], quantity=r[2]))
            if len(records) > 2_000_000:
                raise ValueError('逐笔记录超过适配上限')
    if not records:
        raise ValueError('归档没有成交记录')
    # Symbol split is deliberately explicit for this engineering sample only.
    if not symbol.endswith('USDT'):
        raise ValueError('当前归档适配仅明确支持USDT计价，不能猜测单位')
    manifest = ProfileManifest(algorithm_version=VERSION, data_kind='trade_price_volume', symbol=symbol,
        market='crypto', provider='binance_public_daily_trades', venue='Binance Spot',
        feed_coverage='one_venue_only_not_consolidated_stock_market', range=spec,
        raw_sha256=sha(archive), input_sha256=sha(raw), price_currency='USDT', quantity_unit=symbol[:-4],
        adjustment='unadjusted', timestamp_semantics='executed_trade_event_utc',
        granularity='individual_trade', sequence_status='gaps_detected' if gaps else 'interior_ids_consecutive',
        completeness='provider_daily_archive_interior_checked_boundary_not_independently_proven',
        provenance={'source_url':f'https://data.binance.vision/data/spot/daily/trades/{symbol}/{filename}',
                    'documentation':'https://github.com/binance/binance-public-data',
                    'checksum_sha256':sha(checksum), 'checksum_matches':True, 'authenticated_download_origin':False,
                    'archive_date':day, 'timestamp_unit':'microseconds' if micros else 'milliseconds',
                    'archive_records':len(records), 'first_id':records[0]['id'], 'last_id':records[-1]['id'],
                    'first_time':records[0]['time'], 'last_time':records[-1]['time'], 'gaps':gaps,
                    'corrections':'provider_archive_version_sha_preserved_no_silent_replacement',
                    'entitlement_scope':'public_archive_documented_no_account_required'})
    return trade_profile(records, manifest)


def stock_low_region(high: str, low: str, direction: str):
    """Stock long-only source example, never a symmetric short-entry rule.

    30% is price distance, never a fraction of volume. Anchor authority and
    volume dominance still require review; this calculation grants no entry.
    """
    h, l = number(high), number(low)
    if h <= l or direction != 'long':
        raise ValueError('价格锚点或方向无效')
    edge = l + (h-l)*Decimal('.30')
    return dict(anchor_high=str(h),anchor_low=str(l),direction=direction,price_fraction='0.30',
                boundary=str(edge),interpretation='price_retracement_region_only',
                anchor_authority='manual_unverified',volume_quality='unreviewed',trade_alert_eligible=False)


class TradeImportMetadata(BaseModel):
    """Provenance declarations. No field can grant verified feed authority."""
    model_config = ConfigDict(extra='forbid',frozen=True)
    symbol: str = Field(min_length=1,max_length=30,pattern=r'^[A-Za-z0-9.\-]+$')
    market: Literal['cn','hk','us']
    provider: str = Field(min_length=1,max_length=100)
    venue: str = Field(min_length=1,max_length=100)
    feed_coverage: str = Field(min_length=1,max_length=500)
    price_currency: Literal['CNY','HKD','USD']
    quantity_unit: Literal['shares']
    adjustment: Literal['unadjusted']
    entitlement_scope: str = Field(min_length=1,max_length=500)
    corrections: str = Field(min_length=1,max_length=500)
    source_timezone: str = Field(default='embedded_utc_offset',min_length=1,max_length=100)
    sequence_semantics: str = Field(default='provider_specific_trade_ids',min_length=1,max_length=500)
    declared_gaps: str = Field(default='unknown',min_length=1,max_length=2000)

    @model_validator(mode='after')
    def known_currency(self):
        if self.price_currency != {'cn':'CNY','hk':'HKD','us':'USD'}[self.market]:
            raise ValueError('市场与成交价格币种不匹配')
        if any(not getattr(self,k).strip() for k in ('provider','venue','feed_coverage','entitlement_scope','corrections')):
            raise ValueError('来源声明不能为空白')
        return self


def import_stock_trades(raw: bytes, metadata: TradeImportMetadata, spec: ProfileRange,
                        expected_symbol: str, expected_market: str):
    """Canonical CSV import validation. Missing source qualification stays explicit.

    Times are UTC-offset ISO strings; quantity is shares. Lots, quote counts,
    OHLC bars, adjusted prices and date-less ticks cannot silently enter this path.
    Interior IDs need not be globally contiguous for venue/subscription feeds.
    """
    if metadata.symbol != expected_symbol or metadata.market != expected_market:
        raise ValueError('成交输入与冻结标注品种或市场不匹配')
    if len(raw)>20_000_000:
        raise ValueError('导入CSV超过20MB限制')
    try:
        reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
        if reader.fieldnames != ['id','time','price','quantity']:
            raise ValueError('逐笔CSV需严格包含id,time,price,quantity；不能用OHLCV替代')
        rows=[]
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError('逐笔CSV字段数量无效')
            rows.append(row)
            if len(rows)>200_000:
                raise ValueError('CSV逐笔记录超过20万条限制')
    except UnicodeError:
        raise ValueError('逐笔CSV必须为UTF-8') from None
    manifest=ProfileManifest(algorithm_version=VERSION,data_kind='trade_price_volume',symbol=metadata.symbol,
        market=metadata.market,provider=metadata.provider,venue=metadata.venue,feed_coverage=metadata.feed_coverage,
        range=spec,raw_sha256=sha(raw),input_sha256=digest({'raw_sha256':sha(raw),'metadata':metadata.model_dump()}),
        price_currency=metadata.price_currency,quantity_unit=metadata.quantity_unit,adjustment=metadata.adjustment,
        timestamp_semantics='declared_executed_trade_iso_offset',granularity='declared_individual_trade',
        sequence_status='unique_ids_and_nondecreasing_time_checked_continuity_unverified',completeness='unverified',
        provenance={'import_adapter':'canonical_stock_trades_csv_v1','declarations':metadata.model_dump(),
                    'authenticated_download_origin':False,'feed_entitlement_verified':False,
                    'granularity_verified':False,'source_qualification':'pending_independent_evidence',
                    'corrections_handled':'not_applied_import_original_version_unchanged'})
    return trade_profile(rows,manifest)
