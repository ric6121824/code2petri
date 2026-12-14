import re
import unittest

from tests.test_html_viewer import _read_template_html, _run_node_script, _setup_live_fold_test_harness
from tests.test_viewer_action_history import _generated_viewer_stylesheet_js


class TestDistinctExceptionSequenceFold(unittest.TestCase):
    def test_distinct_handler_destinations_survive_fold_session_and_unfold(self):
        net = '''{
          places: [{id:'entry',label:'entry',initial_tokens:1}, {id:'middle',label:'middle'},
                   {id:'handler_a',label:'handler a'}, {id:'handler_b',label:'handler b'}],
          transitions: [{id:'first',label:'first',tau:2}, {id:'second',label:'second',tau:3},
            {id:'error_a',label:'error a',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'first'}},
            {id:'error_b',label:'error b',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'second'}}],
          arcs: [{source:'entry',target:'first'}, {source:'first',target:'middle'},
            {source:'middle',target:'second'}, {source:'second',target:'entry'},
            {source:'entry',target:'error_a'}, {source:'error_a',target:'handler_a'},
            {source:'middle',target:'error_b'}, {source:'error_b',target:'handler_b'}]
        }'''
        logic = r"""
const {serializeFoldStateSnapshot,parseFoldStateSnapshot}=require('./code2petri/viewer/engine/session_snapshot.js');
const {createExceptionDisplay}=require('./code2petri/viewer/engine/exception_display.js');
const display=createExceptionDisplay(cy, null); display.setOpacity(0.7);
function edge(s,t) {return cy.edges().some(e=>e.source().id()===s && e.target().id()===t);}
if (!handleFoldReduction(cy.getElementById('middle'), null)) throw new Error('distinct outcome fold refused');
const id = selectedInspectorNode.id();
const alternatives=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===id);
if (alternatives.length!==2 || !edge('entry',id) || !edge(id,'entry') ||
    !alternatives.every(n=>edge('entry',n.id())) ||
    !alternatives.some(n=>edge(n.id(),'handler_a')) || !alternatives.some(n=>edge(n.id(),'handler_b')))
  throw new Error('distinct competing outcomes were not preserved');
display.refresh();
if (!alternatives.every(n=>n.style('opacity')==='0.7')) throw new Error('new summaries did not inherit dim view');
display.setOpacity(1);
if (!alternatives.every(n=>n.style('opacity')==='1')) throw new Error('show did not restore summaries');
const doc={title:'distinct',sourceFile:'/test.py',filename:'test.py',functionName:'test',mode:'fold',originalNet:net,compounds:[],foldSteps:[],calleeNets:{},expandedNodes:[],playback:{currentStep:0,totalSteps:0}};
const serialized=serializeFoldStateSnapshot({cy,engine:foldEngine,document:doc});
const saved=parseFoldStateSnapshot(serialized);
for (const mutate of [
  state=>state.elements.find(e=>e.data.id===id).data.consumedSubnet.outcomeRestore.summaries[1].destinationId='handler_a',
  state=>state.elements.find(e=>e.data.id===id).data.consumedSubnet.outcomeRestore.summaries[1].summaryId='other',
  state=>state.elements.find(e=>e.data.id===id).data.consumedSubnet.outcomeRestore.summaries=[],
  state=>state.elements.find(e=>e.data.id===id).data.consumedSubnet.outcomeRestore.edges.push({group:'edges',data:{id:'forged',source:'entry',target:'handler_a',weight:1}}),
  state=>state.elements.find(e=>e.data.id===id).data.consumedSubnet.outcomeRestore.edges.find(e=>e.data.source==='error_a').data.target='handler_b',
  state=>state.elements.find(e=>e.data.id===id+'__exception').data.tau=7,
  state=>state.elements.find(e=>e.data.id===id+'__exception').data.metadata.exception_alternative_of='first',
  state=>{const edge=state.elements.find(e=>e.group==='edges' && e.data.source===id+'__exception');edge.data.target=edge.data.target==='handler_a'?'handler_b':'handler_a';}
]) {
  const bad=JSON.parse(JSON.stringify(serialized)); mutate(bad);
  let rejected=false; try {parseFoldStateSnapshot(JSON.stringify(bad));} catch(e) {rejected=true;}
  if (!rejected) throw new Error('malformed multiple-outcome record was accepted');
}
btnExportPnml.click();
const xml=lastCreatedBlob && lastCreatedBlob.content;
if (!xml || !alternatives.every(n=>xml.includes('source="entry" target="'+n.id()+'"')) ||
    !alternatives.some(n=>xml.includes('source="'+n.id()+'" target="handler_a"')) ||
    !alternatives.some(n=>xml.includes('source="'+n.id()+'" target="handler_b"'))) throw new Error('PNML lost alternatives');
if (!viewerActionHistory.undo() || !edge('entry','error_a') || !edge('middle','error_b')) throw new Error('undo lost routes');
if (!viewerActionHistory.redo() || !edge('entry',id) || !alternatives.every(n=>edge('entry',n.id()))) throw new Error('redo lost routes');
cy.edges().remove();cy.nodes().remove();cy.add(saved.elements);
if (!handleRightClickUnfold(cy.getElementById(id))) throw new Error('reopened distinct fold did not unfold');
if (!edge('entry','first') || !edge('first','middle') || !edge('middle','second') || !edge('second','entry') ||
    !edge('entry','error_a') || !edge('error_a','handler_a') || !edge('middle','error_b') || !edge('error_b','handler_b'))
  throw new Error('unfold lost original routes');
display.destroy();
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic, cytoscape_style_js=_generated_viewer_stylesheet_js()))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_subsequent_fold_reassociates_distinct_and_shared_failures(self):
        net = """{
          places:[{id:'entry',label:'entry',initial_tokens:1},{id:'a',label:'a'},{id:'b',label:'b'},
                  {id:'ha',label:'ha'},{id:'hb',label:'hb'}],
          transitions:[{id:'one',label:'one'},{id:'two',label:'two'},{id:'three',label:'three'},
            {id:'e1',label:'e1',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'one'}},
            {id:'e2',label:'e2',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'two'}},
            {id:'e3',label:'e3',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'three'}}],
          arcs:[{source:'entry',target:'one'},{source:'one',target:'a'},{source:'a',target:'two'},
            {source:'two',target:'b'},{source:'b',target:'three'},{source:'three',target:'entry'},
            {source:'entry',target:'e1'},{source:'e1',target:'ha'},
            {source:'a',target:'e2'},{source:'e2',target:'hb'},
            {source:'b',target:'e3'},{source:'e3',target:'ha'}]
        }"""
        logic = r"""
function edge(s,t){return cy.edges().some(e=>e.source().id()===s&&e.target().id()===t);}
if(!handleFoldReduction(cy.getElementById('a'),null))throw new Error('first fold refused');
const first=selectedInspectorNode.id();
if(!handleFoldReduction(cy.getElementById('b'),null))throw new Error('second fold refused');
const second=selectedInspectorNode.id();
const summaries=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===second);
if(summaries.length!==2 || !summaries.some(n=>edge(n.id(),'ha')) || !summaries.some(n=>edge(n.id(),'hb')) ||
   !summaries.every(n=>edge('entry',n.id()))) throw new Error('fold duplicated or lost outcomes');
const {serializeFoldStateSnapshot,parseFoldStateSnapshot}=require('./code2petri/viewer/engine/session_snapshot.js');
const doc={title:'nested',sourceFile:'/test.py',filename:'test.py',functionName:'test',mode:'fold',originalNet:net,compounds:[],foldSteps:[],calleeNets:{},expandedNodes:[],playback:{currentStep:0,totalSteps:0}};
const saved=parseFoldStateSnapshot(serializeFoldStateSnapshot({cy,engine:foldEngine,document:doc}));
cy.edges().remove();cy.nodes().remove();cy.add(saved.elements);
if(!handleRightClickUnfold(cy.getElementById(second)))throw new Error('outer unfold refused');
const prior=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===first);
if(prior.length!==2 || !edge('b','e3'))throw new Error('outer unfold lost immediate state');
if(!handleRightClickUnfold(cy.getElementById(first)))throw new Error('inner unfold refused');
if(!edge('entry','e1') || !edge('a','e2') || !edge('b','e3'))throw new Error('inner unfold lost origins');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_function_interior_preserves_exceptional_boundary_and_handler(self):
        net = '''{
          compounds:[{id:'function',label:'function()',function_name:'function'}],
          places:[{id:'entry',label:'entry',initial_tokens:1,parent:'function'},
            {id:'middle',label:'middle',parent:'function'},
            {id:'handler',label:'handler',parent:'function'},
            {id:'failure',label:'renamed failure',parent:'function',metadata:{boundary_role:'exceptional_exit'}}],
          transitions:[{id:'one',label:'one',parent:'function'},{id:'two',label:'two',parent:'function'},
            {id:'e1',label:'e1',tau:0,parent:'function',metadata:{exception_alternative:true,exception_alternative_of:'one'}},
            {id:'e2',label:'e2',tau:0,parent:'function',metadata:{exception_alternative:true,exception_alternative_of:'two'}}],
          arcs:[{source:'entry',target:'one'},{source:'one',target:'middle'},
            {source:'middle',target:'two'},{source:'two',target:'entry'},
            {source:'entry',target:'e1'},{source:'e1',target:'handler'},
            {source:'middle',target:'e2'},{source:'e2',target:'failure'}]
        }'''
        logic = r"""
function edge(s,t){return cy.edges().some(e=>e.source().id()===s&&e.target().id()===t);}
if(!handleFoldReduction(cy.getElementById('middle'),null))throw new Error('function interior fold refused');
const id=selectedInspectorNode.id();
const alternatives=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===id);
if(alternatives.length!==2 || alternatives.some(n=>n.data('parent')!=='function') ||
   !alternatives.some(n=>edge(n.id(),'handler')) || !alternatives.some(n=>edge(n.id(),'failure')))
  throw new Error('function outcomes or hierarchy changed');
if(cy.getElementById('failure').data('metadata').boundary_role!=='exceptional_exit') throw new Error('boundary role lost');
if(!handleRightClickUnfold(cy.getElementById(id)) || !edge('entry','e1') || !edge('middle','e2'))
  throw new Error('unfold lost function outcomes');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_distinct_destinations_survive_production_save_open(self):
        net = """{ places:[{id:'entry',label:'entry',initial_tokens:1},{id:'middle',label:'middle'},
            {id:'handler',label:'handler'},{id:'exception_end',label:'exception_end'}],
          transitions:[{id:'one',label:'one'},{id:'two',label:'two'},
            {id:'e1',label:'e1',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'one'}},
            {id:'e2',label:'e2',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'two'}}],
          arcs:[{source:'entry',target:'one'},{source:'one',target:'middle'},{source:'middle',target:'two'},
            {source:'two',target:'entry'},{source:'entry',target:'e1'},{source:'e1',target:'handler'},
            {source:'middle',target:'e2'},{source:'e2',target:'exception_end'}] }"""
        template = _read_template_html()
        match = re.search(r'function getFoldStateDocumentContext\(\) \{.*?(?=\n      function exportCurrentViewerGraph\()', template, re.S)
        self.assertIsNotNone(match)
        actions = match.group(0).replace('{{TITLE_JSON}}', '"distinct"')
        logic = r"""
const {createExceptionDisplay}=require('./code2petri/viewer/engine/exception_display.js');
const {downloadFoldStateSnapshot,parseFoldStateSnapshot}=require('./code2petri/viewer/engine/session_snapshot.js');
let lastOpenError=null;global.alert=function(message){lastOpenError=message;};
function button(){return {listeners:{},addEventListener(name,fn){this.listeners[name]=fn;},click(){if(this.listeners.click)this.listeners.click({});},setAttribute(){}};}
const btnSaveSession=button(),btnOpenSession=button(),inputOpenSession={listeners:{},files:[{name:'save.json'}],value:'',addEventListener(name,fn){this.listeners[name]=fn;},click(){}};
const exceptionDisplay=createExceptionDisplay(cy,null,{expandedNodes});
global.document=document;global.window={location:{pathname:'/distinct.html'}};global.setTimeout=()=>0;
let savedJson='';global.FileReader=function(){this.readAsText=function(){this.result=savedJson;this.onload();};};
let activeDocument={function_name:'distinct',project_title:''};
const setActiveDocumentMetadata=value=>{activeDocument=value;}; const setDockedSidebarVisible=value=>{dockedSidebarVisible=value;};
let initialNet=net,foldSteps=[],totalSteps=0,stepNets=[net],initialSm=0,isFoldMode=false;
const foldControls={style:{}},badgeSm={style:{}},selectionFoldControls=null,btnFoldSelectedPlaces=null;
payload.title='distinct';payload.mode='no-fold';payload.initial_net=net;
__ACTIONS__
exceptionDisplay.setOpacity(0.7);
if(!handleFoldReduction(cy.getElementById('middle'),null))throw new Error('fold failed');
const id=selectedInspectorNode.id();btnSaveSession.click();savedJson=lastCreatedBlob.content;
btnOpenSession.click();inputOpenSession.listeners.change();
const summaries=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===id);
function edge(s,t){return cy.edges().some(e=>e.source().id()===s&&e.target().id()===t);}
if(exceptionDisplay.getOpacity()!==0.7 || summaries.length!==2 ||
  !summaries.some(n=>edge(n.id(),'handler')) || !summaries.some(n=>edge(n.id(),'exception_end')))throw new Error('Open lost distinct outcomes');
const graphBeforeMalformedOpen=JSON.stringify(cy.elements().jsons());
for(const mutate of [
 state=>state.elements.find(e=>e.data.id===id+'__exception').data.tau=7,
 state=>state.elements.find(e=>e.data.id===id+'__exception').data.metadata.exception_alternative_of='one',
 state=>{const edge=state.elements.find(e=>e.group==='edges'&&e.data.source===id+'__exception');edge.data.target=edge.data.target==='handler'?'exception_end':'handler';}
]){
 const malformed=JSON.parse(JSON.stringify(JSON.parse(savedJson)));mutate(malformed);savedJson=JSON.stringify(malformed);
 lastOpenError=null;
 inputOpenSession.listeners.change();
 if(!lastOpenError || !lastOpenError.includes('Invalid Fold State Snapshot') ||
   JSON.stringify(cy.elements().jsons())!==graphBeforeMalformedOpen)throw new Error('Malformed Open was not rejected transactionally');
}
savedJson=lastCreatedBlob.content;
if(!handleRightClickUnfold(cy.getElementById(id)) || !edge('entry','e1') || !edge('middle','e2'))throw new Error('reopened unfold lost origins');
exceptionDisplay.destroy();
""".replace('__ACTIONS__', actions)
        result = _run_node_script(_setup_live_fold_test_harness(net, logic, cytoscape_style_js=_generated_viewer_stylesheet_js()))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_fold_entire_function_keeps_distinct_scoped_outcomes(self):
        net = '''{compounds:[{id:'fn',label:'fn()',function_name:'fn'}],
          places:[{id:'start',label:'start',parent:'fn',initial_tokens:1},
            {id:'middle',label:'middle',parent:'fn'},
            {id:'end',label:'end',parent:'fn',metadata:{boundary_role:'normal_exit'}},
            {id:'handler',label:'handler',parent:'fn'},
            {id:'failure',label:'exception_end',parent:'fn',metadata:{boundary_role:'exceptional_exit'}}],
          transitions:[{id:'one',label:'one',parent:'fn'},{id:'two',label:'two',parent:'fn'},
            {id:'e1',label:'e1',parent:'fn',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'one'}},
            {id:'e2',label:'e2',parent:'fn',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'two'}},
            {id:'propagate',label:'propagate',parent:'fn'}],
          arcs:[{source:'start',target:'one'},{source:'one',target:'middle'},
            {source:'middle',target:'two'},{source:'two',target:'end'},
            {source:'start',target:'e1'},{source:'e1',target:'handler'},
            {source:'middle',target:'e2'},{source:'e2',target:'failure'},
            {source:'handler',target:'propagate'},{source:'propagate',target:'failure'}]}'''
        logic = r"""
function edge(s,t){return cy.edges().some(e=>e.source().id()===s&&e.target().id()===t);}
const result=handleFoldEntireFunction(cy.getElementById('fn'));
if(!result.success) throw new Error('function fold made no progress: '+JSON.stringify(result));
const node=cy.nodes().filter(n=>n.data('consumedSubnet') && n.data('consumedSubnet').outcomeRestore)[0];
if(!node) throw new Error('function fold lost sequence restoration');
const alternatives=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===node.id());
if(alternatives.length!==2 || !alternatives.every(n=>edge('start',n.id())) ||
 !alternatives.some(n=>edge(n.id(),'handler')) || !alternatives.some(n=>edge(n.id(),'failure')))
 throw new Error('function fold lost distinct outcomes: '+JSON.stringify(result));
if(!viewerActionHistory.undo() || !edge('start','e1') || !edge('middle','e2')) throw new Error('undo lost original routes');
if(!viewerActionHistory.redo()) throw new Error('redo refused');
if(!handleRightClickUnfold(cy.getElementById(node.id())) || !edge('start','e1') || !edge('middle','e2'))
 throw new Error('unfold lost original scoped outcomes');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_backend_call_refold_keeps_score_unavailable_after_inner_exception_fold(self):
        net = '''{compounds:[{id:'fn',label:'fn()',function_name:'fn',call_refolding:{version:1,
            call_transition:{id:'call',label:'fn()'},call_input_arcs:[{source:'in',target:'call',weight:1}],
            call_output_arcs:[{source:'call',target:'out',weight:1}],exception_transitions:[],exception_input_arcs:[],exception_output_arcs:[]}}],
          places:[{id:'in',label:'in',initial_tokens:1},{id:'out',label:'out'},
            {id:'loop',label:'loop',parent:'fn'},{id:'middle',label:'middle',parent:'fn'},
            {id:'handler',label:'handler',parent:'fn'}],
          transitions:[{id:'enter',label:'enter',parent:'fn'},{id:'one',label:'one',parent:'fn'},
            {id:'two',label:'two',parent:'fn'}, {id:'error',label:'error',parent:'fn',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'two'}},
            {id:'finish',label:'finish',parent:'fn',metadata:{boundary_exit:{scope:'fn',role:'normal'}}}],
          arcs:[{source:'in',target:'enter'},{source:'enter',target:'loop'},
            {source:'loop',target:'one'},{source:'one',target:'middle'},{source:'middle',target:'two'},
            {source:'two',target:'loop'},{source:'middle',target:'error'},{source:'error',target:'handler'},
            {source:'handler',target:'finish'},{source:'finish',target:'out'}]}'''
        logic = r"""
global.trackScoreState=true;global.reductionOutcome='completed_structured';
global.payload={final_sm:42,final_sm_available:true,incomplete_reason:null};
const result=handleFoldEntireFunction(cy.getElementById('fn'));
if(!result.success || !result.folded.some(item=>item.foldType==='exception_sequence')) throw new Error('exception sequence did not execute: '+JSON.stringify(result));
if(reductionOutcome!=='incomplete' || payload.final_sm!==null || payload.final_sm_available!==false || result.finalSmAvailable!==false)
 throw new Error('inner exception sequence retained an unvalidated final score');
if(!viewerActionHistory.undo() || reductionOutcome!=='completed_structured' || payload.final_sm!==42) throw new Error('Undo did not restore prior score state');
if(!viewerActionHistory.redo() || reductionOutcome!=='incomplete' || payload.final_sm_available!==false) throw new Error('Redo did not restore score deferral');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_browser_call_refold_keeps_score_unavailable_after_inner_exception_fold(self):
        net = '''{places:[{id:'in',label:'in',initial_tokens:1},{id:'out',label:'out'}],
          transitions:[{id:'call',label:'fn()',resolved:true,resolved_to:'fn'}],
          arcs:[{source:'in',target:'call'},{source:'call',target:'out'}]}'''
        logic = r"""
global.trackScoreState=true;global.reductionOutcome='completed_structured';
global.payload={final_sm:42,final_sm_available:true,incomplete_reason:null};
calleeNetsMap.fn={places:[{id:'start',label:'start',metadata:{boundary_role:'source'}},
  {id:'end',label:'end',metadata:{boundary_role:'normal_exit'}}, {id:'loop',label:'loop'},
  {id:'middle',label:'middle'}, {id:'handler',label:'handler'}],
 transitions:[{id:'enter',label:'enter'},{id:'one',label:'one'},{id:'two',label:'two'},
  {id:'error',label:'error',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'two'}},
  {id:'finish',label:'finish'}],
 arcs:[{source:'start',target:'enter'},{source:'enter',target:'loop'},
  {source:'loop',target:'one'},{source:'one',target:'middle'},{source:'middle',target:'two'},
  {source:'two',target:'loop'},{source:'middle',target:'error'},{source:'error',target:'handler'},
  {source:'handler',target:'finish'},{source:'finish',target:'end'}]};
cy.getElementById('call').emit('tap');
if(!expandedNodes.has('call'))throw new Error('expansion failed');
const result=handleFoldEntireFunction(cy.getElementById('call'));
if(!result.success || !result.folded.some(item=>item.foldType==='exception_sequence')) throw new Error('exception sequence did not execute: '+JSON.stringify(result));
if(reductionOutcome!=='incomplete' || payload.final_sm!==null || payload.final_sm_available!==false || result.finalSmAvailable!==false)
 throw new Error('inner exception sequence retained an unvalidated final score');
if(!viewerActionHistory.undo() || reductionOutcome!=='completed_structured' || payload.final_sm!==42) throw new Error('Undo did not restore prior score state');
if(!viewerActionHistory.redo() || reductionOutcome!=='incomplete' || payload.final_sm_available!==false) throw new Error('Redo did not restore score deferral');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_nested_browser_refold_retains_new_caller_exception_boundary(self):
        net = '''{places:[{id:'start',label:'start',initial_tokens:1},{id:'end',label:'end'}],
          transitions:[{id:'outer',label:'outer()',resolved:true,resolved_to:'outer'}],
          arcs:[{source:'start',target:'outer'},{source:'outer',target:'end'}]}'''
        logic = r"""
calleeNetsMap.outer={places:[{id:'s',label:'start'},{id:'e',label:'end'}],
 transitions:[{id:'inner',label:'inner()',resolved:true,resolved_to:'inner'}],
 arcs:[{source:'s',target:'inner'},{source:'inner',target:'e'}]};
calleeNetsMap.inner={places:[{id:'s',label:'start'},{id:'e',label:'end'},{id:'x',label:'exception_end'}],
 transitions:[{id:'return',label:'return'},{id:'raise',label:'raise'}],
 arcs:[{source:'s',target:'return'},{source:'return',target:'e'},{source:'s',target:'raise'},{source:'raise',target:'x'}]};
cy.getElementById('outer').emit('tap');cy.getElementById('outer__inner').emit('tap');
const boundary='outer__exception_end',raise='outer__inner__raise';
function edge(s,t){return cy.edges().some(e=>e.source().id()===s && e.target().id()===t);}
if(!edge(raise,boundary))throw new Error('nested raise did not reach caller boundary');
const {serializeFoldStateSnapshot,parseFoldStateSnapshot}=require('./code2petri/viewer/engine/session_snapshot.js');
const doc={title:'nested',sourceFile:'/test.py',filename:'test.py',functionName:'test',mode:'fold',originalNet:net,compounds:[],foldSteps:[],calleeNets:calleeNetsMap,expandedNodes:Array.from(expandedNodes.entries()),playback:{currentStep:0,totalSteps:0}};
const saved=serializeFoldStateSnapshot({cy,engine:foldEngine,document:doc});
const malformed=JSON.parse(JSON.stringify(saved)); malformed.document.expandedNodes[0][1].collapseExceptionRefusal=5;
let invalid=false;try{parseFoldStateSnapshot(JSON.stringify(malformed));}catch(e){invalid=true;}
if(!invalid)throw new Error('malformed nested collapse refusal was accepted');
const reopened=parseFoldStateSnapshot(saved);cy.edges().remove();cy.nodes().remove();cy.add(reopened.elements);
expandedNodes.clear();reopened.document.expandedNodes.forEach(entry=>expandedNodes.set(entry[0],entry[1]));
const result=handleFoldEntireFunction(cy.getElementById('outer__inner'));
if(!result.success)throw new Error('nested refold failed');
const alternatives=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of==='outer__inner');
if(alternatives.length!==1 || !edge('start',alternatives[0].id()) || !edge(alternatives[0].id(),boundary))
 throw new Error('refold lost nested exceptional caller outcome');
if(!handleRightClickUnfold(cy.getElementById('outer__inner')) || !edge(raise,boundary))
 throw new Error('local unfold failed to restore nested route');
if(!handleFoldEntireFunction(cy.getElementById('outer'))) throw new Error('outer refold failed');
const outerAlternatives=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of==='outer');
if(outerAlternatives.length!==1 || !edge(outerAlternatives[0].id(),boundary)) throw new Error('outer refold lost propagated exceptional outcome');
if(!handleRightClickUnfold(cy.getElementById('outer')) || !edge(raise,boundary)) throw new Error('outer unfold lost nested route');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_browser_call_refold_refuses_incompatible_exception_weights(self):
        net = '''{places:[{id:'start',label:'start',initial_tokens:1},{id:'end',label:'end'}],
          transitions:[{id:'call',label:'fn()',resolved:true,resolved_to:'fn'}],
          arcs:[{source:'start',target:'call'},{source:'call',target:'end'}]}'''
        logic = r"""
calleeNetsMap.fn={places:[{id:'s',label:'start'},{id:'e',label:'end'},{id:'x',label:'exception_end'}],
 transitions:[{id:'return',label:'return'},{id:'e1',label:'raise one'},{id:'e2',label:'raise two'}],
 arcs:[{source:'s',target:'return'},{source:'return',target:'e'},
  {source:'s',target:'e1'},{source:'e1',target:'x',weight:1},
  {source:'s',target:'e2'},{source:'e2',target:'x',weight:2}]};
cy.getElementById('call').emit('tap');
const before=JSON.stringify(cy.elements().jsons()), depth=viewerActionHistory.undoStack.length;
const result=handleFoldEntireFunction(cy.getElementById('call'));
if(result.success || !result.message.includes('incompatible exception-exit weights') || !expandedNodes.has('call') ||
 JSON.stringify(cy.elements().jsons())!==before || viewerActionHistory.undoStack.length!==depth)
 throw new Error('weighted incompatible refolding did not preserve expanded graph');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_nested_call_adds_distinct_exception_to_enclosing_refold(self):
        net = '''{places:[{id:'start',label:'start',initial_tokens:1},{id:'end',label:'end'},
             {id:'handler_a',label:'handler a'},{id:'handler_b',label:'handler b'}],
          transitions:[{id:'outer',label:'outer()',resolved:true,resolved_to:'outer'},
             {id:'outer_error',label:'exception',tau:0,exception_alternative:true,exception_alternative_of:'outer',metadata:{exception_alternative:true,exception_alternative_of:'outer'}}],
          arcs:[{source:'start',target:'outer'},{source:'outer',target:'end'},
             {source:'start',target:'outer_error'},{source:'outer_error',target:'handler_a'}]}'''
        logic = r"""
calleeNetsMap.outer={places:[{id:'s',label:'start'},{id:'e',label:'end'},{id:'x',label:'exception_end'}],
 transitions:[{id:'inner',label:'inner()',resolved:true,resolved_to:'inner'},{id:'raise',label:'raise'}],
 arcs:[{source:'s',target:'inner'},{source:'inner',target:'e'},{source:'s',target:'raise'},{source:'raise',target:'x'}]};
calleeNetsMap.inner={places:[{id:'s',label:'start'},{id:'e',label:'end'},{id:'x',label:'exception_end'}],
 transitions:[{id:'return',label:'return'},{id:'raise',label:'raise'}],
 arcs:[{source:'s',target:'return'},{source:'return',target:'e'},{source:'s',target:'raise'},{source:'raise',target:'x'}]};
cy.getElementById('outer').emit('tap');
cy.add({group:'nodes',data:{id:'inner_error',label:'error',parent:'outer',tau:0,exception_alternative:true,exception_alternative_of:'outer__inner',metadata:{exception_alternative:true,exception_alternative_of:'outer__inner'}},classes:'transition'});
cy.add([{group:'edges',data:{id:'inerr',source:'start',target:'inner_error'}},{group:'edges',data:{id:'outerr',source:'inner_error',target:'handler_b'}}]);
cy.getElementById('outer__inner').emit('tap');
function edge(s,t){return cy.edges().some(e=>e.source().id()===s&&e.target().id()===t);}
if(!edge('outer__inner__raise','handler_b') || !edge('outer__raise','handler_a')) throw new Error('distinct nested paths missing');
const result=handleFoldEntireFunction(cy.getElementById('outer'));
if(!result.success)throw new Error('outer refold refused: '+JSON.stringify(result));
const alternatives=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of==='outer');
if(alternatives.length!==2 || !alternatives.every(n=>edge('start',n.id())) ||
 !alternatives.some(n=>edge(n.id(),'handler_a')) || !alternatives.some(n=>edge(n.id(),'handler_b')))
 throw new Error('outer refold lost distinct competing outcomes');
btnExportPnml.click();
if(!lastCreatedBlob || !alternatives.every(n=>lastCreatedBlob.content.includes('source="start" target="'+n.id()+'"')) ||
 !alternatives.some(n=>lastCreatedBlob.content.includes('source="'+n.id()+'" target="handler_a"')) ||
 !alternatives.some(n=>lastCreatedBlob.content.includes('source="'+n.id()+'" target="handler_b"'))) throw new Error('PNML lost nested alternatives');
const {serializeFoldStateSnapshot,parseFoldStateSnapshot}=require('./code2petri/viewer/engine/session_snapshot.js');
const saved=parseFoldStateSnapshot(serializeFoldStateSnapshot({cy,engine:foldEngine,document:{
 title:'nested',sourceFile:'/test.py',filename:'test.py',functionName:'test',mode:'fold',originalNet:net,compounds:[],foldSteps:[],calleeNets:calleeNetsMap,expandedNodes:Array.from(expandedNodes.entries()),playback:{currentStep:0,totalSteps:0}}}));
cy.edges().remove();cy.nodes().remove();cy.add(saved.elements);expandedNodes.clear();saved.document.expandedNodes.forEach(e=>expandedNodes.set(e[0],e[1]));
if(!handleRightClickUnfold(cy.getElementById('outer')) || !edge('outer__inner__raise','handler_b') || !edge('outer__raise','handler_a'))
 throw new Error('outer local unfold lost nested outcomes');
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_outer_refold_preserves_later_edit_using_reserved_restoration_id(self):
        net = '''{places:[{id:'start',label:'start',initial_tokens:1},{id:'end',label:'end'},
             {id:'handler',label:'handler'}],
          transitions:[{id:'outer',label:'outer()',resolved:true,resolved_to:'outer'},
             {id:'outer_error',label:'exception',tau:0,exception_alternative:true,exception_alternative_of:'outer',metadata:{exception_alternative:true,exception_alternative_of:'outer'}}],
          arcs:[{source:'start',target:'outer'},{source:'outer',target:'end'},
             {source:'start',target:'outer_error'},{source:'outer_error',target:'handler'}]}'''
        logic = r"""
calleeNetsMap.outer={places:[{id:'s',label:'start'},{id:'e',label:'end'}],
 transitions:[{id:'return',label:'return'}],arcs:[{source:'s',target:'return'},{source:'return',target:'e'}]};
cy.getElementById('outer').emit('tap');
const restoreArc=expandedNodes.get('outer').restoreElements.find(element=>element.group==='edges');
if(!restoreArc)throw new Error('setup did not reserve a caller edge ID');
const collisionId=restoreArc.data.id;
cy.add({group:'edges',data:{id:collisionId,source:'start',target:'end',weight:3},classes:'arc'});
const before=JSON.stringify(cy.elements().jsons());
const historyDepth=viewerActionHistory.undoStack.length;
const result=handleFoldEntireFunction(cy.getElementById('outer'));
if(result && result.success)throw new Error('refold replaced an unrelated edit that reused a reserved ID');
const laterEdit=cy.getElementById(collisionId);
if(!laterEdit.length || laterEdit.data('source')!=='start' || laterEdit.data('target')!=='end' || laterEdit.data('weight')!==3 ||
   JSON.stringify(cy.elements().jsons())!==before || !expandedNodes.has('outer') ||
   viewerActionHistory.undoStack.length!==historyDepth) {
  throw new Error('collision refusal changed the graph, position, expansion state, or history');
}
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic))
        self.assertEqual(result.returncode, 0, result.stderr)
