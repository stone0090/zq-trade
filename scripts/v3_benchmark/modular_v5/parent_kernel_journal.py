"""Durable exact kernel-inference receipts; interrupted work need not rerank."""
from pathlib import Path
import hashlib
from .audit import read,save
from .contracts import digest
from .parent_archived_rbf import ArchivedKernelRankings,row_form


class JournaledKernelRankings(ArchivedKernelRankings):
    def __init__(self,model,head_sha,folder,spec_sha):
        super().__init__(model,head_sha);self.folder=Path(folder);self.spec_sha=spec_sha;self.manifest_path=self.folder/'manifest.json';self.manifest=dict(spec_sha=spec_sha,head_sha=head_sha,entries={})
        if self.manifest_path.exists():
            self.manifest=read(self.manifest_path)
            if (self.manifest['spec_sha'],self.manifest['head_sha'])!=(spec_sha,head_sha):raise ValueError('Kernel journal model/spec mismatch')
            for name,h in self.manifest['entries'].items():
                p=self.folder/name
                if self.sha(p)!=h:raise ValueError('Kernel journal record SHA mismatch')
                r=read(p);rows=[(v['span'],v['features22']) for v in r['rows']]
                if (r['spec_sha'],r['head_sha'])!=(spec_sha,head_sha) or p.stem!=digest(self.key(r['input_sha'],r['side'],rows)):raise ValueError('Kernel journal input key mismatch')
                self.add_prediction(r['input_sha'],r['side'],rows,r['prediction'],self.origin(p,h))

    @staticmethod
    def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

    def origin(self,path,h):return dict(kind='completed_runtime_kernel_inference',path=str(path),sha256=h,spec_sha=self.spec_sha)

    def rank(self,frozen,side,rows):
        key=self.key(frozen['sha256'],side,rows);existing=self.entries.get(key);r=super().rank(frozen,side,rows)
        if existing is not None:
            if existing['origin'].get('kind')=='completed_runtime_kernel_inference':
                self.counts['archived_exact_inference']-=1;self.counts['completed_runtime_kernel_inference']+=1;self.events[-1]['kind']='completed_runtime_kernel_inference'
            return r
        path=self.folder/(digest(key)+'.json');record=dict(spec_sha=self.spec_sha,head_sha=self.head_sha,input_sha=frozen['sha256'],side=side,rows=row_form(rows),prediction=r);save(path,record);h=self.sha(path);self.manifest['entries'][path.name]=h;save(self.manifest_path,self.manifest);origin=self.origin(path,h);self.add_prediction(frozen['sha256'],side,rows,r,origin);self.events[-1]['origin']=origin;return r
