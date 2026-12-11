from datetime import datetime
from pathlib import Path
from subprocess import SubprocessError
from zoneinfo import ZoneInfo
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import Field
from web.models import LabelUpsert
from web.routes.labels import AnnotationReviewUpdate
from web.services import gt_holdout as store, gt_holdout_revisions as revisions
from web.services.gt_query import DIMENSIONS
from scripts.gt_rating_lk import RELEASE_SHA as LK_RELEASE_SHA
from scripts.gt_rating_sf import RELEASE_SHA as SF_RELEASE_SHA
from scripts.gt_rating_ty import RELEASE_SHA as TY_RELEASE_SHA
from web.services.gt_rating import RELEASE_SHA, holdout_results
from web import config

class TestLabelRevision(LabelUpsert):
    revision: int = Field(ge=0)


router = APIRouter(prefix='/annotations/test-set')
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / 'templates'))


def rating_release(batch):
    directory = config.DATA_DIR / 'gt_rating_results'
    for release in (RELEASE_SHA, TY_RELEASE_SHA, SF_RELEASE_SHA):
        if (directory / release / (batch + '.json')).is_file():
            return release
    return LK_RELEASE_SHA


@router.get('')
def listing(group: str = ''):
    from urllib.parse import urlencode
    params = {'tag': '测试集', 'reset_filters': '1'}
    if group:
        params['search'] = group
    return RedirectResponse('/annotations?' + urlencode(params))


def card_for(batch, ident):
    if batch not in store.batch_names():
        raise HTTPException(404)
    for card in store.read(store.batch_dir(batch) / 'catalog.json')['cases']:
        if card['id'] == str(ident):
            return card
    raise HTTPException(404)


def reference_label(card):
    review = templates.env.get_template('gt_test_six_review_v3.jinja').module.reviews.get(card['id'])
    grades = review['grades'] if review else card['grades']
    notes = review['notes'] if review else card['notes']
    return LabelUpsert.model_construct(
        **{dim + '_grade': grades.get(dim) for dim in ('dl','pt','lk','sf','ty','dn')},
        **{dim + '_note': notes.get(dim) or '' for dim in ('dl','pt','lk','sf','ty','dn')},
        reason=review['alternative'] if review else '',
    ).model_dump()


def library_rows(*, tag=None, exclude_tag=None, label_status=None, human_unlabeled=False,
                 market=None, status=None, search=None, rating_source='effective', **dimensions):
    from web.services.gt_annotation_review import REVIEW_TAGS
    from web.services.gt_query import grade_options
    if (market is not None and market not in ('', 'cn','hk','us')) or status not in (None, '', 'completed'):
        return []
    refs = revisions.latest_labels()
    reviews = revisions.latest_labels(review=True)
    search = (search or '').casefold()
    rows = []
    for batch in store.batch_names():
        predictions = holdout_results(config.DATA_DIR, batch, release=rating_release(batch))
        for card in store.read(store.batch_dir(batch) / 'catalog.json')['cases']:
            ident = card['id']
            review = reviews.get(ident) or {}
            human = review.get('human')
            tags = ['测试集', card['opportunity_group']]
            if review.get('status') in REVIEW_TAGS:
                tags.append(REVIEW_TAGS[review['status']])
            if (tag and tag not in tags) or (exclude_tag and exclude_tag in tags) or (human_unlabeled and human):
                continue
            if market and market != card['market']:
                continue
            name = card.get('symbol_name') or ''
            cutoff = card['cutoff'].replace('T',' ')[:19]
            if search and not any(search in field.casefold() for field in (card['symbol'],name,card['market'],cutoff,*tags)):
                continue
            label = refs.get(ident) or reference_label(card)
            labeled = any(label.get(field) for field in (*DIMENSIONS, 'reason', 'verdict'))
            label_state = 'labeled' if labeled else 'unlabeled'
            if label_status and label_status != label_state:
                continue
            prediction = predictions.get(ident)
            system = {dim+'_grade': grade for dim, grade in prediction['grades'].items()} if prediction else {}
            effective = label if labeled else system
            source = {'system':system, 'effective':effective, 'human':label}[rating_source]
            if any(source.get(dim+'_grade') not in allowed
                   for dim, value in dimensions.items() if (allowed := grade_options(dim,value))):
                continue
            rows.append(dict(
                id=ident, symbol=card['symbol'], symbol_name=name, market=card['market'],
                end_date=cutoff, kline_end_time=cutoff, analyzed_at=None, status='completed',
                tags=tags, system_judgment=system, human_gt=label if labeled else None, human_review=human,
                review_status=review.get('status'), label_status=label_state, sample_usage='test',
                is_gt_sample=True, testDetail=f'/annotations/test-set/{batch}/{ident}',
            ))
    return rows


def display_snapshot(batch, ident, release):
    path = config.DATA_DIR / 'gt_rating_results' / release / 'presentation-inputs' / (batch + '.json')
    return verified_chart_input(batch, ident, path)


def verified_chart_input(batch, ident, path):
    if not path.is_file():
        return None
    record = store.read(path).get(str(ident))
    if not record:
        return None
    from web.services.gt_rating_display import market_digest
    members = store.read(store.batch_dir(batch) / 'exclusion.json')['cases']
    expected = next((m['market_sha'] for m in members if m['id'] == str(ident)), None)
    if expected != record['sha256'] or market_digest(record['dataset']) != expected:
        raise HTTPException(409, '冻结行情摘要不一致')
    return record


@router.get('/{batch}/{ident}')
def detail(request: Request, batch: str, ident: UUID):
    card = card_for(batch, ident)
    release = rating_release(batch)
    prediction = holdout_results(config.DATA_DIR, batch, release=release).get(str(ident))
    snapshot = display_snapshot(batch, ident, release) if prediction else None
    reasons, system_entry = None, None
    if snapshot:
        from web.services.gt_rating_display import describe, entry_context
        try:
            system_entry = entry_context(snapshot, prediction)
            reasons = describe(snapshot['dataset'], prediction)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
    from web.services.gt_chart import GT_CHART_WINDOW_REVISION

    basis, entry_time = None, None
    if snapshot:
        from web.services.gt_rating_basis import saved
        basis = saved(config.CHARTS_DIR, snapshot, {'prediction': prediction, 'release': release})
        entry_time = snapshot['dataset']['bars'][prediction['bar']]['time']
    stock = {'id': card['id'], 'symbol': card['symbol'], 'symbol_name': card.get('symbol_name'),
             'market': card['market'], 'is_gt_sample': True}
    return templates.TemplateResponse(request=request, name='gt_holdout_detail.html', context={
        'active_page': 'stocks', 'sample_usage': 'test', 'stock': stock, 'batch': batch, 'card': card,
        'prediction': prediction, 'reasons': reasons, 'basis': basis, 'entry_time': entry_time,
        'system_entry': system_entry,
        'reference_label': reference_label(card),
        'label_history': revisions.history(batch, str(ident)),
        'chart_revision': GT_CHART_WINDOW_REVISION,
    })


@router.post('/{batch}/{ident}/label')
def save_test_label(batch: str, ident: UUID, data: TestLabelRevision):
    card_for(batch, ident)
    try:
        return revisions.save(batch, str(ident), data.revision, data.model_dump(exclude={'revision'}))
    except revisions.RevisionConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get('/{batch}/{ident}/annotation-review')
def test_review(batch: str, ident: UUID):
    card = card_for(batch, ident)
    current = next(iter(revisions.history(batch, str(ident), review=True)), None)
    reference = next(iter(revisions.history(batch, str(ident))), None)
    saved = current['label'] if current else {}
    release = rating_release(batch)
    prediction = holdout_results(config.DATA_DIR, batch, release=release).get(str(ident))
    snapshot = display_snapshot(batch, ident, release) if prediction else None
    system_entry = None
    if snapshot:
        from web.services.gt_rating_display import entry_context
        try:
            system_entry = entry_context(snapshot, prediction)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
    return dict(
        revision=current['revision'] if current else None,
        label_etag=str(reference['revision'] if reference else 0), cutoff=card['cutoff'],
        review_cutoff=card['cutoff'] if saved.get('human') else None,
        status=saved.get('status'), human=saved.get('human'), history=[],
        system_entry=system_entry, review_entry=saved.get('system_entry'),
    )


@router.post('/{batch}/{ident}/annotation-review')
def save_test_review(batch: str, ident: UUID, req: AnnotationReviewUpdate):
    from web.services.gt_annotation_review import comparable
    state = test_review(batch, ident)
    if (req.revision, req.label_etag, req.cutoff) != (state['revision'],state['label_etag'],state['cutoff']):
        raise HTTPException(409, '样本或标注已有更新，请刷新页面')
    if req.action == 'clear':
        human, status = None, None
    elif req.action == 'compare' and req.human:
        if 'system_entry' in req.model_fields_set and req.system_entry != state['system_entry']:
            raise HTTPException(409, '系统评估入口已变化，请刷新后重新核对')
        human = {field: getattr(req.human,field) or None for field in DIMENSIONS}
        reason = req.human.reason.strip()
        if not any(human.values()) and not reason:
            raise HTTPException(422, '请填写至少一个评级或复核说明')
        release = rating_release(batch)
        prediction = holdout_results(config.DATA_DIR,batch,release=release).get(str(ident))
        system = {dim+'_grade': grade for dim,grade in prediction['grades'].items()} if prediction else None
        if req.system_grades is not None and (not comparable(system) or req.system_grades != system):
            raise HTTPException(409, '系统评级已变化，请刷新后重新核对')
        status = 'accurate' if comparable(system) and human == system else 'doubtful'
        human['reason'] = reason
    else:
        raise HTTPException(422, '请提交人工标注')
    review_entry = state['system_entry'] if human and 'system_entry' in req.model_fields_set else None
    try:
        revisions.save(batch, str(ident), state['revision'] or 0,
                       dict(human=human, status=status, system_entry=review_entry),
                       reference_revision=state['label_etag'])
    except revisions.RevisionConflict as exc:
        raise HTTPException(409,str(exc)) from exc
    return test_review(batch, ident)


def hour_bar_input(dataset):
    # Identical to the sealed comparison adapter for offset-aware test candles.
    if 'id' in dataset['bars'][0]:
        return None
    zone = ZoneInfo(dataset['timezone'])
    bars = []
    for i, row in enumerate(dataset['bars']):
        stamp = datetime.fromisoformat(row['time'])
        if stamp.tzinfo is None or stamp.astimezone(zone).utcoffset() != stamp.utcoffset():
            raise ValueError('测试行情时间格式与封存输入不一致')
        local = stamp.astimezone(zone).replace(tzinfo=None)
        bars.append({**row, 'id':i, 'time':local.isoformat(sep=' ')})
    return {**dataset, 'bars':bars, 'cutoff':bars[-1]['time']}


@router.get('/{batch}/{ident}/chart')
def chart(batch: str, ident: UUID, view: str = 'blind'):
    card_for(batch, ident)
    if view == 'display':
        from web.services.gt_chart import frozen_chart
        path = config.DATA_DIR / 'gt-holdout-display' / (batch + '.json')
        snapshot = verified_chart_input(batch, ident, path)
        if snapshot:
            return FileResponse(frozen_chart(snapshot, config.CHARTS_DIR), media_type='image/png')
    if view in ('rating', 'plain'):
        release = rating_release(batch)
        snapshot = display_snapshot(batch, ident, release)
        prediction = holdout_results(config.DATA_DIR, batch, release=release).get(str(ident))
        if not snapshot or not prediction:
            raise HTTPException(404, '本次冻结行情暂无系统评级图')
        from web.services.gt_chart import annotated_chart
        from web.services.gt_rating_basis import replay
        details = {}
        if view == 'rating':
            try:
                details = replay(config.CHARTS_DIR, snapshot, {'prediction':prediction, 'release':release},
                                 runtime_input=hour_bar_input(snapshot['dataset']))
            except (OSError, SubprocessError, ValueError):
                pass
        try:
            path = annotated_chart(snapshot, prediction, release, config.CHARTS_DIR,
                                   marks=details.get('marks', {}) if view == 'rating' else None,
                                   show_annotations=view == 'rating')
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return FileResponse(path, media_type='image/png')
    return FileResponse(store.batch_dir(batch) / (str(ident) + '.png'), media_type='image/png')
