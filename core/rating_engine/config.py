"""Frozen release locations and verified adapter declarations."""
from dataclasses import dataclass, field
import os
from pathlib import Path

from .legacy_releases import RELEASES, RELEASE_SHA as BASE_RELEASE
from .seal import MANIFEST, read_active
from .paths import REPO_ROOT, VENDOR_WORK_ROOT
RELEASE_SHA = read_active(REPO_ROOT)
VENDOR_MANIFEST_PATH = VENDOR_WORK_ROOT.parent / 'runtime_manifest.json'
NATIVE_SHA = '8ebaeab0273cc3dc011600afe9440a6a350ccc47fdf9f32ad36c04b19258db20'
NONRATING_DRIFT_ALLOWLIST = ('web/config.py', 'web/services/gt_holdout.py')

@dataclass(frozen=True)
class PatchSpec:
    key: str
    rel_path: str
    expected_sha: str
    error_message: str
    kind: str

FROZEN_JSON_SPECS = (
    PatchSpec('frozen_boundary', '20261129_GT正式DN/20261204_DL同段修复/候选冻结.json', '477c38ad2b0789057b45786ee14eb09ea5dd975fdf06ca85930a369d10281a5c', 'DL 整理边界封存摘要不一致', 'json'),
    PatchSpec('frozen_shared', '20261129_GT正式DN/20261204_DL同段总修/门禁依赖.json', '55a21638499f889666d2a12ad76d4365d7490df71eb597e0aee9e2944a5be5fa', 'DL 共用整理段封存摘要不一致', 'json'),
)

PATCH_SPECS = (
    PatchSpec('retained_gate_family', '20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py', '7d542caafd00a6f12c81cec7f555bf37001a7929921bcd5d1fe569eaee37dadf', '评级门禁适配摘要不一致', 'python'),
    PatchSpec('quote_prefix', '20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py', '05628a86db563990a6b07b515dc7d1f1b34700aa8a90ddb9cc4a3c8ffaabc9d1', '评级门禁适配摘要不一致', 'python'),
    PatchSpec('rating_wire', '20261129_GT正式DN/20261204_DL同段修复/评级接线.py', '4712c8cc4bb7eee335c6c2046c1a7badb1723fc0a6206f6cf6cd950625acd4d0', '评级门禁适配摘要不一致', 'python'),
    PatchSpec('dl_prior_rotations', '20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py', '6c41b1b899d19954bab93520823f80a4d4283d44ed1ebcc6fe737c2a67942111', 'DL 早期往返依赖的封存摘要不一致', 'python'),
    PatchSpec('continuation_wire', '20261129_GT正式DN/20261204_DL同段修复/延续接线.py', '43bc2104c4e6c4b4a2a13973a1af7974659160393810b3adbc40ec3449a06e44', '评级门禁适配摘要不一致', 'python'),
    PatchSpec('shared_gate', '20261129_GT正式DN/20261204_DL同段总修/共用门禁.py', '165ab71038aa5da401550d2a43cc960e67ee447e3cd64f4fdf06a4c3d07dc5c8', '评级门禁适配摘要不一致', 'python'),
    PatchSpec('previous_sf_band_reentry', '20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py', 'bdcbe01c04aa4fc51e6a4e5c45b65def7ed5c52cf5bf3a65a2f1388a246a0de0', 'SF 价带试探规则摘要不一致', 'python'),
    PatchSpec('platform_worker', '20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py', 'd68c6d4402bed0eeb565049b3b8198a05d3a5376654700c8745a03cc6befe864', 'SF 平台判据依赖摘要不一致', 'python'),
    PatchSpec('qualification', '20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py', '9ef7be2bb0ea1f12bf6edd8b34c9eddca5043638b2780f52e6f9ef0a5ad6ffa7', 'GT 资格复核依赖摘要不一致', 'python'),
    PatchSpec('candidate_sf', '20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/SF区内回升-复算DN/sf_band_reentry.py', 'df6f2a37189cd14c3e41b639f3939e5a813b7c522f26caeae2f55035120d05d7', 'GT 资格复核依赖摘要不一致', 'python'),
    PatchSpec('short_platform', '20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py', 'f2d37f82c6dc82dae9fd50c82e13cdbe94f19c85cdae66e45951feab298b8ab3', 'PT 订正规则摘要不一致', 'python'),
    PatchSpec('disjoint_protection', '20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py', '621d119a9bc111c85ae928f033030730fd284cfe6b1654269943c71dab4f5e52', 'PT 独立价带保护摘要不一致', 'python'),
    PatchSpec('pt_tail_overlap', '20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py', '5c6d7ec34c5d4decaa48e479a15a54a20bc38550991c661a5ab1b29a6a49fcb0', 'PT 调整区过滤依赖的封存摘要不一致', 'python'),
    PatchSpec('current_watch_rule', '20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py', '05e75ba033782d0ff0a52c7f2062b886f2b996793a30fe97b458355aa9942e35', '观察分档依赖的封存摘要不一致', 'python'),
    PatchSpec('dl_replacement', '20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py', 'cf3bbed1146b39b35b34b6eb0233f626b30e163ed73dfbaca761f79170c7b50e', 'DL 换层判据封存摘要不一致', 'python'),
    PatchSpec('dl_double_break_recovery', '20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py', '8fcdedf27dcd3b65db09da07b58b9f1e0cdbc0d96939954377047f77ce700a21', 'DL 双破后重新往返适配摘要不一致', 'python'),
    PatchSpec('dl_recover_balance', '20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py', '78c1fb0190af37c7d4cb081413fa8c80d60a0d4e923fe2e47253437e66a1e45d', 'DL 同价区复算依赖的封存摘要不一致', 'python'),
)

@dataclass(frozen=True)
class RatingEngineConfig:
    repo_root: Path = REPO_ROOT
    coord_root: Path = field(default_factory=lambda: Path(os.environ.get('ZQ_RATING_COORD_ROOT') or VENDOR_WORK_ROOT / '协调'))
    packages_dir: Path | None = field(default_factory=lambda: os.environ.get('ZQ_RATING_PACKAGES_DIR'))
    manifest_path: Path | None = None
    worker_path: Path | None = None
    allow_nonrating_drift: bool = field(default_factory=lambda: os.environ.get('ZQ_RATING_STRICT_MANIFEST', '') != '1')

    def __post_init__(self):
        for name in ('repo_root', 'coord_root', 'packages_dir'):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, Path(value))
        object.__setattr__(self, 'manifest_path', Path(self.manifest_path or os.environ.get('ZQ_RATING_MANIFEST') or self.repo_root / MANIFEST))
        object.__setattr__(self, 'worker_path', Path(self.worker_path or self.resolve_coord(Path(RELEASES[BASE_RELEASE].entry).relative_to('协调'))))

    @classmethod
    def vendored(cls):
        return cls(coord_root=VENDOR_WORK_ROOT / '协调', packages_dir=None,
                   manifest_path=REPO_ROOT / MANIFEST)

    def resolve_coord(self, rel_path: str) -> Path:
        return self.coord_root / rel_path

    def patch_path(self, key: str) -> Path:
        spec = next(spec for spec in PATCH_SPECS if spec.key == key)
        return self.resolve_coord(spec.rel_path)
