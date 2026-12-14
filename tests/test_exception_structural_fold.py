import unittest

from tests import test_html_viewer as viewer_tests
from tests.test_html_viewer import _run_node_script, _setup_live_fold_test_harness
from tests.test_viewer_action_history import _generated_viewer_stylesheet_js


class TestExceptionStructuralFold(unittest.TestCase):
    def _exercise_structural_outcome(self, net, fold_type, trigger_id, owner_id, owner_target_id, entry_id, exit_id, destination_id):
        logic = f"""
const {{serializeFoldStateSnapshot,parseFoldStateSnapshot}}=require('./code2petri/viewer/engine/session_snapshot.js');
const {{createExceptionDisplay}}=require('./code2petri/viewer/engine/exception_display.js');
const display=createExceptionDisplay(cy,null);display.setOpacity(0.7);
global.trackScoreState=true;global.reductionOutcome='completed_structured';
global.payload={{reduction_outcome:'completed_structured',final_sm:11,final_sm_available:true}};
const trigger=cy.getElementById('{trigger_id}');
const rejectionReasons=[];
if(foldEngine.getFoldType(trigger,null,rejectionReasons)!=='exception_{fold_type}') {{ const unstructuredReasons=[]; const unstructuredCandidates=foldEngine.detectUnstructured(null,unstructuredReasons,true); throw new Error('Expected exception_{fold_type}, got '+foldEngine.getFoldType(trigger)+'; active='+JSON.stringify(foldEngine.getActiveStructuralCandidates(null,rejectionReasons))+'; reasons='+JSON.stringify(rejectionReasons)+'; directUnstructured='+unstructuredCandidates.length+' '+JSON.stringify(unstructuredReasons)); }}
if(!handleFoldReduction(trigger,null)) throw new Error('{fold_type} exception fold was refused');
const id=selectedInspectorNode.id();
const alt=cy.nodes().filter(n=>(n.data('metadata')||{{}}).exception_alternative_of===id)[0];
const edge=(s,t)=>cy.edges().some(e=>e.source().id()===s&&e.target().id()===t);
if(!alt||selectedInspectorNode.data('component_type')!=='{fold_type.title().replace('_', '')}'||
   !edge('{entry_id}',id)||!edge(id,'{exit_id}')||!edge('{entry_id}',alt.id())||!edge(alt.id(),'{destination_id}'))
  throw new Error('{fold_type} did not preserve both outcome routes');
display.refresh();if(alt.style('opacity')!=='0.7')throw new Error('{fold_type} summary ignored dim opacity');
display.setOpacity(1);if(alt.style('opacity')!=='1')throw new Error('{fold_type} summary did not restore full opacity');
if(reductionOutcome!=='incomplete'||payload.final_sm_available!==false||payload.final_sm!==null)
  throw new Error('{fold_type} exception fold retained a final score');
if(!viewerActionHistory.canUndo||viewerActionHistory.canRedo) throw new Error('{fold_type} fold was not recorded as one history action');
if(!viewerActionHistory.undo()||!cy.getElementById('{owner_id}').length||!edge('{entry_id}','{owner_id}')||!edge('{owner_id}','{owner_target_id}'))
  throw new Error('{fold_type} Undo failed to restore the original subnet');
if(reductionOutcome!=='completed_structured'||payload.final_sm!==11||payload.final_sm_available!==true)
  throw new Error('{fold_type} Undo did not restore the prior score state');
if(!viewerActionHistory.redo()||!cy.getElementById(id).length||!edge('{entry_id}',id))
  throw new Error('{fold_type} Redo failed to restore the folded outcome');
if(reductionOutcome!=='incomplete'||payload.final_sm!==null||payload.final_sm_available!==false)
  throw new Error('{fold_type} Redo did not restore score unavailability');
const doc={{title:'structural outcome',sourceFile:'/test.py',filename:'test.py',functionName:'f',mode:'fold',originalNet:net,compounds:[],foldSteps:[],calleeNets:{{}},expandedNodes:[],playback:{{currentStep:0,totalSteps:0}},reductionOutcome,finalSm:payload.final_sm,finalSmAvailable:payload.final_sm_available,accumulatedReductionWeight:foldEngine.calculateSMScore(),incompleteReason:payload.incomplete_reason||'Structural outcome requires further reduction.'}};
const serialized=serializeFoldStateSnapshot({{cy,engine:foldEngine,document:doc}});
const saved=parseFoldStateSnapshot(serialized);
if(!saved.elements.find(el=>el.data.id===id)) throw new Error('{fold_type} save/open dropped the folded component');
const malformed=JSON.parse(JSON.stringify(serialized));
const malformedComponent=malformed.elements.find(el=>el.data.id===id);
malformedComponent.data.consumedSubnet.internalEdges[0].data.target='missing-node';
let rejected=false;try{{parseFoldStateSnapshot(JSON.stringify(malformed));}}catch(error){{rejected=true;}}
if(!rejected)throw new Error('{fold_type} save/open accepted a forged restoration edge');
btnExportPnml.click();const xml=lastCreatedBlob&&lastCreatedBlob.content;
if(!xml||!xml.includes('source="{entry_id}" target="'+id+'"')||!xml.includes('source="'+id+'" target="{exit_id}"')||
   !xml.includes('source="{entry_id}" target="'+alt.id()+'"')||!xml.includes('source="'+alt.id()+'" target="{destination_id}"'))
  throw new Error('{fold_type} PNML export lost an outcome route');
cy.edges().remove();cy.nodes().remove();cy.add(saved.elements);
foldEngine.stepCounter=saved.engine.stepCounter;foldEngine.cfg=saved.engine.cfg;
foldEngine.rememberedCustomNames=new Map(saved.engine.rememberedCustomNames);
const unfolded=handleRightClickUnfold(cy.getElementById(id));
if(!unfolded||!cy.getElementById('{owner_id}').length||!edge('{entry_id}','{owner_id}')||!edge('{owner_id}','{owner_target_id}'))
  throw new Error('{fold_type} local Unfold did not restore the original owner route: result='+JSON.stringify(unfolded)+'; owner='+cy.getElementById('{owner_id}').length+'; entryEdge='+edge('{entry_id}','{owner_id}')+'; normalEdge='+edge('{owner_id}','{owner_target_id}')+'; component='+cy.getElementById(id).length+'; consumed='+JSON.stringify(cy.getElementById(id).data('consumedSubnet'))+'; resultText='+inspectorActionResult.textContent);
display.destroy();
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic, cytoscape_style_js=_generated_viewer_stylesheet_js()))
        self.assertEqual(result.returncode, 0, result.stderr)

    def _sibling_compound_marked_graph_net(self):
        net = r"""{
          compounds:[
            {id:'nested_a',label:'Nested A',function_name:'nested_a',viewer_state:{
              data:{custom_marker:'compound-a'},classes:'compound retained-a',position:{x:11,y:21}}},
            {id:'nested_b',label:'Nested B',function_name:'nested_b',viewer_state:{
              data:{custom_marker:'compound-b'},classes:'compound retained-b',position:{x:31,y:41}}}
          ],
          places:[
            {id:'p_in',label:'input',initial_tokens:1},
            {id:'p1',label:'one',parent:'nested_a',metadata:{retained_marker:'place-a'}},
            {id:'p2',label:'two',parent:'nested_b',metadata:{retained_marker:'place-b'}},
            {id:'p_out',label:'output'},
            {id:'p_error',label:'exception_end',metadata:{boundary_role:'exceptional_exit'}}
          ],
          transitions:[
            {id:'t_src',label:'call: helper()',tau:2},
            {id:'t_snk',label:'join',tau:3},
            {id:'t_exception',label:'exception',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'t_src'}}
          ],
          arcs:[
            {id:'a_in',source:'p_in',target:'t_src',weight:1}, {id:'a_src_1',source:'t_src',target:'p1'},
            {id:'a_src_2',source:'t_src',target:'p2'}, {id:'a_join_1',source:'p1',target:'t_snk'},
            {id:'a_join_2',source:'p2',target:'t_snk'}, {id:'a_out',source:'t_snk',target:'p_out',weight:1},
            {id:'a_exception_in',source:'p_in',target:'t_exception'},
            {id:'a_exception_out',source:'t_exception',target:'p_error'}
          ]
        }"""
        return net

    def test_marked_graph_outcome_unfold_restores_pruned_sibling_compounds(self):
        net = self._sibling_compound_marked_graph_net()
        logic = r"""
const {serializeFoldStateSnapshot,parseFoldStateSnapshot}=require('./code2petri/viewer/engine/session_snapshot.js');
const callRefolding={
  version:1,
  call_transition:{id:'t_src',label:'call: helper()',metadata:{}},
  exception_transitions:[],
  call_input_arcs:[{source:'p_in',target:'t_src'}],
  call_output_arcs:[{source:'t_src',target:'p1'}],
  exception_input_arcs:[],
  exception_output_arcs:[]
};
cy.getElementById('t_src').data('call_refolding',callRefolding);
cy.edges().filter(edge=>edge.source().id()==='p_in'&&edge.target().id()==='t_src').addClass('retained-input');
cy.edges().filter(edge=>edge.source().id()==='t_snk'&&edge.target().id()==='p_out').addClass('retained-output');
const originalCompounds={};
['nested_a','nested_b'].forEach(id=>{
  const node=cy.getElementById(id);
  originalCompounds[id]={json:node.json(),position:node.position()};
});
if(foldEngine.getFoldType(cy.getElementById('t_src'))!=='exception_marked_graph')
  throw new Error('Expected an exception-aware Marked Graph candidate');
if(!handleFoldReduction(cy.getElementById('t_src'),null))
  throw new Error('Marked Graph with prunable sibling compounds was refused');
const component=selectedInspectorNode;
const id=component.id();
const consumed=component.data('consumedSubnet');
const retainedIds=consumed.consumedCompounds.map(item=>item.data.id).sort();
if(JSON.stringify(retainedIds)!==JSON.stringify(['nested_a','nested_b']))
  throw new Error('Fold did not retain both pruned sibling compound records: '+JSON.stringify(retainedIds));
if(cy.getElementById('nested_a').length||cy.getElementById('nested_b').length)
  throw new Error('Fold did not prune both sibling containers');
if(!consumed.nodes.some(item=>item.data.id==='t_src'&&item.data.call_refolding.call_transition.id==='t_src'))
  throw new Error('Fold lost the nested Call Refolding restoration record');

// Keep a later unrelated edit and a non-default camera through Save/Open and Unfold.
cy.getElementById('p_error').data('custom_note','unrelated later edit');
cy.zoom(1.75);cy.pan({x:91,y:-33});
const viewport={zoom:cy.zoom(),pan:cy.pan()};
const documentContext={title:'sibling compounds',sourceFile:'/test.py',filename:'test.py',functionName:'f',mode:'fold',
  originalNet:net,compounds:net.compounds,foldSteps:[],calleeNets:{},expandedNodes:[],playback:{currentStep:0,totalSteps:0}};
const snapshot=parseFoldStateSnapshot(serializeFoldStateSnapshot({cy,engine:foldEngine,document:documentContext}));
cy.elements().remove();cy.add(snapshot.elements);
foldEngine.stepCounter=snapshot.engine.stepCounter;foldEngine.cfg=snapshot.engine.cfg;
foldEngine.rememberedCustomNames=new Map(snapshot.engine.rememberedCustomNames);
viewerActionHistory.clear();
if(viewerActionHistory.canUndo||viewerActionHistory.canRedo)
  throw new Error('Test requires local restoration after history eviction/reopen');
const reopened=cy.getElementById(id);
const unfoldResult=handleRightClickUnfold(reopened);
if(!unfoldResult||unfoldResult.success===false)throw new Error('Component-Local Unfold refused the saved structural fold');
for(const compoundId of ['nested_a','nested_b']){
  const restored=cy.getElementById(compoundId);
  if(!restored.length)throw new Error('Unfold lost compound '+compoundId);
  const original=originalCompounds[compoundId];
  if(restored.data('custom_marker')!==original.json.data.custom_marker||
     !restored.hasClass(compoundId==='nested_a'?'retained-a':'retained-b'))
    throw new Error('Unfold changed compound metadata or classes for '+compoundId);
  if(restored.position().x!==original.position.x||restored.position().y!==original.position.y)
    throw new Error('Unfold changed compound position for '+compoundId);
}
for(const [placeId,parentId,marker] of [['p1','nested_a','place-a'],['p2','nested_b','place-b']]){
  const place=cy.getElementById(placeId);
  if(place.parent().id()!==parentId||place.data('metadata').retained_marker!==marker)
    throw new Error('Unfold did not restore '+placeId+' to its original compound');
}
if(cy.getElementById('t_src').data('call_refolding').call_transition.id!=='t_src')
  throw new Error('Unfold lost nested Call Refolding data');
const edge=(source,target)=>cy.edges().some(e=>e.source().id()===source&&e.target().id()===target);
if(!edge('p_in','t_src')||!edge('t_src','p1')||!edge('t_src','p2')||!edge('t_snk','p_out')||
   !edge('p_in','t_exception')||!edge('t_exception','p_error'))
  throw new Error('Unfold lost the original normal or exceptional arcs');
const inputArc=cy.edges().filter(e=>e.source().id()==='p_in'&&e.target().id()==='t_src')[0];
const outputArc=cy.edges().filter(e=>e.source().id()==='t_snk'&&e.target().id()==='p_out')[0];
if(Number(inputArc.data('weight'))!==1||!inputArc.hasClass('retained-input')||
   Number(outputArc.data('weight'))!==1||!outputArc.hasClass('retained-output'))
  throw new Error('Unfold changed boundary arc weights or classes');
if(cy.getElementById('p_error').data('custom_note')!=='unrelated later edit')
  throw new Error('Unfold overwrote an unrelated later edit');
if(cy.zoom()!==viewport.zoom||cy.pan().x!==viewport.pan.x||cy.pan().y!==viewport.pan.y)
  throw new Error('Unfold changed the current camera');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_exception_outcome_unfold_orders_nested_compounds_before_children(self):
        net = self._sibling_compound_marked_graph_net()
        logic = r"""
if(!handleFoldReduction(cy.getElementById('t_src'),null))throw new Error('Structural exception fold failed');
const component=selectedInspectorNode;
const subnet=component.data('consumedSubnet');
const child=subnet.consumedCompounds.find(item=>item.data.id==='nested_a');
const parent=subnet.consumedCompounds.find(item=>item.data.id==='nested_b');
if(!child||!parent)throw new Error('Test fixture did not retain both containers');
// Model a nested hierarchy in child-first serialized order, beneath a live outside parent.
child.data.parent='nested_b';
parent.data.parent='live_parent';
subnet.consumedCompounds=[child,parent];
cy.add({group:'nodes',data:{id:'live_parent',label:'Live parent',is_compound:true},classes:'compound outside-parent',position:{x:70,y:80}});
cy.add({group:'nodes',data:{id:'outside_child',label:'Unrelated',parent:'live_parent'},classes:'place'});
const result=handleRightClickUnfold(component);
if(!result||result.success===false)throw new Error('Unfold refused nested compound restoration: '+JSON.stringify(result));
if(cy.getElementById('nested_b').parent().id()!=='live_parent'||
   cy.getElementById('nested_a').parent().id()!=='nested_b'||
   cy.getElementById('p1').parent().id()!=='nested_a'||
   cy.getElementById('p2').parent().id()!=='nested_b')
  throw new Error('Unfold did not restore compounds in parent-before-child order');
if(!cy.getElementById('outside_child').length||cy.getElementById('outside_child').parent().id()!=='live_parent')
  throw new Error('Unfold replaced or detached the live outside parent');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_exception_outcome_unfold_validates_compounds_and_rolls_back_insertion_failure(self):
        net = self._sibling_compound_marked_graph_net()
        logic = r"""
if(!handleFoldReduction(cy.getElementById('t_src'),null))throw new Error('Structural exception fold failed');
const componentId=selectedInspectorNode.id();
const foldedElements=cy.elements().jsons().map(item=>JSON.parse(JSON.stringify(item)));
const stepCounter=foldEngine.stepCounter;
const cfg=JSON.parse(JSON.stringify(foldEngine.cfg));
const remembered=Array.from(foldEngine.rememberedCustomNames.entries());
function resetFolded(){
  cy.elements().remove();cy.add(foldedElements.map(item=>JSON.parse(JSON.stringify(item))));
  foldEngine.stepCounter=stepCounter;foldEngine.cfg=JSON.parse(JSON.stringify(cfg));
  foldEngine.rememberedCustomNames=new Map(remembered);viewerActionHistory.clear();
}
function graphState(){
  return JSON.stringify(cy.elements().jsons().map(item=>item).sort((a,b)=>{
    const ak=(a.group||'')+':'+a.data.id,bk=(b.group||'')+':'+b.data.id;
    return ak.localeCompare(bk);
  }));
}
function historyState(){return JSON.stringify({undo:viewerActionHistory.undoStack.length,redo:viewerActionHistory.redoStack.length,
  bytes:viewerActionHistory.bytes,nextSequence:viewerActionHistory.nextSequence,stepCounter:foldEngine.stepCounter});}
function refuseUnchanged(label,mutate){
  resetFolded();
  const component=cy.getElementById(componentId);
  mutate(component.data('consumedSubnet'));
  const beforeGraph=graphState(),beforeHistory=historyState();
  const result=handleRightClickUnfold(component);
  if(result!==false&&(!result||result.success!==false))throw new Error(label+' restoration plan was accepted: '+JSON.stringify(result));
  if(graphState()!==beforeGraph||historyState()!==beforeHistory)
    throw new Error(label+' refusal mutated graph or history');
}
refuseUnchanged('missing compound parent',subnet=>{
  subnet.consumedCompounds[0].data.parent='missing-parent';
});
refuseUnchanged('missing restored-child parent',subnet=>{
  subnet.nodes.find(item=>item.data.id==='p1').data.parent='missing-parent';
});
refuseUnchanged('compound parent cycle',subnet=>{
  subnet.consumedCompounds.find(item=>item.data.id==='nested_a').data.parent='nested_b';
  subnet.consumedCompounds.find(item=>item.data.id==='nested_b').data.parent='nested_a';
});
refuseUnchanged('duplicate restoration identity',subnet=>{
  subnet.consumedCompounds.push(JSON.parse(JSON.stringify(subnet.consumedCompounds[0])));
});
refuseUnchanged('malformed compound record',subnet=>{
  subnet.consumedCompounds[0]={group:'nodes',data:null};
});
refuseUnchanged('conflicting live identity',subnet=>{
  cy.add({group:'nodes',data:{id:'nested_a',label:'unrelated live node',is_compound:true},classes:'compound'});
});
refuseUnchanged('conflicting live boundary arc identity',subnet=>{
  const boundaryArc=subnet.boundaryInArcs[0];
  if(!boundaryArc||!boundaryArc.edgeId)throw new Error('Test fixture has no captured boundary arc identity');
  cy.add({group:'edges',data:{id:boundaryArc.edgeId,source:'p_in',target:'p_error',weight:1},classes:'arc later-edit'});
});

resetFolded();
viewerActionHistory.perform('temporary later edit',()=>{
  cy.getElementById('p_error').data('temporary_edit',true);return true;
});
if(!viewerActionHistory.undo()||!viewerActionHistory.canRedo)
  throw new Error('Could not prepare an available Redo for rollback verification');
cy.zoom(1.9);cy.pan({x:44,y:-27});
const beforeGraph=graphState(),beforeHistory=historyState();
const viewport={zoom:cy.zoom(),pan:cy.pan()};
const originalAdd=cy.add.bind(cy);
cy.add=function(elements){
  const items=Array.isArray(elements)?elements:[elements];
  if(items.some(item=>item&&item.data&&item.data.id==='nested_b'))throw new Error('injected compound insertion failure');
  return originalAdd(elements);
};
let insertionFailed=false;
try{handleRightClickUnfold(cy.getElementById(componentId));}
catch(error){insertionFailed=String(error&&error.message).includes('injected compound insertion failure');}
cy.add=originalAdd;
if(!insertionFailed)throw new Error('Expected the injected compound insertion failure');
if(graphState()!==beforeGraph||historyState()!==beforeHistory||!viewerActionHistory.canRedo)
  throw new Error('Insertion failure did not restore graph, allocation/history state, or available Redo');
if(cy.zoom()!==viewport.zoom||cy.pan().x!==viewport.pan.x||cy.pan().y!==viewport.pan.y)
  throw new Error('Insertion failure changed the camera');
if(!viewerActionHistory.redo()||!cy.getElementById('p_error').data('temporary_edit'))
  throw new Error('Available Redo no longer replays after insertion rollback');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_state_machine_with_exception_outcome_keeps_competing_route(self):
        net = viewer_tests.TestCLIEngineHTMLIntegration.STATE_MACHINE_NET_JSON.replace(
            "{ id: 'p_snk', label: 'snk', initial_tokens: 0 }",
            "{ id: 'p_snk', label: 'snk', initial_tokens: 0 }, {id:'p_error',label:'exception_end',metadata:{boundary_role:'exceptional_exit'}}",
        ).replace(
            "{ source: 't4', target: 'p_snk' }",
            "{ source: 't4', target: 'p_snk' }, {source:'p_src',target:'t_exception'}, {source:'t_exception',target:'p_error'}",
        ).replace(
            "{ id: 't5', label: 't5', tau: 3.0, metadata: { tau: 3.0 } }",
            "{ id: 't5', label: 't5', tau: 3.0, metadata: { tau: 3.0 } }, {id:'t_exception',label:'exception',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'t1'}}",
        )
        self._exercise_structural_outcome(net, 'state_machine', 'p_src', 't1', 'p_mid1', 'p_src', 'p_snk', 'p_error')

    def test_well_structured_with_exception_outcome_keeps_competing_route(self):
        net = viewer_tests.TestCLIEngineHTMLIntegration.WELL_STRUCTURED_NET_JSON.replace(
            "{ id: 'pw5', label: 'pw5', initial_tokens: 0 }",
            "{ id: 'pw5', label: 'pw5', initial_tokens: 0 }, {id:'p_error',label:'exception_end',metadata:{boundary_role:'exceptional_exit'}}",
        ).replace(
            "{ source: 'tw4', target: 'pw5' }",
            "{ source: 'tw4', target: 'pw5' }, {source:'pw1',target:'te'}, {source:'te',target:'p_error'}",
        ).replace(
            "{ id: 'tw4', label: 'tw4', tau: 2.0, metadata: { tau: 2.0 } }",
            "{ id: 'tw4', label: 'tw4', tau: 2.0, metadata: { tau: 2.0 } }, {id:'te',label:'exception',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'tw1'}}",
        )
        self._exercise_structural_outcome(net, 'well_structured', 'pw1', 'tw1', 'pw2', 'pw1', 'pw5', 'p_error')

    def test_unstructured_with_exception_outcome_keeps_competing_route(self):
        net = viewer_tests.TestCLIEngineHTMLIntegration.UNSTRUCTURED_IRREDUCIBLE_NET_JSON.replace(
            "{ id: 'p_out', label: 'out', initial_tokens: 0 }",
            "{ id: 'p_out', label: 'out', initial_tokens: 0 }, {id:'p_error',label:'exception_end',metadata:{boundary_role:'exceptional_exit'}}",
        ).replace(
            "{ source: 't3', target: 'p_out' }",
            "{ source: 't3', target: 'p_out' }, {source:'p_in',target:'te'}, {source:'te',target:'p_error'}",
        ).replace(
            "{ id: 't4', label: 't4', tau: 1.0, metadata: { tau: 1.0 } }",
            "{ id: 't4', label: 't4', tau: 1.0, metadata: { tau: 1.0 } }, {id:'te',label:'exception',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'t1'}}",
        )
        self._exercise_structural_outcome(net, 'unstructured', 'p_in', 't1', 'p1', 'p_in', 'p_out', 'p_error')
    def test_marked_graph_with_exception_outcome_keeps_competing_route(self):
        net = """{
          places:[
            {id:'p_in',label:'input',initial_tokens:1},
            {id:'p1',label:'one'}, {id:'p2',label:'two'},
            {id:'p_out',label:'output'},
            {id:'p_error',label:'exception_end',metadata:{boundary_role:'exceptional_exit'}}
          ],
          transitions:[
            {id:'t_src',label:'fork',tau:2}, {id:'t_snk',label:'join',tau:3},
            {id:'t_exception',label:'exception',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'t_src'}}
          ],
          arcs:[
            {source:'p_in',target:'t_src'}, {source:'t_src',target:'p1'}, {source:'t_src',target:'p2'},
            {source:'p1',target:'t_snk'}, {source:'p2',target:'t_snk'}, {source:'t_snk',target:'p_out'},
            {source:'p_in',target:'t_exception'}, {source:'t_exception',target:'p_error'}
          ]
        }"""
        logic = r"""
const {createExceptionDisplay}=require('./code2petri/viewer/engine/exception_display.js');
const {classifyEscapingExceptionBranches}=require('./code2petri/viewer/engine/exception_display.js');
const {serializeFoldStateSnapshot,parseFoldStateSnapshot}=require('./code2petri/viewer/engine/session_snapshot.js');
const display=createExceptionDisplay(cy,null); display.setOpacity(0.7);
global.trackScoreState=true; global.reductionOutcome='completed_structured';
global.payload={reduction_outcome:'completed_structured',final_sm:5,final_sm_available:true};
const trigger=cy.getElementById('t_src');
if(foldEngine.getFoldType(trigger)!=='exception_marked_graph')
  throw new Error('Expected an exception-aware Marked Graph candidate, got '+foldEngine.getFoldType(trigger));
if(!handleFoldReduction(trigger,null)) throw new Error('Marked Graph with an exception route was refused');
const component=selectedInspectorNode;
const id=component.id();
const alternatives=cy.nodes().filter(node=>(node.data('metadata')||{}).exception_alternative_of===id);
const edge=(source,target)=>cy.edges().some(e=>e.source().id()===source&&e.target().id()===target);
if(alternatives.length!==1||!edge('p_in',id)||!edge(id,'p_out')||
   !edge('p_in',alternatives[0].id())||!edge(alternatives[0].id(),'p_error'))
  throw new Error('Marked Graph fold lost a normal or exceptional route');
display.refresh();
const classification=classifyEscapingExceptionBranches(cy, expandedNodes);
if(!classification.selected.contains(alternatives[0]))throw new Error('Classifier omitted summary: '+classification.reason+'; transitions='+cy.nodes('.transition').map(n=>n.id()+':'+n.incomers('edge').length+'/'+n.outgoers('edge').length).join(','));
if(alternatives[0].style('opacity')!=='0.7')throw new Error('Folded alternative did not inherit dim opacity: '+alternatives[0].style('opacity')+'; '+display.getOpacity());
if(reductionOutcome!=='incomplete'||payload.final_sm_available!==false||payload.final_sm!==null)throw new Error('Structural exception fold retained final SM');
const documentContext={title:'marked graph',sourceFile:'/test.py',filename:'test.py',functionName:'f',mode:'fold',originalNet:net,compounds:[],foldSteps:[],calleeNets:{},expandedNodes:[],playback:{currentStep:0,totalSteps:0}};
const saved=parseFoldStateSnapshot(serializeFoldStateSnapshot({cy,engine:foldEngine,document:documentContext}));
cy.edges().remove();cy.nodes().remove();cy.add(saved.elements);
foldEngine.stepCounter=saved.engine.stepCounter;
foldEngine.cfg=saved.engine.cfg;
foldEngine.rememberedCustomNames=new Map(saved.engine.rememberedCustomNames);
const reopenedComponent=cy.getElementById(id);
if(!handleRightClickUnfold(reopenedComponent)||!cy.getElementById('t_exception').length)
  throw new Error('Local Unfold did not restore the original alternative');
display.destroy();
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic, cytoscape_style_js=_generated_viewer_stylesheet_js()))
        self.assertEqual(result.returncode, 0, result.stderr)
