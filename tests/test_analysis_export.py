import json
import re
import unittest
import tempfile
import subprocess
from tests.test_html_viewer import _extract_template_net_to_elements
from pathlib import Path

from code2petri.engine import code2petri

from code2petri.model import PetriNet, Place, Transition
from code2petri.viewer import generate_analysis_export, generate_html


class AnalysisExportTests(unittest.TestCase):
    def test_analysis_export_matches_embedded_viewer_data(self):
        net = PetriNet()
        net.places.append(Place(id='p1', label='start'))
        net.transitions.append(Transition(id='t1', label='work'))
        options = dict(source_file='example.py', function_name='run',
                       project_title='Example', callee_nets={'worker': {'places': [], 'transitions': [], 'arcs': []}})
        export = json.loads(generate_analysis_export(net, **options))
        html = generate_html(net, **options)
        embedded = re.search(r'<script id="code2petri-data" type="application/json">\s*(\{.*?\})\s*</script>', html, re.S)
        self.assertEqual(export['format'], 'code2petri-analysis')
        self.assertEqual(export['version'], 1)
        self.assertEqual(export['payload'], json.loads(embedded.group(1)))
        self.assertEqual(export['callee_nets'], options['callee_nets'])

    def test_analysis_export_matches_html_through_analysis_api(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'sample.py'
            source.write_text('def run():\n    return 42\n')
            html_path = Path(directory) / 'sample.html'
            export_path = Path(directory) / 'sample.c2p'
            for path in (html_path, export_path):
                code2petri(str(source), str(path), target_function='run', project_title='Sample')
            export = json.loads(export_path.read_text())
            match = re.search(r'<script id="code2petri-data" type="application/json">\s*(\{.*?\})\s*</script>', html_path.read_text(), re.S)
            self.assertEqual(export['payload'], json.loads(match.group(1)))

    def test_analysis_export_is_accepted_by_viewer_open_parser(self):
        net = PetriNet()
        net.places.append(Place(id='p1', label='start'))
        net.transitions.append(Transition(id='t1', label='work'))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'example.py'
            source.write_text('def run():\n    value = 1\n    return value\n')
            result_file = Path(directory) / 'example.c2p'
            code2petri(str(source), str(result_file), target_function='run')
            export = result_file.read_text()
        template = Path('code2petri/viewer/template.html').read_text()
        adapter = re.search(r'function analysisExportToSnapshot\(input, isPnml\) \{.*?\n      \}', template, re.S).group(0)
        script = """
const {parseFoldStateSnapshot} = require('./code2petri/viewer/engine/session_snapshot.js');
const payload = {};
const defaultFoldConfig = {};
""" + _extract_template_net_to_elements() + '\n' + adapter + '\n' + '''
const snapshot = analysisExportToSnapshot(JSON.parse(process.argv[1]));
if (snapshot.document.filename !== 'example.py' || snapshot.elements.length < 2) throw Error('wrong graph or identity');
const incomplete = JSON.parse(process.argv[1]);
incomplete.payload.reduction_outcome = 'incomplete';
incomplete.payload.final_sm_available = false;
incomplete.payload.final_sm = null;
incomplete.payload.incomplete_reason = 'Still contains a region';
incomplete.payload.accumulated_reduction_weight = 17;
if (analysisExportToSnapshot(incomplete).document.accumulatedReductionWeight !== 17) throw Error('lost accumulated weight');
for (const value of [null, '', false, undefined]) {
  const invalid = JSON.parse(JSON.stringify(incomplete));
  invalid.payload.accumulated_reduction_weight = value;
  let rejected = false; try { analysisExportToSnapshot(invalid); } catch (_) { rejected = true; }
  if (!rejected) throw Error('invalid accumulated weight accepted');
}
for (const value of [null, '', 0, undefined]) {
  const invalid = JSON.parse(JSON.stringify(incomplete));
  invalid.payload.final_sm_available = value;
  let rejected = false; try { analysisExportToSnapshot(invalid); } catch (_) { rejected = true; }
  if (!rejected) throw Error('invalid final SM availability accepted');
}
for (const field of ['final_sm', 'reduction_outcome']) {
  const invalid = JSON.parse(JSON.stringify(incomplete));
  invalid.payload[field] = field === 'final_sm' ? 123 : null;
  let rejected = false; try { analysisExportToSnapshot(invalid); } catch (_) { rejected = true; }
  if (!rejected) throw Error('invalid ' + field + ' accepted');
}
for (const input of [{format:'code2petri-analysis', version:2}, {format:'code2petri-analysis', version:1}]) {
  let rejected = false;
  try { analysisExportToSnapshot(input); } catch (error) { rejected = true; }
  if (!rejected) throw Error('invalid export accepted');
}
'''
        result = subprocess.run(['node', '-e', script, export], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_standalone_build_is_self_contained_and_identified(self):
        from code2petri.viewer import generate_standalone_viewer
        document = generate_standalone_viewer()
        self.assertRegex(document, r'Viewer Build: [0-9a-f]{16}')
        self.assertNotIn('{{VENDOR_SCRIPTS}}', document)
        self.assertIn('analysisExportToSnapshot(input, isPnml)', document)

    def test_api_export_retains_callees_for_browser_expansion(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'calls.py'
            source.write_text('def child():\n    return 7\n\ndef run():\n    return child()\n')
            outputs = [Path(directory) / ('calls.' + ext) for ext in ('html', 'c2p')]
            for path in outputs:
                code2petri(str(source), str(path), target_function='run', no_fold=True)
            export = json.loads(outputs[1].read_text())
            match = re.search(r'window\.CALLEE_NETS_JSON\s*=\s*(\{.*?\});', outputs[0].read_text(), re.S)
            self.assertEqual(export['callee_nets'], json.loads(match.group(1)))
            self.assertIn('child', export['callee_nets'])

    def test_api_export_matches_backend_inlined_html(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'calls.py'
            source.write_text('def child():\n    return 7\n\ndef run():\n    return child()\n')
            outputs = [Path(directory) / ('inline.' + ext) for ext in ('html', 'c2p')]
            for path in outputs:
                code2petri(str(source), str(path), target_function='run', context=[str(source)],
                           inline=True, no_fold=True, project_title='Calls')
            export = json.loads(outputs[1].read_text())
            html = outputs[0].read_text()
            payload = re.search(r'<script id="code2petri-data" type="application/json">\s*(\{.*?\})\s*</script>', html, re.S)
            callees = re.search(r'window\.CALLEE_NETS_JSON\s*=\s*(\{.*?\});', html, re.S)
            self.assertEqual(export['payload'], json.loads(payload.group(1)))
            self.assertEqual(export['callee_nets'], json.loads(callees.group(1)))
            self.assertTrue(export['payload']['compounds'])
