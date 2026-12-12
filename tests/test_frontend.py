import re, subprocess, tempfile, shutil, sys, os
from unittest.mock import patch
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[1]))
if not shutil.which('node'):
 print('Frontend syntax checks skipped: Node.js not available');raise SystemExit(0)
from pathlib import Path
from fastapi.testclient import TestClient
from web.app import app
with TestClient(app) as c, tempfile.TemporaryDirectory() as t:
 from web.database import get_db
 with get_db() as conn:
  conn.execute("INSERT OR IGNORE INTO stocks(id,symbol,market,status,created_at) VALUES ('frontend-check','TEST','us','pending','2026-10-03')")
  conn.execute("INSERT OR IGNORE INTO stocks(id,symbol,market,status,is_gt_sample,created_at) VALUES ('frontend-gt-check','GTEST','us','completed',1,'2026-10-03')")
 for i,p in enumerate(['/', '/opportunities', '/dashboard', '/universe', '/trading', '/scheduler', '/settings','/annotations','/annotations/evaluation','/scan','/stocks/frontend-check','/stocks/frontend-gt-check']):
  r=c.get(p); assert r.status_code==200,(p,r.status_code)
  if p == '/stocks/frontend-gt-check':
   assert 'function updateReviewGradeDefaults(' in r.text
  scripts=re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',r.text,re.S)
  f=Path(t)/f'{i}.js'; f.write_text('\n'.join(scripts)); subprocess.run(['node','--check',str(f)],check=True)
 print('Rendered pages: JavaScript syntax passed')
 with patch.dict(os.environ,{'ZQ_HOLDING_RESEARCH_ENABLED':'1','ZQ_HOLDING_RESEARCH_DB':str(Path(t)/'holding.db')}):
  r=c.get('/research/holdings');assert r.status_code==200
  f=Path(t)/'holding.js';f.write_text('\n'.join(re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',r.text,re.S)))
  subprocess.run(['node','--check',str(f)],check=True)
  assert 'function holdingApi(' in r.text and 'async function api(' in r.text
 with patch.dict(os.environ,{'ZQ_PLAN_RESEARCH_ENABLED':'1','ZQ_PLAN_RESEARCH_DB':str(Path(t)/'plans.db')}):
  r=c.get('/research/plans');assert r.status_code==200
  f=Path(t)/'plans.js';f.write_text('\n'.join(re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',r.text,re.S)))
  subprocess.run(['node','--check',str(f)],check=True)
from jinja2 import Environment,FileSystemLoader
env=Environment(loader=FileSystemLoader('web/templates'))
with tempfile.TemporaryDirectory() as t:
 html=env.get_template('opportunity_detail.html').render(oid='test',active_page='opportunities')
 file=Path(t)/'opportunity.js';file.write_text('\n'.join(re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',html,re.S)))
 subprocess.run(['node','--check',str(file)],check=True)
base=Path('web/templates/base.html').read_text()
helpers=base[base.index('    function escapeHtml'):base.index('    async function api')]
js=helpers+r'''
const assert=require('assert');
for(const input of ["O'Reilly",'a\\b',`');globalThis.injected=true;//`,'<img src=x onerror=alert(1)>','" & 中文\n']) {
 const encoded=inlineText(input);
 const decoded=encoded.replace(/&#39;/g,"'").replace(/&quot;/g,'"').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&');
 const output=new Function("return '"+decoded+"'")();
 assert.strictEqual(output,input);
 assert.strictEqual(globalThis.injected,undefined);
}
console.log('HTML and inline handler escaping passed');
'''
subprocess.run(['node','-e',js],check=True)

review_source=Path('web/templates/gt_annotation_review_scripts.html').read_text()
review_parts=[]
for pattern in (
 r'^const reviewDimensions = \[.*?\];$',
 r'^const reviewStopDownstream = \{.*?^\};$',
 r'^function isReviewStopGrade\(key, value\) \{.*?^\}$',
 r'^function updateReviewGradeDefaults\(changedField\) \{.*?^\}$',
):
 match=re.search(pattern,review_source,re.M|re.S)
 assert match, f'Missing review JavaScript declaration: {pattern}'
 review_parts.append(match.group())
review_js='\n'.join(review_parts)+r'''
const assert = require('assert');
const reviewForm = {elements: {}};
const autoReviewGrades = new Set();
function reset(initial = {}) {
  autoReviewGrades.clear();
  reviewForm.elements = Object.fromEntries(reviewDimensions.map(name =>
    [name, {name, value: initial[name] || ''}]));
}
function change(name, value) {
  const field = reviewForm.elements[name];
  field.value = value;
  updateReviewGradeDefaults(field);
}
function expect(grades) {
  for (const [key, value] of Object.entries(grades)) {
    assert.strictEqual(reviewForm.elements[key].value, value, key);
  }
}
const stopped = {sf_grade: '不适用', ty_grade: '不适用', dn_grade: '不适用'};
const cleared = {sf_grade: '', ty_grade: '', dn_grade: ''};

reset();
change('pt_grade', 'C');
expect({lk_grade: '', ...stopped});
reset({lk_grade: 'B'});
change('pt_grade', 'C');
expect({lk_grade: 'B', ...stopped});
change('pt_grade', 'B');
expect({lk_grade: 'B', ...cleared});

for (const pt of ['', 'A']) {
  reset({pt_grade: pt});
  change('lk_grade', 'C');
  expect({pt_grade: pt, ...stopped});
}

reset();
change('dl_grade', 'C');
expect({pt_grade: '不适用', lk_grade: '不适用', ...stopped});
change('pt_grade', 'C');
assert(!autoReviewGrades.has('pt_grade'));
change('dl_grade', 'S');
expect({pt_grade: 'C', lk_grade: '', ...stopped});

reset();
change('pt_grade', 'C');
change('lk_grade', 'C');
change('pt_grade', 'B');
expect(stopped);
change('lk_grade', 'B');
expect(cleared);
assert.strictEqual(autoReviewGrades.size, 0);

reset();
change('sf_grade', '3rd');
expect({ty_grade: '不适用', dn_grade: '不适用'});
change('sf_grade', '2nd');
expect({ty_grade: '', dn_grade: ''});
reset();
change('ty_grade', 'C');
expect({dn_grade: '不适用'});
change('ty_grade', 'A');
expect({dn_grade: ''});

// Existing human values remain human values, including an explicit 不适用.
reset({lk_grade: 'B', sf_grade: '1st', ty_grade: 'A', dn_grade: '不适用'});
change('pt_grade', 'C');
expect({lk_grade: 'B', sf_grade: '1st', ty_grade: 'A', dn_grade: '不适用'});
assert.strictEqual(autoReviewGrades.size, 0);
change('pt_grade', 'B');
expect({lk_grade: 'B', sf_grade: '1st', ty_grade: 'A', dn_grade: '不适用'});

// Editing an automatically filled field transfers ownership to the human.
reset();
change('pt_grade', 'C');
change('sf_grade', '1st');
change('dn_grade', '不适用');
change('pt_grade', 'B');
expect({sf_grade: '1st', ty_grade: '', dn_grade: '不适用'});
assert.strictEqual(autoReviewGrades.size, 0);
updateReviewGradeDefaults({name: 'reason', value: 'C'});
expect({sf_grade: '1st', ty_grade: '', dn_grade: '不适用'});
console.log('updateReviewGradeDefaults behavioral assertions passed');
'''
subprocess.run(['node','-e',review_js],check=True)
