"""冻结两套历史推理和共同计分器。写入后只核验，禁止隐式重发版本。"""
import hashlib
from importlib.metadata import version
from pathlib import Path
import json,os,sys,tempfile
from 纯行情整链 import ChartRater
from 研究范围 import OUT
from 固定分母计分 import score


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def save_once(path,obj):
    data=(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=1,allow_nan=False)+'\n').encode()
    if path.exists():
        if path.read_bytes()!=data:raise FileExistsError(f'Conflicting sealed file: {path.name}')
        return
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
    try:os.link(temp,path)
    finally:temp.unlink(missing_ok=True)


def runtime():
    return dict(python=sys.version,packages={k:version(k) for k in ('numpy','scipy','scikit-learn','joblib','threadpoolctl')})


def verify(lock):
    if runtime()!=lock['runtime']:raise ValueError('Different library runtime')
    for name,expected in lock['files'].items():
        if sha(name)!=expected:raise ValueError(f'Frozen dependency changed: {name}')


def freeze():
    import 固定行情入口的六维输出
    root=Path.cwd().resolve()
    documents=OUT.parents[4]
    models=json.loads((OUT/'新图推理的模型文件摘要.json').read_text())
    paths=set()
    for module in list(sys.modules.values()):
        filename=getattr(module,'__file__',None)
        if not filename:continue
        p=Path(filename).resolve()
        if p.suffix=='.py' and (p.is_relative_to(documents) or p.is_relative_to(root) and not p.is_relative_to(root/'venv')):paths.add(p)
    # Include lazy imports alongside the older frozen research modules.
    for directory in {p.parent for p in paths if p.is_relative_to(documents) and p.parent!=OUT}:
        paths.update(directory.glob('*.py'))
    paths.update((root/'scripts/v3_benchmark/modular_v5').glob('*.py'))
    for p in (OUT/'核对裸行情整链.py',OUT/'固定分母计分.py'):paths.add(p)
    for p,h in models.items():
        if sha(p)!=h:raise ValueError('Runtime inputs changed since smoke test')
    f=dict(models,**{str(p):sha(p) for p in paths})
    lock=dict(versions=['162','171'],runtime=runtime(),files=f,
              parity=sha(OUT/'由冻结裸行情贯通两版的抽样核验.json'),
              old_scores=sha(OUT/'两套基线旧库冻结分数.json'))
    dest=OUT/'两套历史版本锁.json'
    if dest.exists():verify(json.loads(dest.read_text()))
    else:save_once(dest,lock)
    print('baseline lock',sha(dest),'dependencies',len(f))
if __name__=='__main__':freeze()
