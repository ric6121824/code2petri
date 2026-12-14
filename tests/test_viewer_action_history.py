import json
from pathlib import Path
import re
import subprocess
import unittest

from code2petri.model import PetriNet
from code2petri.viewer import generate_html
from tests.test_html_viewer import _make_sese_test_net, _setup_live_fold_test_harness


def _generated_viewer_stylesheet_js():
    generated_html = generate_html(PetriNet(), title="Call Refolding Style Fixture")
    match = re.search(
        r"style:\s*(\[.*?\]),\s*layout:\s*DAGRE_LAYOUT_OPTIONS",
        generated_html,
        re.DOTALL,
    )
    if not match:
        raise AssertionError("Generated viewer did not contain a Cytoscape stylesheet")
    return match.group(1)


_CALL_REFOLD_STYLE_ASSERTIONS_JS = r"""
function assertRefoldedCallPresentation(graph, callId) {
  const callNode = graph.getElementById(callId);
  if (!callNode.length || callNode.data('is_call_refolded') !== true) {
    throw new Error('Expected a refolded call node: ' + callId);
  }
  if (callNode.style('border-color') !== 'rgb(210,153,34)') {
    throw new Error('Refolded call did not use the gold completion border: ' + callNode.style('border-color'));
  }
  if (!callNode.data('label') || callNode.style('label') !== callNode.data('label')) {
    throw new Error('Refolded call did not display its call label: ' + callNode.style('label'));
  }
}

const styleControlsCy = cytoscape({
  headless: true,
  styleEnabled: true,
  style: generatedViewerStyles,
  elements: [
    { group: 'nodes', data: { id: 'ordinary_opaque_control', label: 'ordinary opaque()' }, classes: 'transition opaque' },
    { group: 'nodes', data: { id: 'structural_compound_control', label: 'structural()', collapsed_label: 'structural() (c_42)' }, classes: 'compound collapsed-compound' },
    { group: 'nodes', data: { id: 'structural_child_control', parent: 'structural_compound_control', label: 'child()' }, classes: 'transition opaque collapsed-child' }
  ]
});
const ordinaryOpaqueControl = styleControlsCy.getElementById('ordinary_opaque_control');
if (ordinaryOpaqueControl.style('border-color') !== 'rgb(17,17,17)' ||
    ordinaryOpaqueControl.style('label') !== ordinaryOpaqueControl.data('label')) {
  throw new Error('The ordinary opaque transition style changed unexpectedly');
}
const structuralCompoundControl = styleControlsCy.getElementById('structural_compound_control');
if (structuralCompoundControl.style('border-color') !== 'rgb(210,153,34)' ||
    structuralCompoundControl.style('label') !== structuralCompoundControl.data('collapsed_label')) {
  throw new Error('The structural collapsed-compound style or label changed unexpectedly');
}
styleControlsCy.destroy();
"""


class ViewerActionHistoryTests(unittest.TestCase):
    def run_node(self, script):
        return subprocess.run(["node", "-e", script], capture_output=True, text=True)

    def test_history_restores_exact_graph_state_and_keeps_current_camera(self):
        script = r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { ViewerActionHistory } = require('./code2petri/viewer/engine/action_history.js');
const cy = cytoscape({
  headless: true,
  elements: [
    { group: 'nodes', data: { id: 'root', label: 'Root' }, position: { x: 10, y: 20 } },
    { group: 'nodes', data: { id: 'p', parent: 'root', label: 'Place', initial_tokens: 1 }, position: { x: 30, y: 40 } },
    { group: 'nodes', data: { id: 't', parent: 'root', label: 'Call', function_ref: 'fn-1' }, position: { x: 50, y: 60 } },
    { group: 'edges', data: { id: 'e', source: 'p', target: 't', weight: 3 } }
  ]
});
const engine = { stepCounter: 4, cfg: { choice: 1 }, rememberedCustomNames: new Map([['key', 'Known']]) };
let currentStep = 2;
const history = new ViewerActionHistory({
  cy,
  captureContext: () => ({
    stepCounter: engine.stepCounter,
    cfg: engine.cfg,
    rememberedCustomNames: Array.from(engine.rememberedCustomNames),
    currentStep
  }),
  restoreContext: state => {
    engine.stepCounter = state.stepCounter;
    engine.cfg = state.cfg;
    engine.rememberedCustomNames = new Map(state.rememberedCustomNames);
    currentStep = state.currentStep;
  }
});
function graphState() {
  return cy.elements().jsons().map(element => ({
    group: element.group, data: element.data, classes: element.classes, position: element.position
  })).sort((a, b) => a.data.id.localeCompare(b.data.id));
}
const before = JSON.stringify({ graph: graphState(), context: history.captureContext() });
const didEdit = history.perform('fold', () => {
  cy.getElementById('t').remove();
  cy.getElementById('e').remove();
  cy.add({ group: 'nodes', data: { id: 'c_5', type: 'Opaque Transition', custom_name: 'Nested' }, position: { x: 70, y: 80 } });
  engine.stepCounter = 5;
  engine.rememberedCustomNames.set('place::p', 'Remembered');
  currentStep = 3;
  return true;
});
if (!didEdit || !history.canUndo || history.canRedo) throw new Error('successful edit was not recorded');
cy.viewport({ zoom: 1.7, pan: { x: 91, y: -33 } });
cy.getElementById('p').select();
if (!history.undo()) throw new Error('undo failed');
const undone = JSON.stringify({ graph: graphState(), context: history.captureContext() });
if (undone !== before) throw new Error('undo did not restore exact graph and editing state');
if (cy.zoom() !== 1.7 || cy.pan().x !== 91 || cy.pan().y !== -33) throw new Error('undo rewound the camera');
if (!history.canRedo || history.canUndo) throw new Error('undo did not move the history cursor');
if (!history.redo()) throw new Error('redo failed');
if (!cy.getElementById('c_5').length || engine.stepCounter !== 5 || currentStep !== 3) throw new Error('redo did not restore its recorded result');
"""
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_fold_handler_records_one_exact_undoable_action(self):
        logic = r"""
function normalizedGraph() {
  return cy.elements().jsons().map(element => {
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    if (copy.data.consumedSubgraph !== undefined) delete copy.data.consumedSubgraph;
    return copy;
  }).sort((a, b) => a.data.id.localeCompare(b.data.id));
}
const before = JSON.stringify(normalizedGraph());
if (!handleFoldReduction(cy.getElementById('p1'), null)) throw new Error('production fold handler did not fold');
const folded = JSON.stringify(normalizedGraph());
if (!viewerActionHistory.canUndo || viewerActionHistory.canRedo) throw new Error('production fold was not added to history');
if (!viewerActionHistory.undo()) throw new Error('production fold Undo failed');
if (JSON.stringify(normalizedGraph()) !== before) throw new Error('Undo did not restore the production fold input');
if (!viewerActionHistory.redo()) throw new Error('production fold Redo failed');
if (JSON.stringify(normalizedGraph()) !== folded) throw new Error('Redo did not restore the exact production fold output');
"""
        script = _setup_live_fold_test_harness(_make_sese_test_net(), logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_rename_and_local_unfold_are_separate_gestures_with_draft_continuity(self):
        logic = r"""
if (!handleFoldReduction(cy.getElementById('p1'), null)) throw new Error('fold setup failed');
const componentId = selectedInspectorNode.id();
const originalGeneratedName = selectedInspectorNode.data('label');
if (viewerActionHistory.undoStack.length !== 1) throw new Error('fold was split into multiple gestures');
inspectorInput.value = 'Semantic name';
if (!applyComponentNodeRename()) throw new Error('production rename did not commit');
if (viewerActionHistory.undoStack.length !== 2 || cy.getElementById(componentId).data('custom_name') !== 'Semantic name') {
  throw new Error('rename was not recorded as one gesture');
}
inspectorInput.value = 'unfinished draft';
if (!viewerActionHistory.undo()) throw new Error('rename undo failed');
if (cy.getElementById(componentId).data('label') !== originalGeneratedName || inspectorInput.value !== 'unfinished draft') {
  throw new Error('Undo did not restore the committed name while retaining an unfinished draft');
}
if (!viewerActionHistory.redo()) throw new Error('rename redo failed');
if (cy.getElementById(componentId).data('label') !== 'Semantic name' || inspectorInput.value !== 'unfinished draft') {
  throw new Error('Redo did not restore the name while retaining the current draft');
}
function currentGraph() {
  return JSON.stringify(cy.elements().jsons().map(element => {
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    if (copy.data.consumedSubgraph !== undefined) delete copy.data.consumedSubgraph;
    return copy;
  }).sort((a, b) => a.data.id.localeCompare(b.data.id)));
}
const foldedGraph = currentGraph();
if (!handleRightClickUnfold(cy.getElementById(componentId))) throw new Error('production Component-Local Unfold failed');
if (viewerActionHistory.undoStack.length !== 3 || cy.getElementById('p1').length === 0) {
  throw new Error('Component-Local Unfold did not produce one history entry');
}
if (!viewerActionHistory.undo() || currentGraph() !== foldedGraph) {
  throw new Error('Undo did not restore the exact named folded component');
}
if (!viewerActionHistory.redo() || cy.getElementById(componentId).length !== 0) {
  throw new Error('Redo did not restore the exact unfolded result');
}
if (!handleFoldReduction(cy.getElementById('p1'), null)) throw new Error('refold after local unfold failed');
const refolded = cy.nodes('.opaque').filter(node => node.data('custom_name') === 'Semantic name');
if (refolded.length !== 1 || refolded.id() === componentId) {
  throw new Error('Refold did not reuse the remembered name with a collision-free component ID');
}
const refoldedGraph = currentGraph();
if (!viewerActionHistory.undo() || cy.getElementById('p1').length === 0 || currentGraph() === refoldedGraph) {
  throw new Error('Undo did not restore the graph before the remembered-name refold');
}
if (!viewerActionHistory.redo() || currentGraph() !== refoldedGraph ||
    cy.nodes('.opaque').filter(node => node.data('custom_name') === 'Semantic name').length !== 1) {
  throw new Error('Redo did not restore the remembered-name refold exactly');
}
"""
        script = _setup_live_fold_test_harness(_make_sese_test_net(), logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_batch_and_function_folds_each_form_one_gesture(self):
        net_literal = """{
  compounds: [{ id: 'fn', label: 'called()', function_name: 'called' }],
  places: [
    { id: 'p_entry', label: 'entry' }, { id: 'p_trigger', parent: 'fn', label: 'split' },
    { id: 'p1', parent: 'fn', label: 'left middle' }, { id: 'p2', parent: 'fn', label: 'right middle' },
    { id: 'p_unused', parent: 'fn', label: 'unconnected' },
    { id: 'p_exit', label: 'exit' }
  ],
  transitions: [
    { id: 't_before', parent: 'fn', label: 'before()' }, { id: 't1', parent: 'fn', label: 'left first()' },
    { id: 't1b', parent: 'fn', label: 'left second()' }, { id: 't2', parent: 'fn', label: 'right first()' },
    { id: 't2b', parent: 'fn', label: 'right second()' }
  ],
  arcs: [
    { source: 'p_entry', target: 't_before' }, { source: 't_before', target: 'p_trigger' },
    { source: 'p_trigger', target: 't1' }, { source: 't1', target: 'p1' },
    { source: 'p1', target: 't1b' }, { source: 't1b', target: 'p_exit' },
    { source: 'p_trigger', target: 't2' }, { source: 't2', target: 'p2' },
    { source: 'p2', target: 't2b' }, { source: 't2b', target: 'p_exit' }
  ]
}"""
        batch_logic = r"""
const selectionFoldControls = { style: { display: 'none' } };
const batchFoldResult = { textContent: '' };
const btnFoldSelectedPlaces = { textContent: '' };
const DAGRE_LAYOUT_OPTIONS = { name: 'dagre' };
cy.layout = function() { return { run: function() {} }; };
function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (!value || typeof value !== 'object') return value;
  const copy = {};
  Object.keys(value).forEach(key => {
    if (key === 'consumedSubgraph' && value.consumedSubnet !== undefined) return;
    if (key === 'consumedSubgraph' && value.data && value.data.consumedSubnet !== undefined) return;
    copy[key] = canonical(value[key]);
  });
  if (copy.data && copy.data.consumedSubnet === undefined && copy.data.consumedSubgraph !== undefined) {
    copy.data.consumedSubnet = canonical(copy.data.consumedSubgraph);
    delete copy.data.consumedSubgraph;
  }
  return copy;
}
function graph() {
  return JSON.stringify(cy.elements().jsons().map(element => {
    const copy = canonical(element);
    delete copy.selected;
    return copy;
  }).sort((a, b) => a.data.id.localeCompare(b.data.id)));
}
const before = graph();
cy.getElementById('p1').select();
cy.getElementById('p2').select();
const batch = handleBatchPlaceFold();
if (!batch || batch.folded.length !== 2 || viewerActionHistory.undoStack.length !== 1) {
  throw new Error('Batch fold was not recorded as one gesture');
}
const folded = graph();
if (!viewerActionHistory.undo() || graph() !== before) {
  throw new Error('Batch Undo did not restore both original branches');
}
if (!viewerActionHistory.redo() || graph() !== folded) {
  throw new Error('Batch Redo did not restore both recorded folds');
}
"""
        batch_script = _setup_live_fold_test_harness(net_literal, batch_logic)
        batch_result = self.run_node(batch_script)
        self.assertEqual(batch_result.returncode, 0, batch_result.stderr)

        function_logic = r"""
const DAGRE_LAYOUT_OPTIONS = { name: 'dagre' };
cy.layout = function() { return { run: function() {} }; };
function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (!value || typeof value !== 'object') return value;
  const copy = {};
  Object.keys(value).forEach(key => {
    if (key === 'consumedSubgraph' && value.consumedSubnet !== undefined) return;
    if (key === 'consumedSubgraph' && value.data && value.data.consumedSubnet !== undefined) return;
    copy[key] = canonical(value[key]);
  });
  if (copy.data && copy.data.consumedSubnet === undefined && copy.data.consumedSubgraph !== undefined) {
    copy.data.consumedSubnet = canonical(copy.data.consumedSubgraph);
    delete copy.data.consumedSubgraph;
  }
  return copy;
}
function graph() {
  return JSON.stringify(cy.elements().jsons().map(element => {
    const copy = canonical(element);
    delete copy.selected;
    if (copy.data.consumedSubgraph !== undefined) delete copy.data.consumedSubgraph;
    return copy;
  }).sort((a, b) => a.data.id.localeCompare(b.data.id)));
}
const before = graph();
const result = handleFoldEntireFunction(cy.getElementById('fn'));
if (!result || !result.success || result.complete || result.folded.length < 2 || viewerActionHistory.undoStack.length !== 1) {
  throw new Error('Partial Fold Entire Function progress was not grouped as one gesture');
}
const folded = graph();
if (!viewerActionHistory.undo() || graph() !== before) {
  throw new Error('Function-fold Undo did not restore its original subnet');
}
if (!viewerActionHistory.redo() || graph() !== folded) {
  throw new Error('Function-fold Redo did not restore the recorded subnet');
}
"""
        function_script = _setup_live_fold_test_harness(net_literal, function_logic)
        function_result = self.run_node(function_script)
        self.assertEqual(function_result.returncode, 0, function_result.stderr)

    def test_production_batch_records_valid_partial_progress_as_one_action(self):
        net_literal = """{
  places: [{ id: 'p0', label: 'start' }, { id: 'p1', label: 'middle' }, { id: 'p2', label: 'end' }],
  transitions: [{ id: 't0', label: 'first' }, { id: 't1', label: 'second' }],
  arcs: [{ source: 'p0', target: 't0' }, { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' }, { source: 't1', target: 'p2' }]
}"""
        logic = r"""
const selectionFoldControls = { style: {} };
const batchFoldResult = { textContent: '' };
const btnFoldSelectedPlaces = { textContent: '' };
const DAGRE_LAYOUT_OPTIONS = { name: 'dagre' };
cy.layout = function() { return { run: function() {} }; };
function graph() {
  return JSON.stringify(cy.elements().jsons().map(element => {
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    if (copy.data.consumedSubgraph !== undefined) delete copy.data.consumedSubgraph;
    return copy;
  }).sort((a, b) => a.data.id.localeCompare(b.data.id)));
}
const before = graph();
cy.getElementById('p0').select();
cy.getElementById('p1').select();
const result = handleBatchPlaceFold();
if (!result || result.folded.length !== 1 || result.skipped.length !== 1 || viewerActionHistory.undoStack.length !== 1) {
  throw new Error('Valid partial Batch Place Fold was not recorded as one action');
}
const folded = graph();
if (!viewerActionHistory.undo() || graph() !== before) throw new Error('Undo did not roll back the whole partial batch');
if (!viewerActionHistory.redo() || graph() !== folded) throw new Error('Redo did not restore the partial batch result');
"""
        result = self.run_node(_setup_live_fold_test_harness(net_literal, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_failed_batch_rolls_back_and_preserves_redo(self):
        net_literal = _make_sese_test_net()
        logic = r"""
const selectionFoldControls = { style: {} };
const batchFoldResult = { textContent: '' };
const btnFoldSelectedPlaces = { textContent: '' };
const DAGRE_LAYOUT_OPTIONS = { name: 'dagre' };
cy.layout = function() { return { run: function() {} }; };
function graph() {
  return JSON.stringify(cy.elements().jsons().map(element => {
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    return copy;
  }).sort((a, b) => a.data.id.localeCompare(b.data.id)));
}
if (!handleFoldReduction(cy.getElementById('p1'), null) || !viewerActionHistory.undo()) {
  throw new Error('Redo setup action failed');
}
const before = graph();
cy.getElementById('p1').select();
cy.getElementById('p_src').select();
foldEngine.executeBatchFold = function() {
  cy.getElementById('p1').data('label', 'partial mutation before failure');
  foldEngine.stepCounter += 1;
  return { success: false, folded: [], skipped: [{ placeId: 'p1', reason: 'injected failure' }], message: 'No progress.' };
};
const result = handleBatchPlaceFold();
if (!result || result.success || graph() !== before || foldEngine.stepCounter !== 0) {
  throw new Error('Production batch failure did not restore graph and editing context');
}
if (!viewerActionHistory.canRedo || viewerActionHistory.canUndo) {
  throw new Error('Failed production batch cleared or advanced Redo');
}
"""
        result = self.run_node(_setup_live_fold_test_harness(net_literal, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_function_call_expansion_and_collapse_are_undoable(self):
        net_literal = """{
  places: [{ id: 'p_in', label: 'in', initial_tokens: 1 }, { id: 'p_out', label: 'out' }, { id: 'p_error', label: 'error' }],
  transitions: [
    { id: 't_call', label: 'helper()' },
    { id: 't_call_error', label: 'exception: helper()', metadata: { exception_alternative: true, exception_alternative_of: 't_call' } }
  ],
  arcs: [
    { source: 'p_in', target: 't_call' }, { source: 't_call', target: 'p_out' },
    { source: 'p_in', target: 't_call_error' }, { source: 't_call_error', target: 'p_error' }
  ]
}"""
        logic = r"""
const call = cy.getElementById('t_call');
call.data('resolved', true);
call.data('resolved_to', 'helper');
call.data('raw_label', 'helper()');
cy.add({
  group: 'nodes',
  data: { id: 't_C7', label: 'Manual fold', raw_label: 'Manual fold', type: 'Opaque Transition', is_opaque: true, tau: 7, metadata: { opaque: true, tau: 7, component_type: 'sequence' } },
  classes: 'transition opaque component',
  position: { x: 321, y: 123 }
});
cy.add([
  { group: 'nodes', data: { id: 'unrelated_start', label: 'start', type: 'Place', initial_tokens: 0 }, classes: 'place' },
  { group: 'nodes', data: { id: 'unrelated_end', label: 'end', type: 'Place', initial_tokens: 0 }, classes: 'place' },
  { group: 'edges', data: { id: 'manual_in', source: 'unrelated_start', target: 't_C7', weight: 4 }, classes: 'arc' },
  { group: 'edges', data: { id: 'manual_out', source: 't_C7', target: 'unrelated_end', weight: 5 }, classes: 'arc' }
]);
cy.getElementById('t_C7').data('custom_name', 'Keep my fold');
cy.getElementById('t_C7').data('metadata', { opaque: true, tau: 7, component_type: 'sequence', user_tag: 'retained' });
cy.viewport({ zoom: 1.7, pan: { x: 91, y: -33 } });
const originalPositions = new Map(cy.nodes().map(node => [node.id(), node.position()]));
layoutShiftHook = function() {
  cy.nodes().forEach(node => node.position({ x: node.position().x + 500, y: node.position().y - 300 }));
};
calleeNetsMap.helper = {
  places: [{ id: 'helper_start', label: 'start' }, { id: 'helper_end', label: 'end' }, { id: 'helper_exception_end', label: 'exception_end' }],
  transitions: [{ id: 'helper_return', label: 'return' }, { id: 'helper_raise', label: 'raise' }],
  arcs: [
    { source: 'helper_start', target: 'helper_return' }, { source: 'helper_return', target: 'helper_end' },
    { source: 'helper_start', target: 'helper_raise' }, { source: 'helper_raise', target: 'helper_exception_end' }
  ]
};
cy.getElementById('t_call').emit('tap');
if (!expandedNodes.has('t_call') || viewerActionHistory.undoStack.length !== 1) {
  throw new Error('Production resolved-call tap did not record expansion');
}
['p_in', 'p_out', 'p_error'].forEach(id => {
  const expected = originalPositions.get(id);
  const actual = cy.getElementById(id).position();
  if (actual.x !== expected.x || actual.y !== expected.y) throw new Error('Expansion moved an unrelated caller place: ' + id);
});
const originalCallPosition = originalPositions.get('t_call');
if (cy.getElementById('t_call').position().x !== originalCallPosition.x || cy.getElementById('t_call').position().y !== originalCallPosition.y) {
  throw new Error('Expanded call container did not retain its original position: ' + JSON.stringify({ expected: originalCallPosition, actual: cy.getElementById('t_call').position() }));
}
if (cy.getElementById('t_C7').data('tau') !== 7 || cy.getElementById('t_C7').position().x !== 321 ||
    cy.getElementById('t_C7').data('custom_name') !== 'Keep my fold' ||
    cy.getElementById('t_C7').data('metadata').user_tag !== 'retained' ||
    cy.getElementById('manual_in').data('weight') !== 4 || cy.getElementById('manual_out').data('weight') !== 5) {
  throw new Error('Expansion changed an unrelated fold, its name, metadata, position, or weighted arcs');
}
if (cy.zoom() !== 1.7 || cy.pan().x !== 91 || cy.pan().y !== -33) throw new Error('Expansion changed the current camera');
if (cy.getElementById('t_call__helper_return').length !== 1 || cy.getElementById('t_call__helper_raise').length !== 1) {
  throw new Error('Production call expansion did not retain both callee outcome transitions');
}
if (!cy.edges().some(edge => edge.source().id() === 't_call__helper_return' && edge.target().id() === 'p_out')) {
  throw new Error('Normal completion did not reach the caller continuation');
}
if (!cy.edges().some(edge => edge.source().id() === 't_call__helper_raise' && edge.target().id() === 'p_error')) {
  throw new Error('Exceptional completion did not reach the caller handler');
}
if (cy.getElementById('t_call_error').length || cy.getElementById('t_call').data('tau') !== 0) {
  throw new Error('Concrete exceptional completion did not replace the opaque alternative or zero its presentation container');
}
const pnmlExporter = require('./code2petri/viewer/engine/pnml_exporter.js');
const pnml = pnmlExporter.serializeToPnml(cy, 'Outcome paths');
if (!pnml.includes('id="t_call__helper_return"') || !pnml.includes('id="t_call__helper_raise"') || pnml.includes('id="t_call"')) {
  throw new Error('PNML did not preserve expanded outcome transitions while omitting the presentation container');
}
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const serializedRefoldSession = serializeFoldStateSnapshot({
  cy,
  engine: foldEngine,
  document: {
    title: 'Expansion session', sourceFile: 'sample.py', filename: 'sample.py', functionName: '', mode: 'composite',
    originalNet: net, compounds: [], foldSteps: [], calleeNets: calleeNetsMap,
    expandedNodes: Array.from(expandedNodes.entries()), playback: { currentStep: 0, totalSteps: 0 }
  }
});
const session = parseFoldStateSnapshot(serializedRefoldSession);
const savedRestore = JSON.stringify(expandedNodes.get('t_call').restoreElements);
expandedNodes.clear();
session.document.expandedNodes.forEach(entry => expandedNodes.set(entry[0], entry[1]));
if (JSON.stringify(expandedNodes.get('t_call').restoreElements) !== savedRestore) {
  throw new Error('Save/open did not retain call-local collapse restoration data');
}
cy.getElementById('t_C7').data('custom_name', 'Edited while call was expanded');
cy.getElementById('t_C7').data('metadata', { opaque: true, tau: 7, component_type: 'sequence', user_tag: 'later-edit' });
cy.getElementById('t_call').emit('tap');
if (!expandedNodes.has('t_call')) throw new Error('Inspecting an expanded call changed its graph');
hudBtnFoldEntireFunction.click();
if (expandedNodes.has('t_call') || viewerActionHistory.undoStack.length !== 2) {
  throw new Error('Production expanded-call tap did not record collapse');
}
['p_in', 'p_out', 'p_error'].forEach(id => {
  const expected = originalPositions.get(id);
  const actual = cy.getElementById(id).position();
  if (actual.x !== expected.x || actual.y !== expected.y) throw new Error('Collapse moved an unrelated caller place: ' + id);
});
if (cy.getElementById('t_C7').data('custom_name') !== 'Edited while call was expanded' ||
    cy.getElementById('t_C7').data('metadata').user_tag !== 'later-edit' || cy.getElementById('t_C7').position().x !== 321) {
  throw new Error('Collapse discarded an unrelated fold edit or position');
}
if (cy.getElementById('t_call').position().x !== originalCallPosition.x || cy.getElementById('t_call').position().y !== originalCallPosition.y) {
  throw new Error('Collapse moved the call away from its preserved position');
}
if (cy.zoom() !== 1.7 || cy.pan().x !== 91 || cy.pan().y !== -33) throw new Error('Collapse changed the current camera');
if (!viewerActionHistory.undo() || !expandedNodes.has('t_call')) {
  throw new Error('Undo did not restore the expanded function-call state');
}
if (!viewerActionHistory.redo() || expandedNodes.has('t_call')) {
  throw new Error('Redo did not restore the collapsed function-call state');
}
const beforeRestoreCount = viewerActionHistory.undoStack.length;
const savedLocalPositions = new Map(cy.getElementById('t_call').data('function_restoration').elements
  .filter(element => element.group === 'nodes' && element.position)
  .map(element => [element.data.id, element.position]));
cy.getElementById('t_C7').position({ x: 444, y: 222 });
layoutShiftHook = function() { throw new Error('Local restoration ran a global layout'); };
cy.getElementById('t_call').emit('tap');
savedLocalPositions.forEach((position, id) => {
  const node = cy.getElementById(id);
  if (!node.length || node.position().x !== position.x || node.position().y !== position.y) {
    throw new Error('Local restoration changed position of ' + id);
  }
});
if (cy.getElementById('t_C7').position().x !== 444 || cy.getElementById('t_C7').position().y !== 222) {
  throw new Error('Local restoration changed a later unrelated move');
}
if (!expandedNodes.has('t_call') || viewerActionHistory.undoStack.length !== beforeRestoreCount + 1) {
  throw new Error('Refolded call tap did not restore the expansion as one history action');
}
if (!viewerActionHistory.undo() || expandedNodes.has('t_call')) throw new Error('Undo did not refold the restored call');
if (!viewerActionHistory.undo() || !viewerActionHistory.undo() || expandedNodes.has('t_call')) {
  throw new Error('Undo did not restore the original unexpanded call');
}
"""
        script = _setup_live_fold_test_harness(net_literal, logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_fold_entire_function_refolds_two_outcome_call(self):
        net_literal = """{
  places: [{ id: 'p_in', label: 'in', initial_tokens: 1 }, { id: 'p_out', label: 'out' }, { id: 'p_error', label: 'error' }],
  transitions: [
    { id: 't_call', label: 'helper()' },
    { id: 't_call_error', label: 'exception: helper()', metadata: { exception_alternative: true, exception_alternative_of: 't_call' } }
  ],
  arcs: [
    { source: 'p_in', target: 't_call' }, { source: 't_call', target: 'p_out' },
    { source: 'p_in', target: 't_call_error' }, { source: 't_call_error', target: 'p_error' }
  ]
}"""
        logic = _CALL_REFOLD_STYLE_ASSERTIONS_JS + r"""
global.trackScoreState = true;
global.reductionOutcome = 'completed_structured';
global.payload = { final_sm: 3, final_sm_available: true, incomplete_reason: null };
const call = cy.getElementById('t_call');
call.data('resolved', true);
call.data('resolved_to', 'helper');
call.data('raw_label', 'helper()');
const DAGRE_LAYOUT_OPTIONS = { name: 'dagre' };
let simulateLocalFinalLayout = false;
let componentLocalLayoutRuns = 0;
cy.layout = function() {
  return { run: function() {
    if (!simulateLocalFinalLayout) return;
    componentLocalLayoutRuns += 1;
    cy.nodes().forEach(node => {
      const position = node.position();
      node.position({ x: position.x - 250, y: position.y + 800 });
    });
  } };
};
cy.add({
  group: 'nodes', data: { id: 'unrelated', label: 'Separate component', type: 'Place' },
  classes: 'place', position: { x: 222, y: 333 }
});
calleeNetsMap.helper = {
  places: [
    { id: 'helper_start', label: 'start', metadata: { boundary_role: 'source' } },
    { id: 'helper_return_end', label: 'end', metadata: { boundary_role: 'normal_exit' } },
    { id: 'helper_exception_end', label: 'exception_end', metadata: { boundary_role: 'exceptional_exit' } }
  ],
  transitions: [{ id: 'helper_return', label: 'return' }, { id: 'helper_raise', label: 'raise' }],
  arcs: [
    { source: 'helper_start', target: 'helper_return' }, { source: 'helper_return', target: 'helper_return_end' },
    { source: 'helper_start', target: 'helper_raise' }, { source: 'helper_raise', target: 'helper_exception_end' }
  ]
};
call.emit('tap');
if (!expandedNodes.has('t_call')) throw new Error('setup failed to expand the two-outcome call');
const beforeRefold = JSON.stringify(cy.elements().jsons());
if (hudBtnFoldEntireFunction.style.display !== 'block') throw new Error('expanded call did not expose Fold Entire Function');
const actualFoldEntireFunction = handleFoldEntireFunction;
let result = null;
handleFoldEntireFunction = function(node) {
  result = actualFoldEntireFunction(node);
  return result;
};
hudBtnFoldEntireFunction.click();
if (!result || !result.success) throw new Error('Fold Entire Function did not refold an eligible two-outcome call: ' + JSON.stringify(result));
if (result.complete !== true) throw new Error('successful call refolding was conflated with score availability');
if (result.reductionOutcome !== 'incomplete' || result.finalSmAvailable !== false) {
  throw new Error('the Fold Entire Function result conflated graph completion with score availability');
}
if (reductionOutcome !== 'incomplete' || payload.final_sm !== null || payload.final_sm_available !== false) {
  throw new Error('refolded call claimed an unvalidated final SM');
}
if (inspectorSm.textContent !== 'Unavailable') throw new Error('inspector presented a numeric final SM for the refolded call');
if (expandedNodes.has('t_call')) throw new Error('refold left the call marked as expanded');
if (cy.getElementById('t_call').data('is_expansion_container') === true) throw new Error('refold left the presentation container expanded');
if (!cy.getElementById('t_call_error').length) throw new Error('refold lost the exceptional caller alternative');
if (cy.getElementById('t_call').data('tau') !== 2 || cy.getElementById('t_call_error').data('tau') !== 0) {
  throw new Error('the retained accumulated weight was not counted once across alternatives');
}
if (cy.getElementById('t_call__helper_return').length || cy.getElementById('t_call__helper_raise').length) {
  throw new Error('refold left callee outcome transitions exposed');
}
assertRefoldedCallPresentation(cy, 't_call');
if (viewerActionHistory.undoStack.length !== 2) throw new Error('expansion and refolding were not each one history gesture');
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const serializedRefoldSession = serializeFoldStateSnapshot({
  cy, engine: foldEngine,
  document: {
    title: 'Refolded call', sourceFile: 'sample.py', filename: 'sample.py', functionName: '', mode: 'composite',
    originalNet: net, compounds: [], foldSteps: [], calleeNets: calleeNetsMap,
    expandedNodes: Array.from(expandedNodes.entries()), playback: { currentStep: 0, totalSteps: 0 },
    reductionOutcome: reductionOutcome, finalSm: null, finalSmAvailable: false,
    accumulatedReductionWeight: foldEngine.calculateSMScore(), incompleteReason: payload.incomplete_reason
  }
});
const session = parseFoldStateSnapshot(serializedRefoldSession);
const reopenedCy = cytoscape({
  headless: true,
  styleEnabled: true,
  style: generatedViewerStyles,
  elements: session.elements
});
assertRefoldedCallPresentation(reopenedCy, 't_call');
reopenedCy.destroy();
const savedCall = session.elements.find(element => element.group === 'nodes' && element.data.id === 't_call');
if (!savedCall || !savedCall.data.function_restoration || !savedCall.data.function_restoration.elements.length) {
  throw new Error('save/open did not retain call-local restoration data');
}
if (session.document.reductionOutcome !== 'incomplete' || session.document.finalSm !== null) {
  throw new Error('save/open claimed a final score for the refolded multi-exit call');
}
const malformedRefoldSession = JSON.parse(JSON.stringify(serializedRefoldSession));
malformedRefoldSession.elements.find(element => element.group === 'nodes' && element.data.id === 't_call')
  .data.function_restoration.version = 2;
let malformedRefoldRejected = false;
try { parseFoldStateSnapshot(malformedRefoldSession); }
catch (error) { malformedRefoldRejected = /function_restoration/.test(error.message); }
if (!malformedRefoldRejected) throw new Error('session parser accepted an unsupported call-restoration version');
const pnmlExporter = require('./code2petri/viewer/engine/pnml_exporter.js');
const pnml = pnmlExporter.serializeToPnml(cy, 'Refolded call', {
  includeTools: true,
  reductionOutcome: reductionOutcome,
  finalSmAvailable: false,
  accumulatedReductionWeight: foldEngine.calculateSMScore(),
  incompleteReason: payload.incomplete_reason
});
if (!pnml.includes('id="t_call"') || !pnml.includes('id="t_call_error"') ||
    pnml.includes('t_call__helper_return') || pnml.includes('t_call__helper_raise')) {
  throw new Error('PNML did not export the opaque call and both separate caller outcomes');
}
if (!pnml.includes('name="final_sm_available" value="false"') || pnml.includes('name="final_sm" value=')) {
  throw new Error('PNML claimed a final SM for the refolded multi-outcome call');
}
btnExportPnml.click();
if (!lastCreatedBlob || !lastCreatedBlob.content.includes('id="t_call"') ||
    !lastCreatedBlob.content.includes('id="t_call_error"') ||
    !lastCreatedBlob.content.includes('name="final_sm_available" value="false"') ||
    lastCreatedBlob.content.includes('name="final_sm" value=')) {
  throw new Error('the production export action did not export the live refolded graph with unavailable score metadata');
}
const laterUnrelatedPosition = { x: 654, y: 987 };
cy.getElementById('unrelated').position(laterUnrelatedPosition);
const expectedUnfoldElements = JSON.parse(beforeRefold);
expectedUnfoldElements.find(element => element.data.id === 'unrelated').position = laterUnrelatedPosition;
const savedLocalPositions = new Map(expectedUnfoldElements
  .filter(element => element.group === 'nodes')
  .map(element => [element.data.id, element.position]));
layoutShiftHook = function() {
  cy.nodes().forEach(node => {
    const position = node.position();
    node.position({ x: position.x + 500, y: position.y - 300 });
  });
};
simulateLocalFinalLayout = true;
if (!handleRightClickUnfold(cy.getElementById('t_call'))) throw new Error('Component-Local Unfold could not restore the refolded call');
const restoredElements = cy.elements().jsons();
if (JSON.stringify(restoredElements) !== JSON.stringify(expectedUnfoldElements)) {
  throw new Error('local Unfold moved restored or unrelated nodes during layout');
}
savedLocalPositions.forEach((expected, id) => {
  const actual = cy.getElementById(id).position();
  if (!expected || actual.x !== expected.x || actual.y !== expected.y) {
    throw new Error('local Unfold changed the saved position of ' + id);
  }
});
const unrelatedPosition = cy.getElementById('unrelated').position();
if (unrelatedPosition.x !== laterUnrelatedPosition.x || unrelatedPosition.y !== laterUnrelatedPosition.y) {
  throw new Error('local Unfold changed an unrelated node position made later in the session');
}
if (componentLocalLayoutRuns !== 0) throw new Error('Component-Local Unfold ran a graph-wide layout for function restoration');
if (!viewerActionHistory.undo() || expandedNodes.has('t_call')) throw new Error('Undo did not restore the refolded call');
if (!viewerActionHistory.redo() || !expandedNodes.has('t_call')) throw new Error('Redo did not restore local Unfold from the recorded state');
"""
        script = _setup_live_fold_test_harness(
            net_literal,
            logic,
            cytoscape_style_js=_generated_viewer_stylesheet_js(),
        )
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_local_unfold_preserves_newer_incomplete_score_state(self):
        net_literal = """{
  places: [{ id: 'p_in', label: 'in', initial_tokens: 1 }, { id: 'p_out', label: 'out' }, { id: 'p_error', label: 'error' }],
  transitions: [
    { id: 't_call', label: 'helper()' },
    { id: 't_call_error', label: 'exception: helper()', metadata: { exception_alternative: true, exception_alternative_of: 't_call' } }
  ],
  arcs: [
    { source: 'p_in', target: 't_call' }, { source: 't_call', target: 'p_out' },
    { source: 'p_in', target: 't_call_error' }, { source: 't_call_error', target: 'p_error' }
  ]
}"""
        logic = r"""
global.trackScoreState = true;
global.reductionOutcome = 'completed_structured';
global.payload = { final_sm: 3, final_sm_available: true, incomplete_reason: null };
const call = cy.getElementById('t_call');
call.data('resolved', true);
call.data('resolved_to', 'helper');
call.data('raw_label', 'helper()');
calleeNetsMap.helper = {
  places: [
    { id: 'helper_start', label: 'start', metadata: { boundary_role: 'source' } },
    { id: 'helper_return_end', label: 'end', metadata: { boundary_role: 'normal_exit' } },
    { id: 'helper_exception_end', label: 'exception_end', metadata: { boundary_role: 'exceptional_exit' } }
  ],
  transitions: [{ id: 'helper_return', label: 'return' }, { id: 'helper_raise', label: 'raise' }],
  arcs: [
    { source: 'helper_start', target: 'helper_return' }, { source: 'helper_return', target: 'helper_return_end' },
    { source: 'helper_start', target: 'helper_raise' }, { source: 'helper_raise', target: 'helper_exception_end' }
  ]
};
call.emit('tap');
if (!expandedNodes.has('t_call')) throw new Error('setup failed to expand the two-outcome call');
const actualFoldEntireFunction = handleFoldEntireFunction;
let foldResult = null;
handleFoldEntireFunction = function(node) {
  foldResult = actualFoldEntireFunction(node);
  return foldResult;
};
hudBtnFoldEntireFunction.click();
if (!foldResult || !foldResult.success || reductionOutcome !== 'incomplete' ||
    payload.final_sm !== null || payload.final_sm_available !== false) {
  throw new Error('the production call refold did not establish the later incomplete document state');
}
const laterIncompleteReason = payload.incomplete_reason;
const callNode = cy.getElementById('t_call');
const restoration = JSON.parse(JSON.stringify(callNode.data('function_restoration')));
const savedDocumentAnalysis = Object.prototype.hasOwnProperty.call(restoration, 'analysis');
restoration.analysis = {
  reductionOutcome: 'completed_structured', incompleteReason: null, finalSm: 3, finalSmAvailable: true
};
callNode.data('function_restoration', restoration);
if (!handleRightClickUnfold(callNode)) throw new Error('production Component-Local Unfold failed');
if (reductionOutcome !== 'incomplete' || payload.reduction_outcome !== 'incomplete' ||
    payload.final_sm !== null || payload.final_sm_available !== false ||
    payload.incomplete_reason !== laterIncompleteReason) {
  throw new Error('local Unfold reverted the current document-wide incomplete analysis state');
}
if (savedDocumentAnalysis) throw new Error('call-local restoration persisted document-wide analysis state');
"""
        result = self.run_node(_setup_live_fold_test_harness(net_literal, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_fold_entire_function_refolds_backend_inlined_occurrence(self):
        net_literal = """{
  compounds: [{
    id: 'compound_helper', label: 'helper()', function_name: 'helper', parent: null,
    call_refolding: {
      version: 1,
      call_transition: { id: 't_call', label: 'helper()', metadata: { resolved: true, resolved_to: 'helper' }, resolved: true, resolved_to: 'helper' },
      exception_transitions: [{ id: 't_call_error', label: 'exception: helper()', metadata: { exception_alternative: true, exception_alternative_of: 't_call' } }],
      call_input_arcs: [{ source: 'p_in', target: 't_call', weight: 1 }],
      call_output_arcs: [{ source: 't_call', target: 'p_out', weight: 1 }],
      exception_input_arcs: [{ source: 'p_in', target: 't_call_error', weight: 1 }],
      exception_output_arcs: [{ source: 't_call_error', target: 'p_error', weight: 1 }]
    }
  }],
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 }, { id: 'p_out', label: 'out' },
    { id: 'p_error', label: 'error' }, { id: 'p_helper', label: 'helper state', parent: 'compound_helper' }
  ],
  transitions: [
    { id: 't_helper_return', label: 'return', parent: 'compound_helper' },
    { id: 't_helper_raise', label: 'raise', parent: 'compound_helper' }
  ],
  arcs: [
    { source: 'p_in', target: 't_helper_return' }, { source: 't_helper_return', target: 'p_out' },
    { source: 'p_in', target: 't_helper_raise' }, { source: 't_helper_raise', target: 'p_error' }
  ]
}"""
        logic = _CALL_REFOLD_STYLE_ASSERTIONS_JS + r"""
function normalizedGraph() {
  return JSON.stringify(cy.elements().jsons().map(element => {
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    return copy;
  }).sort((left, right) => left.data.id.localeCompare(right.data.id)));
}
global.trackScoreState = true;
global.reductionOutcome = 'completed_structured';
global.payload = { final_sm: 2, final_sm_available: true, incomplete_reason: null };
const beforeRefold = normalizedGraph();
const backendCompound = cy.getElementById('compound_helper');
if (!backendCompound.data('call_refolding')) throw new Error('compound call restoration metadata did not reach the viewer');
backendCompound.emit('tap');
if (hudBtnFoldEntireFunction.style.display !== 'block') throw new Error('inlined call did not expose Fold Entire Function');
const actualFoldEntireFunction = handleFoldEntireFunction;
let result = null;
handleFoldEntireFunction = function(node) {
  result = actualFoldEntireFunction(node);
  return result;
};
hudBtnFoldEntireFunction.click();
if (!result || !result.success || result.complete !== true || result.reductionOutcome !== 'incomplete' || result.finalSmAvailable !== false) {
  throw new Error('backend inlined occurrence did not refold with separate score status: ' + JSON.stringify(result));
}
if (cy.getElementById('compound_helper').length || cy.getElementById('p_helper').length ||
    cy.getElementById('t_helper_return').length || cy.getElementById('t_helper_raise').length) {
  throw new Error('backend refold retained the inlined callee subnet');
}
if (!cy.getElementById('t_call').length || !cy.getElementById('t_call_error').length) {
  throw new Error('backend refold did not restore both call alternatives');
}
if (!cy.edges().some(edge => edge.source().id() === 't_call' && edge.target().id() === 'p_out') ||
    !cy.edges().some(edge => edge.source().id() === 't_call_error' && edge.target().id() === 'p_error')) {
  throw new Error('backend refold lost the original normal or exception destination');
}
if (reductionOutcome !== 'incomplete' || payload.final_sm !== null || payload.final_sm_available !== false) {
  throw new Error('backend multi-outcome call claimed an unvalidated final SM');
}
assertRefoldedCallPresentation(cy, 't_call');
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const backendSession = parseFoldStateSnapshot(serializeFoldStateSnapshot({
  cy, engine: foldEngine,
  document: {
    title: 'Backend refolded call', sourceFile: 'sample.py', filename: 'sample.py', functionName: '', mode: 'composite',
    originalNet: net, compounds: net.compounds, foldSteps: [], calleeNets: {},
    expandedNodes: Array.from(expandedNodes.entries()), playback: { currentStep: 0, totalSteps: 0 },
    reductionOutcome: reductionOutcome, finalSm: null, finalSmAvailable: false,
    accumulatedReductionWeight: foldEngine.calculateSMScore(), incompleteReason: payload.incomplete_reason
  }
}));
if (backendSession.elements.find(element => element.data.id === 't_call').data.function_restoration.elements
    .find(element => element.data.id === 'compound_helper').data.call_refolding.version !== 1) {
  throw new Error('backend call provenance did not survive a session snapshot');
}
const reopenedCy = cytoscape({
  headless: true,
  styleEnabled: true,
  style: generatedViewerStyles,
  elements: backendSession.elements
});
assertRefoldedCallPresentation(reopenedCy, 't_call');
reopenedCy.destroy();
if (!handleRightClickUnfold(cy.getElementById('t_call'))) throw new Error('backend refold could not be locally unfolded');
if (normalizedGraph() !== beforeRefold) throw new Error('backend local Unfold did not restore the exact inlined graph');
"""
        script = _setup_live_fold_test_harness(
            net_literal,
            logic,
            cytoscape_style_js=_generated_viewer_stylesheet_js(),
        )
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_repeated_backend_refold_removes_its_generated_components(self):
        net_literal = """{
  compounds: [
    {
      id: 'compound_helper', label: 'helper()', function_name: 'helper', parent: null,
      call_refolding: {
        version: 1,
        call_transition: { id: 't_call', label: 'helper()', metadata: { resolved: true, resolved_to: 'helper' }, resolved: true, resolved_to: 'helper' },
        exception_transitions: [{ id: 't_call_error', label: 'exception: helper()', metadata: { exception_alternative: true, exception_alternative_of: 't_call' } }],
        call_input_arcs: [{ source: 'p_in', target: 't_call', weight: 1 }],
        call_output_arcs: [{ source: 't_call', target: 'p_out', weight: 1 }],
        exception_input_arcs: [{ source: 'p_in', target: 't_call_error', weight: 1 }],
        exception_output_arcs: [{ source: 't_call_error', target: 'p_error', weight: 1 }]
      }
    },
    { id: 'compound_sibling', label: 'sibling()', function_name: 'sibling', parent: null }
  ],
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 }, { id: 'p_middle', label: 'middle', parent: 'compound_helper' },
    { id: 'p_auto_middle', label: 'auto middle', parent: 'compound_helper' },
    { id: 'p_branch', label: 'branch', parent: 'compound_helper' }, { id: 'p_out', label: 'out' },
    { id: 'p_error', label: 'error' }, { id: 'p_sibling_in', label: 'sibling in', parent: 'compound_sibling' },
    { id: 'p_sibling_out', label: 'sibling out', parent: 'compound_sibling' }
  ],
  transitions: [
    { id: 't_helper_prepare', label: 'prepare', parent: 'compound_helper' },
    { id: 't_helper_manual_next', label: 'manual next', parent: 'compound_helper' },
    { id: 't_helper_auto_next', label: 'automatic next', parent: 'compound_helper' },
    { id: 't_helper_return', label: 'return', parent: 'compound_helper' },
    { id: 't_helper_raise', label: 'raise', parent: 'compound_helper' },
    { id: 'c_sibling_manual', label: 'sibling manual fold', parent: 'compound_sibling', tau: 7, omega: 0, component_type: 'Sequence', is_opaque: true }
  ],
  arcs: [
    { source: 'p_in', target: 't_helper_prepare' }, { source: 't_helper_prepare', target: 'p_middle' },
    { source: 'p_middle', target: 't_helper_manual_next' }, { source: 't_helper_manual_next', target: 'p_auto_middle' },
    { source: 'p_auto_middle', target: 't_helper_auto_next' }, { source: 't_helper_auto_next', target: 'p_branch' },
    { source: 'p_branch', target: 't_helper_return' }, { source: 't_helper_return', target: 'p_out' },
    { source: 'p_branch', target: 't_helper_raise' }, { source: 't_helper_raise', target: 'p_error' },
    { source: 'p_sibling_in', target: 'c_sibling_manual' }, { source: 'c_sibling_manual', target: 'p_sibling_out' }
  ]
}"""
        logic = r"""
function normalizedGraph() {
  return JSON.stringify(cy.elements().jsons().map(element => {
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    return copy;
  }).sort((left, right) => left.data.id.localeCompare(right.data.id)));
}
global.trackScoreState = true;
global.reductionOutcome = 'completed_structured';
global.payload = { final_sm: 2, final_sm_available: true, incomplete_reason: null };
if (!handleFoldReduction(cy.getElementById('p_middle'), null)) {
  throw new Error('setup failed to create a prior manual reduction inside the selected function');
}
if (!cy.getElementById('c_01').length) throw new Error('prior manual reduction was not retained in the function');
const initialGraph = normalizedGraph();
const siblingBefore = JSON.stringify(cy.getElementById('compound_sibling').jsons());
let refoldScore = null;
for (let cycle = 0; cycle < 3; cycle += 1) {
  const compound = cy.getElementById('compound_helper');
  if (!compound.length) throw new Error('Unfold did not restore the backend function compound');
  compound.emit('tap');
  if (hudBtnFoldEntireFunction.style.display !== 'block') throw new Error('backend function did not expose Fold Entire Function');
  const originalHandler = handleFoldEntireFunction;
  let result = null;
  handleFoldEntireFunction = function(node) {
    result = originalHandler(node);
    return result;
  };
  hudBtnFoldEntireFunction.click();
  if (!result || !result.success || !Array.isArray(result.folded) || result.folded.length === 0) {
    throw new Error('Fold Entire Function did not perform an eligible reduction in cycle ' + (cycle + 1));
  }
  if (!result.folded.some(step => step.foldType === 'sequence')) {
    throw new Error('the helper sequence was not reduced before Call Refolding');
  }
  const generatedIds = result.folded.map(step => step.componentId).filter(Boolean);
  generatedIds.forEach(id => {
    if (cy.getElementById(id).length) throw new Error('Fold left its newly generated reduction component live: ' + id);
  });
  if (cy.getElementById('compound_helper').length || cy.getElementById('p_middle').length ||
      cy.getElementById('p_auto_middle').length || cy.getElementById('p_branch').length ||
      cy.getElementById('c_01').length || cy.getElementById('t_helper_prepare').length ||
      cy.getElementById('t_helper_manual_next').length || cy.getElementById('t_helper_auto_next').length ||
      cy.getElementById('t_helper_return').length ||
      cy.getElementById('t_helper_raise').length) {
    throw new Error('Fold left part of the inlined function live after restoring its call');
  }
  if (!cy.getElementById('t_call').length || !cy.getElementById('t_call_error').length) {
    throw new Error('Fold did not restore the opaque call and its exception alternative');
  }
  if (cy.getElementById('t_call').data('tau') !== 5 || cy.getElementById('t_call_error').data('tau') !== 0) {
    throw new Error('Call Refolding did not retain the pre-existing manual and automatic contributions exactly once');
  }
  const callerOutgoing = cy.edges().filter(edge => edge.source().id() === 'p_in')
    .map(edge => edge.target().id()).sort();
  if (JSON.stringify(callerOutgoing) !== JSON.stringify(['t_call', 't_call_error'])) {
    throw new Error('Fold left duplicate or incorrect caller routes: ' + JSON.stringify(callerOutgoing));
  }
  if (!cy.getElementById('c_sibling_manual').length ||
      JSON.stringify(cy.getElementById('compound_sibling').jsons()) !== siblingBefore) {
    throw new Error('Fold changed an unrelated sibling manual component');
  }
  if (reductionOutcome !== 'incomplete' || payload.final_sm !== null || payload.final_sm_available !== false) {
    throw new Error('multi-outcome Call Refolding claimed an unvalidated final SM');
  }
  const scoreAfterFold = foldEngine.calculateSMScore();
  if (refoldScore !== null && scoreAfterFold !== refoldScore) {
    throw new Error('equivalent refold cycle inflated accumulated weight from ' + refoldScore + ' to ' + scoreAfterFold);
  }
  refoldScore = scoreAfterFold;
  if (!handleRightClickUnfold(cy.getElementById('t_call'))) throw new Error('Component-Local Unfold failed after cycle ' + (cycle + 1));
  if (!cy.getElementById('c_01').length) throw new Error('Component-Local Unfold did not restore the prior manual fold');
  if (normalizedGraph() !== initialGraph) throw new Error('Component-Local Unfold did not restore the exact pre-action graph after cycle ' + (cycle + 1));
}
"""
        result = self.run_node(_setup_live_fold_test_harness(net_literal, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_repeated_browser_refold_removes_its_generated_components(self):
        net_literal = """{
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 }, { id: 'p_out', label: 'out' },
    { id: 'p_error', label: 'error' }
  ],
  transitions: [
    { id: 't_call', label: 'helper()' },
    { id: 't_call_error', label: 'exception: helper()', metadata: { exception_alternative: true, exception_alternative_of: 't_call' } }
  ],
  arcs: [
    { source: 'p_in', target: 't_call' }, { source: 't_call', target: 'p_out' },
    { source: 'p_in', target: 't_call_error' }, { source: 't_call_error', target: 'p_error' }
  ]
}"""
        logic = r"""
function normalizedGraph() {
  return JSON.stringify(cy.elements().jsons().map(element => {
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    return copy;
  }).sort((left, right) => left.data.id.localeCompare(right.data.id)));
}
global.trackScoreState = true;
global.reductionOutcome = 'completed_structured';
global.payload = { final_sm: 2, final_sm_available: true, incomplete_reason: null };
const call = cy.getElementById('t_call');
call.data('resolved', true);
call.data('resolved_to', 'helper');
call.data('raw_label', 'helper()');
calleeNetsMap.helper = {
  places: [
    { id: 'helper_start', label: 'start', metadata: { boundary_role: 'source' } },
    { id: 'helper_middle', label: 'middle' }, { id: 'helper_auto_middle', label: 'auto middle' },
    { id: 'helper_branch', label: 'branch' },
    { id: 'helper_normal_end', label: 'normal end', metadata: { boundary_role: 'normal_exit' } },
    { id: 'helper_error_end', label: 'exception end', metadata: { boundary_role: 'exceptional_exit' } }
  ],
  transitions: [
    { id: 'helper_prepare', label: 'prepare' }, { id: 'helper_manual_next', label: 'manual next' },
    { id: 'helper_auto_next', label: 'automatic next' },
    { id: 'helper_return', label: 'return' }, { id: 'helper_raise', label: 'raise' }
  ],
  arcs: [
    { source: 'helper_start', target: 'helper_prepare' }, { source: 'helper_prepare', target: 'helper_middle' },
    { source: 'helper_middle', target: 'helper_manual_next' }, { source: 'helper_manual_next', target: 'helper_auto_middle' },
    { source: 'helper_auto_middle', target: 'helper_auto_next' }, { source: 'helper_auto_next', target: 'helper_branch' },
    { source: 'helper_branch', target: 'helper_return' }, { source: 'helper_return', target: 'helper_normal_end' },
    { source: 'helper_branch', target: 'helper_raise' }, { source: 'helper_raise', target: 'helper_error_end' }
  ]
};
call.emit('tap');
if (!expandedNodes.has('t_call')) throw new Error('the resolved call did not expand through the production handler');
if (!handleFoldReduction(cy.getElementById('t_call__helper_middle'), null)) {
  throw new Error('setup failed to create a prior manual reduction inside the expanded call');
}
if (!cy.getElementById('c_01').length) throw new Error('prior browser manual reduction was not retained in the call');
openInspector(cy.getElementById('t_call'));
const expandedGraphBeforeFunctionFold = normalizedGraph();
let refoldScore = null;
for (let cycle = 0; cycle < 3; cycle += 1) {
  if (cycle > 0) openInspector(cy.getElementById('t_call'));
  if (hudBtnFoldEntireFunction.style.display !== 'block') throw new Error('expanded call did not expose Fold Entire Function');
  const originalHandler = handleFoldEntireFunction;
  let result = null;
  handleFoldEntireFunction = function(node) {
    result = originalHandler(node);
    return result;
  };
  hudBtnFoldEntireFunction.click();
  if (!result || !result.success || !result.folded.some(step => step.foldType === 'sequence')) {
    throw new Error('Fold did not reduce the call subnet before refolding in cycle ' + (cycle + 1));
  }
  const generatedIds = result.folded.map(step => step.componentId).filter(Boolean);
  if (generatedIds.includes('c_01')) throw new Error('automatic refold reused the pre-existing manual component');
  generatedIds.forEach(id => {
    if (cy.getElementById(id).length) throw new Error('browser Call Refolding left generated reduction component live: ' + id);
  });
  if (cy.getElementById('c_01').length) throw new Error('Call Refolding left a prior manual function component visible');
  if (cy.getElementById('t_call').data('tau') !== 5 || cy.getElementById('t_call_error').data('tau') !== 0) {
    throw new Error('browser Call Refolding did not retain the prior manual and automatic contributions exactly once');
  }
  const callerOutgoing = cy.edges().filter(edge => edge.source().id() === 'p_in')
    .map(edge => edge.target().id()).sort();
  if (JSON.stringify(callerOutgoing) !== JSON.stringify(['t_call', 't_call_error'])) {
    throw new Error('browser Call Refolding left duplicate or incorrect caller routes: ' + JSON.stringify(callerOutgoing));
  }
  if (reductionOutcome !== 'incomplete' || payload.final_sm !== null || payload.final_sm_available !== false) {
    throw new Error('browser multi-outcome Call Refolding claimed an unvalidated final SM');
  }
  const scoreAfterFold = foldEngine.calculateSMScore();
  if (refoldScore !== null && scoreAfterFold !== refoldScore) {
    throw new Error('browser refold cycle inflated accumulated weight from ' + refoldScore + ' to ' + scoreAfterFold);
  }
  refoldScore = scoreAfterFold;
  if (!handleRightClickUnfold(cy.getElementById('t_call'))) throw new Error('browser Component-Local Unfold failed after cycle ' + (cycle + 1));
  if (!expandedNodes.has('t_call')) throw new Error('browser Component-Local Unfold did not restore the expanded occurrence');
  if (normalizedGraph() !== expandedGraphBeforeFunctionFold) {
    throw new Error('browser Component-Local Unfold did not restore the exact function state including its prior manual fold');
  }
  if (!cy.getElementById('c_01').length) throw new Error('browser Component-Local Unfold did not restore its prior manual fold');
  const restoredIds = new Set(cy.nodes().map(node => node.id()));
  generatedIds.forEach(id => {
    if (restoredIds.has(id)) throw new Error('browser Component-Local Unfold restored an action-created component: ' + id);
  });
}
"""
        result = self.run_node(_setup_live_fold_test_harness(net_literal, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_exception_only_call_has_no_normal_route(self):
        net_literal = """{
  places: [{ id: 'before', label: 'before' }, { id: 'after', label: 'after' }, { id: 'error', label: 'error' }],
  transitions: [
    { id: 'call', label: 'fails()' },
    { id: 'call_error', label: 'exception: fails()', metadata: { exception_alternative: true, exception_alternative_of: 'call' } }
  ],
  arcs: [
    { source: 'before', target: 'call' }, { source: 'call', target: 'after' },
    { source: 'before', target: 'call_error' }, { source: 'call_error', target: 'error' }
  ]
}"""
        logic = r"""
const call = cy.getElementById('call');
call.data('resolved', true);
call.data('resolved_to', 'fails');
call.data('raw_label', 'fails()');
calleeNetsMap.fails = {
  places: [{ id: 'start', label: 'start' }, { id: 'unused_normal', label: 'end' }, { id: 'failure', label: 'exception_end' }],
  transitions: [{ id: 'raise', label: 'raise' }],
  arcs: [{ source: 'start', target: 'raise' }, { source: 'raise', target: 'failure' }]
};
cy.getElementById('call').emit('tap');
if (!expandedNodes.has('call')) throw new Error('Production tap did not expand exception-only callee');
if (!cy.edges().some(edge => edge.source().id() === 'call__raise' && edge.target().id() === 'error')) {
  throw new Error('Exception-only callee did not reach its caller exception destination');
}
if (cy.edges().some(edge => edge.source().id() === 'call__raise' && edge.target().id() === 'after')) {
  throw new Error('Unused normal-end placeholder invented a normal return');
}
if (cy.getElementById('call_error').length) throw new Error('Explicit exceptional callee exit retained the paired opaque alternative');
"""
        script = _setup_live_fold_test_harness(net_literal, logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_normal_only_call_retains_bounded_exception_alternative(self):
        net_literal = """{
  places: [{ id: 'before', label: 'before' }, { id: 'after', label: 'after' }, { id: 'error', label: 'error' }],
  transitions: [
    { id: 'call', label: 'returns()' },
    { id: 'call_error', label: 'exception: returns()', metadata: { exception_alternative: true, exception_alternative_of: 'call', tau: 3 } }
  ],
  arcs: [
    { source: 'before', target: 'call' }, { source: 'call', target: 'after' },
    { source: 'before', target: 'call_error' }, { source: 'call_error', target: 'error', weight: 2 }
  ]
}"""
        logic = r"""
const call = cy.getElementById('call');
call.data('resolved', true);
call.data('resolved_to', 'returns');
call.data('raw_label', 'returns()');
calleeNetsMap.returns = {
  places: [{ id: 'start', label: 'start' }, { id: 'end', label: 'end' }],
  transitions: [{ id: 'return', label: 'return' }],
  arcs: [{ source: 'start', target: 'return' }, { source: 'return', target: 'end' }]
};
cy.getElementById('call').emit('tap');
if (!expandedNodes.has('call')) throw new Error('Production tap did not expand normal-only callee');
if (!cy.edges().some(edge => edge.source().id() === 'call__return' && edge.target().id() === 'after')) {
  throw new Error('Normal-only callee did not reach caller continuation');
}
if (!cy.getElementById('call_error').length) throw new Error('Missing explicit exceptional exit discarded bounded opaque-call exception behavior');
function exceptionRoute() {
  const alternative = cy.getElementById('call_error');
  if (!alternative.length) throw new Error('Missing bounded exception during refold lifecycle');
  return alternative.connectedEdges().map(edge => edge.data()).sort((a,b) => a.id.localeCompare(b.id));
}
const expandedRoute = JSON.stringify(exceptionRoute());
const expandedWeight = foldEngine.calculateSMScore();
cy.getElementById('call').emit('tap');
hudBtnFoldEntireFunction.click();
if (cy.getElementById('call').data('tau') !== 4 || cy.getElementById('call_error').data('tau') !== 0 ||
    foldEngine.calculateSMScore() !== expandedWeight || JSON.stringify(exceptionRoute()) !== expandedRoute) {
  throw new Error('Refold did not preserve the bounded route and count its contribution once');
}
cy.getElementById('call').emit('tap');
if (!expandedNodes.has('call') || cy.getElementById('call_error').data('tau') !== 3 ||
    cy.getElementById('call_error').data('metadata').call_refolded_alternative !== undefined ||
    foldEngine.calculateSMScore() !== expandedWeight || JSON.stringify(exceptionRoute()) !== expandedRoute) {
  throw new Error('Unfold did not restore the browser-expanded bounded alternative exactly');
}
"""
        script = _setup_live_fold_test_harness(net_literal, logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_draw_frame_bounded_route_survives_legacy_and_fresh_refolding(self):
        from tests.test_interactive_expansion import _production_session_action_harness_js

        fixture_path = (
            Path(__file__).resolve().parents[1] / ".scratch" / "code2petri" / "examples"
            / "exception_fold_demo_global_20261117_session_save.json"
        )
        snapshot_text = fixture_path.read_text(encoding="utf-8")
        original_net = json.loads(snapshot_text)["document"]["originalNet"]
        logic = r"""
const originalSave = __SAVED_JSON__;
function open(text) {
  savedSessionText = text;
  btnOpenSession.click();
  inputOpenSession.listeners.change();
}
function tap(id) {
  const target = cy.getElementById(id);
  if (!target.length) throw new Error('Missing viewer element ' + id);
  target.emit('tap');
}
function assertDrawFrame(normal, callTau) {
  const failure = cy.getElementById('t6__exception');
  const success = cy.getElementById(normal);
  const choices = [
    [success, 'p3', callTau],
    [failure, 'p4', normal === 't6' ? 0 : 1]
  ];
  for (const [transition, destination, tau] of choices) {
    const incoming = transition.incomers('edge');
    const outgoing = transition.outgoers('edge');
    if (!transition.length || transition.data('tau') !== tau ||
        incoming.length !== 1 || incoming.source().id() !== 'p6' || incoming.data('weight') !== 1 ||
        outgoing.length !== 1 || outgoing.target().id() !== destination || outgoing.data('weight') !== 1) {
      throw new Error('A single token at p6 must enable the intended separate route to ' + destination);
    }
  }
}
const interior = 'inline_draw_frame__t1';
assertDrawFrame(interior, 1);
const originalEdgeIds = cy.getElementById('t6__exception').connectedEdges().map(e => e.id()).sort().join();
tap('compound_draw_frame');
hudBtnFoldEntireFunction.click();
assertDrawFrame('t6', 2);
btnSaveSession.click();
open(lastCreatedBlob.content);
const outsidePlace = cy.getElementById('p4');
outsidePlace.position({ x: outsidePlace.position('x') + 55, y: outsidePlace.position('y') });
const laterPosition = JSON.stringify(outsidePlace.position());
tap('t6');
assertDrawFrame(interior, 1);
if (cy.getElementById('t6__exception').connectedEdges().map(e => e.id()).sort().join() !== originalEdgeIds ||
    JSON.stringify(cy.getElementById('p4').position()) !== laterPosition) {
  throw new Error('Restoration changed original arc IDs or moved the outside handler place');
}
if (!viewerActionHistory.undo() || viewerActionHistory.undoStack.length !== 0) {
  throw new Error('Restoration must be a single action after reopening');
}
assertDrawFrame('t6', 2);
if (!viewerActionHistory.redo()) throw new Error('Could not redo local restoration');
assertDrawFrame(interior, 1);

open(originalSave);
assertDrawFrame('t6', 2);
const {createExceptionDisplay} = require('./code2petri/viewer/engine/exception_display.js');
const display = createExceptionDisplay(cy, null, {expandedNodes});
display.setOpacity(0.7);
tap('t6');
assertDrawFrame(interior, 1);
display.refresh();
const dimmed = cy.getElementById('t6__exception');
if (dimmed.style('opacity') !== '0.7' || dimmed.connectedEdges().some(edge => edge.style('opacity') !== '0.7') ||
    cy.getElementById(interior).style('opacity') !== '1') {
  throw new Error('Restored bounded exception must inherit the existing dim preference');
}
display.destroy();

open(originalSave);
tap('p5');
hudBtnFoldPlace.click();
tap('p6');
hudBtnFoldPlace.click();
for (const id of ['c_08', 'c_07']) {
  const target = cy.getElementById(id);
  if (!target.length) throw new Error('Missing outer Sequence summary ' + id);
  target.emit('cxttap');
}
tap('t5');
assertDrawFrame('t6', 2);
tap('t6');
assertDrawFrame(interior, 1);

const inconsistent = JSON.parse(originalSave);
const exceptionArc = inconsistent.elements.find(element =>
  element.group === 'edges' && element.data.source === 't6__exception');
exceptionArc.data.weight = 2;
open(JSON.stringify(inconsistent));
const graphBeforeRefusal = JSON.stringify(cy.elements().jsons());
tap('t6');
if (JSON.stringify(cy.elements().jsons()) !== graphBeforeRefusal || viewerActionHistory.undoStack.length ||
    !inspectorActionResult.textContent.includes('original exception route')) {
  throw new Error('Conflicting legacy route must be refused without changing graph or history');
}
""".replace("__SAVED_JSON__", json.dumps(snapshot_text))
        harness = _setup_live_fold_test_harness(
            json.dumps(original_net), _production_session_action_harness_js() + logic,
            cytoscape_style_js=_generated_viewer_stylesheet_js(),
        )
        result = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_uncaught_callee_exception_reaches_caller_boundary(self):
        net_literal = """{
  places: [{ id: 'before', label: 'before' }, { id: 'after', label: 'after' }],
  transitions: [{ id: 'call', label: 'raises()' }],
  arcs: [{ source: 'before', target: 'call' }, { source: 'call', target: 'after' }]
}"""
        logic = r"""
const call = cy.getElementById('call');
call.data('resolved', true);
call.data('resolved_to', 'raises');
call.data('raw_label', 'raises()');
calleeNetsMap.raises = {
  places: [{ id: 'start', label: 'start' }, { id: 'normal', label: 'end' }, { id: 'error', label: 'exception_end' }],
  transitions: [{ id: 'return', label: 'return' }, { id: 'raise', label: 'raise' }],
  arcs: [
    { source: 'start', target: 'return' }, { source: 'return', target: 'normal' },
    { source: 'start', target: 'raise' }, { source: 'raise', target: 'error' }
  ]
};
cy.getElementById('call').emit('tap');
const exceptionBoundary = cy.nodes('.place').filter(node => node.data('raw_label') === 'exception_end' && node.id() !== 'error');
if (exceptionBoundary.length !== 1) throw new Error('Expansion did not create a caller-scope exception boundary');
if (!cy.edges().some(edge => edge.source().id() === 'call__raise' && edge.target().id() === exceptionBoundary.id())) {
  throw new Error('Uncaught exceptional completion did not reach the caller exception boundary');
}
if (cy.edges().some(edge => edge.source().id() === 'call__raise' && edge.target().id() === 'after')) {
  throw new Error('Uncaught exceptional completion was routed to normal continuation');
}
const expansionState = expandedNodes.get('call');
cy.getElementById('call').emit('tap');
if (!expandedNodes.has('call')) throw new Error('Inspecting an expanded call changed its graph');
hudBtnFoldEntireFunction.click();
if (expandedNodes.has('call') || !cy.getElementById('call__exception_end').length) {
  throw new Error('Collapse did not retain the caller exception boundary');
}
const alternative = cy.nodes().filter(node => (node.data('metadata') || {}).exception_alternative_of === 'call');
if (alternative.length !== 1 || !cy.edges().some(edge => edge.source().id() === 'before' && edge.target().id() === alternative.id()) ||
    !cy.edges().some(edge => edge.source().id() === alternative.id() && edge.target().id() === 'call__exception_end')) {
  throw new Error('Collapse lost the uncaught caller outcome');
}
"""
        script = _setup_live_fold_test_harness(net_literal, logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_ambiguous_callee_boundary_refuses_without_history_or_graph_changes(self):
        net_literal = """{
  places: [{ id: 'before', label: 'before' }, { id: 'after', label: 'after' }],
  transitions: [{ id: 'call', label: 'ambiguous()' }],
  arcs: [{ source: 'before', target: 'call' }, { source: 'call', target: 'after' }]
}"""
        logic = r"""
const call = cy.getElementById('call');
call.data('resolved', true);
call.data('resolved_to', 'ambiguous');
call.data('raw_label', 'ambiguous()');
calleeNetsMap.ambiguous = {
  places: [{ id: 'start_a', label: 'start' }, { id: 'start_b', label: 'start' }, { id: 'end', label: 'end' }],
  transitions: [{ id: 'work', label: 'work' }],
  arcs: [{ source: 'start_a', target: 'work' }, { source: 'work', target: 'end' }]
};
function graphState() {
  return JSON.stringify(cy.elements().jsons().map(element => {
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    return copy;
  }).sort((left, right) => left.data.id.localeCompare(right.data.id)));
}
const before = graphState();
let refusal = '';
try { cy.getElementById('call').emit('tap'); } catch (error) { refusal = error.message; }
if (!refusal.includes('exactly one explicit source boundary')) throw new Error('Ambiguous boundary did not give a specific refusal: ' + refusal);
const after = graphState();
if (after !== before || expandedNodes.size !== 0 || viewerActionHistory.undoStack.length !== 0) {
  throw new Error('Rejected expansion left a partial graph, expansion state, or history entry: ' + JSON.stringify({ graphChanged: after !== before, expansions: expandedNodes.size, undo: viewerActionHistory.undoStack.length }));
}
"""
        script = _setup_live_fold_test_harness(net_literal, logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_repeated_call_occurrences_expand_and_collapse_independently(self):
        net_literal = """{
  places: [
    { id: 'start', label: 'start' }, { id: 'between', label: 'between' },
    { id: 'after_a', label: 'after a' }, { id: 'after_b', label: 'after b' },
    { id: 'error_a', label: 'error a' }, { id: 'error_b', label: 'error b' }
  ],
  transitions: [
    { id: 'call_a', label: 'worker()' },
    { id: 'error_call_a', label: 'exception: worker()', metadata: { exception_alternative: true, exception_alternative_of: 'call_a' } },
    { id: 'call_b', label: 'worker()' },
    { id: 'error_call_b', label: 'exception: worker()', metadata: { exception_alternative: true, exception_alternative_of: 'call_b' } }
  ],
  arcs: [
    { source: 'start', target: 'call_a' }, { source: 'call_a', target: 'between' },
    { source: 'start', target: 'error_call_a' }, { source: 'error_call_a', target: 'error_a' },
    { source: 'between', target: 'call_b' }, { source: 'call_b', target: 'after_b' },
    { source: 'between', target: 'error_call_b' }, { source: 'error_call_b', target: 'error_b' }
  ]
}"""
        logic = r"""
['call_a', 'call_b'].forEach(id => {
  const call = cy.getElementById(id);
  call.data('resolved', true);
  call.data('resolved_to', 'worker');
  call.data('raw_label', 'worker()');
});
calleeNetsMap.worker = {
  places: [{ id: 'start', label: 'start' }, { id: 'end', label: 'end' }, { id: 'exception_end', label: 'exception_end' }],
  transitions: [{ id: 'return', label: 'return' }, { id: 'raise', label: 'raise' }],
  arcs: [
    { source: 'start', target: 'return' }, { source: 'return', target: 'end' },
    { source: 'start', target: 'raise' }, { source: 'raise', target: 'exception_end' }
  ]
};
cy.getElementById('call_a').emit('tap');
cy.getElementById('call_b').emit('tap');
if (!expandedNodes.has('call_a') || !expandedNodes.has('call_b')) throw new Error('Repeated call occurrences did not retain separate expansion state');
if (cy.getElementById('call_a__return').length !== 1 || cy.getElementById('call_b__return').length !== 1 ||
    cy.getElementById('call_a__raise').length !== 1 || cy.getElementById('call_b__raise').length !== 1) {
  throw new Error('Repeated call occurrences shared or lost cloned node identities');
}
if (!cy.edges().some(edge => edge.source().id() === 'call_a__return' && edge.target().id() === 'between') ||
    !cy.edges().some(edge => edge.source().id() === 'call_b__return' && edge.target().id() === 'after_b') ||
    !cy.edges().some(edge => edge.source().id() === 'call_a__raise' && edge.target().id() === 'error_a') ||
    !cy.edges().some(edge => edge.source().id() === 'call_b__raise' && edge.target().id() === 'error_b')) {
  throw new Error('A repeated call occurrence routed to another call site’s destinations');
}
cy.getElementById('call_a').emit('tap');
if (!expandedNodes.has('call_a')) throw new Error('Inspecting an expanded call changed its graph');
hudBtnFoldEntireFunction.click();
if (expandedNodes.has('call_a') || !expandedNodes.has('call_b') || cy.getElementById('call_a__return').length ||
    !cy.getElementById('call_b__return').length || !cy.getElementById('error_call_a').length || cy.getElementById('error_call_b').length) {
  throw new Error('Collapsing one occurrence changed the other call expansion or exception alternative');
}
"""
        script = _setup_live_fold_test_harness(net_literal, logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_nested_call_exception_routes_to_its_own_handler(self):
        net_literal = """{
  places: [{ id: 'before', label: 'before' }, { id: 'after', label: 'after' }, { id: 'caller_error', label: 'caller error' }],
  transitions: [
    { id: 'outer_call', label: 'outer()' },
    { id: 'outer_error', label: 'exception: outer()', metadata: { exception_alternative: true, exception_alternative_of: 'outer_call' } }
  ],
  arcs: [
    { source: 'before', target: 'outer_call' }, { source: 'outer_call', target: 'after' },
    { source: 'before', target: 'outer_error' }, { source: 'outer_error', target: 'caller_error' }
  ]
}"""
        logic = r"""
const outerCall = cy.getElementById('outer_call');
outerCall.data('resolved', true);
outerCall.data('resolved_to', 'outer');
outerCall.data('raw_label', 'outer()');
calleeNetsMap.outer = {
  places: [
    { id: 'start', label: 'start' }, { id: 'inner_after', label: 'inner after' },
    { id: 'handler_entry', label: 'except_entry' }, { id: 'end', label: 'end' }, { id: 'exception_end', label: 'exception_end' }
  ],
  transitions: [
    { id: 'inner_call', label: 'inner()', resolved: true, resolved_to: 'inner' },
    { id: 'inner_error', label: 'exception: inner()', metadata: { exception_alternative: true, exception_alternative_of: 'inner_call' } },
    { id: 'continue', label: 'continue' }, { id: 'handle', label: 'handle' }
  ],
  arcs: [
    { source: 'start', target: 'inner_call' }, { source: 'inner_call', target: 'inner_after' },
    { source: 'start', target: 'inner_error' }, { source: 'inner_error', target: 'handler_entry' },
    { source: 'inner_after', target: 'continue' }, { source: 'continue', target: 'end' },
    { source: 'handler_entry', target: 'handle' }, { source: 'handle', target: 'end' }
  ]
};
calleeNetsMap.inner = {
  places: [{ id: 'start', label: 'start' }, { id: 'end', label: 'end' }, { id: 'exception_end', label: 'exception_end' }],
  transitions: [{ id: 'return', label: 'return' }, { id: 'raise', label: 'raise' }],
  arcs: [
    { source: 'start', target: 'return' }, { source: 'return', target: 'end' },
    { source: 'start', target: 'raise' }, { source: 'raise', target: 'exception_end' }
  ]
};
cy.getElementById('outer_call').emit('tap');
const innerId = 'outer_call__inner_call';
const innerAlternativeId = 'outer_call__inner_error';
if (cy.getElementById(innerId).data('exception_alternative_of')) throw new Error('Nested call incorrectly became an exception alternative');
cy.getElementById(innerId).emit('tap');
if (!expandedNodes.has(innerId)) throw new Error('Nested resolved call did not expand independently');
if (!cy.edges().some(edge => edge.source().id() === innerId + '__raise' && edge.target().id() === 'outer_call__handler_entry')) {
  throw new Error('Nested exceptional completion did not reach its enclosing handler');
}
if (!cy.edges().some(edge => edge.source().id() === innerId + '__return' && edge.target().id() === 'outer_call__inner_after')) {
  throw new Error('Nested normal completion did not reach its normal continuation');
}
if (cy.getElementById(innerAlternativeId).length) throw new Error('Nested explicit exceptional result retained its paired opaque alternative');
if (cy.edges().some(edge => edge.source().id() === innerId + '__raise' && edge.target().id() === 'outer_call__inner_after')) {
  throw new Error('Nested exception was routed through normal continuation instead of handler');
}
"""
        script = _setup_live_fold_test_harness(net_literal, logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_playback_fold_unfold_and_reset_are_undoable(self):
        from tests.test_html_viewer import _read_template_html

        html = _read_template_html()

        def extract(pattern):
            match = re.search(pattern, html, re.DOTALL)
            if not match:
                raise AssertionError("Could not extract production playback control")
            return match.group(0)

        update_ui = extract(r"function updateUI\(\) \{.*?\n      \}")
        render_step = extract(r"function renderStep\(stepIndex, animate(?:, netOverride, expansionIds)?\) \{.*?\n      \}")
        controls = extract(r"if \(btnFold\) \{.*?(?=\n\n      function getSelectedPlaceIds\()")
        net_literal = """{
  places: [{ id: 'p0', label: 'start' }, { id: 'p1', label: 'end' }],
  transitions: [{ id: 't0', label: 'first()' }],
  arcs: [{ source: 'p0', target: 't0' }, { source: 't0', target: 'p1' }]
}"""
        logic = f"""
const isFoldMode = true;
const reductionOutcome = null;
var payload = {{}};
const totalSteps = 2;
const foldSteps = [
  {{ component_type: 'Sequence', opaque_transition: 'c_01', sm_score: 1.0, omega: 0, tau: 2 }},
  {{ component_type: 'Choice', opaque_transition: 'c_02', sm_score: 0.5, omega: 1, tau: 3 }}
];
const stepNets = [net,
  {{ places: [{{ id: 'p0', label: 'start' }}, {{ id: 'p1', label: 'end' }}], transitions: [{{ id: 'c_01', label: 'first()' }}], arcs: [{{ source: 'p0', target: 'c_01' }}, {{ source: 'c_01', target: 'p1' }}] }},
  {{ places: [{{ id: 'p0', label: 'start' }}, {{ id: 'p1', label: 'end' }}], transitions: [{{ id: 'c_02', label: 'first()' }}], arcs: [{{ source: 'p0', target: 'c_02' }}, {{ source: 'c_02', target: 'p1' }}] }}
];
const valStep = {{ textContent: '' }};
const btnFold = {{ listener: null, disabled: false, addEventListener: function(name, listener) {{ this.listener = listener; }} }};
const btnUnfold = {{ listener: null, disabled: false, addEventListener: function(name, listener) {{ this.listener = listener; }} }};
const btnReset = {{ listener: null, disabled: false, addEventListener: function(name, listener) {{ this.listener = listener; }} }};
const initialSm = 2.0;
const infoTitle = {{ textContent: '' }}, infoDesc = {{ textContent: '' }};
function applyLayout() {{}}
{update_ui}
{render_step}
{controls}
function graph() {{
  return JSON.stringify(cy.elements().jsons().map(element => {{
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    return copy;
  }}).sort((a, b) => a.data.id.localeCompare(b.data.id)));
}}
cy.zoom(1.6);
cy.pan({{ x: 41, y: -12 }});
const initial = graph();
btnFold.listener();
if (currentStep !== 1 || !viewerActionHistory.canUndo || btnUnfold.disabled || btnReset.disabled) throw new Error('Fold playback control did not advance one step');
const stepOne = graph();
if (stepOne === initial) throw new Error('Fold playback did not change the graph');
if (!viewerActionHistory.undo() || currentStep !== 0 || graph() !== initial || btnUnfold.disabled !== true) throw new Error('Undo did not restore the initial playback step');
if (cy.zoom() !== 1.6 || cy.pan().x !== 41 || cy.pan().y !== -12) throw new Error('Playback Undo changed the camera');
if (!viewerActionHistory.redo() || currentStep !== 1 || graph() !== stepOne) throw new Error('Redo did not restore the exact playback fold');
btnFold.listener();
const stepTwo = graph();
btnReset.listener();
if (currentStep !== 0 || graph() !== initial) throw new Error('Reset did not restore the initial graph');
if (!viewerActionHistory.undo() || currentStep !== 2 || graph() !== stepTwo) throw new Error('Undo did not restore the pre-reset playback state');
btnUnfold.listener();
if (currentStep !== 1 || graph() !== stepOne) throw new Error('Unfold playback control did not move back one step');
if (!viewerActionHistory.undo() || currentStep !== 2 || graph() !== stepTwo) throw new Error('Undo did not restore the unfolded playback step');
"""
        script = _setup_live_fold_test_harness(net_literal, logic)
        script = script.replace(
            "afterRestore: () => updateFoldableHighlights()",
            "afterRestore: () => { updateFoldableHighlights(); updateUI(); }"
        )
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_compound_drag_groups_all_moved_descendants(self):
        from tests.test_html_viewer import _read_template_html

        html = _read_template_html()
        match = re.search(r"let moveGesture = null;.*?(?=\n\n      function handleBatchPlaceFold\()", html, re.DOTALL)
        self.assertIsNotNone(match)
        net_literal = """{
  compounds: [{ id: 'fn', label: 'function()' }],
  places: [{ id: 'p1', parent: 'fn' }, { id: 'p2', parent: 'fn' }],
  transitions: [], arcs: []
}"""
        logic = f"""
let isPanningDrag = false;
{match.group(0)}
function graph() {{
  return JSON.stringify(cy.elements().jsons().map(element => {{
    const copy = JSON.parse(JSON.stringify(element));
    delete copy.selected;
    return copy;
  }}).sort((a, b) => a.data.id.localeCompare(b.data.id)));
}}
const parent = cy.getElementById('fn');
const left = cy.getElementById('p1');
const right = cy.getElementById('p2');
const original = graph();
parent.emit('grab');
parent.emit('free');
Promise.resolve().then(() => new Promise(resolve => setTimeout(resolve, 5))).then(() => {{
  if (viewerActionHistory.undoStack.length !== 0) throw new Error('Unchanged drag created a history entry');
  parent.emit('grab');
  left.position({{ x: 32, y: 18 }});
  right.position({{ x: 72, y: 18 }});
  parent.emit('free');
  return new Promise(resolve => setTimeout(resolve, 5));
}}).then(() => {{
  const moved = graph();
  if (moved === original || viewerActionHistory.undoStack.length !== 1) throw new Error('Compound drag was split or not recorded');
  if (!viewerActionHistory.undo() || graph() !== original) throw new Error('Undo did not restore all moved descendants');
  if (!viewerActionHistory.redo() || graph() !== moved) throw new Error('Redo did not restore the complete compound move');
}}).catch(error => {{
  console.error(error && error.stack ? error.stack : error);
  process.exitCode = 1;
}});
"""
        script = _setup_live_fold_test_harness(net_literal, logic)
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_noops_failures_and_branching_preserve_history_semantics(self):
        script = r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { ViewerActionHistory } = require('./code2petri/viewer/engine/action_history.js');
const cy = cytoscape({ headless: true, elements: [{ data: { id: 'n', label: 'start' } }] });
let context = { count: 0 };
let failRestore = false;
const history = new ViewerActionHistory({
  cy,
  captureContext: () => context,
  restoreContext: next => {
    if (failRestore && next.count === 0) { failRestore = false; throw new Error('injected restore error'); }
    context = next;
  }
});
history.perform('first', () => { context.count = 1; cy.getElementById('n').data('label', 'one'); return true; });
if (!history.undo() || !history.canRedo) throw new Error('setup undo failed');
history.perform('unchanged', () => false);
if (!history.canRedo) throw new Error('unchanged action cleared Redo');
const oldGraph = JSON.stringify(cy.elements().jsons());
const rejected = history.perform('rejected mutation', () => {
  context.count = 9;
  cy.getElementById('n').data('label', 'bad');
  return false;
});
if (rejected !== false) throw new Error('rejected action result was not preserved');
if (context.count !== 0 || JSON.stringify(cy.elements().jsons()) !== oldGraph || !history.canRedo) {
  throw new Error('failed action did not roll back while preserving Redo');
}
history.perform('second branch', () => { context.count = 2; cy.getElementById('n').data('label', 'two'); return true; });
if (history.canRedo) throw new Error('successful new edit did not clear Redo');
const afterBranch = JSON.stringify(cy.elements().jsons());
failRestore = true;
let sawError = false;
try { history.undo(); } catch (error) { sawError = /injected restore error/.test(error.message); }
if (!sawError || !history.canUndo || history.canRedo || context.count !== 2 || JSON.stringify(cy.elements().jsons()) !== afterBranch) {
  throw new Error('failed Undo did not restore graph and keep the history cursor unchanged');
}
"""
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_history_retention_evicts_oldest_and_keeps_an_oversized_newest_action(self):
        script = r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { ViewerActionHistory } = require('./code2petri/viewer/engine/action_history.js');
const cy = cytoscape({ headless: true, elements: [{ data: { id: 'n', value: 0 } }] });
const history = new ViewerActionHistory({ cy, maxActions: 2, maxBytes: 1 });
for (let value = 1; value <= 3; value++) {
  history.perform('set value', () => { cy.getElementById('n').data('value', value); return true; });
}
if (history.undoStack.length + history.redoStack.length !== 1 || history.bytes <= 1) {
  throw new Error('byte eviction did not retain exactly the oversized newest gesture');
}
if (!history.undo() || cy.getElementById('n').data('value') !== 2 || history.canUndo) {
  throw new Error('oldest retained history path was not evicted');
}
"""
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_retention_compacts_earliest_redo_without_breaking_the_remaining_path(self):
        script = r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { ViewerActionHistory } = require('./code2petri/viewer/engine/action_history.js');
const cy = cytoscape({ headless: true, elements: [{ data: { id: 'n', value: 0 } }] });
let context = { value: 0 };
const history = new ViewerActionHistory({
  cy,
  maxActions: 4,
  captureContext: () => context,
  restoreContext: next => { context = next; }
});
for (let value = 1; value <= 4; value++) {
  history.perform('set value ' + value, () => {
    cy.getElementById('n').data('value', value);
    context = { value };
    return true;
  });
}
if (!history.undo() || !history.undo() || !history.undo()) throw new Error('undo mix setup failed');
if (cy.getElementById('n').data('value') !== 1 || history.redoStack.length !== 3) {
  throw new Error('mixed history was not positioned after the first gesture');
}
history.maxActions = 2;
if (!history.undo()) throw new Error('oldest gesture undo failed');
if (cy.getElementById('n').data('value') !== 0 || history.undoStack.length !== 0 ||
    history.undoStack.length + history.redoStack.length !== 2) {
  throw new Error('retention did not trim the over-limit mixed history');
}
if (!history.redo() || cy.getElementById('n').data('value') !== 3 || context.value !== 3) {
  throw new Error('earliest retained Redo did not replay its compacted contiguous path');
}
if (!history.undo() || cy.getElementById('n').data('value') !== 0 || context.value !== 0) {
  throw new Error('Undo of the compacted Redo path did not return to its reachable base');
}
if (!history.redo() || !history.redo() || cy.getElementById('n').data('value') !== 4 || context.value !== 4) {
  throw new Error('remaining Redo entries were not replayable after compaction');
}
"""
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_generated_viewer_has_toolbar_and_native_editing_shortcut_guards(self):
        net = PetriNet()
        net.add_place('p0', 'start', initial_tokens=1)
        net.add_transition('t0', 'work()')
        net.add_place('p1', 'end')
        nodes = net.get_node_map()
        net.add_arc(nodes['p0'], nodes['t0'])
        net.add_arc(nodes['t0'], nodes['p1'])
        html = generate_html(net, title='History Controls')
        self.assertIn('id="btn-undo"', html)
        self.assertIn('id="btn-redo"', html)
        self.assertIn('event.isComposing || event.keyCode === 229', html)
        self.assertIn('target.isContentEditable === true', html)
        self.assertIn("if (viewerActionHistory) viewerActionHistory.clear();", html)
        self.assertIn('class ViewerActionHistory', html)

    def test_session_serialization_excludes_action_history_stacks(self):
        script = r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { serializeFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const { ViewerActionHistory } = require('./code2petri/viewer/engine/action_history.js');
const cy = cytoscape({ headless: true, elements: [{ data: { id: 'n', label: 'start' } }] });
const engine = { stepCounter: 0, cfg: {}, rememberedCustomNames: new Map() };
const history = new ViewerActionHistory({ cy });
history.perform('rename', () => { cy.getElementById('n').data('label', 'edited'); return true; });
const snapshot = serializeFoldStateSnapshot({
  cy, engine,
  document: { title: 'Session', originalNet: { places: [], transitions: [], arcs: [] }, foldSteps: [], calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 } }
});
if (history.canUndo !== true) throw new Error('history setup failed');
if (Object.prototype.hasOwnProperty.call(snapshot, 'history') || Object.prototype.hasOwnProperty.call(snapshot.engine, 'history') ||
    Object.prototype.hasOwnProperty.call(snapshot.document, 'history')) {
  throw new Error('session serialization retained viewer action history');
}
"""
        result = self.run_node(script)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
