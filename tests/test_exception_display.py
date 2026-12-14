import ast
import json
import re
import tempfile
import unittest
from pathlib import Path

from code2petri.python_walker import PythonWalker
from code2petri.viewer import generate_html
from tests.test_html_viewer import _read_template_html, _run_node_script, _setup_live_fold_test_harness
from tests.test_viewer_action_history import _generated_viewer_stylesheet_js


class TestExceptionDisplay(unittest.TestCase):
    def test_generated_viewer_connects_opacity_control_and_saved_view(self):
        walker = PythonWalker()
        tree = ast.parse('def sample():\n    raise ValueError()\n')
        net = walker.walk_function(walker.find_function(tree, 'sample'), 'sample').net
        html = generate_html(net)
        self.assertIn('id="btn-exception-display"', html)
        self.assertIn('createExceptionDisplay(cy, btnExceptionDisplay, { expandedNodes: expandedNodes })', html)
        self.assertIn('exceptionOpacity: exceptionDisplay.getOpacity()', html)
        self.assertIn('exceptionDisplay.setOpacity(doc.exceptionOpacity === undefined ? 1 : doc.exceptionOpacity)', html)

    def test_production_control_save_and_open_preserves_view_and_positions(self):
        walker = PythonWalker()
        function = walker.find_function(ast.parse('def f():\n    raise ValueError()\n'), 'f')
        net = walker.walk_function(function, 'f').net.to_dict()
        template = _read_template_html()
        action = re.search(
            r'function getFoldStateDocumentContext\(\) \{.*?(?=\n      function exportCurrentViewerGraph\()',
            template, re.S,
        )
        self.assertIsNotNone(action)
        actions = action.group(0).replace('{{TITLE_JSON}}', '"f"')
        logic = r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const { downloadFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
function makeButton() { return { listeners: {}, addEventListener(name, cb) { this.listeners[name] = cb; },
  click() { if (this.listeners.click) this.listeners.click({}); }, setAttribute(name, value) { this[name] = value; } }; }
const btnExceptionDisplay = makeButton(), btnSaveSession = makeButton(), btnOpenSession = makeButton();
const inputOpenSession = { listeners: {}, files: [{name: 'saved.json'}], value: '',
  addEventListener(name, cb) { this.listeners[name] = cb; }, click() {} };
const exceptionDisplay = createExceptionDisplay(cy, btnExceptionDisplay, { expandedNodes });
global.document = document;
global.window = {location: {pathname: '/f.html'}};
global.setTimeout = () => 0;
let savedJson = '';
global.FileReader = function() { this.readAsText = function() { this.result = savedJson; this.onload(); }; };
let activeDocument = {function_name: 'f', project_title: ''};
const setActiveDocumentMetadata = value => { activeDocument = value; };
const setDockedSidebarVisible = value => { dockedSidebarVisible = value; };
let initialNet = net, foldSteps = [], totalSteps = 0, stepNets = [net], initialSm = 0, isFoldMode = false;
const foldControls = {style: {}}, badgeSm = {style: {}};
const selectionFoldControls = null, btnFoldSelectedPlaces = null;
payload.title = 'f'; payload.mode = 'no-fold'; payload.initial_net = net;
__ACTIONS__
cy.getElementById('p_exception_end').position({x: 73, y: 91});
cy.zoom(1.4); cy.pan({x: 29, y: -17});
const normalEntry = cy.getElementById('p_start');
const originalGraph = JSON.stringify(cy.elements().map(e => e.data()));
btnExceptionDisplay.click();
if (cy.getElementById('p_exception_end').style('opacity') !== '0.7') throw new Error('Control did not dim exception');
if (normalEntry.length && normalEntry.style('opacity') !== '1') throw new Error('Normal entry was dimmed');
if (JSON.stringify(cy.elements().map(e => e.data())) !== originalGraph) throw new Error('Dim control changed graph data');
btnSaveSession.click();
if (!lastCreatedBlob || downloadedFilename !== 'f_session_save.json') throw new Error('Save action did not download session');
savedJson = lastCreatedBlob.content;
const saved = JSON.parse(savedJson);
if (saved.document.exceptionOpacity !== 0.7) throw new Error('Save did not retain dim preference');
btnExceptionDisplay.click();
cy.getElementById('p_exception_end').position({x: 4, y: 5});
cy.zoom(1); cy.pan({x: 0, y: 0});
btnOpenSession.click(); inputOpenSession.listeners.change();
const position = cy.getElementById('p_exception_end').position();
if (exceptionDisplay.getOpacity() !== 0.7 || cy.getElementById('p_exception_end').style('opacity') !== '0.7') throw new Error('Open did not restore dim exception');
if (position.x !== 73 || position.y !== 91 || cy.zoom() !== 1.4 || cy.pan().x !== 29 || cy.pan().y !== -17) throw new Error('Open did not restore positions and camera');
btnExceptionDisplay.click();
if (cy.getElementById('p_exception_end').style('opacity') !== '1') throw new Error('Show did not restore opacity after opening');
exceptionDisplay.destroy();
console.log('PASS');
""".replace('__ACTIONS__', actions)
        script = _setup_live_fold_test_harness(json.dumps(net), logic, cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS', result.stdout)

    def test_exception_exit_and_recovering_handler_have_distinct_presentation(self):
        source = "def f(x):\n    try:\n        return call(x)\n    except ValueError:\n        if x:\n            return 1\n        raise ValueError()\n"
        walker = PythonWalker()
        function = walker.find_function(ast.parse(source), 'f')
        net = walker.walk_function(function, 'f').net.to_dict()
        script = _setup_live_fold_test_harness(json.dumps(net), r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
button.click();
const errorExit = cy.nodes().filter(n => (n.data('metadata') || {}).boundary_role === 'exceptional_exit')[0];
const normalExit = cy.nodes().filter(n => (n.data('metadata') || {}).boundary_role === 'normal_exit')[0];
const handler = cy.nodes().filter(n => n.data('raw_label') === 'except_entry')[0];
if (errorExit.style('opacity') !== '0.7') throw new Error('Exceptional exit was not dimmed');
if (normalExit.style('opacity') !== '1' || handler.style('opacity') !== '1') throw new Error('Recovery or normal exit was dimmed');
if (errorExit.incomers('edge').some(e => e.style('opacity') !== '0.7')) throw new Error('Exceptional route arc was not dimmed');
display.destroy();
""", cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_legacy_snapshot_boundary_roles_can_be_validated_without_display_names(self):
        source = 'def f():\n    raise ValueError()\n'
        walker = PythonWalker()
        function = walker.find_function(ast.parse(source), 'f')
        net = walker.walk_function(function, 'f').net.to_dict()
        for place in net['places']:
            place.pop('metadata', None)
        script = _setup_live_fold_test_harness(json.dumps(net), r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
const exit = cy.getElementById('p_exception_end');
exit.data('label', 'renamed exit');
button.click();
if (exit.style('opacity') !== '0.7') throw new Error('Validated legacy exit not dimmed after rename');
display.destroy();
""", cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_exception_alternative_with_ambiguous_owner_stays_visible(self):
        net = {'places': [{'id': 'p0', 'label': 'start', 'initial_tokens': 1, 'metadata': {'boundary_role': 'source'}}, {'id': 'p_exception_end', 'label': 'exception_end', 'metadata': {'boundary_role': 'exceptional_exit'}}], 'transitions': [{'id': 't1', 'label': 'error', 'metadata': {'exception_alternative': True, 'exception_alternative_of': 'missing'}}], 'arcs': [{'source': 'p0', 'target': 't1'}, {'source': 't1', 'target': 'p_exception_end'}]}
        script = _setup_live_fold_test_harness(json.dumps(net), r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
button.click();
if (cy.getElementById('t1').style('opacity') !== '1') throw new Error('Unjustified exception alternative was dimmed');
if (!button.title.includes('owner')) throw new Error('Ambiguous alternative was not explained');
display.destroy();
""", cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dead_end_and_indefinite_loop_are_not_exception_branches(self):
        net = {'places': [{'id': 'p0', 'label': 'start', 'initial_tokens': 1, 'metadata': {'boundary_role': 'source'}}, {'id': 'p_loop', 'label': 'loop head'}, {'id': 'p_dead', 'label': 'dead'}, {'id': 'p_exception_end', 'label': 'exception_end', 'metadata': {'boundary_role': 'exceptional_exit'}}], 'transitions': [{'id': 't_enter', 'label': 'enter'}, {'id': 't_raise', 'label': 'raise'}, {'id': 't_loop', 'label': 'loop'}, {'id': 't_dead', 'label': 'dead'}], 'arcs': [{'source': 'p0', 'target': 't_enter'}, {'source': 't_enter', 'target': 'p_loop'}, {'source': 'p_loop', 'target': 't_raise'}, {'source': 't_raise', 'target': 'p_exception_end'}, {'source': 'p_loop', 'target': 't_loop'}, {'source': 't_loop', 'target': 'p_loop'}, {'source': 'p_loop', 'target': 't_dead'}, {'source': 't_dead', 'target': 'p_dead'}]}
        script = _setup_live_fold_test_harness(json.dumps(net), r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
button.click();
if (cy.getElementById('t_raise').style('opacity') !== '0.7') throw new Error('Exception not dimmed');
for (const id of ['t_loop','t_dead','p_dead']) if (cy.getElementById(id).style('opacity') !== '1') throw new Error(id + ' incorrectly dimmed');
display.destroy();
""", cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_nonterminal_exception_boundary_is_not_treated_as_an_exit(self):
        net = {'places': [{'id': 'p0', 'label': 'start', 'initial_tokens': 1, 'metadata': {'boundary_role': 'source'}}, {'id': 'p1', 'label': 'ambiguous', 'metadata': {'boundary_role': 'exceptional_exit'}}, {'id': 'p2', 'label': 'end', 'metadata': {'boundary_role': 'normal_exit'}}], 'transitions': [{'id': 't1', 'label': 'run'}, {'id': 't2', 'label': 'continue'}], 'arcs': [{'source': 'p0', 'target': 't1'}, {'source': 't1', 'target': 'p1'}, {'source': 'p1', 'target': 't2'}, {'source': 't2', 'target': 'p2'}]}
        script = _setup_live_fold_test_harness(json.dumps(net), r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
button.click();
if (cy.getElementById('p1').style('opacity') !== '1') throw new Error('Nonterminal boundary was dimmed');
if (!button.title.includes('boundary')) throw new Error('Ambiguous boundary was not explained');
display.destroy();
""", cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unsupported_reachable_sibling_keeps_justified_exception_branch(self):
        net = {'places': [{'id': 'p0', 'label': 'start', 'initial_tokens': 1, 'metadata': {'boundary_role': 'source'}}, {'id': 'p1', 'label': 'sync input'}, {'id': 'p2', 'label': 'other input'}, {'id': 'p_end', 'label': 'end', 'metadata': {'boundary_role': 'normal_exit'}}, {'id': 'p_exception_end', 'label': 'exception_end', 'metadata': {'boundary_role': 'exceptional_exit'}}], 'transitions': [{'id': 't1', 'label': 'error'}, {'id': 't2', 'label': 'continue'}, {'id': 't3', 'label': 'sync'}], 'arcs': [{'source': 'p0', 'target': 't1'}, {'source': 't1', 'target': 'p_exception_end'}, {'source': 'p0', 'target': 't2'}, {'source': 't2', 'target': 'p1'}, {'source': 'p1', 'target': 't3'}, {'source': 'p2', 'target': 't3'}, {'source': 't3', 'target': 'p_end'}]}
        script = _setup_live_fold_test_harness(json.dumps(net), r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
button.click();
if (cy.getElementById('t1').style('opacity') !== '0.7') throw new Error('Justified local exception route not dimmed: ' + button.title);
if (cy.getElementById('t3').style('opacity') !== '1') throw new Error('Unsupported synchronization was dimmed');
if (!button.title.includes('multi-place')) throw new Error('Unsupported region was not explained');
display.destroy();
""", cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_exception_recovery_through_unsupported_route_stays_visible(self):
        net = {
            'places': [
                {'id': 'p0', 'label': 'loop', 'initial_tokens': 1},
                {'id': 'handler', 'label': 'handler'},
            ],
            'transitions': [
                {'id': 'call', 'label': 'call'},
                {'id': 'error', 'label': 'exception', 'metadata': {'exception_alternative': True, 'exception_alternative_of': 'call'}},
                {'id': 'recover', 'label': 'recover'},
            ],
            'arcs': [
                {'source': 'p0', 'target': 'call'}, {'source': 'call', 'target': 'p0'},
                {'source': 'p0', 'target': 'error'}, {'source': 'error', 'target': 'handler'},
                {'source': 'handler', 'target': 'recover', 'weight': 2}, {'source': 'recover', 'target': 'p0'},
            ],
        }
        script = _setup_live_fold_test_harness(json.dumps(net), r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
button.click();
if (cy.getElementById('error').style('opacity') !== '1') throw new Error('Uncertain recovery path was dimmed');
if (!button.title.includes('weight')) throw new Error('Unsupported recovery was not explained');
display.destroy();
""", cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unreachable_unsupported_region_does_not_block_local_classification(self):
        source = 'def f():\n    raise ValueError()\n'
        walker = PythonWalker()
        function = walker.find_function(ast.parse(source), 'f')
        net = walker.walk_function(function, 'f').net.to_dict()
        net['places'].extend([{'id': 'orphan_1', 'label': 'orphan_1'}, {'id': 'orphan_2', 'label': 'orphan_2'}, {'id': 'orphan_3', 'label': 'orphan_3'}])
        net['transitions'].append({'id': 'orphan_t', 'label': 'synchronized'})
        net['arcs'].extend([{'source': 'orphan_1', 'target': 'orphan_t'}, {'source': 'orphan_2', 'target': 'orphan_t'}, {'source': 'orphan_t', 'target': 'orphan_3'}])
        script = _setup_live_fold_test_harness(json.dumps(net), r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
button.click();
if (cy.getElementById('p_exception_end').style('opacity') !== '0.7') throw new Error('Unrelated synchronization blocked local classification: ' + button.title);
if (cy.getElementById('orphan_t').style('opacity') !== '1') throw new Error('Unreachable region changed');
display.destroy();
""", cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dimmed_view_follows_graph_restore_and_reopen(self):
        walker = PythonWalker()
        function = walker.find_function(ast.parse('def f():\n    raise ValueError()\n'), 'f')
        net = walker.walk_function(function, 'f').net.to_dict()
        logic = r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
button.click();
const snapshot = parseFoldStateSnapshot(serializeFoldStateSnapshot({cy, engine: foldEngine, document: {
  title: 'f', sourceFile: '', filename: '', functionName: 'f', mode: 'no-fold', originalNet: net,
  compounds: [], foldSteps: [], calleeNets: {}, expandedNodes: [], playback: {currentStep: 0, totalSteps: 0},
  exceptionOpacity: display.getOpacity()
}}));
cy.elements().remove();
cy.add(snapshot.elements);
display.setOpacity(snapshot.document.exceptionOpacity);
Promise.resolve().then(() => {
  if (cy.getElementById('p_exception_end').style('opacity') !== '0.7') throw new Error('Reopened graph did not inherit dim opacity');
  const exit = cy.getElementById('p_exception_end');
  const restored = exit.json();
  const edges = exit.connectedEdges().jsons();
  exit.remove();
  cy.add(restored);
  cy.add(edges);
  return Promise.resolve();
}).then(() => {
  if (cy.getElementById('p_exception_end').style('opacity') !== '0.7') throw new Error('Restored graph did not inherit dim opacity');
  display.destroy();
  cy.destroy();
  console.log('PASS');
}).catch(error => { console.error(error.stack); process.exitCode = 1; });
"""
        script = _setup_live_fold_test_harness(json.dumps(net), logic, cytoscape_style_js=_generated_viewer_stylesheet_js())
        script = script.rsplit('cy.destroy();', 1)[0]
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS', result.stdout)

    def test_nested_browser_expansion_preserves_caller_recovery_presentation(self):
        from tests.test_interactive_expansion import _get_current_graph_expansion_functions, _get_viewer_functions
        styles = _generated_viewer_stylesheet_js()
        script = f"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const {{ createExceptionDisplay }} = require('./code2petri/viewer/engine/exception_display.js');
{_get_viewer_functions()}
{_get_current_graph_expansion_functions()}
const styles = {styles};
const root = {{
  places: [{{ id: 'p0', label: 'start', initial_tokens: 1, metadata: {{boundary_role:'source'}} }}, {{ id: 'p_end', label: 'end', metadata: {{boundary_role:'normal_exit'}} }}, {{ id: 'caught', label: 'except_entry' }}],
  transitions: [{{ id: 'outer', label: 'outer()' }}, {{ id: 'outer_error', label: 'error', metadata: {{ exception_alternative: true, exception_alternative_of: 'outer' }} }}, {{id:'recover',label:'recover'}}],
  arcs: [{{source:'p0',target:'outer'}}, {{source:'outer',target:'p_end'}}, {{source:'p0',target:'outer_error'}}, {{source:'outer_error',target:'caught'}}, {{source:'caught',target:'recover'}}, {{source:'recover',target:'p_end'}}]
}};
const calleeNetsMap = {{
  outer: {{ places: [{{id:'s',label:'start'}}, {{id:'e',label:'end'}}, {{id:'x',label:'exception_end'}}], transitions: [{{id:'inner',label:'inner()'}}, {{id:'raise',label:'raise'}}], arcs: [{{source:'s',target:'inner'}}, {{source:'inner',target:'e'}}, {{source:'s',target:'raise'}}, {{source:'raise',target:'x'}}] }},
  inner: {{ places: [{{id:'s',label:'start'}}, {{id:'e',label:'end'}}, {{id:'x',label:'exception_end'}}], transitions: [{{id:'return',label:'return'}}, {{id:'raise',label:'raise'}}], arcs: [{{source:'s',target:'return'}}, {{source:'return',target:'e'}}, {{source:'s',target:'raise'}}, {{source:'raise',target:'x'}}] }}
}};
const expandedNodes = new Map();
const cy = cytoscape({{headless:true, styleEnabled:true, style:styles, elements:netToElements(root)}});
const button = {{ addEventListener(name, cb) {{ this.click = cb; }}, setAttribute() {{}} }};
const display = createExceptionDisplay(cy, button, {{ expandedNodes }});
function expand(id, callee) {{ const elements = buildCurrentGraphWithExpandedCall(id, callee); cy.elements().remove(); cy.add(elements); }}
expand('outer','outer'); expand('outer__inner','inner');
button.click();
if (cy.getElementById('outer__inner__raise').style('opacity') !== '1' || cy.getElementById('caught').style('opacity') !== '1') throw new Error('Caller recovery was dimmed');
root.transitions = root.transitions.filter(t => t.id !== 'outer_error' && t.id !== 'recover');
root.arcs = root.arcs.filter(a => !['outer_error','recover','caught'].includes(a.source) && !['outer_error','recover','caught'].includes(a.target));
root.places = root.places.filter(p => p.id !== 'caught');
calleeNetsMap.outer.places = calleeNetsMap.outer.places.filter(p => p.id !== 'x');
calleeNetsMap.outer.transitions = calleeNetsMap.outer.transitions.filter(t => t.id !== 'raise');
calleeNetsMap.outer.arcs = calleeNetsMap.outer.arcs.filter(a => a.source !== 'raise' && a.target !== 'raise');
expandedNodes.clear(); cy.elements().remove(); cy.add(netToElements(root));
expand('outer','outer'); expand('outer__inner','inner'); display.refresh();
if (cy.getElementById('outer__inner__raise').style('opacity') !== '0.7') throw new Error('Nested uncaught raise not dimmed: ' + button.title);
cy.edges().filter(e => e.source().id() === 'outer__inner__raise')[0].move({{target:'p_end'}});
display.refresh();
if (!button.title.includes('provenance')) throw new Error('Swapped normal and exceptional destinations were not refused');
cy.edges().filter(e => e.source().id() === 'outer__inner__raise')[0].move({{target:'outer__exception_end'}});
cy.add({{group:'nodes', data:{{id:'fake_exit', label:'fake exit', type:'Place', metadata:{{boundary_role:'exceptional_exit'}}}}, classes:'place'}});
cy.edges().filter(e => e.source().id() === 'outer__inner__raise')[0].move({{target:'fake_exit'}});
display.refresh();
if (cy.getElementById('outer__inner__raise').style('opacity') !== '1') throw new Error('A route outside the retained occurrence interface was dimmed');
if (!button.title.includes('provenance')) throw new Error('Missing fused route provenance was not explained');
display.destroy(); cy.destroy(); console.log('PASS');
"""
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS', result.stdout)

    def test_backend_inlining_uses_fused_caller_outcome(self):
        from code2petri.inline import inline_expand
        from code2petri.symbol_table import SymbolTable

        for catches in (False, True):
            with self.subTest(catches=catches), tempfile.TemporaryDirectory() as directory:
                source = 'def worker():\n    if flag:\n        raise ValueError()\n    return 1\n\n'
                source += ('def caller():\n    try:\n        return worker()\n    except ValueError:\n        return 2\n' if catches else 'def caller():\n    return worker()\n')
                path = Path(directory) / 'sample.py'
                path.write_text(source)
                symbols = SymbolTable()
                symbols.index_file(str(path))
                walker = PythonWalker()
                function = walker.find_function(walker.parse_file(str(path)), 'caller')
                caller = walker.walk_function(function, 'caller', filepath=str(path))
                net = inline_expand(caller.net, caller.call_sites, symbols, max_depth=1).to_dict()
                logic = r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = { addEventListener(name, cb) { this.click = cb; }, setAttribute() {} };
const display = createExceptionDisplay(cy, button);
button.click();
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const saved = parseFoldStateSnapshot(serializeFoldStateSnapshot({cy, engine: foldEngine, document: {
  title:'inline', sourceFile:'', filename:'', functionName:'caller', mode:'composite', originalNet:net,
  compounds:net.compounds, foldSteps:[], calleeNets:{}, expandedNodes:[], playback:{currentStep:0,totalSteps:0}, exceptionOpacity:display.getOpacity()
}}));
if (saved.document.exceptionOpacity !== 0.7) throw new Error('Inline session lost the viewing choice');
cy.elements().remove(); cy.add(saved.elements); display.setOpacity(saved.document.exceptionOpacity);
const raise = cy.nodes().filter(node => node.data('raw_label') === 'raise ValueError()')[0];
if (!raise || raise.style('opacity') !== EXPECTED) throw new Error('Fused caller outcome has wrong opacity: ' + button.title);
if (EXPECTED === '0.7') {
  cy.add({ group:'nodes', data:{id:'fake_exit', label:'fake exit', type:'Place', metadata:{boundary_role:'exceptional_exit'}}, classes:'place' });
  raise.connectedEdges().filter(edge => edge.source().id() === raise.id())[0].move({ target:'fake_exit' });
  display.refresh();
  if (raise.style('opacity') !== '1' || !button.title.includes('provenance')) throw new Error('Unjustified backend fused route was not refused');
}
display.destroy(); console.log('PASS');
""".replace('EXPECTED', json.dumps('1' if catches else '0.7'))
                script = _setup_live_fold_test_harness(json.dumps(net), logic, cytoscape_style_js=_generated_viewer_stylesheet_js())
                result = _run_node_script(script)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_loop_escape_can_be_dimmed_without_changing_graph_or_view(self):
        source = '''def loop():
    try:
        while True:
            work()
    except RuntimeError:
        pass
'''
        walker = PythonWalker()
        function = walker.find_function(ast.parse(source), 'loop')
        net = walker.walk_function(function, 'loop').net.to_dict()
        script = _setup_live_fold_test_harness(json.dumps(net), r"""
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const button = {
  attrs: {}, listener: null,
  addEventListener(name, listener) { if (name === 'click') this.listener = listener; },
  setAttribute(key, value) { this.attrs[key] = value; },
  click() { this.listener({ stopPropagation() {} }); }
};
const display = createExceptionDisplay(cy, button);
const alternative = cy.nodes().filter(node => node.data('exception_alternative') === true)[0];
if (!alternative) throw new Error('Source fixture has no exception alternative');
const before = JSON.stringify(cy.elements().jsons());
const pnmlBefore = exportCurrentViewerGraph();
const foldsBefore = JSON.stringify(foldEngine.getActiveStructuralCandidates());
const beforeZoom = cy.zoom();
const beforePan = JSON.stringify(cy.pan());
button.click();
if (alternative.style('opacity') !== '0.7') throw new Error('Escaping alternative not dimmed');
const handler = cy.nodes().filter(node => node.data('raw_label') === 'except_entry')[0];
if (handler.style('opacity') !== '0.7') throw new Error('Exclusive escaping handler entry not dimmed');
const end = cy.nodes().filter(node => node.data('raw_label') === 'end')[0];
if (end.style('opacity') !== '1') throw new Error('Shared normal endpoint was dimmed');
if (JSON.stringify(cy.elements().jsons()) !== before) throw new Error('Display control changed the graph');
if (exportCurrentViewerGraph() !== pnmlBefore) throw new Error('Display control changed PNML export');
if (JSON.stringify(foldEngine.getActiveStructuralCandidates()) !== foldsBefore) throw new Error('Display control changed fold eligibility');
if (cy.zoom() !== beforeZoom || JSON.stringify(cy.pan()) !== beforePan) throw new Error('Camera changed');
button.click();
if (alternative.style('opacity') !== '1') throw new Error('Show did not restore opacity');
display.destroy();
console.log('PASS');
""", cytoscape_style_js=_generated_viewer_stylesheet_js())
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS', result.stdout)
