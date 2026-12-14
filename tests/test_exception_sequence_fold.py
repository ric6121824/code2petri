import re
import unittest

from tests.test_html_viewer import _read_template_html, _run_node_script, _setup_live_fold_test_harness
from tests.test_viewer_action_history import _generated_viewer_stylesheet_js


class TestExceptionSequenceFold(unittest.TestCase):
    def test_saved_demo_folds_both_orders_and_restores_nested_calls(self):
        net = "{ places: [], transitions: [], arcs: [] }"
        logic = r"""
const fs = require('fs');
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const display = createExceptionDisplay(cy, null);
const { parseFoldStateSnapshot, serializeFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const saved = parseFoldStateSnapshot(fs.readFileSync('.scratch/code2petri/examples/exception_fold_demo_global_20261117_session_save.json', 'utf8'));
function load() {
  cy.edges().remove();
  cy.nodes().remove();
  cy.add(JSON.parse(JSON.stringify(saved.elements)));
  foldEngine.stepCounter = saved.engine.stepCounter;
  foldEngine.cfg = saved.engine.cfg;
  foldEngine.rememberedCustomNames = new Map(saved.engine.rememberedCustomNames);
  viewerActionHistory.clear();
  updateFoldableHighlights();
}
function edge(src, dst) { return cy.edges().some(e => e.source().id() === src && e.target().id() === dst); }
function snapshot() {
  return JSON.stringify(cy.elements().jsons().map(e => {
    const x = JSON.parse(JSON.stringify(e)); delete x.selected; delete x.data.consumedSubgraph; return x;
  }).sort((a,b) => a.data.id.localeCompare(b.data.id)), (key,value) => key === 'consumedSubgraph' ? undefined : value);
}
for (const [order, opacity] of [[['p5','p6'], 1], [['p6','p5'], 0.7], [['p5','p6'], 0.7], [['p6','p5'], 1]]) {
  load();
  display.setOpacity(opacity);
  const handlerPos = JSON.stringify(cy.getElementById('p4').position());
  const before = snapshot();
  if (!handleFoldReduction(cy.getElementById(order[0]), null)) throw new Error('first fold failed: ' + order);
  const first = selectedInspectorNode.id(), firstState = snapshot();
  if (!handleFoldReduction(cy.getElementById(order[1]), null)) throw new Error('second fold failed: ' + order);
  const second = selectedInspectorNode.id(), after = snapshot();
  const reopened = parseFoldStateSnapshot(serializeFoldStateSnapshot({ cy, engine: foldEngine, document: saved.document }));
  if (!reopened.elements.find(element => element.data.id === second)) throw new Error('save/open lost folded component');
  const corrupt = JSON.parse(JSON.stringify(serializeFoldStateSnapshot({ cy, engine: foldEngine, document: saved.document })));
  corrupt.elements.find(element => element.data.id === second).data.consumedSubnet.outcomeRestore.edges = 'invalid';
  let rejected = false;
  try { parseFoldStateSnapshot(JSON.stringify(corrupt)); } catch (error) { rejected = true; }
  if (!rejected) throw new Error('Malformed outcome restoration was accepted');
  const extraEdge = JSON.parse(JSON.stringify(serializeFoldStateSnapshot({ cy, engine: foldEngine, document: saved.document })));
  extraEdge.elements.find(element => element.data.id === second).data.consumedSubnet.outcomeRestore.edges.push({group:'edges', data:{id:'malicious',source:'p3',target:'p4'}});
  rejected = false;
  try { parseFoldStateSnapshot(JSON.stringify(extraEdge)); } catch (error) { rejected = true; }
  if (!rejected) throw new Error('Unrelated restoration edge was accepted');
  const alternatives = cy.nodes().filter(n => (n.data('metadata') || {}).exception_alternative_of === second);
  if (alternatives.length !== 1 || !edge('p3', second) || !edge(second, 'p3') ||
      !edge('p3', alternatives[0].id()) || !edge(alternatives[0].id(), 'p4')) throw new Error('wrong final outcomes: ' + order);
  display.refresh();
  if (alternatives[0].style('opacity') !== String(opacity)) throw new Error('summary opacity was not retained');
  btnExportPnml.click();
  const xml = lastCreatedBlob && lastCreatedBlob.content;
  if (!xml || !xml.includes('source="p3" target="' + second + '"') ||
      !xml.includes('source="' + second + '" target="p3"') ||
      !xml.includes('source="p3" target="' + alternatives[0].id() + '"') ||
      !xml.includes('source="' + alternatives[0].id() + '" target="p4"')) throw new Error('PNML export lost competing routes');
  if (JSON.stringify(cy.getElementById('p4').position()) !== handlerPos) throw new Error('handler moved');
  if (!viewerActionHistory.undo() || snapshot() !== firstState) throw new Error('Undo did not restore first fold');
  if (!viewerActionHistory.redo() || snapshot() !== after) throw new Error('Redo did not restore second fold');
  cy.edges().remove();
  cy.nodes().remove();
  cy.add(JSON.parse(JSON.stringify(reopened.elements)));
  foldEngine.stepCounter = reopened.engine.stepCounter;
  foldEngine.cfg = reopened.engine.cfg;
  foldEngine.rememberedCustomNames = new Map(reopened.engine.rememberedCustomNames);
  updateFoldableHighlights();
  if (!handleRightClickUnfold(cy.getElementById(second)) || snapshot() !== firstState) throw new Error('outer local unfold did not restore first fold');
  if (!handleRightClickUnfold(cy.getElementById(first)) || snapshot() !== before) throw new Error('inner local unfold did not restore original graph');
  if (!cy.getElementById('t5').data('function_restoration') || !cy.getElementById('t6').data('function_restoration')) throw new Error('nested call restoration was lost');
}
load();
const untouched = snapshot();
const counter = foldEngine.stepCounter;
const candidate = cy.getElementById('p5');
const weighted = candidate.outgoers('edge').filter(e => e.target().id() === 't5')[0];
weighted.data('weight', 2);
const weightedBefore = snapshot();
if (handleFoldReduction(candidate, null) || snapshot() !== weightedBefore || foldEngine.stepCounter !== counter) throw new Error('weighted candidate was not refused safely');
if (!inspectorActionResult.textContent.toLowerCase().includes('weight')) throw new Error('weighted refusal was not explained');
weighted.data('weight', 1);
if (!handleFoldReduction(candidate, null)) throw new Error('candidate did not recover after removing weight');
if (!viewerActionHistory.undo() || snapshot() !== untouched || !viewerActionHistory.canRedo) throw new Error('undo setup failed');
cy.getElementById('p5').data('tokens', 1);
const markedBefore = snapshot();
if (handleFoldReduction(cy.getElementById('p5'), null) || snapshot() !== markedBefore || !viewerActionHistory.canRedo) throw new Error('marked refusal damaged state or redo');
cy.getElementById('p5').data('tokens', 0);
const beforeFailure = snapshot(), counterBeforeFailure = foldEngine.stepCounter;
const realAdd = cy.add.bind(cy);
let inject = true;
cy.add = function(item) {
  if (inject && item && item.data && String(item.data.id).endsWith('__exception')) {
    inject = false;
    throw new Error('injected exception summary failure');
  }
  return realAdd(item);
};
let failed = false;
try { handleFoldReduction(cy.getElementById('p5'), null); } catch (error) { failed = /injected exception summary failure/.test(error.message); }
cy.add = realAdd;
if (!failed || snapshot() !== beforeFailure || foldEngine.stepCounter !== counterBeforeFailure || !viewerActionHistory.canRedo) {
  throw new Error('exception fold failure did not restore graph, counter, and redo');
}
display.destroy();

"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic, cytoscape_style_js=_generated_viewer_stylesheet_js()))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_saved_demo_open_fold_save_reopen_and_unfold_via_viewer_actions(self):
        template = _read_template_html()
        match = re.search(r'function getFoldStateDocumentContext\(\) \{.*?(?=\n      function exportCurrentViewerGraph\()', template, re.S)
        self.assertIsNotNone(match)
        actions = match.group(0).replace('{{TITLE_JSON}}', '"example"')
        logic = r"""
const fs = require('fs');
const { createExceptionDisplay } = require('./code2petri/viewer/engine/exception_display.js');
const { downloadFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
function makeButton() { return {listeners:{}, addEventListener(name, cb){this.listeners[name]=cb;}, click(){if(this.listeners.click)this.listeners.click({});}, setAttribute(){}}; }
const btnSaveSession=makeButton(), btnOpenSession=makeButton();
const inputOpenSession={listeners:{},files:[{name:'session.json'}],value:'',addEventListener(name,cb){this.listeners[name]=cb;},click(){}};
const exceptionDisplay=createExceptionDisplay(cy, null, {expandedNodes});
global.document=document; global.window={location:{pathname:'/example.html'}}; global.setTimeout=()=>0;
let savedJson=fs.readFileSync('.scratch/code2petri/examples/exception_fold_demo_global_20261117_session_save.json','utf8');
global.FileReader=function(){this.readAsText=function(){this.result=savedJson;this.onload();};};
let activeDocument={function_name:'(global)',project_title:''};
const setActiveDocumentMetadata=value=>{activeDocument=value;};
const setDockedSidebarVisible=value=>{dockedSidebarVisible=value;};
let initialNet=net, foldSteps=[], totalSteps=0, stepNets=[net], initialSm=0, isFoldMode=false;
const foldControls={style:{}}, badgeSm={style:{}}, selectionFoldControls=null, btnFoldSelectedPlaces=null;
payload.title='example'; payload.mode='no-fold'; payload.initial_net=net;
__ACTIONS__
btnOpenSession.click(); inputOpenSession.listeners.change();
exceptionDisplay.setOpacity(0.7);
const initialWeight = foldEngine.calculateSMScore();
if (!handleFoldReduction(cy.getElementById('p5'),null)) throw new Error('first fold failed after Open');
const first=selectedInspectorNode.id();
if (!handleFoldReduction(cy.getElementById('p6'),null)) throw new Error('second fold failed after Open');
const second=selectedInspectorNode.id();
btnSaveSession.click();
if (!lastCreatedBlob || !lastCreatedBlob.content) throw new Error('Save failed');
savedJson=lastCreatedBlob.content;
const saved=JSON.parse(savedJson);
if (saved.document.exceptionOpacity!==0.7 || saved.document.finalSmAvailable!==false || saved.document.reductionOutcome!=='incomplete') throw new Error('Save lost analysis or display state');
if (saved.document.accumulatedReductionWeight !== initialWeight) throw new Error('Save reported the wrong accumulated contribution');
const corrupted = JSON.parse(savedJson);
corrupted.elements.find(element=>element.data.id===second).data.consumedSubnet.outcomeRestore.edges.push({group:'edges',data:{id:'malicious',source:'p3',target:'p4'}});
let shown=''; global.alert=message=>{shown=message;};
const activeBefore=JSON.stringify(cy.elements().map(e=>e.data()));
const validJson=savedJson; savedJson=JSON.stringify(corrupted);
inputOpenSession.listeners.change();
if (!shown.includes('outcome restoration') || JSON.stringify(cy.elements().map(e=>e.data()))!==activeBefore) throw new Error('Open accepted malformed restoration or changed the active graph');
savedJson=validJson;
btnOpenSession.click(); inputOpenSession.listeners.change();
if (!cy.getElementById(second).length || exceptionDisplay.getOpacity()!==0.7) throw new Error('Open lost fold or display state');
if (!handleRightClickUnfold(cy.getElementById(second)) || !handleRightClickUnfold(cy.getElementById(first))) throw new Error('Reopened nested folds cannot unfold');
if (!cy.getElementById('t5').data('function_restoration') || !cy.getElementById('t6').data('function_restoration')) throw new Error('Reopened call restoration was lost');
exceptionDisplay.destroy();
""".replace('__ACTIONS__', actions)
        result = _run_node_script(_setup_live_fold_test_harness('{places:[], transitions:[], arcs:[]}', logic, cytoscape_style_js=_generated_viewer_stylesheet_js()))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_fold_entire_function_preserves_exception_and_defers_final_score(self):
        net = """{compounds:[{id:'fn',label:'fn()',function_name:'fn'}],
          places:[{id:'p0',label:'start',parent:'fn',initial_tokens:1,metadata:{boundary_role:'source'}},{id:'p1',label:'middle',parent:'fn'}, {id:'p2',label:'end',parent:'fn',metadata:{boundary_role:'normal_exit'}},{id:'pE',label:'exception_end',parent:'fn',metadata:{boundary_role:'exceptional_exit'}}],
          transitions:[{id:'t0',label:'first',parent:'fn',tau:2}, {id:'t1',label:'second',parent:'fn',tau:3}, {id:'ex',label:'exception',parent:'fn',metadata:{exception_alternative:true,exception_alternative_of:'t0',tau:0}}],
          arcs:[{source:'p0',target:'t0'},{source:'t0',target:'p1'},{source:'p1',target:'t1'},{source:'t1',target:'p2'},{source:'p0',target:'ex'},{source:'ex',target:'pE'}]}"""
        logic = r"""
global.trackScoreState = true;
global.reductionOutcome = 'completed_structured';
global.payload = {reduction_outcome:'completed_structured', final_sm:5, final_sm_available:true};
function graph() {return JSON.stringify(cy.elements().jsons().map(e => {const copy = JSON.parse(JSON.stringify(e)); delete copy.selected; delete copy.data.consumedSubgraph; return copy;}).sort((a,b)=>a.data.id.localeCompare(b.data.id)));}
function edge(a,b){return cy.edges().some(e=>e.source().id()===a && e.target().id()===b);}
const before = graph();
const weightBefore = foldEngine.calculateSMScore();
const viewportBefore = JSON.stringify({zoom:cy.zoom(),pan:cy.pan()});
const exitPosition = JSON.stringify(cy.getElementById('pE').position());
const result = handleFoldEntireFunction(cy.getElementById('fn'));
if (!result || !result.success || result.complete || !result.folded.some(f=>f.foldType==='exception_sequence')) throw new Error('Expected partial exception-aware function fold: '+JSON.stringify(result));
const id = result.folded.find(f=>f.foldType==='exception_sequence').componentId;
const alt = cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===id);
if (alt.length!==1 || !edge('p0',id) || !edge(id,'p2') || !edge('p0',alt[0].id()) || !edge(alt[0].id(),'pE')) throw new Error('Function action damaged alternative routes');
if (foldEngine.calculateSMScore()!==weightBefore) throw new Error('Function action changed accumulated contribution');
if (JSON.stringify({zoom:cy.zoom(),pan:cy.pan()})!==viewportBefore || JSON.stringify(cy.getElementById('pE').position())!==exitPosition) throw new Error('Function action moved the view or exceptional boundary');
btnExportPnml.click();
const xml=lastCreatedBlob && lastCreatedBlob.content;
if (!xml || !xml.includes('source="p0" target="'+id+'"') || !xml.includes('source="p0" target="'+alt[0].id()+'"') || !xml.includes('source="'+alt[0].id()+'" target="pE"')) throw new Error('Function action PNML lost an alternative');
if (reductionOutcome!=='incomplete' || payload.final_sm_available!==false || payload.final_sm!==null) throw new Error('Function action incorrectly retained final score');
const after = graph();
if (viewerActionHistory.undoStack.length!==1 || !viewerActionHistory.undo() || graph()!==before || reductionOutcome!=='completed_structured' || payload.final_sm!==5) throw new Error('Undo did not restore graph and analysis');
if (!viewerActionHistory.redo() || graph()!==after || reductionOutcome!=='incomplete' || payload.final_sm!==null) throw new Error('Redo did not restore graph and analysis');
if (!handleRightClickUnfold(cy.getElementById(id)) || !edge('p0','ex') || !edge('ex','pE')) throw new Error('Unfold lost original exception');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_scoped_function_sequence_preserves_exception_outcome(self):
        net = """{compounds:[{id:'fn',label:'fn()',function_name:'fn'}],
          places:[{id:'p0',label:'start',parent:'fn',initial_tokens:1,metadata:{boundary_role:'source'}},{id:'p1',label:'middle',parent:'fn'}, {id:'p2',label:'end',parent:'fn',metadata:{boundary_role:'normal_exit'}},{id:'pE',label:'exception_end',parent:'fn',metadata:{boundary_role:'exceptional_exit'}}],
          transitions:[{id:'t0',label:'first',parent:'fn'}, {id:'t1',label:'second',parent:'fn'}, {id:'ex',label:'exception',parent:'fn',metadata:{exception_alternative:true,exception_alternative_of:'t0',tau:0}}],
          arcs:[{source:'p0',target:'t0'},{source:'t0',target:'p1'},{source:'p1',target:'t1'},{source:'t1',target:'p2'},{source:'p0',target:'ex'},{source:'ex',target:'pE'}]}"""
        logic = r"""
const result=foldEngine.executeBatchFold(['p1'],'fn');
if (!result.success || result.folded[0].foldType!=='exception_sequence') throw new Error('scoped fold did not preserve exception: '+JSON.stringify(result));
const id=result.folded[0].componentId, node=cy.getElementById(id);
const alt=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===id);
if (node.data('parent')!=='fn' || alt.length!==1 || alt[0].data('parent')!=='fn' || alt[0].outgoers('edge')[0].target().id()!=='pE') throw new Error('scoped outcome escaped its function');
if (!foldEngine.executeComponentLocalUnfold(node).success || !cy.getElementById('ex').length) throw new Error('scoped unfold failed');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_acyclic_source_exception_is_reassociated_on_fold(self):
        net = """{places:[{id:'p0',label:'start',initial_tokens:1},{id:'p1',label:'middle'}, {id:'p2',label:'end',metadata:{boundary_role:'normal_exit'}},{id:'pE',label:'exception_end',metadata:{boundary_role:'exceptional_exit'}}],
          transitions:[{id:'t0',label:'first'}, {id:'t1',label:'second'}, {id:'ex',label:'exception',metadata:{exception_alternative:true,exception_alternative_of:'t0',tau:0}}],
          arcs:[{source:'p0',target:'t0'},{source:'t0',target:'p1'},{source:'p1',target:'t1'},{source:'t1',target:'p2'},{source:'p0',target:'ex'},{source:'ex',target:'pE'}]}"""
        logic = r"""
function edge(a,b){return cy.edges().some(e=>e.source().id()===a && e.target().id()===b);}
if (!handleFoldReduction(cy.getElementById('p1'),null)) throw new Error('acyclic source-exception sequence not foldable');
const id=selectedInspectorNode.id(), alternatives=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===id);
if (alternatives.length!==1 || cy.getElementById('ex').length || !edge('p0',id) || !edge(id,'p2') || !edge('p0',alternatives[0].id()) || !edge(alternatives[0].id(),'pE')) throw new Error('source exception was not reassociated');
if (!handleRightClickUnfold(cy.getElementById(id)) || !edge('p0','ex') || (cy.getElementById('ex').data('metadata')||{}).exception_alternative_of!=='t0') throw new Error('unfold failed to restore source alternative');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_local_unfold_refuses_to_discard_later_summary_edits(self):
        net = """{places:[{id:'entry',label:'entry',initial_tokens:1},{id:'middle',label:'middle'},{id:'handler',label:'handler'},{id:'other',label:'other'}],
          transitions:[{id:'first',label:'first'},{id:'second',label:'second'},{id:'error',label:'error',metadata:{exception_alternative:true,exception_alternative_of:'second',tau:0}}],
          arcs:[{source:'entry',target:'first'},{source:'first',target:'middle'},{source:'middle',target:'second'},{source:'second',target:'entry'},{source:'middle',target:'error'},{source:'error',target:'handler'}]}"""
        logic = r"""
if (!handleFoldReduction(cy.getElementById('middle'), null)) throw new Error('fold failed');
const id = selectedInspectorNode.id();
cy.add({group:'edges', data:{id:'later_edit', source:id + '__exception', target:'other', weight:1}, classes:'arc'});
if (handleRightClickUnfold(cy.getElementById(id))) throw new Error('unfold discarded a later edit');
if (!cy.getElementById('later_edit').length || !cy.getElementById(id).length) throw new Error('refused unfold changed graph');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_place_fold_preserves_shared_exception_and_local_unfold(self):
        net = '''{
          places: [{id:'p3', label:'loop', initial_tokens:1}, {id:'p5', label:'first'},
                   {id:'p6', label:'second'}, {id:'p4', label:'except_entry'}],
          transitions: [{id:'t4', label:'while'}, {id:'t5', label:'advance', tau:2},
            {id:'t6', label:'draw', tau:3},
            {id:'e5', label:'exception', tau:0, metadata:{exception_alternative:true, exception_alternative_of:'t5', tau:0}},
            {id:'e6', label:'exception', tau:0, metadata:{exception_alternative:true, exception_alternative_of:'t6', tau:0}}],
          arcs: [{source:'p3',target:'t4'}, {source:'t4',target:'p5'},
            {source:'p5',target:'t5'}, {source:'t5',target:'p6'}, {source:'p6',target:'t6'}, {source:'t6',target:'p3'},
            {source:'p5',target:'e5'}, {source:'e5',target:'p4'}, {source:'p6',target:'e6'}, {source:'e6',target:'p4'}]
        }'''
        logic = r"""
function edge(src, dst) { return cy.edges().some(e => e.source().id() === src && e.target().id() === dst); }
global.reductionOutcome = 'completed_structured';
global.payload = { final_sm: 12, final_sm_available: true };
if (!handleFoldReduction(cy.getElementById('p5'), null)) throw new Error('first place did not fold');
if (reductionOutcome !== 'incomplete' || payload.final_sm !== null || payload.final_sm_available !== false) throw new Error('fold claimed a final score');
const first = selectedInspectorNode.id();
const alternatives = cy.nodes().filter(n => (n.data('metadata') || {}).exception_alternative_of === first);
if (alternatives.length !== 1 || !edge('p3', first) || !edge(first, 'p6') ||
    !edge('p3', alternatives[0].id()) || !edge(alternatives[0].id(), 'p4')) {
  throw new Error('first fold lost competing normal or exception routes');
}
if (!handleRightClickUnfold(cy.getElementById(first))) throw new Error('local unfold failed');
if (!edge('p3','t4') || !edge('t4','p5') || !edge('p5','t5') || !edge('t5','p6') ||
    !edge('p5','e5') || !edge('e5','p4') || !edge('p6','e6')) {
  throw new Error('local unfold did not restore the immediate original routes');
}
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)
