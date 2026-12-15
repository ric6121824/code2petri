import json
import os
import re
import subprocess
import tempfile
import unittest

from code2petri.engine import code2petri, discover_context_files
from code2petri.inline import _prefix_occurrence_call_refolding, _splice_callee_net, precompute_callee_nets
from code2petri.model import PetriNet, Place, Transition
from code2petri.symbol_table import SymbolTable
from code2petri.viewer import generate_html
from code2petri.walker_protocol import CallSite


def _production_session_action_harness_js():
    """Return the viewer's actual Save/Open handlers with browser-action stubs."""
    from tests.test_html_viewer import _read_template_html

    html = _read_template_html()
    context = re.search(
        r"function getFoldStateDocumentContext\(\) \{.*?(?=\n      if \(btnSaveSession)", html, re.S
    )
    save = re.search(
        r"if \(btnSaveSession\) \{.*?(?=\n      function restoreFoldStateSnapshot)", html, re.S
    )
    restore = re.search(
        r"function restoreFoldStateSnapshot\(snapshot\) \{.*?(?=\n      if \(btnOpenSession)", html, re.S
    )
    open_handler = re.search(
        r"if \(btnOpenSession && inputOpenSession\) \{.*?(?=\n      function exportCurrentViewerGraph)", html, re.S
    )
    if not all((context, save, restore, open_handler)):
        raise AssertionError("Could not extract production viewer Save/Open Session actions")

    source = r"""
const { downloadFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
let activeDocument = { project_title: 'Dots & Boxes', function_name: 'GameState._edge_for_move', return_metadata: null };
const exceptionDisplay = { getOpacity: () => 1, setOpacity: () => {} };
Object.assign(global.payload, {
  title: 'Dots & Boxes', filename: 'dots_and_boxes.py', source_file: '/frozen/dots_and_boxes.py',
  mode: 'composite', composite_net: net, compounds: net.compounds || []
});
let reductionOutcome = global.reductionOutcome;
let initialNet = net, foldSteps = [], totalSteps = 0, stepNets = [net], initialSm = 0, isFoldMode = false;
const foldControls = { style: {} }, badgeSm = { style: {} }, infoTitle = {}, infoDesc = {};
const selectionFoldControls = null, btnFoldSelectedPlaces = null;
function setActiveDocumentMetadata(metadata) { activeDocument = metadata; }
function setDockedSidebarVisible(visible) { dockedSidebarVisible = visible; }
function makeSessionButton() {
  return { listeners: {}, addEventListener(name, callback) { this.listeners[name] = callback; },
    click() { const listener = this.listeners.click; if (typeof listener === 'function') listener({ stopPropagation() {} }); } };
}
const btnSaveSession = makeSessionButton();
const btnOpenSession = makeSessionButton();
let savedSessionText = '';
const inputOpenSession = {
  listeners: {}, files: [{ name: 'dots-and-boxes.json' }], value: '',
  addEventListener(name, callback) { this.listeners[name] = callback; },
  click() {},
};
global.window = { location: { pathname: '/dots_and_boxes.html' } };
global.setTimeout = function(callback) { if (typeof callback === 'function') callback(); return 0; };
global.FileReader = function() {
  this.readAsText = function() { this.result = savedSessionText; this.onload(); };
};
__CONTEXT__
__SAVE__
__RESTORE__
__OPEN__
"""
    return (source
        .replace("__CONTEXT__", context.group(0).replace("{{TITLE_JSON}}", '"Dots & Boxes"'))
        .replace("__SAVE__", save.group(0))
        .replace("__RESTORE__", restore.group(0))
        .replace("__OPEN__", open_handler.group(0)))


class TestPrecomputeCalleeNets(unittest.TestCase):
    def setUp(self):
        self.game_of_life_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "test_code", "game_of_life")
        )
        self.app_js = os.path.join(self.game_of_life_dir, "app.js")
        self.webgl_js = os.path.join(self.game_of_life_dir, "webgl-engine.js")

        self.symbol_table = SymbolTable()
        self.symbol_table.index_file(self.app_js)
        self.symbol_table.index_file(self.webgl_js)

    def test_precompute_depth_1(self):
        """Validates that depth=1 precomputes top-level resolved callees."""
        call_sites = [
            CallSite(
                caller_file=self.app_js,
                caller_function="loop",
                callee_name="step",
                callee_owner="gpuEngine",
                line_number=120,
                transition_id="t_step",
            ),
            CallSite(
                caller_file=self.app_js,
                caller_function="loop",
                callee_name="stepCpu",
                callee_owner=None,
                line_number=122,
                transition_id="t_step_cpu",
            ),
        ]
        caller_net = PetriNet()
        caller_net.add_place("p0", "start", initial_tokens=1)
        caller_net.add_transition("t_step", "gpuEngine.step()")
        caller_net.add_transition("t_step_cpu", "stepCpu()")
        caller_net.add_place("p1", "end")

        callee_nets = precompute_callee_nets(
            call_sites=call_sites,
            symbol_table=self.symbol_table,
            max_depth=1,
        )

        self.assertIn("WebGLEngine.step", callee_nets)
        self.assertIn("stepCpu", callee_nets)

        # Check structure of WebGLEngine.step
        step_net = callee_nets["WebGLEngine.step"]
        self.assertIn("places", step_net)
        self.assertIn("transitions", step_net)
        self.assertIn("arcs", step_net)
        self.assertGreater(len(step_net["transitions"]), 0)

        # Bare name should also be keyed for easy lookup
        self.assertIn("step", callee_nets)

    def test_precompute_depth_2_nested_calls(self):
        """Validates that depth=2 resolves and precomputes callees called inside callee subnets."""
        # In Game of Life, randomizeBoth calls WebGLEngine.randomize and randomizeCpu (or init calls initShaders)
        call_sites = [
            CallSite(
                caller_file=self.app_js,
                caller_function="init",
                callee_name="initShaders",
                callee_owner="gpuEngine",
                line_number=45,
                transition_id="t_init_shaders",
            ),
        ]
        caller_net = PetriNet()
        caller_net.add_place("p0", "start", initial_tokens=1)
        caller_net.add_transition("t_init_shaders", "gpuEngine.initShaders()")
        caller_net.add_place("p1", "end")

        callee_nets = precompute_callee_nets(
            call_sites=call_sites,
            symbol_table=self.symbol_table,
            max_depth=2,
        )

        self.assertIn("WebGLEngine.initShaders", callee_nets)

    def test_precompute_recursion_guard(self):
        """Validates that recursive functions do not cause an infinite recursion loop."""
        tmp_file = tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False)
        try:
            tmp_file.write(
                "def rec_a(n):\n"
                "    if n > 0:\n"
                "        rec_a(n - 1)\n"
            )
            tmp_file.close()

            st = SymbolTable()
            st.index_file(tmp_file.name)

            caller_net = PetriNet()
            caller_net.add_place("p0", "start", initial_tokens=1)
            caller_net.add_transition("t_rec", "rec_a(10)")
            caller_net.add_place("p1", "end")

            call_sites = [
                CallSite(
                    caller_file=tmp_file.name,
                    caller_function="main",
                    callee_name="rec_a",
                    callee_owner=None,
                    line_number=3,
                    transition_id="t_rec",
                )
            ]

            callee_nets = precompute_callee_nets(
                call_sites=call_sites,
                symbol_table=st,
                max_depth=5,
            )
            self.assertIn("rec_a", callee_nets)
        finally:
            if os.path.exists(tmp_file.name):
                os.remove(tmp_file.name)


class TestExplicitExceptionRouteInlining(unittest.TestCase):
    def _caller_net(self, routes=None):
        caller = PetriNet()
        start = caller.add_place("start", "start", initial_tokens=1)
        normal = caller.add_place("normal", "normal")
        handler_a = caller.add_place("handler_a", "handler a")
        handler_b = caller.add_place("handler_b", "handler b")
        metadata = {"exception_routes": routes} if routes is not None else {}
        call = caller.add_transition("call", "worker()", metadata=metadata)
        exception_a = caller.add_transition("call__exception_a", "exception a", metadata={
            "exception_alternative": True, "exception_alternative_of": "call", "tau": 0
        })
        exception_b = caller.add_transition("call__exception_b", "exception b", metadata={
            "exception_alternative": True, "exception_alternative_of": "call", "tau": 0
        })
        caller.add_arc(start, call)
        caller.add_arc(call, normal)
        caller.add_arc(start, exception_a)
        caller.add_arc(exception_a, handler_a)
        caller.add_arc(start, exception_b)
        caller.add_arc(exception_b, handler_b)
        return caller, call

    def _callee_net(self):
        callee = PetriNet()
        start = callee.add_place("s", "start", initial_tokens=1)
        normal = callee.add_place("e", "end")
        exceptional = callee.add_place("x", "exception_end", metadata={"boundary_role": "exceptional_exit"})
        finish = callee.add_transition("return", "return")
        raise_a = callee.add_transition("raise_a", "raise a")
        raise_b = callee.add_transition("raise_b", "raise b")
        callee.add_arc(start, finish)
        callee.add_arc(finish, normal)
        callee.add_arc(start, raise_a)
        callee.add_arc(raise_a, exceptional)
        callee.add_arc(start, raise_b)
        callee.add_arc(raise_b, exceptional)
        return callee

    def test_backend_inline_routes_each_exception_to_its_explicit_destination(self):
        routes = [
            {"alternative_id": "call__exception_a", "destination_id": "handler_a", "callee_exit_transition_ids": ["raise_a"]},
            {"alternative_id": "call__exception_b", "destination_id": "handler_b", "callee_exit_transition_ids": ["raise_b"]},
        ]
        caller, call = self._caller_net(routes)
        _splice_callee_net(caller, call, self._callee_net(), "worker", set(), callee_name="worker")
        edges = {(arc.source.id, arc.target.id) for arc in caller.arcs}
        self.assertIn(("inline_worker__raise_a", "handler_a"), edges)
        self.assertIn(("inline_worker__raise_b", "handler_b"), edges)
        self.assertNotIn(("inline_worker__raise_a", "handler_b"), edges)
        self.assertNotIn(("inline_worker__raise_b", "handler_a"), edges)
        self.assertNotIn("call__exception_a", {transition.id for transition in caller.transitions})
        call_refolding = next(compound for compound in caller.compounds if compound.function_name == "worker").call_refolding
        self.assertEqual(call_refolding["exception_routes"], [
            {"alternative_id": "call__exception_a", "destination_id": "handler_a",
             "callee_exit_transition_ids": ["inline_worker__raise_a"]},
            {"alternative_id": "call__exception_b", "destination_id": "handler_b",
             "callee_exit_transition_ids": ["inline_worker__raise_b"]},
        ])

    def test_backend_inline_refuses_unmapped_multiple_alternatives_transactionally(self):
        caller, call = self._caller_net()
        before = json.dumps(caller.to_dict(), sort_keys=True)
        with self.assertRaisesRegex(ValueError, "explicit exception route mapping"):
            _splice_callee_net(caller, call, self._callee_net(), "worker", set(), callee_name="worker")
        self.assertEqual(json.dumps(caller.to_dict(), sort_keys=True), before)

    def test_nested_call_refolding_prefixes_routes_and_keeps_callee_exit_ids_local(self):
        record = {
            "version": 1,
            "call_transition": {
                "id": "nested_call", "label": "nested()",
                "metadata": {"exception_routes": [{
                    "alternative_id": "nested_error", "destination_id": "outer_handler",
                    "callee_exit_transition_ids": ["inner_raise"],
                }]},
            },
            "exception_transitions": [{
                "id": "nested_error", "label": "exception",
                "metadata": {"exception_alternative": True, "exception_alternative_of": "nested_call"},
            }],
            "call_input_arcs": [{"source": "source", "target": "nested_call", "weight": 1}],
            "call_output_arcs": [{"source": "nested_call", "target": "normal_exit", "weight": 1}],
            "exception_input_arcs": [{"source": "source", "target": "nested_error", "weight": 1}],
            "exception_output_arcs": [{"source": "nested_error", "target": "exception_end", "weight": 1}],
            "exception_routes": [{
                "alternative_id": "nested_error", "destination_id": "exception_end",
                "callee_exit_transition_ids": ["raised_exit"],
            }],
        }
        mapped = _prefix_occurrence_call_refolding(
            record,
            prefix="outer__",
            fallback_parent="outer_scope",
            source_place_id="source",
            preset_places=[Place("outer_start", "outer start")],
            sink_postsets={"normal_exit": [Place("outer_end", "outer end")],
                           "exception_end": [Place("outer_handler", "handler")]},
            sink_arc_destinations={"nested_error": Place("outer_handler", "handler")},
        )
        self.assertIsNotNone(mapped)
        self.assertEqual(mapped["exception_routes"], [{
            "alternative_id": "outer__nested_error", "destination_id": "outer_handler",
            "callee_exit_transition_ids": ["outer__raised_exit"],
        }])
        self.assertEqual(mapped["call_transition"]["metadata"]["exception_routes"], [{
            "alternative_id": "outer__nested_error", "destination_id": "outer_handler",
            "callee_exit_transition_ids": ["inner_raise"],
        }])
        self.assertEqual(mapped["exception_output_arcs"], [
            {"source": "outer__nested_error", "target": "outer_handler", "weight": 1},
        ])

    def test_real_dots_and_boxes_inline_keeps_both_coercion_callers_distinct(self):
        fixture_path = os.path.join(os.path.dirname(__file__), "fixtures", "dots_and_boxes_ticket77_callers.json")
        with open(fixture_path, "r", encoding="utf-8") as fixture_file:
            fixture = json.load(fixture_file)
        net = fixture["backend_inlined"]
        # The compact fixture preserves refs but omits the registry that a full viewer payload includes.
        function_records = {}
        for compound in net.get("compounds", []):
            reference = compound.get("function_ref")
            if not reference:
                continue
            definition = re.search(r"@(\d+):(\d+)$", reference)
            self.assertIsNotNone(
                definition, f"Frozen function reference has no definition location: {reference}"
            )
            function_records[reference] = {
                "function_name": compound["function_name"],
                "source_file": compound["file"],
                "qualified_name": compound["function_name"],
                "definition_location": {"line": int(definition.group(1)), "column": int(definition.group(2))},
                "analysis_status": "unknown",
                "inferred": [], "inferred_types": [], "observed": [], "observed_types": [],
                "declared": None,
            }
        net["function_metadata_registry"] = function_records
        place_by_id = {place["id"]: place for place in net["places"]}
        compounds = [compound for compound in net["compounds"]
                     if compound.get("function_name") == "GameState._coerce_direction"]
        self.assertEqual(len(compounds), 2, "Depth-3 backend inline should preserve both real call occurrences")
        self.assertTrue(all(compound.get("call_refolding") for compound in compounds),
                        "Backend inline should retain call-refolding restoration for both occurrences")
        expected_by_context = {
            "_edge_for_move": ("p3", "except_entry"),
            "_adjacent_boxes": ("p_exception_end", "exception_end"),
        }
        for compound in compounds:
            context = next(name for name in expected_by_context if name in compound["id"])
            expected_id, expected_label = expected_by_context[context]
            exits = [transition for transition in net["transitions"]
                     if transition.get("parent") == compound["id"] and
                     transition["label"].startswith("raise ValueError") and
                     (transition.get("metadata") or {}).get("boundary_exit", {}).get("role") == "exceptional"]
            self.assertEqual(len(exits), 1, f"{context} should preserve its unsupported-direction escape")
            destinations = [arc["target"] for arc in net["arcs"] if arc["source"] == exits[0]["id"]]
            self.assertEqual(destinations, [expected_id], f"{context} reached the wrong enclosing destination")
            self.assertEqual(place_by_id[expected_id]["label"], expected_label)
            normal_exits = [transition for transition in net["transitions"]
                            if transition.get("parent") == compound["id"] and
                            (transition.get("metadata") or {}).get("boundary_exit", {}).get("role") == "normal"]
            self.assertTrue(normal_exits, f"{context} lost its normally returning coercion routes")

        logic = r"""
const cases=[
  ['inline_GameState._edge_for_move__compound_GameState__coerce_direction',
   'inline_GameState._edge_for_move__t7__exception','p3',
   'inline_GameState._edge_for_move__inline_GameState._coerce_direction__t11'],
  ['inline_GameState._adjacent_boxes__compound_GameState__coerce_direction',
   'inline_GameState._adjacent_boxes__t1__exception','p_exception_end',
   'inline_GameState._adjacent_boxes__inline_GameState._coerce_direction_t1__t11']
];
function hasEdge(source,target){return cy.edges().some(edge=>edge.source().id()===source&&edge.target().id()===target);}
function saveAndOpen(scope,destination,nestedRaise){
 btnSaveSession.click();
 if(!lastCreatedBlob||!downloadedFilename.endsWith('.json'))throw new Error('Production Save Session action did not download JSON');
 const stored=JSON.parse(lastCreatedBlob.content);
 const savedCaller=stored.elements.some(element=>element.data&&element.data.id===scope)||
   (stored.document.originalNet.compounds||[]).some(compound=>compound.id===scope);
 if(!savedCaller)throw new Error('Session omitted the real caller identity');
 savedSessionText=lastCreatedBlob.content;
 btnOpenSession.click();
 inputOpenSession.listeners.change();
 if(!hasEdge(nestedRaise,destination))throw new Error('Production Open Session lost backend caller destination '+destination);
 if(viewerActionHistory.undoStack.length!==0)throw new Error('Open Session did not reset action history');
}
let exportedPnml=[];
for(const [scope,summary,destination,nestedRaise] of cases){
 saveAndOpen(scope,destination,nestedRaise);
 const before=viewerActionHistory.undoStack.length;
 const result=handleFoldEntireFunction(cy.getElementById(scope));
 if(!result.success||!result.complete||result.finalSmAvailable!==false)
   throw new Error('Production inline fold failed for '+scope+': '+JSON.stringify(result));
 if(viewerActionHistory.undoStack.length!==before+1)
   throw new Error('Production inline fold did not group its reductions into one history action');
 if(!hasEdge(summary,destination))throw new Error('Backend inline fold lost the expected destination for '+scope);
 if(!viewerActionHistory.undo())throw new Error('Undo refused production backend inline fold');
 if(!hasEdge(nestedRaise,destination))
   throw new Error('Undo did not restore the nested real caller route for '+scope);
 if(!viewerActionHistory.redo()||!hasEdge(summary,destination))
   throw new Error('Redo did not restore the backend inline fold route for '+scope);
 const unfoldTargets=cy.nodes('.component').filter(node=>{
   const restoration=node.data('function_restoration');
   return restoration&&restoration.elements.some(element=>element.data&&element.data.id===nestedRaise);
 });
 if(unfoldTargets.length!==1)throw new Error('Expected one caller-specific backend inline component to locally unfold for '+scope);
 const unfolded=handleRightClickUnfold(unfoldTargets[0]);
 if(!unfolded||unfolded.success===false||!hasEdge(nestedRaise,destination))
   throw new Error('Production local Unfold lost nested caller route for '+scope+': '+JSON.stringify(unfolded));
 btnExportPnml.click();
 if(!lastCreatedBlob||!downloadedFilename.endsWith('.pnml'))throw new Error('Production PNML export action did not download XML');
 exportedPnml.push(lastCreatedBlob.content);
}
for(const xml of exportedPnml)console.log('PNML_START'+xml+'PNML_END');
console.log('PASS');
"""
        from tests.test_html_viewer import _run_node_script, _setup_live_fold_test_harness
        result = _run_node_script(_setup_live_fold_test_harness(json.dumps(net), _production_session_action_harness_js() + logic))
        self.assertEqual(result.returncode, 0, f"Real Dots & Boxes backend inline fold failed: {result.stderr}")
        self.assertIn("PASS", result.stdout)
        import xml.etree.ElementTree as ET
        pnml_documents = re.findall(r"PNML_START(.*?)PNML_END", result.stdout, re.S)
        self.assertEqual(len(pnml_documents), 2)
        pnml_ns = {"p": "http://www.pnml.org/version-2009/grammar/pnml"}
        for xml, (_, _, destination, nested_raise) in zip(pnml_documents, [
            ("edge", None, "p3", "inline_GameState._edge_for_move__inline_GameState._coerce_direction__t11"),
            ("adjacent", None, "p_exception_end", "inline_GameState._adjacent_boxes__inline_GameState._coerce_direction_t1__t11"),
        ]):
            arcs = ET.fromstring(xml).findall(".//p:arc", pnml_ns)
            routes = [arc for arc in arcs if arc.get("source") == nested_raise and arc.get("target") == destination]
            source_arcs = [arc for arc in arcs if arc.get("source") == nested_raise]
            self.assertEqual(
                len(routes), 1,
                f"PNML lost backend inline route {nested_raise} -> {destination}; "
                f"got {[(arc.get('source'), arc.get('target')) for arc in source_arcs]}",
            )


def _get_viewer_functions() -> str:
    """Extracts findBoundaryPlaces and netToElements directly from template.html."""
    import re
    template_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "code2petri", "viewer", "template.html")
    )
    with open(template_path, "r", encoding="utf-8") as f:
        html = f.read()

    m1 = re.search(r"(function findBoundaryPlaces\(calleeNet\) \{[\s\S]*?\n      \})", html)
    m2 = re.search(r"(function getCompoundDepthPresentation\(compoundId, getParentId\) \{[\s\S]*?\n      \})", html)
    m3 = re.search(r"(function netToElements\(net(?:, expansionIds)?\) \{[\s\S]*?\n      \})", html)
    if not m1 or not m2 or not m3:
        raise ValueError("Could not extract findBoundaryPlaces or netToElements from template.html")
    return f"{m1.group(1)}\n{m2.group(1)}\n{m3.group(1)}\n"


def _get_current_graph_expansion_functions() -> str:
    import re

    template_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "code2petri", "viewer", "template.html")
    )
    with open(template_path, "r", encoding="utf-8") as template_file:
        html = template_file.read()
    patterns = [
        r"(function collectDescendantNodeIds\(elements, rootNodeIds\) \{[\s\S]*?\n      \})",
        r"(function currentGraphToNet\(\) \{[\s\S]*?\n      \})",
        r"(function buildCurrentGraphWithExpandedCall\(parentId, calleeName\) \{[\s\S]*?\n      \})",
        r"(function collapseCallExpansion\(elements, parentId, expansionState(?:, additionalRemovalNodeIds)?\) \{[\s\S]*?\n      \})",
    ]
    matches = [re.search(pattern, html) for pattern in patterns]
    if any(match is None for match in matches):
        raise ValueError("Could not extract current graph expansion and restoration functions")
    return "\n".join(match.group(1) for match in matches if match is not None)


class TestCytoscapeClientSideExpansion(unittest.TestCase):
    """Verifies Cytoscape compound node expansion, rewiring, and collapse via Node.js."""

    def test_expanding_and_collapsing_preserves_current_graph_edits(self):
        viewer_fns = _get_viewer_functions()
        current_graph_fns = _get_current_graph_expansion_functions()
        node_script = f"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');

{viewer_fns}
{current_graph_fns}

const initialNet = {{
  places: [
    {{ id: 'caller_start', label: 'start', initial_tokens: 1 }},
    {{ id: 'normal_after', label: 'after call' }},
    {{ id: 'caught', label: 'except_entry' }},
    {{ id: 'unrelated_start', label: 'unrelated start', parent: 'unrelated_compound' }},
    {{ id: 'unrelated_end', label: 'unrelated end' }}
  ],
  transitions: [
    {{ id: 'call', label: 'worker()', resolved: true, resolved_to: 'worker', metadata: {{ tau: 1.0 }} }},
    {{ id: 'call__exception', label: 'exception: worker()', metadata: {{ exception_alternative: true, exception_alternative_of: 'call' }} }},
    {{ id: 'unrelated_one', label: 'first unrelated step' }},
    {{ id: 'unrelated_two', label: 'second unrelated step' }}
  ],
  compounds: [{{ id: 'unrelated_compound', label: 'Unrelated Scope', function_name: 'unrelated_scope', file: 'scope.py', function_ref: 'scope-ref' }}],
  arcs: [
    {{ id: 'call_in', source: 'caller_start', target: 'call', weight: 1 }},
    {{ id: 'call_out', source: 'call', target: 'normal_after', weight: 1 }},
    {{ id: 'call_exception_in', source: 'caller_start', target: 'call__exception', weight: 1 }},
    {{ id: 'call_exception_out', source: 'call__exception', target: 'caught', weight: 1 }},
    {{ id: 'unrelated_in', source: 'unrelated_start', target: 'unrelated_one', weight: 2 }},
    {{ id: 'unrelated_middle', source: 'unrelated_one', target: 'unrelated_two', weight: 2 }},
    {{ id: 'unrelated_out', source: 'unrelated_two', target: 'unrelated_end', weight: 2 }}
  ]
}};
const calleeNetsMap = {{ worker: {{
  places: [{{ id: 'worker_start', label: 'start' }}, {{ id: 'worker_end', label: 'end' }}],
  transitions: [{{ id: 'return', label: 'return' }}],
  arcs: [{{ source: 'worker_start', target: 'return', weight: 1 }}, {{ source: 'return', target: 'worker_end', weight: 1 }}]
}} }};
const expandedNodes = new Map();
const cy = cytoscape({{ headless: true, elements: netToElements(initialNet) }});
cy.getElementById('unrelated_one').remove();
cy.getElementById('unrelated_two').remove();
cy.add({{ group: 'nodes', data: {{ id: 't_C7', label: 'kept manual fold', raw_label: 'kept manual fold', type: 'Opaque Transition', is_opaque: true, tau: 7, metadata: {{ opaque: true, tau: 7, component_type: 'sequence' }} }}, classes: 'transition opaque component', position: {{ x: 321, y: 123 }} }});
cy.add([
  {{ group: 'edges', data: {{ id: 'manual_fold_in', source: 'unrelated_start', target: 't_C7', weight: 4 }}, classes: 'arc' }},
  {{ group: 'edges', data: {{ id: 'manual_fold_out', source: 't_C7', target: 'unrelated_end', weight: 5 }}, classes: 'arc' }}
]);
cy.getElementById('unrelated_start').data('raw_label', 'renamed by user');
cy.getElementById('unrelated_start').data('custom_name', 'renamed by user');
cy.getElementById('unrelated_start').data('metadata', {{ user_tag: 'keep-me' }});
const expandedElements = buildCurrentGraphWithExpandedCall('call', 'worker');
cy.elements().remove();
cy.add(expandedElements);
const expandedCy = cy;
if (!expandedCy.getElementById('t_C7').length || expandedCy.getElementById('unrelated_one').length) throw new Error('Expansion replaced or resurrected an unrelated live fold');
if (expandedCy.getElementById('t_C7').data('tau') !== 7 || expandedCy.getElementById('t_C7').position().x !== 321) throw new Error('Expansion changed an unrelated fold weight or position');
if (expandedCy.getElementById('unrelated_start').data('custom_name') !== 'renamed by user' || expandedCy.getElementById('unrelated_start').data('metadata').user_tag !== 'keep-me') throw new Error('Expansion discarded an unrelated name or metadata edit');
if (!expandedCy.getElementById('unrelated_compound').hasClass('compound') ||
    expandedCy.getElementById('unrelated_compound').data('function_ref') !== 'scope-ref' ||
    expandedCy.getElementById('unrelated_start').data('parent') !== 'unrelated_compound') {{
  throw new Error('Expansion changed an unrelated compound container or its hierarchy');
}}
if (expandedCy.edges().filter(function(edge) {{ return edge.id() === 'manual_fold_in'; }}).data('weight') !== 4) throw new Error('Expansion discarded an unrelated live arc weight');
const collapsedElements = collapseCallExpansion(expandedCy.elements().jsons(), 'call', expandedNodes.get('call'));
if (!collapsedElements) throw new Error('Expansion did not retain local collapse restoration data');
expandedCy.elements().remove();
expandedCy.add(collapsedElements);
const collapsedCy = expandedCy;
if (collapsedCy.getElementById('call').hasClass('compound') || !collapsedCy.getElementById('call__exception').length) throw new Error('Collapse did not restore the opaque call and its paired exception alternative');
if (collapsedCy.getElementById('call__return').length || !collapsedCy.getElementById('t_C7').length) throw new Error('Collapse left callee nodes behind or discarded unrelated edits');
if (collapsedCy.getElementById('unrelated_start').data('custom_name') !== 'renamed by user') throw new Error('Collapse discarded an unrelated committed name');
console.log('PASS');
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Current-graph expansion preservation failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_expansion_routes_each_explicit_callee_outcome_to_its_caller_destination(self):
        viewer_fns = _get_viewer_functions()
        node_script = f"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');

{viewer_fns}

const callerNet = {{
  places: [
    {{ id: 'caller_start', label: 'start', initial_tokens: 1 }},
    {{ id: 'normal_after', label: 'after call' }},
    {{ id: 'caught', label: 'except_entry' }}
  ],
  transitions: [
    {{ id: 'call', label: 'worker()', resolved: true, resolved_to: 'worker', metadata: {{ tau: 1.0 }} }},
    {{ id: 'call__exception', label: 'exception: worker()', metadata: {{ exception_alternative: true, exception_alternative_of: 'call' }} }}
  ],
  arcs: [
    {{ source: 'caller_start', target: 'call', weight: 1 }},
    {{ source: 'call', target: 'normal_after', weight: 1 }},
    {{ source: 'caller_start', target: 'call__exception', weight: 1 }},
    {{ source: 'call__exception', target: 'caught', weight: 1 }}
  ]
}};
const calleeNet = {{
  places: [
    {{ id: 'callee_start', label: 'start', initial_tokens: 1 }},
    {{ id: 'callee_internal', label: 'work', initial_tokens: 9 }},
    {{ id: 'callee_end', label: 'end' }},
    {{ id: 'callee_exception_end', label: 'exception_end' }}
  ],
  transitions: [
    {{ id: 'return', label: 'return value', metadata: {{ tau: 2.5, call_results: [{{ transition_id: 'return', call_site_id: 'worker:return' }}] }} }},
    {{ id: 'raise', label: 'raise ValueError', metadata: {{ tau: 1.25 }} }}
  ],
  arcs: [
    {{ source: 'callee_start', target: 'return', weight: 1 }},
    {{ source: 'return', target: 'callee_end', weight: 2 }},
    {{ source: 'callee_start', target: 'raise', weight: 1 }},
    {{ source: 'raise', target: 'callee_exception_end', weight: 3 }}
  ]
}};
const expandedNodes = new Map([['call', {{ calleeName: 'worker' }}]]);
const calleeNetsMap = {{ worker: calleeNet }};
const elements = netToElements(callerNet);
const cy = cytoscape({{ headless: true, elements: elements }});
function edge(source, target) {{
  return cy.edges().filter(function(item) {{
    return item.data('source') === source && item.data('target') === target;
  }});
}}
if (edge('call__return', 'normal_after').length !== 1) throw new Error('Normal completion did not reach the call’s normal continuation');
if (edge('call__raise', 'caught').length !== 1) throw new Error('Exceptional completion did not reach the paired caller handler');
if (edge('call__return', 'caught').length || edge('call__raise', 'normal_after').length) throw new Error('Expansion crossed normal and exceptional outcomes');
if (cy.getElementById('call__exception').length) throw new Error('The replaced opaque exception alternative remained live');
if (cy.getElementById('call__callee_exception_end').length) throw new Error('Callee exceptional boundary remained as a disconnected internal exit');
if (cy.getElementById('call__callee_internal').data('initial_tokens') !== 0) throw new Error('Expansion added an invocation token from an internal callee marking');
if (edge('call__return', 'normal_after').data('weight') !== 2 || edge('call__raise', 'caught').data('weight') !== 3) throw new Error('Expansion discarded callee exit arc weights');
if (cy.getElementById('call__return').data('call_results')[0].transition_id !== 'call__return') throw new Error('Expansion did not remap call-result ownership');
if (cy.getElementById('call').data('tau') !== 0) throw new Error('Expanded call container still contributes its original transition weight');
const transitionIds = cy.nodes('.transition').filter(function(transition) {{ return !transition.hasClass('compound'); }})
  .map(function(transition) {{ return transition.id(); }});
const inputs = new Map(transitionIds.map(function(id) {{ return [id, []]; }}));
const outputs = new Map(transitionIds.map(function(id) {{ return [id, []]; }}));
cy.edges().forEach(function(arc) {{
  const source = arc.data('source');
  const target = arc.data('target');
  const weight = Number(arc.data('weight') || 1);
  if (inputs.has(target)) inputs.get(target).push([source, weight]);
  if (outputs.has(source)) outputs.get(source).push([target, weight]);
}});
const queue = [{{ caller_start: 1 }}];
const seen = new Set();
let normalReached = false;
let exceptionReached = false;
let bothReached = false;
while (queue.length) {{
  const marking = queue.shift();
  const key = JSON.stringify(Object.keys(marking).sort().map(function(id) {{ return [id, marking[id]]; }}));
  if (seen.has(key)) continue;
  seen.add(key);
  normalReached = normalReached || Boolean(marking.normal_after);
  exceptionReached = exceptionReached || Boolean(marking.caught);
  bothReached = bothReached || (Boolean(marking.normal_after) && Boolean(marking.caught));
  transitionIds.forEach(function(id) {{
    const preset = inputs.get(id);
    if (!preset.every(function(pair) {{ return (marking[pair[0]] || 0) >= pair[1]; }})) return;
    const next = Object.assign({{}}, marking);
    preset.forEach(function(pair) {{ next[pair[0]] -= pair[1]; }});
    outputs.get(id).forEach(function(pair) {{ next[pair[0]] = (next[pair[0]] || 0) + pair[1]; }});
    Object.keys(next).forEach(function(placeId) {{ if (next[placeId] === 0) delete next[placeId]; }});
    queue.push(next);
  }});
}}
if (!normalReached || !exceptionReached || bothReached) throw new Error('Reachable execution did not preserve alternative normal/error outcomes');
console.log('PASS');
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Outcome-aware browser expansion failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_multiple_caller_exception_alternatives_require_and_follow_explicit_routes(self):
        viewer_fns = _get_viewer_functions()
        current_graph_fns = _get_current_graph_expansion_functions()
        script = f"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
{viewer_fns}
{current_graph_fns}
const callerNet = {{
  places: [
    {{id:'start',label:'start',initial_tokens:1}}, {{id:'normal',label:'normal'}},
    {{id:'handler_a',label:'handler a'}}, {{id:'handler_b',label:'handler b'}}
  ],
  transitions: [
    {{id:'call',label:'worker()',resolved:true,resolved_to:'worker',metadata:{{exception_routes:[
      {{alternative_id:'call__exception_a',destination_id:'handler_a',callee_exit_transition_ids:['raise_a']}},
      {{alternative_id:'call__exception_b',destination_id:'handler_b',callee_exit_transition_ids:['raise_b']}}
    ]}}}},
    {{id:'call__exception_a',label:'exception a',metadata:{{exception_alternative:true,exception_alternative_of:'call',tau:0}}}},
    {{id:'call__exception_b',label:'exception b',metadata:{{exception_alternative:true,exception_alternative_of:'call',tau:0}}}}
  ],
  arcs: [
    {{source:'start',target:'call'}}, {{source:'call',target:'normal'}},
    {{source:'start',target:'call__exception_a'}}, {{source:'call__exception_a',target:'handler_a'}},
    {{source:'start',target:'call__exception_b'}}, {{source:'call__exception_b',target:'handler_b'}}
  ]
}};
const calleeNetsMap = {{worker:{{
  places:[{{id:'s',label:'start'}},{{id:'e',label:'end'}},{{id:'x',label:'exception_end'}}],
  transitions:[{{id:'return',label:'return'}},{{id:'raise_a',label:'raise a'}},{{id:'raise_b',label:'raise b'}}],
  arcs:[{{source:'s',target:'return'}},{{source:'return',target:'e'}},
    {{source:'s',target:'raise_a'}},{{source:'raise_a',target:'x'}},
    {{source:'s',target:'raise_b'}},{{source:'raise_b',target:'x'}}]
}}}};
const expandedNodes = new Map();
const cy = cytoscape({{headless:true,elements:netToElements(callerNet)}});
function expand() {{ const graph=buildCurrentGraphWithExpandedCall('call','worker');cy.elements().remove();cy.add(graph); }}
expand();
function edge(s,t) {{return cy.edges().some(e=>e.source().id()===s&&e.target().id()===t);}}
if(!edge('call__raise_a','handler_a') || !edge('call__raise_b','handler_b') ||
   edge('call__raise_a','handler_b') || edge('call__raise_b','handler_a'))
 throw new Error('Mapped callee exceptions reached the wrong or multiple handlers');
if(expandedNodes.get('call').exceptionRoutes.length!==2)throw new Error('Validated routes were not retained in expansion state');
const {{parseFoldStateSnapshot}}=require('./code2petri/viewer/engine/session_snapshot.js');
const snapshot={{schemaVersion:1,snapshotType:'code2petri-fold-state',elements:cy.elements().jsons(),
  engine:{{stepCounter:0,cfg:{{}},rememberedCustomNames:[]}},viewport:{{zoom:1,pan:{{x:0,y:0}}}},
  document:{{title:'mapped',sourceFile:'/mapped.py',filename:'mapped.py',functionName:'mapped',mode:'fold',
    originalNet:callerNet,compounds:[],foldSteps:[],calleeNets:calleeNetsMap,
    expandedNodes:Array.from(expandedNodes.entries()),playback:{{currentStep:0,totalSteps:0}}}}}};
parseFoldStateSnapshot(snapshot);
const redirected=JSON.parse(JSON.stringify(snapshot));
redirected.elements.find(e=>e.group==='edges'&&e.data.source==='call__raise_a').data.target='handler_b';
let malformedRouteRejected=false;try{{parseFoldStateSnapshot(redirected);}}catch(error){{malformedRouteRejected=error.message.includes('live expanded exception route');}}
if(!malformedRouteRejected)throw new Error('Session parser accepted a redirected mapped exception route');
const collapsed=collapseCallExpansion(cy.elements().jsons(),'call',expandedNodes.get('call'));
cy.elements().remove();cy.add(collapsed);
if(!cy.getElementById('call__exception_a').length || !cy.getElementById('call__exception_b').length)
 throw new Error('Call collapse did not restore both original alternatives');

const unmapped=JSON.parse(JSON.stringify(callerNet));delete unmapped.transitions[0].metadata.exception_routes;
expandedNodes.clear();
cy.elements().remove();cy.add(netToElements(unmapped));
const before=JSON.stringify(cy.elements().jsons()),historyState=Array.from(expandedNodes.entries());
let refused=false;
try {{ buildCurrentGraphWithExpandedCall('call','worker'); }} catch(error) {{
 refused=error.message.includes('explicit exception route mapping');
}}
if(!refused || JSON.stringify(cy.elements().jsons())!==before ||
   JSON.stringify(Array.from(expandedNodes.entries()))!==JSON.stringify(historyState))
 throw new Error('Unmapped alternatives were not refused transactionally');
console.log('PASS');
"""
        proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"Mapped multiple-outcome browser expansion failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_real_dots_and_boxes_nested_coercion_contexts_keep_distinct_browser_destinations(self):
        fixture_path = os.path.join(os.path.dirname(__file__), "fixtures", "dots_and_boxes_ticket77_callers.json")
        with open(fixture_path, "r", encoding="utf-8") as fixture_file:
            fixture = json.load(fixture_file)
        from tests.test_html_viewer import _run_node_script, _setup_live_fold_test_harness

        logic = r"""
Object.assign(calleeNetsMap, __CALLEES__);
function tap(id){const node=cy.getElementById(id);if(!node.length)throw new Error('Missing call '+id);node.emit('tap');}
function rootCall(name){const matches=cy.nodes('.transition').filter(node=>node.data('resolved_to')===name&&!node.data('parent'));if(matches.length!==1)throw new Error('Expected one root '+name+' call');return matches.id();}
function nestedCall(parent){const matches=cy.nodes('.transition').filter(node=>node.data('resolved_to')==='GameState._coerce_direction'&&node.id().startsWith(parent+'__'));if(matches.length!==1)throw new Error('Expected one nested _coerce_direction call under '+parent);return matches.id();}
function hasEdge(source,target){return cy.edges().some(edge=>edge.source().id()===source&&edge.target().id()===target);}
function assertOneStepFold(root,destination){
  const before=viewerActionHistory.undoStack.length;
  const result=handleFoldEntireFunction(cy.getElementById(root));
  if(!result.success||!result.complete||result.finalSmAvailable!==false)throw new Error('Real function fold did not complete safely: '+JSON.stringify(result));
  if(viewerActionHistory.undoStack.length!==before+1)throw new Error('Multi-reduction function fold did not use one history step');
  if(!hasEdge(root+'__exception',destination))throw new Error('Refold lost the expected caller destination '+destination);
  if(!viewerActionHistory.undo())throw new Error('Undo refused the production function fold');
  return result;
}
function assertRedoFold(root,destination){
  if(!viewerActionHistory.redo()||!hasEdge(root+'__exception',destination))throw new Error('Redo did not restore the production exception route');
}
function saveAndOpen(root,destination,nestedRaise){
  btnSaveSession.click();
  if(!lastCreatedBlob||!downloadedFilename.endsWith('.json'))throw new Error('Production Save Session action did not download JSON');
  const stored=JSON.parse(lastCreatedBlob.content);
  const savedCallerIds=stored.document.expandedNodes.map(entry=>entry[0]);
  if(!savedCallerIds.includes(root)||!savedCallerIds.some(id=>id.startsWith(root+'__')))
    throw new Error('Saved session lost the expanded caller occurrence for '+root);
  if(!stored.elements.some(element=>element.data&&element.data.id===nestedRaise))
    throw new Error('Saved elements lost the real nested exception caller '+nestedRaise);
  savedSessionText=lastCreatedBlob.content;
  btnOpenSession.click();
  inputOpenSession.listeners.change();
  if(!expandedNodes.has(root)||!expandedNodes.has(nestedCall(root))||!hasEdge(nestedRaise,destination))
    throw new Error('Production Open Session lost nested caller context or destination for '+root);
  if(viewerActionHistory.undoStack.length!==0)throw new Error('Open Session did not reset action history');
}
let exportedPnml=[];
let exportedRoutes=[];
const coerce=calleeNetsMap['GameState._coerce_direction'];
const failure=coerce.transitions.find(item=>item.label.startsWith('raise ValueError'));
if(!failure)throw new Error('Real callee fixture lost its unsupported-direction raise');

const edgeCall=rootCall('GameState._edge_for_move');
tap(edgeCall);
if(!expandedNodes.has(edgeCall))throw new Error('_edge_for_move did not expand through the production tap handler');
if(!viewerActionHistory.undo()||expandedNodes.has(edgeCall))throw new Error('Undo did not return the caller to its unexpanded state');
if(!viewerActionHistory.redo()||!expandedNodes.has(edgeCall))throw new Error('Redo did not restore the _edge_for_move expansion');
const edgeCoerce=nestedCall(edgeCall);
tap(edgeCoerce);
const edgeRaise=edgeCoerce+'__'+failure.id;
if(!hasEdge(edgeRaise,'p3'))throw new Error('Nested _edge_for_move raise missed apply_move except_entry');
saveAndOpen(edgeCall,'p3',edgeRaise);
assertOneStepFold(edgeCall,'p3');
if(!hasEdge(edgeRaise,'p3'))throw new Error('Undo did not restore the expanded _edge_for_move route');
assertRedoFold(edgeCall,'p3');
const edgeUnfold=handleRightClickUnfold(cy.getElementById(edgeCall));
if(!edgeUnfold||edgeUnfold.success===false||!hasEdge(edgeRaise,'p3'))
  throw new Error('Production local Unfold lost _edge_for_move caller destination: '+JSON.stringify(edgeUnfold));
btnExportPnml.click();
if(!lastCreatedBlob||!downloadedFilename.endsWith('.pnml'))throw new Error('Production PNML export action did not download XML');
exportedPnml.push(lastCreatedBlob.content);
exportedRoutes.push([edgeRaise,'p3']);

const adjacentCall=rootCall('GameState._adjacent_boxes');
tap(adjacentCall);
const adjacentCoerce=nestedCall(adjacentCall);
tap(adjacentCoerce);
const boundaries=cy.nodes('.place').filter(node=>node.data('raw_label')==='exception_end'&&!node.data('parent'));
if(boundaries.length!==1)throw new Error('_adjacent_boxes did not retain one root exception boundary');
const exceptionBoundary=boundaries.id();
const adjacentRaise=adjacentCoerce+'__'+failure.id;
if(exceptionBoundary==='p3'||!hasEdge(adjacentRaise,exceptionBoundary))
  throw new Error('Nested _adjacent_boxes raise missed its uncaught exception boundary');
saveAndOpen(adjacentCall,exceptionBoundary,adjacentRaise);
const discoveries = new Map();
const getCandidates = foldEngine.getActiveStructuralCandidates;
foldEngine.getActiveStructuralCandidates = function(scope = null, reasons) {
  discoveries.set(scope, (discoveries.get(scope) || 0) + 1);
  return getCandidates.call(this, scope, reasons);
};
updateFoldableHighlights();
foldEngine.getActiveStructuralCandidates = getCandidates;
if (!discoveries.has(null) || !discoveries.has(adjacentCoerce) ||
    Array.from(discoveries.values()).some(count => count !== 1)) {
  throw new Error('Highlighting must calculate structural candidates once per graph scope');
}
assertOneStepFold(adjacentCoerce, exceptionBoundary);
if(!hasEdge(adjacentRaise,exceptionBoundary))throw new Error('Undo lost the child call raise');
assertRedoFold(adjacentCoerce,exceptionBoundary);
btnSaveSession.click();
savedSessionText=lastCreatedBlob.content;
btnOpenSession.click();
inputOpenSession.listeners.change();
if(!hasEdge(adjacentCoerce+'__exception',exceptionBoundary))throw new Error('Opening folded child lost its external exception route');
const childUnfold=handleRightClickUnfold(cy.getElementById(adjacentCoerce));
if(!childUnfold||!hasEdge(adjacentRaise,exceptionBoundary))throw new Error('Unfold lost the child call raise');
assertOneStepFold(adjacentCall,exceptionBoundary);
if(!hasEdge(adjacentRaise,exceptionBoundary))throw new Error('Undo lost the expanded _adjacent_boxes route');
assertRedoFold(adjacentCall,exceptionBoundary);
const adjacentUnfold=handleRightClickUnfold(cy.getElementById(adjacentCall));
if(!adjacentUnfold||adjacentUnfold.success===false||!hasEdge(adjacentRaise,exceptionBoundary))
  throw new Error('Production local Unfold lost _adjacent_boxes caller destination: '+JSON.stringify(adjacentUnfold));
btnExportPnml.click();
if(!lastCreatedBlob||!downloadedFilename.endsWith('.pnml'))throw new Error('Production PNML export action did not download XML');
exportedPnml.push(lastCreatedBlob.content);
exportedRoutes.push([adjacentRaise,exceptionBoundary]);
if(edgeCoerce===adjacentCoerce)throw new Error('The two real nested call occurrences lost separate identities');
console.log('EXPECTED_ROUTES'+JSON.stringify(exportedRoutes));
for(const xml of exportedPnml)console.log('PNML_START'+xml+'PNML_END');
console.log('PASS');
""".replace("__CALLEES__", json.dumps(fixture["callee_nets"]))
        result = _run_node_script(_setup_live_fold_test_harness(
            json.dumps(fixture["browser_root"]), _production_session_action_harness_js() + logic
        ))
        self.assertEqual(result.returncode, 0, f"Real Dots & Boxes browser actions failed: {result.stderr}")
        self.assertIn("PASS", result.stdout)
        import xml.etree.ElementTree as ET
        pnml_documents = re.findall(r"PNML_START(.*?)PNML_END", result.stdout, re.S)
        self.assertEqual(len(pnml_documents), 2)
        pnml_ns = {"p": "http://www.pnml.org/version-2009/grammar/pnml"}
        expected_routes = json.loads(re.search(r"EXPECTED_ROUTES(\[.*\])", result.stdout).group(1))
        self.assertEqual(expected_routes[0][1], "p3")
        self.assertTrue(
            expected_routes[1][1] == "p_exception_end" or expected_routes[1][1].endswith("__exception_end"),
            f"Adjacent-box route must reach the root exception_end boundary: {expected_routes[1][1]}",
        )
        for xml, (source, destination) in zip(pnml_documents, expected_routes):
            arcs = ET.fromstring(xml).findall(".//p:arc", pnml_ns)
            self.assertEqual(
                sum(arc.get("source") == source and arc.get("target") == destination for arc in arcs),
                1,
                f"PNML lost caller-specific route {source} -> {destination}",
            )

    def test_nested_exception_reaches_enclosing_caller_handler(self):
        viewer_fns = _get_viewer_functions()
        current_graph_fns = _get_current_graph_expansion_functions()
        script = f"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
{viewer_fns}
{current_graph_fns}
const root = {{
  places: [{{ id: 'start', label: 'start' }}, {{ id: 'end', label: 'end' }}, {{ id: 'caught', label: 'except_entry' }}],
  transitions: [{{ id: 'outer', label: 'outer()' }}, {{ id: 'outer_error', label: 'error', metadata: {{ exception_alternative_of: 'outer' }} }}],
  arcs: [{{source:'start',target:'outer'}}, {{source:'outer',target:'end'}}, {{source:'start',target:'outer_error'}}, {{source:'outer_error',target:'caught'}}]
}};
const calleeNetsMap = {{
  outer: {{ places: [{{id:'s',label:'start'}}, {{id:'e',label:'end'}}, {{id:'x',label:'exception_end'}}],
    transitions: [{{id:'inner',label:'inner()'}}, {{id:'raise',label:'raise'}}],
    arcs: [{{source:'s',target:'inner'}}, {{source:'inner',target:'e'}}, {{source:'s',target:'raise'}}, {{source:'raise',target:'x'}}] }},
  inner: {{ places: [{{id:'s',label:'start'}}, {{id:'e',label:'end'}}, {{id:'x',label:'exception_end'}}],
    transitions: [{{id:'return',label:'return'}}, {{id:'raise',label:'raise'}}],
    arcs: [{{source:'s',target:'return'}}, {{source:'return',target:'e'}}, {{source:'s',target:'raise'}}, {{source:'raise',target:'x'}}] }}
}};
const expandedNodes = new Map();
const cy = cytoscape({{headless:true, elements: netToElements(root)}});
function expand(id, callee) {{ const elements = buildCurrentGraphWithExpandedCall(id, callee); cy.elements().remove(); cy.add(elements); }}
expand('outer', 'outer');
const {{ serializeFoldStateSnapshot, parseFoldStateSnapshot }} = require('./code2petri/viewer/engine/session_snapshot.js');
const documentContext = {{ title:'sample', sourceFile:'/sample.py', filename:'sample.py', functionName:'root', mode:'fold',
  originalNet:root, compounds:[], foldSteps:[], calleeNets:calleeNetsMap, expandedNodes:Array.from(expandedNodes.entries()),
  playback:{{currentStep:0,totalSteps:0}} }};
const snapshot = serializeFoldStateSnapshot({{cy,engine:{{}},document:documentContext}});
const reopened = parseFoldStateSnapshot(snapshot);
expandedNodes.clear();
reopened.document.expandedNodes.forEach(entry => expandedNodes.set(entry[0], entry[1]));
const malformed = JSON.parse(JSON.stringify(snapshot));
malformed.document.expandedNodes[0][1].exceptionalPostsetPlaceIds = [123];
let rejected = false;
try {{ parseFoldStateSnapshot(malformed); }} catch (error) {{ rejected = error.message.includes('exceptionalPostsetPlaceIds'); }}
if (!rejected) throw new Error('Invalid saved exceptional destination accepted');
expand('outer__inner', 'inner');
if (!cy.edges().some(e => e.source().id() === 'outer__inner__raise' && e.target().id() === 'caught'))
  throw new Error('Nested raise missed the enclosing caller handler');
if (cy.getElementById('outer__inner__exception_end').length) throw new Error('Unexpected local exceptional sink');
const collapsed = collapseCallExpansion(cy.elements().jsons(), 'outer__inner', expandedNodes.get('outer__inner'));
cy.elements().remove(); cy.add(collapsed); expandedNodes.delete('outer__inner');
// Remove the now-retained nested alternative to exercise the enclosing-provenance fallback.
cy.nodes().filter(n => (n.data('metadata') || {{}}).exception_alternative_of === 'outer__inner').remove();
expandedNodes.get('outer').exceptionalPostsetPlaceIds = ['missing'];
let refused = false;
try {{ buildCurrentGraphWithExpandedCall('outer__inner', 'inner'); }} catch (error) {{ refused = error.message.includes('invalid or missing'); }}
if (!refused || expandedNodes.has('outer__inner')) throw new Error('Refused nested expansion changed active expansion state');
// The outer callee may have no exceptional boundary until a nested call is expanded.
root.transitions = root.transitions.filter(t => t.id !== 'outer_error');
root.arcs = root.arcs.filter(a => a.source !== 'outer_error' && a.target !== 'outer_error');
calleeNetsMap.outer.places = calleeNetsMap.outer.places.filter(p => p.id !== 'x');
calleeNetsMap.outer.transitions = calleeNetsMap.outer.transitions.filter(t => t.id !== 'raise');
calleeNetsMap.outer.arcs = calleeNetsMap.outer.arcs.filter(a => a.source !== 'raise' && a.target !== 'raise');
expandedNodes.clear(); cy.elements().remove(); cy.add(netToElements(root));
expand('outer', 'outer'); expand('outer__inner', 'inner');
const propagatedExit = cy.getElementById('outer__exception_end');
if (!propagatedExit.length || propagatedExit.data('parent')) throw new Error('Exceptional boundary is not at caller scope');
if (!cy.edges().some(e => e.source().id() === 'outer__inner__raise' && e.target().id() === propagatedExit.id()))
  throw new Error('Nested uncaught raise missed caller exceptional boundary');
console.log('PASS');
"""
        result = subprocess.run(['node', '-e', script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS', result.stdout)

    def test_nested_exception_survives_open_session_and_pnml_export_actions(self):
        """A nested call keeps its caller handler after Open Session and PNML export."""
        import re
        import xml.etree.ElementTree as ET
        from tests.test_html_viewer import _read_template_html, _setup_live_fold_test_harness

        html = _read_template_html()
        restore = re.search(r"function restoreFoldStateSnapshot\(snapshot\) \{.*?(?=\n      if \(btnOpenSession)", html, re.S)
        open_handler = re.search(r"if \(btnOpenSession && inputOpenSession\) \{.*?(?=\n      function exportCurrentViewerGraph)", html, re.S)
        self.assertIsNotNone(restore)
        self.assertIsNotNone(open_handler)
        net = """{
          places: [{id:'start',label:'start',initial_tokens:1}, {id:'end',label:'end'}, {id:'caught',label:'except_entry'}],
          transitions: [{id:'outer',label:'outer()',resolved:true,resolved_to:'outer'},
            {id:'outer_error',label:'error',metadata:{exception_alternative_of:'outer'}}],
          arcs: [{source:'start',target:'outer'}, {source:'outer',target:'end'},
            {source:'start',target:'outer_error'}, {source:'outer_error',target:'caught'}]
        }"""
        logic = r"""
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const handled = __HANDLED__;
let initialNet = net, foldSteps = [], totalSteps = 0, stepNets = [], initialSm = 0, isFoldMode = false;
const foldControls = {style:{}}, badgeSm = {style:{}}, infoTitle = {}, infoDesc = {};
const selectionFoldControls = null, btnFoldSelectedPlaces = null;
function setActiveDocumentMetadata() {}
function setDockedSidebarVisible() {}
const btnOpenSession = {addEventListener() {}};
const inputOpenSession = {listeners:{}, files:[{}], addEventListener(name, cb) {this.listeners[name] = cb;}};
let savedText = '';
global.FileReader = function() { this.readAsText = function() { this.result = savedText; this.onload(); }; };
let savedSessionSignature = null;
function rememberSavedSession() {}
__RESTORE__
__OPEN__
calleeNetsMap.outer = {
  places:[{id:'s',label:'start'}, {id:'e',label:'end'}, {id:'x',label:'exception_end'}],
  transitions:[{id:'inner',label:'inner()',resolved:true,resolved_to:'inner'}, {id:'raise',label:'raise'}],
  arcs:[{source:'s',target:'inner'}, {source:'inner',target:'e'}, {source:'s',target:'raise'}, {source:'raise',target:'x'}]
};
calleeNetsMap.inner = {
  places:[{id:'s',label:'start'}, {id:'e',label:'end'}, {id:'x',label:'exception_end'}],
  transitions:[{id:'return',label:'return'}, {id:'raise',label:'raise'}],
  arcs:[{source:'s',target:'return'}, {source:'return',target:'e'}, {source:'s',target:'raise'}, {source:'raise',target:'x',weight:3}]
};
if (!handled) {
  cy.getElementById('outer_error').remove();
  calleeNetsMap.outer.places = calleeNetsMap.outer.places.filter(p => p.id !== 'x');
  calleeNetsMap.outer.transitions = calleeNetsMap.outer.transitions.filter(t => t.id !== 'raise');
  calleeNetsMap.outer.arcs = calleeNetsMap.outer.arcs.filter(a => a.source !== 'raise' && a.target !== 'raise');
}
const expectedDestination = handled ? 'caught' : 'outer__exception_end';
function saveAndOpen() {
  savedText = JSON.stringify(serializeFoldStateSnapshot({cy,engine:foldEngine,document:{
    title:'Nested',sourceFile:'/sample.py',filename:'sample.py',functionName:'root',mode:'composite',
    originalNet:net,compounds:[],foldSteps:[],calleeNets:calleeNetsMap,
    expandedNodes:Array.from(expandedNodes.entries()),playback:{currentStep:0,totalSteps:0}
  }}));
  inputOpenSession.listeners.change();
}
cy.getElementById('outer').emit('tap');
if (!expandedNodes.has('outer')) throw new Error('Outer call did not expand');
saveAndOpen();
cy.getElementById('outer__inner').emit('tap');
if (!expandedNodes.has('outer__inner')) throw new Error('Nested call did not expand after Open Session');
if (!cy.edges().some(e => e.source().id() === 'outer__inner__raise' && e.target().id() === expectedDestination && e.data('weight') === 3))
  throw new Error('Nested exception lost the weighted caller handler route');
saveAndOpen();
if (!cy.edges().some(e => e.source().id() === 'outer__inner__raise' && e.target().id() === expectedDestination && e.data('weight') === 3))
  throw new Error('Reopened graph lost the nested exception route');
btnExportPnml.click();
if (!lastCreatedBlob || !downloadedFilename.endsWith('.pnml')) throw new Error('PNML download did not occur');
console.log('XML_START' + lastCreatedBlob.content + 'XML_END');
""".replace('__RESTORE__', restore.group(0)).replace('__OPEN__', open_handler.group(0))
        for handled, destination in ((True, 'caught'), (False, 'outer__exception_end')):
            with self.subTest(handled=handled):
                script = _setup_live_fold_test_harness(net, logic.replace('__HANDLED__', str(handled).lower()))
                result = subprocess.run(['node', '-e', script], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                xml = result.stdout.split('XML_START', 1)[1].split('XML_END', 1)[0]
                root = ET.fromstring(xml)
                ns = {'p': 'http://www.pnml.org/version-2009/grammar/pnml'}
                arcs = root.findall('.//p:arc', ns)
                route = [arc for arc in arcs if arc.get('source') == 'outer__inner__raise' and arc.get('target') == destination]
                self.assertEqual(len(route), 1)
                self.assertEqual(route[0].find('p:inscription/p:text', ns).text, '3')
                self.assertFalse(any(arc.get('source') == 'outer__inner__raise' and arc.get('target') == 'end' for arc in arcs))

    def test_headless_cytoscape_compound_expansion_and_collapse(self):
        """Simulates client-side tap events, compound node mutation, boundary unification, and collapse."""
        viewer_fns = _get_viewer_functions()
        node_script = f"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');

{viewer_fns}

const initialNet = {{
  places: [{{ id: 'p0', initial_tokens: 1, label: 'start' }}, {{ id: 'p1', label: 'mid' }}, {{ id: 'p2', label: 'end' }}],
  transitions: [
    {{ id: 't0', label: 'setup()' }},
    {{ id: 't1', label: 'gpuEngine.step()', resolved: true, resolved_to: 'WebGLEngine.step' }}
  ],
  arcs: [
    {{ source: 'p0', target: 't0' }},
    {{ source: 't0', target: 'p1' }},
    {{ source: 'p1', target: 't1' }},
    {{ source: 't1', target: 'p2' }}
  ]
}};

const calleeNetsMap = {{
  'WebGLEngine.step': {{
    places: [
      {{ id: 'cp_in', initial_tokens: 1, label: 'start' }},
      {{ id: 'cp_mid', label: 'intermediate' }},
      {{ id: 'cp_out', label: 'end' }}
    ],
    transitions: [
      {{ id: 'ct1', label: 'compute_step' }},
      {{ id: 'ct2', label: 'swap_buffers' }}
    ],
    arcs: [
      {{ source: 'cp_in', target: 'ct1' }},
      {{ source: 'ct1', target: 'cp_mid' }},
      {{ source: 'cp_mid', target: 'ct2' }},
      {{ source: 'ct2', target: 'cp_out' }}
    ]
  }}
}};

const expandedNodes = new Map();

// 1. Initial graph before expansion
const cy1 = cytoscape({{ headless: true, elements: netToElements(initialNet) }});
if (cy1.nodes().length !== 5) throw new Error('Expected 5 nodes initially, got ' + cy1.nodes().length);
if (cy1.$('#t1').isParent()) throw new Error('t1 should not be parent initially');

// 2. Expand t1
expandedNodes.set('t1', {{ calleeName: 'WebGLEngine.step' }});
const cy2 = cytoscape({{ headless: true, elements: netToElements(initialNet) }});

if (!cy2.$('#t1').isParent()) throw new Error('t1 should be parent after expansion');
// With boundary place unification (ADR-0002), cp_in and cp_out are unified away, leaving 3 children (1 place + 2 transitions)
if (cy2.$('#t1').children().length !== 3) throw new Error('t1 should have 3 children, got ' + cy2.$('#t1').children().length);
if (!cy2.$('#t1').hasClass('compound')) throw new Error('t1 should have compound class');

// Assert boundary places are unified and not rendered as orphan places
if (cy2.$('#t1__cp_in').length !== 0) throw new Error('Boundary place t1__cp_in must be unified');
if (cy2.$('#t1__cp_out').length !== 0) throw new Error('Boundary place t1__cp_out must be unified');

// Assert strict bipartite graph integrity (ADR-0002): No Place-to-Place or Transition-to-Transition arcs
cy2.edges().forEach(e => {{
  const srcIsPlace = e.source().hasClass('place');
  const tgtIsPlace = e.target().hasClass('place');
  if (srcIsPlace === tgtIsPlace) {{
    throw new Error('Bipartite net violation: edge ' + e.source().id() + ' -> ' + e.target().id() + ' connects identical types');
  }}
}});

// Check boundary place unification: preset place p1 connects directly to callee entrance transition (t1__ct1)
const inEdge = cy2.edges('[source = "p1"]');
if (inEdge.target().id() !== 't1__ct1') throw new Error('Incoming arc should target callee entrance transition t1__ct1, got ' + inEdge.target().id());

// Check boundary place unification: callee exit transition (t1__ct2) connects directly to postset place p2
const outEdge = cy2.edges('[target = "p2"]');
if (outEdge.source().id() !== 't1__ct2') throw new Error('Outgoing arc should source from callee exit transition t1__ct2, got ' + outEdge.source().id());

// 3. Collapse t1
expandedNodes.delete('t1');
const cy3 = cytoscape({{ headless: true, elements: netToElements(initialNet) }});

if (cy3.$('#t1').isParent()) throw new Error('t1 should not be parent after collapse');
if (cy3.nodes().length !== 5) throw new Error('Expected 5 nodes after collapse, got ' + cy3.nodes().length);

// Arcs should be restored to connect directly to t1
if (cy3.edges('[source = "p1"]').target().id() !== 't1') throw new Error('Incoming arc should be restored to target t1');
if (cy3.edges('[target = "p2"]').source().id() !== 't1') throw new Error('Outgoing arc should be restored to source t1');

console.log('PASS');
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_fold_slider_independence_with_active_expansion(self):
        """Verifies that the fold slider operates independently of expanded compound nodes."""
        viewer_fns = _get_viewer_functions()
        node_script = f"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');

{viewer_fns}

// Step 0: Unfolded net
const step0 = {{
  places: [{{ id: 'p0', label: 'start' }}, {{ id: 'p1', label: 'mid' }}, {{ id: 'p2', label: 'end' }}],
  transitions: [
    {{ id: 't0', label: 'stmt1' }},
    {{ id: 't1', label: 'call()', resolved: true, resolved_to: 'callee' }}
  ],
  arcs: [
    {{ source: 'p0', target: 't0' }},
    {{ source: 't0', target: 'p1' }},
    {{ source: 'p1', target: 't1' }},
    {{ source: 't1', target: 'p2' }}
  ]
}};

// Step 1: Sequence fold collapsed p0 -> t0 -> p1 into t_C1 -> p1
const step1 = {{
  places: [{{ id: 'p1', label: 'mid' }}, {{ id: 'p2', label: 'end' }}],
  transitions: [
    {{ id: 't_C1', label: 'folded_t0', metadata: {{ opaque: true, tau: 1.0 }} }},
    {{ id: 't1', label: 'call()', resolved: true, resolved_to: 'callee' }}
  ],
  arcs: [
    {{ source: 't_C1', target: 'p1' }},
    {{ source: 'p1', target: 't1' }},
    {{ source: 't1', target: 'p2' }}
  ]
}};

const calleeNetsMap = {{
  'callee': {{
    places: [{{ id: 'cp0', label: 'start' }}, {{ id: 'cp1', label: 'end' }}],
    transitions: [{{ id: 'ct0', label: 'raw_callee_stmt' }}],
    arcs: [
      {{ source: 'cp0', target: 'ct0' }},
      {{ source: 'ct0', target: 'cp1' }}
    ]
  }}
}};

const expandedNodes = new Map();
expandedNodes.set('t1', {{ calleeName: 'callee' }});

// Check at Step 0: outer net unreduced, t1 expanded with raw callee (boundary places cp0/cp1 unified)
const cy0 = cytoscape({{ headless: true, elements: netToElements(step0) }});
if (!cy0.$('#t1').isParent()) throw new Error('t1 should be parent at step 0');
if (cy0.$('#t1').children().length !== 1) throw new Error('t1 should have 1 raw child (ct0) at step 0');
if (cy0.edges('[source = "p1"]').target().id() !== 't1__ct0') throw new Error('p1 should target t1__ct0');

// Check at Step 1: outer net folded (t_C1 exists), but t1 REMAINS expanded with raw callee!
const cy1 = cytoscape({{ headless: true, elements: netToElements(step1) }});
if (!cy1.$('#t1').isParent()) throw new Error('t1 should remain parent at step 1');
if (cy1.$('#t1').children().length !== 1) throw new Error('t1 should have 1 raw child at step 1');
if (cy1.$('#t_C1').length === 0) throw new Error('Outer fold transition t_C1 should exist at step 1');
if (cy1.edges('[source = "p1"]').target().id() !== 't1__ct0') throw new Error('p1 should target t1__ct0 at step 1');

// Check at Step 2: Caller transition t1 itself is collapsed into opaque transition t_C2
const step2 = {{
  places: [{{ id: 'p1', label: 'mid' }}, {{ id: 'p2', label: 'end' }}],
  transitions: [
    {{ id: 't_C2', label: 'folded_t1', metadata: {{ opaque: true, tau: 2.0 }} }}
  ],
  arcs: [
    {{ source: 'p1', target: 't_C2' }},
    {{ source: 't_C2', target: 'p2' }}
  ]
}};

const cy2 = cytoscape({{ headless: true, elements: netToElements(step2) }});
if (cy2.$('#t_C2').length === 0) throw new Error('t_C2 should exist at step 2');
if (cy2.$('#t1').length !== 0) throw new Error('t1 should be absent at step 2');
if (cy2.$('#t1__ct0').length !== 0) throw new Error('t1__ct0 should be absent when parent is folded away');

// Step back to Step 1: t1 exists again and is immediately re-expanded from expandedNodes!
const cy1_back = cytoscape({{ headless: true, elements: netToElements(step1) }});
if (!cy1_back.$('#t1').isParent()) throw new Error('t1 should be parent again when stepping back');
if (cy1_back.$('#t1').children().length !== 1) throw new Error('t1 should have 1 child when stepping back');

console.log('PASS');
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


if __name__ == "__main__":
    unittest.main()

