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
 for i,p in enumerate(['/', '/opportunities', '/dashboard', '/universe', '/trading', '/scheduler', '/settings','/annotations','/scan','/stocks/frontend-check']):
  r=c.get(p); assert r.status_code==200,(p,r.status_code)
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
