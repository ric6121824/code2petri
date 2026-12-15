import json
import subprocess
import unittest
from pathlib import Path


class HistoricalHtmlOpenTests(unittest.TestCase):
    def test_supported_html_extracts_data_without_executing_embedded_code(self):
        fixture = Path('.scratch/code2petri/exports/browser-checks/round08-repacked-20261214/dots-browser.html')
        script = '''
const fs = require('fs');
const {readHistoricalHtml} = require('./code2petri/viewer/engine/historical_html.js');
const source = fs.readFileSync(process.argv[1], 'utf8') + '<script>globalThis.__executed=true</script>';
const result = readHistoricalHtml(source);
if (globalThis.__executed) throw Error('script executed');
if (result.payload.document.filename !== 'rules.py' || !result.callee_nets['_edge_for_move']) throw Error('missing data');
for (const invalid of [
  '<html></html>', source + source,
  '<script id="code2petri-data" type="application/json">null</script><script>window.CALLEE_NETS_JSON = {};</script>',
  '<script id="code2petri-data" type="application/json">{}</script><script>window.CALLEE_NETS_JSON = [];</script>'
]) {
  let refused = false;
  try { readHistoricalHtml(invalid); } catch (_) { refused = true; }
  if (!refused) throw Error('accepted unsupported HTML');
}
'''
        result = subprocess.run(['node', '-e', script, str(fixture)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
