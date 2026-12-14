import unittest

from tests.test_html_viewer import _run_node_script, _setup_live_fold_test_harness
from tests.test_viewer_action_history import _generated_viewer_stylesheet_js


class TestExceptionChoiceFold(unittest.TestCase):
    def test_choice_with_distinct_exceptions_round_trips_and_unfolds(self):
        net = '''{
          places:[{id:'start',label:'start',initial_tokens:1},{id:'entry',label:'entry'},{id:'exit',label:'exit'},
                  {id:'ha',label:'handler a',metadata:{boundary_role:'exceptional_exit'}},{id:'hb',label:'handler b',metadata:{boundary_role:'exceptional_exit'}}],
          transitions:[{id:'begin',label:'begin'},{id:'a',label:'a',tau:2},{id:'b',label:'b',tau:3},
            {id:'ea',label:'ea',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'a'}},
            {id:'eb',label:'eb',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'b'}}],
          arcs:[{source:'start',target:'begin'},{source:'begin',target:'entry'},{source:'entry',target:'a'},{source:'a',target:'exit'},
            {source:'entry',target:'b'},{source:'b',target:'exit'},
            {source:'entry',target:'ea'},{source:'ea',target:'ha'},
            {source:'entry',target:'eb'},{source:'eb',target:'hb'}]
        }'''
        logic = r"""
const {serializeFoldStateSnapshot,parseFoldStateSnapshot}=require('./code2petri/viewer/engine/session_snapshot.js');
const {createExceptionDisplay}=require('./code2petri/viewer/engine/exception_display.js');
const display=createExceptionDisplay(cy,null); display.setOpacity(0.7);
const edge=(s,t)=>cy.edges().some(e=>e.source().id()===s&&e.target().id()===t);
if(!handleFoldReduction(cy.getElementById('entry'),null)) throw new Error('choice with exceptions was refused: '+JSON.stringify(foldEngine.canFoldChoiceWithException(cy.getElementById('entry'))));
const id=selectedInspectorNode.id();
const summaries=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===id);
if(summaries.length!==2 || !edge('entry',id) || !edge(id,'exit') ||
   !summaries.every(n=>edge('entry',n.id())) ||
   !summaries.some(n=>edge(n.id(),'ha')) || !summaries.some(n=>edge(n.id(),'hb'))) throw new Error('outcomes lost');
display.refresh();if(!summaries.every(n=>n.style('opacity')==='0.7'))throw new Error('dim setting lost');
display.setOpacity(1);if(!summaries.every(n=>n.style('opacity')==='1'))throw new Error('show setting lost');
if(foldEngine.calculateSMScore()!==6) throw new Error('accumulated contribution changed without derivation');
const doc={title:'choice',sourceFile:'/test.py',filename:'test.py',functionName:'test',mode:'fold',originalNet:net,compounds:[],foldSteps:[],calleeNets:{},expandedNodes:[],playback:{currentStep:0,totalSteps:0}};
const serialized=serializeFoldStateSnapshot({cy,engine:foldEngine,document:doc});
const saved=parseFoldStateSnapshot(serialized);
const corrupt=JSON.parse(JSON.stringify(serialized));
corrupt.elements.find(e=>e.data.id===id).data.consumedSubnet.outcomeRestore.edges.push({group:'edges',data:{id:'forged',source:'entry',target:'exit'}});
let rejected=false;try{parseFoldStateSnapshot(JSON.stringify(corrupt));}catch(e){rejected=true;}
if(!rejected)throw new Error('malformed restoration accepted');
btnExportPnml.click();const xml=lastCreatedBlob&&lastCreatedBlob.content;
if(!xml || !summaries.every(n=>xml.includes('source="entry" target="'+n.id()+'"')))throw new Error('PNML lost competing routes');
if(!viewerActionHistory.undo() || !edge('entry','ea')) throw new Error('undo lost original');
if(!viewerActionHistory.redo() || !edge('entry',id)) throw new Error('redo lost component');
cy.edges().remove();cy.nodes().remove();cy.add(saved.elements);
if(!handleRightClickUnfold(cy.getElementById(id))) throw new Error('unfold refused');
for (const [s,t] of [['entry','a'],['a','exit'],['entry','b'],['b','exit'],['entry','ea'],['ea','ha'],['entry','eb'],['eb','hb']]) if(!edge(s,t))throw new Error('lost '+s+' -> '+t);
display.destroy();
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic, cytoscape_style_js=_generated_viewer_stylesheet_js()))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_while_with_exception_round_trips_and_unfolds(self):
        net = """{
          places:[{id:'start',label:'start',initial_tokens:1},{id:'head',label:'head'},
            {id:'exit',label:'exit'},{id:'failure',label:'failure',metadata:{boundary_role:'exceptional_exit'}}],
          transitions:[{id:'enter',label:'enter',tau:2},{id:'loop',label:'loop',tau:3},{id:'leave',label:'leave',tau:4},
            {id:'err',label:'err',tau:0,metadata:{exception_alternative:true,exception_alternative_of:'loop'}}],
          arcs:[{source:'start',target:'enter'},{source:'enter',target:'head'},
            {source:'head',target:'loop'},{source:'loop',target:'head'},
            {source:'head',target:'leave'},{source:'leave',target:'exit'},
            {source:'head',target:'err'},{source:'err',target:'failure'}]
        }"""
        logic = r"""
const {serializeFoldStateSnapshot,parseFoldStateSnapshot}=require('./code2petri/viewer/engine/session_snapshot.js');
const {createExceptionDisplay}=require('./code2petri/viewer/engine/exception_display.js');
const display=createExceptionDisplay(cy,null); display.setOpacity(0.7);
const edge=(s,t)=>cy.edges().some(e=>e.source().id()===s&&e.target().id()===t);
if(!handleFoldReduction(cy.getElementById('head'),null))throw new Error('while with exception refused');
const id=selectedInspectorNode.id(), summary=cy.nodes().filter(n=>(n.data('metadata')||{}).exception_alternative_of===id);
if(summary.length!==1||!edge('start',id)||!edge(id,'exit')||!edge('start',summary[0].id())||!edge(summary[0].id(),'failure'))throw new Error('while outcomes incorrect');
display.refresh();if(summary[0].style('opacity')!=='0.7')throw new Error('while dim setting lost');
display.setOpacity(1);if(summary[0].style('opacity')!=='1')throw new Error('while show setting lost');
if(foldEngine.calculateSMScore()!==9)throw new Error('while contribution changed without derivation');
const doc={title:'while',sourceFile:'/test.py',filename:'test.py',functionName:'test',mode:'fold',originalNet:net,compounds:[],foldSteps:[],calleeNets:{},expandedNodes:[],playback:{currentStep:0,totalSteps:0}};
const saved=parseFoldStateSnapshot(serializeFoldStateSnapshot({cy,engine:foldEngine,document:doc}));
if(!viewerActionHistory.undo()||!edge('head','err'))throw new Error('undo failed');
if(!viewerActionHistory.redo()||!edge('start',id))throw new Error('redo failed');
cy.edges().remove();cy.nodes().remove();cy.add(saved.elements);
if(!handleRightClickUnfold(cy.getElementById(id)))throw new Error('unfold refused');
for(const [s,t] of [['start','enter'],['enter','head'],['head','loop'],['loop','head'],['head','leave'],['leave','exit'],['head','err'],['err','failure']])if(!edge(s,t))throw new Error('lost '+s+' -> '+t);
display.destroy();
"""
        result = _run_node_script(_setup_live_fold_test_harness(net, logic, cytoscape_style_js=_generated_viewer_stylesheet_js()))
        self.assertEqual(result.returncode, 0, result.stderr)
