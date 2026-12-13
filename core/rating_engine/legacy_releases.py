"""Historical receipt identities and their repository-local replay entry points."""
from dataclasses import dataclass

RELEASE_173_SHA = 'f15544c06dfe6aebe0b5feb309ddc3e51a6751a3a5c5b199b564e706a31cfcd0'
PT_RELEASE_SHA = '386655cb385fa6bd86cf23e2f3ae37f2af6c3412d2b012553ef1bee7b2b22ede'
LK_RELEASE_SHA = '856d5840aadf730e4adacf335ab6abd736fe1a85cf41b267155fc976bf1f6343'
SF_RELEASE_SHA = '686e38d2e80afb7507923ab191f2edf39fadef1736b1b12d79a78e2a0ee8f8b0'
TY_RELEASE_SHA = '23f5c7d2e502fd996ec79aa74b48439a56cc7ba929ce38abea1258706d613b46'
RELEASE_SHA = 'e8376b032a7d0ab0f42b98c2c9938b1eab529abcf2e482d7002196b68d82feab'

_V5 = '研究过程/V3独立评级/20261120_整体对照/V5'
RELEASE_173_ENTRY = (
    f'{_V5}/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/release_entry.py'
)


@dataclass(frozen=True)
class Release:
    entry: str
    market_candidate: bool = False


RELEASES = {
    RELEASE_173_SHA: Release(RELEASE_173_ENTRY),
    PT_RELEASE_SHA: Release(f'{_V5}/20261127_PT夜间连续执行/PT正式接入候选/发布入口.py'),
    LK_RELEASE_SHA: Release('协调/20261128_GT正式LK/发布入口.py'),
    SF_RELEASE_SHA: Release('协调/20261129_GT正式SF/发布入口.py'),
    TY_RELEASE_SHA: Release('协调/20261129_GT正式TY/发布入口.py'),
    RELEASE_SHA: Release('协调/20261129_GT正式DN/20261202_DL正式发布/rating_worker.py', market_candidate=True),
}

HOLDOUT_RELEASE_ORDER = (RELEASE_SHA, TY_RELEASE_SHA, SF_RELEASE_SHA)
