"""Old PT explanations stay recoverable without posing as current judgments."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node is needed for the actual template helper')
class LegacyChronologyDisplayTests(unittest.TestCase):
    def test_real_template_helper_preserves_history_and_escapes_text(self):
        root = Path(__file__).resolve().parents[1]
        template = (root/'web/templates/stock_detail.html').read_text()
        helper = template[template.index('function dimensionReasoningHtml('):
                          template.index('function renderAlgoResults(')]
        script = r'''
const assert = require('node:assert/strict');
function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
HELPER
const old = '警告: 最后一次测试(idx=464)与TY/DN(idx=452)仅间隔-12根K线（<8），缺乏充分调整<script>unsafe</script>';
const current = '时序待核: 区间重叠，调整形态仍待核验';
const pt = {reasoning:['阻力位S', old]};
const unchanged = JSON.stringify(pt);
const output = dimensionReasoningHtml('PT', pt);
assert(output.includes('历史时序提示尚未复核'));
assert(output.includes('不能作为评级或交易依据'));
assert(output.includes('<details><summary>原始历史提示（仅供追溯）</summary>'));
assert(output.includes(escapeHtml(old)));
assert(!output.includes('<script>unsafe'));
assert.equal(JSON.stringify(pt), unchanged);
assert.equal(dimensionReasoningHtml('PT', {reasoning:[current]}), current);
assert.equal(dimensionReasoningHtml('DL', pt), escapeHtml(pt.reasoning.join('; ')));
assert.equal(dimensionReasoningHtml('PT', {reasoning:['影线<1']}), '影线&lt;1');
assert.equal(dimensionReasoningHtml('PT', {}), '');
assert.equal(dimensionReasoningHtml('PT', null), '');
assert.equal(mergedDimensionDetail('PT', pt, null), output);
const merged = mergedDimensionDetail('PT', pt, '本次只完成两轮<三轮');
assert(merged.startsWith('阻力位S 本次只完成两轮&lt;三轮<div'));
assert(merged.includes('<details><summary>原始历史提示（仅供追溯）</summary>'));
assert(merged.includes(escapeHtml(old)));
assert(!merged.includes('<script>unsafe'));
assert.equal(JSON.stringify(pt), unchanged);
console.log(JSON.stringify({old_history_preserved:true, input_unchanged:true}));
'''.replace('HELPER', helper)
        completed = subprocess.run(['node','-e',script],text=True,capture_output=True)
        self.assertEqual(completed.returncode,0,completed.stderr)
        self.assertTrue(json.loads(completed.stdout)['old_history_preserved'])
        self.assertIn("detail = mergedDimensionDetail(d.key, d.result, evidence);",template)
        self.assertNotIn("escapeHtml(detail) + '</span>'", template)


if __name__ == '__main__':
    unittest.main()
