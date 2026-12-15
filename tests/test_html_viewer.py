import json
import os
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET

from code2petri.engine import code2petri, main, TEXT_SERIALIZERS
from code2petri.fold import FoldConfig, fold_net, FoldResult
from code2petri.model import PetriNet, Transition, Place
from code2petri.viewer import generate_html
from tests.petri_assertions import assert_valid_petri_net


_CANONICAL_SNAPSHOT_ASSERTION_JS = r"""
function assertCanonicalSnapshot(value) {
  if (!value || typeof value !== 'object') return;
  if (value.group === 'nodes' && value.data && Object.prototype.hasOwnProperty.call(value.data, 'consumedSubgraph')) {
    throw new Error('snapshot retained a legacy restoration alias');
  }
  Object.keys(value).forEach(key => assertCanonicalSnapshot(value[key]));
}
"""


def _extract_embedded_data(html_content: str) -> dict:
    """Helper to extract and parse the embedded code2petri-data JSON block."""
    match = re.search(
        r'<script id="code2petri-data" type="application/json">\s*(\{.*?\})\s*</script>',
        html_content,
        re.DOTALL,
    )
    if not match:
        raise ValueError("Could not find embedded code2petri-data in HTML content")
    return json.loads(match.group(1))


def _extract_callee_nets_data(html_content: str) -> dict:
    """Helper to extract and parse the embedded CALLEE_NETS_JSON script block."""
    match = re.search(
        r'window\.CALLEE_NETS_JSON\s*=\s*(\{.*?\});',
        html_content,
        re.DOTALL,
    )
    if not match:
        raise ValueError("Could not find window.CALLEE_NETS_JSON in HTML content")
    return json.loads(match.group(1))


def _read_template_html() -> str:
    """Helper to read template.html content."""
    from code2petri.viewer import _load_template
    return _load_template()


def _run_node_script(script: str):
    """Helper to run a Node.js script synchronously with captured output."""
    import subprocess
    return subprocess.run(["node", "-e", script], capture_output=True, text=True)


def _extract_template_net_to_elements() -> str:
    """Helper to extract the depth presentation helper and element builder from template.html."""
    html = _read_template_html()
    depth_match = re.search(r'function getCompoundDepthPresentation\(compoundId, getParentId\) \{.*?\n      \}', html, re.DOTALL)
    match = re.search(r'function netToElements\(net(?:, expansionIds)?\) \{(.*?)\n      \}', html, re.DOTALL)
    if not depth_match or not match:
        raise ValueError("Could not extract netToElements from template.html")
    return depth_match.group(0) + "\n" + match.group(0)


def _setup_live_fold_test_harness(net_json_literal: str, test_logic_js: str, cytoscape_style_js=None) -> str:
    """Helper to construct a self-contained Node.js harness containing Cytoscape, LiveFoldReductionEngine, and inspector mocks."""
    html = _read_template_html()
    net_to_elements_js = _extract_template_net_to_elements()

    m_sese = re.search(r'class SESEInfrastructure \{(.*?)\n      \}', html, re.DOTALL)
    sese_js = m_sese.group(0) if m_sese else ""

    m_engine = re.search(r'class LiveFoldReductionEngine \{(.*?)\n      \}', html, re.DOTALL)
    assert m_engine is not None, "Could not extract LiveFoldReductionEngine from template.html"
    engine_js = m_engine.group(0)

    m_inspect = re.search(r'function getInspectorData\(node\) \{.*?\n      function closeInspector\(\) \{.*?\n      \}', html, re.DOTALL)
    assert m_inspect is not None, "Could not extract inspector functions from template.html"
    inspector_js = m_inspect.group(0)

    m_tap = re.search(r"cy\.on\('tap', 'node', function\(evt\) \{(.*?)\n      \}\);", html, re.DOTALL)
    assert m_tap is not None, "Could not extract cy.on('tap', 'node') from template.html"
    tap_handler_js = m_tap.group(0)

    m_fold_place_button = re.search(r"if \(hudEls\.foldPlaceBtnEl\) \{.*?\n      \}", html, re.DOTALL)
    assert m_fold_place_button is not None

    m_fold_reduce = re.search(r'function handleFoldReduction\(node, fallbackType\) \{(.*?)\n      \}', html, re.DOTALL)
    assert m_fold_reduce is not None, "Could not extract handleFoldReduction from template.html"
    fold_reduce_js = m_fold_reduce.group(0)

    m_update = re.search(r'function updateFoldableHighlights\(\) \{(.*?)\n      \}', html, re.DOTALL)
    assert m_update is not None, "Could not extract updateFoldableHighlights from template.html"
    update_highlights_js = m_update.group(0)

    m_cxttap = re.search(r"function handleRightClickUnfold\(node\) \{.*?\n      cy\.on\('cxttap', 'node', function\(evt\) \{.*?\n      \}\);", html, re.DOTALL)
    assert m_cxttap is not None, "Could not extract handleRightClickUnfold and cy.on('cxttap') from template.html"
    m_component_unfold = re.search(r'function performComponentLocalUnfold\(node\) \{.*?\n      \}', html, re.DOTALL)
    assert m_component_unfold is not None, "Could not extract the shared component-local unfold operation"
    cxttap_handler_js = m_component_unfold.group(0) + "\n" + m_cxttap.group(0)

    def extract_function(name, end_marker):
        start = html.index(f"      function {name}(")
        end = html.index(end_marker, start)
        return html[start:end].rstrip()

    fold_entire_function_js = extract_function(
        "handleFoldEntireFunction", "\n\n      if (hudEls.foldEntireFunctionBtnEl)"
    )
    fold_entire_function_button_js = re.search(
        r"if \(hudEls\.foldEntireFunctionBtnEl\) \{.*?\n      \}", html, re.DOTALL
    )
    assert fold_entire_function_button_js is not None, "Could not extract Fold Entire Function button handler"
    calculate_net_reduction_weight_js = extract_function(
        "calculateNetReductionWeight", "\n\n      function updateScoreBadge("
    )
    export_current_viewer_graph_js = extract_function(
        "exportCurrentViewerGraph", "\n\n      if (btnExportPnml)"
    )
    current_graph_expansion_js = "\n".join([
        extract_function("findBoundaryPlaces", "\n\n      // Convert PetriNet dict to Cytoscape elements"),
        extract_function("collectDescendantNodeIds", "\n\n      function currentGraphToNet("),
        extract_function("currentGraphToNet", "\n      function buildCurrentGraphWithExpandedCall("),
        extract_function("buildCurrentGraphWithExpandedCall", "\n      function collapseCallExpansion("),
        extract_function("collapseCallExpansion", "\n      function renderGraphElements("),
    ])
    render_graph_js = extract_function("renderGraphElements", "\n      function renderStep(")
    get_selected_place_ids_js = extract_function("getSelectedPlaceIds", "\n      function refreshFoldActionView(")
    refresh_fold_action_view_js = extract_function("refreshFoldActionView", "\n      function formatFoldActionResult(")
    format_fold_action_result_js = extract_function("formatFoldActionResult", "\n      function updateBatchPlaceFoldControls(")
    update_batch_controls_js = extract_function("updateBatchPlaceFoldControls", "\n\n      function updateActionHistoryControls(")
    batch_place_fold_js = extract_function("handleBatchPlaceFold", "\n\n      if (btnFoldSelectedPlaces)")

    m_pnml = re.search(r'function escapeXml\(unsafe\) \{.*?\n\s*const triggerClientSideExport = exportClientSidePnml;', html, re.DOTALL)
    assert m_pnml is not None, "Could not extract PNML export functions from template.html"
    pnml_js = m_pnml.group(0)

    viewer_style_setup_js = ""
    viewer_style_options_js = ""
    viewer_style_cleanup_js = ""
    if cytoscape_style_js is not None:
        viewer_style_setup_js = f"const generatedViewerStyles = {cytoscape_style_js};"
        viewer_style_options_js = ",\n  headless: true,\n  styleEnabled: true,\n  style: generatedViewerStyles"
        viewer_style_cleanup_js = "cy.destroy();"

    return f"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const {{ ViewerActionHistory }} = require('./code2petri/viewer/engine/action_history.js');
const {{ captureViewport, computeAnchoredPan, restoreViewport }} = require('./code2petri/viewer/engine/viewport.js');
global.captureViewport = captureViewport;
global.computeAnchoredPan = computeAnchoredPan;
global.restoreViewport = restoreViewport;
global.alert = function(message) {{ throw new Error(message); }};

global.reductionOutcome = null;
global.payload = {{}};
global.trackScoreState = false;

{net_to_elements_js}
{sese_js}
{engine_js}

// Mock DOM elements for inspector and export
let lastCreatedBlob = null;
let lastCreatedUrl = null;
let downloadedFilename = null;

global.Blob = function(parts, options) {{
  this.parts = parts;
  this.options = options;
  this.content = parts.join('');
  lastCreatedBlob = this;
}};
global.URL = {{
  createObjectURL: function(blob) {{
    lastCreatedUrl = 'blob:mock-url-' + Math.random();
    return lastCreatedUrl;
  }},
  revokeObjectURL: function(url) {{}}
}};

const inspectorPanel = {{ style: {{ display: 'flex' }} }};
const inspectorEmpty = {{ style: {{ display: 'block' }} }};
const inspectorContent = {{ style: {{ display: 'none' }} }};
const inspectorLabel = {{ textContent: '' }};
const inspectorId = {{ textContent: '—' }};
const inspectorInput = {{
  value: '',
  _listeners: {{}},
  addEventListener: function(evt, cb) {{
    this._listeners[evt] = this._listeners[evt] || [];
    this._listeners[evt].push(cb);
  }},
  trigger: function(evt, data) {{
    if (this._listeners[evt]) {{
      this._listeners[evt].forEach(cb => cb(data || {{}}));
    }}
  }},
  blur: function() {{}}
}};
const inspectorSaveBtn = {{
  _listeners: {{}},
  addEventListener: function(evt, cb) {{
    this._listeners[evt] = this._listeners[evt] || [];
    this._listeners[evt].push(cb);
  }},
  click: function() {{
    if (this._listeners['click']) {{
      this._listeners['click'].forEach(cb => cb({{}}));
    }}
  }}
}};
const inspectorType = {{ textContent: '' }};
const inspectorTau = {{ textContent: '' }};
const inspectorOmega = {{ textContent: '—' }};
const inspectorLine = {{ textContent: '' }};
const inspectorActionResult = {{ textContent: '' }};
const btnUndo = {{ disabled: true, addEventListener: function(name, listener) {{}} }};
const btnRedo = {{ disabled: true, addEventListener: function(name, listener) {{}} }};
const inspectorCloseBtn = {{
  addEventListener: function(evt, cb) {{
    if (evt === 'click') this.onclick = cb;
  }},
  click: function() {{
    if (this.onclick) this.onclick();
  }}
}};

const btnExportPnml = {{
  _listeners: {{}},
  addEventListener: function(evt, cb) {{
    this._listeners[evt] = this._listeners[evt] || [];
    this._listeners[evt].push(cb);
  }},
  click: function() {{
    if (this._listeners['click']) {{
      this._listeners['click'].forEach(cb => cb({{}}));
    }}
  }}
}};
const infoFilename = {{ textContent: 'sample_test.py' }};
const headerTitle = {{ textContent: 'Sample Test' }};
const valSm = {{ textContent: '0.0' }};
function updateScoreBadge() {{}}
const inspectorSm = {{ textContent: '—' }};
const hudBtnFoldPlace = {{
  style: {{ display: 'none' }}, _listeners: {{}},
  addEventListener: function(evt, cb) {{ this._listeners[evt] = cb; }},
  click: function() {{ if (this._listeners.click) this._listeners.click({{}}); }}
}};
const hudBtnContractMg = {{
  style: {{ display: 'none' }},
  _listeners: {{}},
  addEventListener: function(evt, cb) {{
    this._listeners[evt] = this._listeners[evt] || [];
    this._listeners[evt].push(cb);
  }},
  click: function() {{
    if (this._listeners['click']) {{
      this._listeners['click'].forEach(cb => cb({{}}));
    }}
  }}
}};
const hudBtnUnfold = {{
  style: {{ display: 'none' }},
  _listeners: {{}},
  addEventListener: function(evt, cb) {{
    this._listeners[evt] = this._listeners[evt] || [];
    this._listeners[evt].push(cb);
  }},
  click: function() {{
    if (this._listeners['click']) {{
      this._listeners['click'].forEach(cb => cb({{}}));
    }}
  }}
}};
const hudBtnFoldEntireFunction = {{
  style: {{ display: 'none' }},
  _listeners: {{}},
  addEventListener: function(evt, cb) {{
    this._listeners[evt] = this._listeners[evt] || [];
    this._listeners[evt].push(cb);
  }},
  click: function() {{
    if (this._listeners['click']) this._listeners['click'].forEach(cb => cb({{}}));
  }}
}};
let dockedSidebarVisible = true;

const document = {{
  addEventListener: function(name, listener) {{}},
  getElementById: function(id) {{
    if (id === 'inspector-panel') return inspectorPanel;
    if (id === 'inspector-empty') return inspectorEmpty;
    if (id === 'inspector-content') return inspectorContent;
    if (id === 'inspector-label') return inspectorLabel;
    if (id === 'inspector-id') return inspectorId;
    if (id === 'hud-input-label' || id === 'inspector-input-label') return inspectorInput;
    if (id === 'hud-btn-save' || id === 'inspector-btn-save') return inspectorSaveBtn;
    if (id === 'inspector-type') return inspectorType;
    if (id === 'inspector-tau') return inspectorTau;
    if (id === 'inspector-omega') return inspectorOmega;
    if (id === 'inspector-line') return inspectorLine;
    if (id === 'inspector-action-result') return inspectorActionResult;
    if (id === 'inspector-sm') return inspectorSm;
    if (id === 'val-sm') return valSm;
    if (id === 'hud-btn-fold-place') return hudBtnFoldPlace;
    if (id === 'hud-btn-contract-mg') return hudBtnContractMg;
    if (id === 'hud-btn-unfold') return hudBtnUnfold;
    if (id === 'hud-btn-fold-entire-function') return hudBtnFoldEntireFunction;
    if (id === 'inspector-close' || id === 'btn-close-hud') return inspectorCloseBtn;
    if (id === 'btn-export-pnml') return btnExportPnml;
    if (id === 'info-filename') return infoFilename;
    return null;
  }},
  querySelector: function(sel) {{
    if (sel === '.header-title') return headerTitle;
    return null;
  }},
  createElement: function(tag) {{
    if (tag === 'a') {{
      return {{
        href: '',
        download: '',
        click: function() {{
          downloadedFilename = this.download;
        }}
      }};
    }}
    return {{}};
  }},
  body: {{
    appendChild: function(el) {{}},
    removeChild: function(el) {{}}
  }}
}};

{inspector_js}

let layoutShiftHook = null;
function applyLayout() {{ if (layoutShiftHook) layoutShiftHook(); }}
function updateUI() {{}}

if (inspectorSaveBtn) {{
  inspectorSaveBtn.addEventListener('click', function(e) {{
    applyComponentNodeRename();
  }});
}}
if (inspectorInput) {{
  inspectorInput.addEventListener('keydown', function(e) {{
    if (e.key === 'Enter') applyComponentNodeRename();
  }});
}}
if (inspectorCloseBtn) {{
  inspectorCloseBtn.addEventListener('click', closeInspector);
}}

{pnml_js}

{calculate_net_reduction_weight_js}
{export_current_viewer_graph_js}

if (btnExportPnml) {{
  btnExportPnml.addEventListener('click', function(e) {{
    exportCurrentViewerGraph();
  }});
}}

const net = {net_json_literal};
{viewer_style_setup_js}

const expandedNodes = new Map();
const calleeNetsMap = {{}};
let currentStep = 0;
function renderStep() {{}}

const cy = cytoscape({{
  elements: netToElements(net),
  userPanningEnabled: false{viewer_style_options_js}
}});

cy.on('tap', function(evt) {{
  if (evt.target === cy) {{
    closeInspector();
  }}
}});

const foldEngine = new LiveFoldReductionEngine(cy, {{ expandedNodes: expandedNodes, classifyEscapingExceptions: require('./code2petri/viewer/engine/exception_display.js').classifyEscapingExceptionBranches }});
viewerActionHistory = new ViewerActionHistory({{
  cy,
  captureContext: () => ({{
    stepCounter: foldEngine.stepCounter,
    cfg: foldEngine.cfg,
    rememberedCustomNames: Array.from(foldEngine.rememberedCustomNames.entries()),
    expandedNodes: Array.from(expandedNodes.entries()),
    currentStep,
    ...(global.trackScoreState ? {{
      scoreState: true,
      reductionOutcome: global.reductionOutcome,
      incompleteReason: global.payload.incomplete_reason || null,
      finalSm: global.payload.final_sm === undefined ? null : global.payload.final_sm,
      finalSmAvailable: global.payload.final_sm_available === true
    }} : {{}})
  }}),
  restoreContext: state => {{
    foldEngine.stepCounter = state.stepCounter;
    foldEngine.cfg = state.cfg;
    foldEngine.rememberedCustomNames = new Map(state.rememberedCustomNames);
    expandedNodes.clear();
    state.expandedNodes.forEach(entry => expandedNodes.set(entry[0], entry[1]));
    currentStep = state.currentStep;
    if (global.trackScoreState && state.scoreState) {{
      global.reductionOutcome = state.reductionOutcome;
      global.payload.incomplete_reason = state.incompleteReason;
      global.payload.final_sm = state.finalSm;
      global.payload.final_sm_available = state.finalSmAvailable;
    }}
  }},
  captureUi: () => ({{
    selectionIds: cy.nodes(':selected').map(node => node.id()),
    inspectorId: selectedInspectorNode && selectedInspectorNode.inside() ? selectedInspectorNode.id() : null,
    draft: inspectorInput.value,
    draftDirty: selectedInspectorNode && selectedInspectorNode.inside()
      ? inspectorInput.value !== String(selectedInspectorNode.data('label') || '') : false
  }}),
  restoreUi: state => {{
    cy.nodes(':selected').unselect();
    (state.selectionIds || []).forEach(id => {{
      const selectedNode = cy.getElementById(id);
      if (selectedNode.length) selectedNode.select();
    }});
    const inspected = state.inspectorId ? cy.getElementById(state.inspectorId) : null;
    if (inspected && inspected.length) {{
      openInspector(inspected);
      if (state.draftDirty) inspectorInput.value = state.draft || '';
    }}
    else closeInspector();
  }},
  afterRestore: () => updateFoldableHighlights()
}});

{update_highlights_js}
updateFoldableHighlights();

{fold_reduce_js}

{fold_entire_function_js}
const hudEls = _resolveHudElements();
{fold_entire_function_button_js.group(0)}
{m_fold_place_button.group(0)}

{get_selected_place_ids_js}
{refresh_fold_action_view_js}
{format_fold_action_result_js}
{update_batch_controls_js}
{batch_place_fold_js}
{current_graph_expansion_js}
{render_graph_js}

let hasDragged = false;

{tap_handler_js}

if (hudBtnContractMg) {{
  hudBtnContractMg.addEventListener('click', function(e) {{
    if (typeof selectedInspectorNode !== 'undefined' && selectedInspectorNode) {{
      const target = selectedInspectorNode;
      closeInspector();
      handleFoldReduction(target, 'marked_graph');
    }}
  }});
}}

if (hudBtnUnfold) {{
  hudBtnUnfold.addEventListener('click', function(e) {{
    if (typeof selectedInspectorNode !== 'undefined' && selectedInspectorNode) {{
      handleRightClickUnfold(selectedInspectorNode);
    }}
  }});
}}

{cxttap_handler_js}

{test_logic_js}
{viewer_style_cleanup_js}
"""


def _make_sese_test_net(leak_in: bool = False, leak_out: bool = False) -> str:
    """Generates a synthetic Petri Net JSON literal for SESE testing with optional boundary leaks."""
    places = [
        "{ id: 'p_src', label: 'src', initial_tokens: 0 }",
        "{ id: 'p1', label: 'p1', initial_tokens: 0 }",
        "{ id: 'p_snk', label: 'snk', initial_tokens: 0 }",
    ]
    transitions = [
        "{ id: 't1', label: 't1' }",
        "{ id: 't2', label: 't2' }",
    ]
    arcs = [
        "{ source: 'p_src', target: 't1' }",
        "{ source: 't1', target: 'p1' }",
        "{ source: 'p1', target: 't2' }",
        "{ source: 't2', target: 'p_snk' }",
    ]
    if leak_in:
        places.append("{ id: 'p_ext_in', label: 'ext_in', initial_tokens: 0 }")
        transitions.append("{ id: 't_leak_in', label: 'leak_in' }")
        arcs.append("{ source: 'p_ext_in', target: 't_leak_in' }")
        arcs.append("{ source: 't_leak_in', target: 'p1' }")
    if leak_out:
        places.append("{ id: 'p_ext_out', label: 'ext_out', initial_tokens: 0 }")
        transitions.append("{ id: 't_leak_out', label: 'leak_out' }")
        arcs.append("{ source: 'p1', target: 't_leak_out' }")
        arcs.append("{ source: 't_leak_out', target: 'p_ext_out' }")

    places_str = ",\n    ".join(places)
    transitions_str = ",\n    ".join(transitions)
    arcs_str = ",\n    ".join(arcs)

    return f"""{{\n  places: [\n    {places_str}\n  ],\n  transitions: [\n    {transitions_str}\n  ],\n  arcs: [\n    {arcs_str}\n  ]\n}}"""


class TestHTMLViewerGenerator(unittest.TestCase):
    def setUp(self):
        self.net = PetriNet()
        self.net.add_place("p0", "start", initial_tokens=1)
        self.net.add_transition("t0", "a = 1", line_number=10)
        self.net.add_place("p1", "mid")
        self.net.add_transition(
            "t1",
            "resolved_call()",
            metadata={"resolved": True, "resolved_to": "helper", "target_file": "lib.py"},
        )
        self.net.add_place("p2", "after_resolved")
        self.net.add_transition(
            "t2",
            "unresolved_call()",
            metadata={"resolved": False},
        )
        self.net.add_place("p3", "end")

        node_map = self.net.get_node_map()
        self.net.add_arc(node_map["p0"], node_map["t0"])
        self.net.add_arc(node_map["t0"], node_map["p1"])
        self.net.add_arc(node_map["p1"], node_map["t1"])
        self.net.add_arc(node_map["t1"], node_map["p2"])
        self.net.add_arc(node_map["p2"], node_map["t2"])
        self.net.add_arc(node_map["t2"], node_map["p3"])

    def test_generate_html_self_contained_no_external_references(self):
        """Validates that the generated HTML has zero external URLs or CDN links."""
        html_content = generate_html(self.net, title="Test Net")
        self.assertIn("<!DOCTYPE html>", html_content)
        self.assertIn("</html>", html_content)

        # Ensure no external resources (http://, https://, //cdn)
        external_urls = re.findall(r'(?:src|href)=["\'](https?://[^"\']+)["\']', html_content)
        self.assertEqual(external_urls, [], f"Found external URL references: {external_urls}")

    def test_generate_html_inlines_libraries(self):
        """Validates that Cytoscape.js, Dagre, and Cytoscape-Dagre are inlined."""
        html_content = generate_html(self.net)
        self.assertIn("cytoscape.min.js", html_content)
        self.assertIn("dagre.min.js", html_content)
        self.assertIn("cytoscape-dagre.js", html_content)
        self.assertIn('<script id="code2petri-data"', html_content)

    def test_generate_html_no_fold_mode(self):
        """Validates that passing a raw PetriNet sets mode='no-fold'."""
        html_content = generate_html(self.net, title="Static View")
        self.assertIn("Static View", html_content)

        data = _extract_embedded_data(html_content)
        self.assertEqual(data["mode"], "no-fold")
        self.assertEqual(data["fold_steps"], [])
        self.assertEqual(data["final_sm"], 0.0)
        self.assertIn("places", data["initial_net"])
        self.assertIn("transitions", data["initial_net"])

    def test_generate_html_fold_mode(self):
        """Validates that passing a FoldResult sets mode='fold' and embeds fold steps."""
        fold_res = fold_net(self.net, FoldConfig())
        html_content = generate_html(fold_res)

        data = _extract_embedded_data(html_content)
        self.assertEqual(data["mode"], "fold")
        self.assertGreater(len(data["fold_steps"]), 0)
        self.assertEqual(data["final_sm"], fold_res.final_sm)

    def test_text_serializers_html_dispatch(self):
        """Validates that TEXT_SERIALIZERS['html'] delegates to generate_html for nets and fold results."""
        html_net = TEXT_SERIALIZERS["html"](self.net)
        self.assertIn("<!DOCTYPE html>", html_net)
        data_net = _extract_embedded_data(html_net)
        self.assertEqual(data_net["mode"], "no-fold")

        fold_res = fold_net(self.net, FoldConfig())
        html_fold = TEXT_SERIALIZERS["html"](fold_res)
        self.assertIn("<!DOCTYPE html>", html_fold)
        data_fold = _extract_embedded_data(html_fold)
        self.assertEqual(data_fold["mode"], "fold")

    def test_opaque_transition_visual_tau_badge_elements(self):
        """Validates that the template renders an inline SVG tau badge rather than label text."""
        fold_res = fold_net(self.net, FoldConfig())
        html_content = generate_html(fold_res)

        self.assertIn("node.transition.opaque[badge_svg]", html_content)
        self.assertIn("background-image", html_content)
        self.assertIn("data(badge_svg)", html_content)
        self.assertIn("data:image/svg+xml;utf8,", html_content)
        # Verify that tau is NOT appended as raw label text
        self.assertNotIn("(τ=", html_content)

    def test_generate_html_embeds_callee_nets(self):
        """Validates that passing callee_nets embeds window.CALLEE_NETS_JSON without payload duplication."""
        dummy_callee = {
            "places": [{"id": "cp0", "label": "start"}],
            "transitions": [{"id": "ct0", "label": "helper()"}],
            "arcs": [],
        }
        callee_dict = {"helper": dummy_callee}
        html_content = generate_html(self.net, callee_nets=callee_dict)

        self.assertIn("window.CALLEE_NETS_JSON", html_content)
        callee_data = _extract_callee_nets_data(html_content)
        self.assertEqual(callee_data, callee_dict)

        embedded_data = _extract_embedded_data(html_content)
        self.assertNotIn("callee_nets", embedded_data)

    def test_generate_html_default_empty_callee_nets(self):
        """Validates that omitting callee_nets defaults to an empty dictionary in window.CALLEE_NETS_JSON."""
        html_content = generate_html(self.net)
        callee_data = _extract_callee_nets_data(html_content)
        self.assertEqual(callee_data, {})

        embedded_data = _extract_embedded_data(html_content)
        self.assertNotIn("callee_nets", embedded_data)

    def test_html_compound_node_styles_and_events(self):
        """Validates that the template includes compound node CSS, Cytoscape styles, and tap handlers."""
        html_content = generate_html(self.net)
        self.assertIn(".legend-swatch.compound", html_content)
        self.assertIn("node.compound, node:parent", html_content)
        self.assertIn("#e8f5e9", html_content)
        self.assertIn("cy.on('tap', 'node'", html_content)

    def test_generate_html_embeds_source_file_and_filename(self):
        """Validates that passing source_file embeds filename in info-panel and code2petri-data."""
        html_content = generate_html(self.net, source_file="/path/to/my_module.py")
        self.assertIn("my_module.py", html_content)
        self.assertIn('id="info-filename"', html_content)
        self.assertIn('title="/path/to/my_module.py"', html_content)

        embedded_data = _extract_embedded_data(html_content)
        self.assertEqual(embedded_data["filename"], "my_module.py")
        self.assertEqual(embedded_data["source_file"], "/path/to/my_module.py")

    def test_generate_html_displays_named_root_function_identity(self):
        """The generated viewer identifies its root function alongside the source file."""
        html_content = generate_html(
            self.net,
            source_file="/path/to/my_module.py",
            function_name="process_order",
        )

        embedded_data = _extract_embedded_data(html_content)
        self.assertEqual(
            embedded_data["document"],
            {
                "source_file": "/path/to/my_module.py",
                "filename": "my_module.py",
                "function_name": "process_order",
            },
        )
        self.assertIn('id="info-function-name"', html_content)
        self.assertIn(">process_order</span>", html_content)

    def test_generate_html_displays_unavailable_when_root_function_is_missing(self):
        """Missing root metadata is explicit instead of guessed from the file name."""
        html_content = generate_html(self.net, source_file="/path/to/process_order.py")
        embedded_data = _extract_embedded_data(html_content)
        self.assertEqual(embedded_data["document"]["function_name"], "Unavailable")
        self.assertIn(">Unavailable</span>", html_content)

    def test_info_panel_tracks_active_document_metadata(self):
        """Session restoration can refresh the browser-visible document identity."""
        html_content = generate_html(self.net)

        self.assertIn("window.code2petriViewer.setActiveDocumentMetadata", html_content)
        self.assertIn("infoFilename.textContent = activeDocument.filename", html_content)
        self.assertIn("infoFunctionName.textContent = activeDocument.function_name", html_content)

    def test_active_document_metadata_update_rerenders_visible_identity(self):
        """The public viewer metadata boundary rerenders both visible identity rows."""
        html_content = generate_html(self.net)
        match = re.search(
            r"const unavailableFunctionName = 'Unavailable';.*?"
            r"setActiveDocumentMetadata\(activeDocument\);",
            html_content,
            re.DOTALL,
        )
        self.assertIsNotNone(match)

        node_script = """
const payload = {
  document: {
    source_file: '/initial/source.py',
    filename: 'source.py',
    function_name: 'initial_root',
    return_metadata: {
      analysis_status: 'complete', declared: { expression: 'Result[str]' },
      inferred: [{ expression: '"a:b"', type: 'str', role: 'call_result',
        source_location: { line: 8, column: 4 }, expression_location: { line: 8, column: 11 },
        evidence: [{ expression: 'value = "a:b"', type: 'str', provenance: 'local_assignment',
          source_location: { line: 7, column: 4 } }] }]
    }
  }
};
const infoFileBox = { style: {} };
const infoFilename = { textContent: '', title: '' };
const infoFunctionName = { textContent: '', title: '' };
const infoReturnMetadata = { textContent: '' };
const elements = {
  'info-file-box': infoFileBox,
  'info-filename': infoFilename,
  'info-function-name': infoFunctionName,
  'info-return-metadata': infoReturnMetadata
};
const document = { getElementById: id => elements[id] || null };
const window = {};
""" + match.group(0) + """
if (infoFunctionName.textContent !== 'initial_root') {
  throw new Error('Initial root function did not render');
}
if (!infoReturnMetadata.textContent.includes('Declared: Result[str]') ||
    !infoReturnMetadata.textContent.includes('Returned expression: "a:b"') ||
    !infoReturnMetadata.textContent.includes('Inferred type at this return: str') ||
    !infoReturnMetadata.textContent.includes('Evidence: value = "a:b" (str at line 7)')) {
  throw new Error('Declared and inferred return evidence did not render separately');
}
window.code2petriViewer.setActiveDocumentMetadata({
  source_file: '/restored/very/long/path/restored.py',
  filename: 'restored.py',
  function_name: 'Processor.run',
  return_metadata: { analysis_status: 'unknown', declared: null, inferred: [] }
});
if (infoFilename.textContent !== 'restored.py' || infoFilename.title !== '/restored/very/long/path/restored.py') {
  throw new Error('Restored source identity did not render');
}
if (infoFunctionName.textContent !== 'Processor.run') {
  throw new Error('Restored root function did not render');
}
if (!infoReturnMetadata.textContent.includes('Unknown')) throw new Error('Unknown analysis status was not explained');
window.code2petriViewer.setActiveDocumentMetadata({});
if (infoFunctionName.textContent !== 'Unavailable') {
  throw new Error('Missing restored function metadata was not explicit');
}
if (infoFileBox.style.display !== 'none') {
  throw new Error('Missing restored file metadata did not hide the file row');
}
"""
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_generate_html_without_source_file(self):
        """Validates that omitting source_file defaults to empty string and hides info-file-box."""
        html_content = generate_html(self.net)
        embedded_data = _extract_embedded_data(html_content)
        self.assertEqual(embedded_data.get("filename"), "")
        self.assertEqual(embedded_data.get("source_file"), "")

    def test_info_panel_layout(self):
        """Validates that the info panel is positioned in the bottom-left corner."""
        html_content = generate_html(self.net)
        self.assertIn("bottom: 20px;", html_content)
        self.assertIn("left: 20px;", html_content)

    def test_canvas_panning_and_ungrabify_settings(self):
        """Validates that Cytoscape allows node dragging, disables background left-drag pan, binds right and middle drag pan, and supports wheel zoom."""
        html_content = generate_html(self.net)
        # Verify Cytoscape canvas settings
        self.assertIn("autoungrabify: false", html_content)
        self.assertIn("userPanningEnabled: false", html_content)
        self.assertIn("boxSelectionEnabled: true", html_content)

        # Verify contextmenu and auxclick suppression on canvas
        self.assertIn("'contextmenu'", html_content)
        self.assertIn("'auxclick'", html_content)
        self.assertIn("preventDefault()", html_content)

        # Verify button constants and dragging lifecycle for middle and right mouse buttons
        self.assertIn("MOUSE_BUTTON_MIDDLE = 1;", html_content)
        self.assertIn("MOUSE_BUTTON_RIGHT = 2;", html_content)
        self.assertIn("MOUSE_BUTTONS_MIDDLE_MASK = 4;", html_content)
        self.assertIn("MOUSE_BUTTONS_RIGHT_MASK = 2;", html_content)
        self.assertIn("MOUSE_BUTTON_MIDDLE", html_content)
        self.assertIn("MOUSE_BUTTON_RIGHT", html_content)
        self.assertIn("'mousemove'", html_content)
        self.assertIn("'mouseup'", html_content)
        self.assertIn("cy.panBy({ x: dx, y: dy })", html_content)

        # Verify wheel/scroll zoom listener is explicitly attached to canvas container
        self.assertIn("'wheel'", html_content)
        self.assertIn("cy.zoom({", html_content)
        self.assertIn("renderedPosition", html_content)

        # Verify coexistence: node tap handling for expand/collapse remains intact
        self.assertIn("cy.on('tap', 'node'", html_content)
        self.assertIn("expandedNodes", html_content)

    def test_headless_canvas_panning_and_wheel_zoom(self):
        """Validates that Cytoscape headless instance allows node dragging, pans, and zooms."""
        import shutil
        import subprocess

        if not shutil.which("node"):
            self.skipTest("Node.js not available in environment")

        vendor_path = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "code2petri", "viewer", "vendor", "cytoscape.min.js")
        )
        js_code = f"""
        const cytoscape = require({json.dumps(vendor_path)});
        const cy = cytoscape({{
          headless: true,
          minZoom: 0.2,
          maxZoom: 3.5,
          autoungrabify: false,
          userPanningEnabled: false,
          boxSelectionEnabled: false,
          elements: [
            {{ data: {{ id: "n1" }}, position: {{ x: 0, y: 0 }} }}
          ]
        }});

        // Validate node is grabbable for left-click drag
        if (!cy.$("#n1").grabbable()) {{
          process.exit(1);
        }}

        // Validate panning via panBy
        cy.panBy({{ x: 40, y: -25 }});
        if (cy.pan().x !== 40 || cy.pan().y !== -25) {{
          process.exit(2);
        }}

        // Validate wheel zooming via cy.zoom with renderedPosition
        const initialZoom = cy.zoom();
        const s = (-100 / -250) * 0.25;
        const targetZoom = initialZoom * Math.pow(10, s);
        cy.zoom({{ level: targetZoom, renderedPosition: {{ x: 100, y: 100 }} }});
        if (cy.zoom() <= initialZoom) {{
          process.exit(3);
        }}
        process.exit(0);
        """
        proc = subprocess.run(["node", "-e", js_code], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"Headless test failed: {proc.stderr}")




class TestCLIEngineHTMLIntegration(unittest.TestCase):
    def setUp(self):
        self.game_of_life_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "test_code", "game_of_life")
        )
        self.app_js = os.path.join(self.game_of_life_dir, "app.js")
        self.webgl_js = os.path.join(self.game_of_life_dir, "webgl-engine.js")
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_implicit_fold_activation_on_html_output(self):
        """Validates that .html output extension activates fold analysis implicitly."""
        out_html = os.path.join(self.temp_dir.name, "stepCpu.html")
        res = code2petri(
            source_path=self.app_js,
            target_function="stepCpu",
            output_file=out_html,
        )
        self.assertIsInstance(res, FoldResult)
        self.assertTrue(os.path.exists(out_html))
        self.assertGreater(os.path.getsize(out_html), 500000)  # Bundles ~670KB libraries

        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()

        self.assertIn("<!DOCTYPE html>", content)
        data = _extract_embedded_data(content)
        self.assertEqual(data["mode"], "fold")
        self.assertGreater(len(data["fold_steps"]), 0)
        self.assertEqual(data["final_sm"], res.final_sm)

    def test_no_fold_flag_overrides_implicit_html_activation(self):
        """Validates that --no-fold produces static Petri net HTML view."""
        out_html = os.path.join(self.temp_dir.name, "stepCpu_nofold.html")
        res = code2petri(
            source_path=self.app_js,
            target_function="stepCpu",
            output_file=out_html,
            no_fold=True,
        )
        self.assertIsInstance(res, PetriNet)
        self.assertTrue(os.path.exists(out_html))

        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()

        self.assertIn("<!DOCTYPE html>", content)
        data = _extract_embedded_data(content)
        self.assertEqual(data["mode"], "no-fold")
        self.assertEqual(data["fold_steps"], [])

    def test_cli_main_html_output(self):
        """Validates code2petri CLI main with -o file.html."""
        out_html = os.path.join(self.temp_dir.name, "cli_stepCpu.html")
        main([
            self.app_js,
            "-t", "stepCpu",
            "-o", out_html,
        ])
        self.assertTrue(os.path.exists(out_html))
        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()
        data = _extract_embedded_data(content)
        self.assertEqual(data["mode"], "fold")

    def test_cli_engine_precomputes_callee_nets_for_html(self):
        """Validates that code2petri with HTML output and --context precomputes callee subnets."""
        out_html = os.path.join(self.temp_dir.name, "loop_interactive.html")
        code2petri(
            source_path=self.app_js,
            target_function="loop",
            context=[self.webgl_js],
            output_file=out_html,
        )
        self.assertTrue(os.path.exists(out_html))
        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()

        callee_data = _extract_callee_nets_data(content)
        # Verify resolved callees are pre-computed in the HTML payload
        self.assertIn("WebGLEngine.step", callee_data)
        self.assertIn("places", callee_data["WebGLEngine.step"])
        self.assertIn("transitions", callee_data["WebGLEngine.step"])
        self.assertIn("arcs", callee_data["WebGLEngine.step"])
        self.assertIn("stepCpu", callee_data)


    def test_cli_engine_precomputes_callee_nets_for_html_without_context(self):
        """Validates that code2petri with HTML output and context=None precomputes same-file callees."""
        out_html = os.path.join(self.temp_dir.name, "loop_no_context.html")
        code2petri(
            source_path=self.app_js,
            target_function="loop",
            context=None,
            output_file=out_html,
        )
        self.assertTrue(os.path.exists(out_html))
        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()

        callee_data = _extract_callee_nets_data(content)
        # Same-file internal callee stepCpu should be pre-computed
        self.assertIn("stepCpu", callee_data)
        self.assertIn("places", callee_data["stepCpu"])
        self.assertIn("transitions", callee_data["stepCpu"])
        self.assertIn("arcs", callee_data["stepCpu"])
        # Cross-file callee WebGLEngine.step should NOT be present without context
        self.assertNotIn("WebGLEngine.step", callee_data)

    def test_cli_engine_embeds_source_filename_in_html(self):
        """Validates that code2petri with HTML output embeds source_file and filename in payload and DOM."""
        out_html = os.path.join(self.temp_dir.name, "stepCpu_filename.html")
        code2petri(
            source_path=self.app_js,
            target_function="stepCpu",
            output_file=out_html,
        )
        self.assertTrue(os.path.exists(out_html))
        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()

        data = _extract_embedded_data(content)
        self.assertEqual(data["filename"], "app.js")
        self.assertEqual(data["source_file"], self.app_js)
        self.assertEqual(data["document"]["function_name"], "stepCpu")
        self.assertIn("app.js", content)
        self.assertIn(">stepCpu</span>", content)
        self.assertIn('id="info-filename"', content)

    def test_cli_engine_displays_canonical_global_scope_identity(self):
        """The viewer translates the CLI's global-scope token into its canonical name."""
        source_path = os.path.join(self.temp_dir.name, "module_scope.py")
        out_html = os.path.join(self.temp_dir.name, "module_scope.html")
        with open(source_path, "w", encoding="utf-8") as f:
            f.write("result = 1\n")

        code2petri(
            source_path=source_path,
            target_function="(global)",
            output_file=out_html,
        )
        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()

        data = _extract_embedded_data(content)
        self.assertEqual(data["document"]["function_name"], "Global Scope")
        self.assertIn(">Global Scope</span>", content)
        self.assertNotIn(">(global)</span>", content)

    def test_single_file_global_html_starts_with_same_file_callees_inlined(self):
        source_path = os.path.join(self.temp_dir.name, "single_file_global.py")
        out_html = os.path.join(self.temp_dir.name, "single_file_global.html")
        with open(source_path, "w", encoding="utf-8") as source_file:
            source_file.write(
                "def leaf():\n    value = 1\n\n"
                "def middle():\n    leaf()\n\n"
                "def outer():\n    middle()\n\n"
                "def recursive_a():\n    recursive_a()\n\n"
                "outer()\nrecursive_a()\n"
            )

        result = code2petri(
            source_path=source_path,
            target_function="(global)",
            output_file=out_html,
            inline_depth=2,
        )
        self.assertIsInstance(result, PetriNet)
        with open(out_html, encoding="utf-8") as html_file:
            data = _extract_embedded_data(html_file.read())

        self.assertEqual(data["mode"], "composite")
        composite = data["composite_net"]
        assert_valid_petri_net(self, result)
        compounds = composite["compounds"]
        inlined_names = [compound["function_name"] for compound in compounds]
        self.assertIn("outer", inlined_names)
        self.assertIn("middle", inlined_names)
        self.assertNotIn("leaf", inlined_names, "inline depth 2 must stop before a third callee")
        self.assertIn("recursive_a", inlined_names)
        self.assertTrue(any((t.get("metadata") or {}).get("recursive_cycle") for t in composite["transitions"]))

    def test_multi_file_global_html_still_starts_with_callees_inlined(self):
        source_path = os.path.join(self.temp_dir.name, "entry.py")
        helper_path = os.path.join(self.temp_dir.name, "helper.py")
        out_html = os.path.join(self.temp_dir.name, "entry_global.html")
        with open(source_path, "w", encoding="utf-8") as source_file:
            source_file.write("helper()\n")
        with open(helper_path, "w", encoding="utf-8") as helper_file:
            helper_file.write("def helper():\n    value = 1\n")

        result = code2petri(
            source_path=source_path,
            target_function="(global)",
            context=[helper_path],
            output_file=out_html,
        )
        self.assertIsInstance(result, PetriNet)
        with open(out_html, encoding="utf-8") as html_file:
            data = _extract_embedded_data(html_file.read())

        self.assertEqual(data["mode"], "composite")
        assert_valid_petri_net(self, result)
        self.assertTrue(any(c.get("function_name") == "helper" for c in data["composite_net"]["compounds"]))

    def test_cli_engine_preserves_qualified_method_identity(self):
        """Qualified root method names remain intact in the viewer identity."""
        source_path = os.path.join(self.temp_dir.name, "processor.py")
        out_html = os.path.join(self.temp_dir.name, "processor.html")
        with open(source_path, "w", encoding="utf-8") as f:
            f.write(
                "class Processor:\n"
                "    def run(self):\n"
                "        return 1\n"
            )

        code2petri(
            source_path=source_path,
            target_function="Processor.run",
            output_file=out_html,
        )
        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()

        data = _extract_embedded_data(content)
        self.assertEqual(data["document"]["function_name"], "Processor.run")
        self.assertIn(">Processor.run</span>", content)

    def test_cli_main_embeds_source_filename_in_html(self):
        """Validates that CLI main with HTML output propagates source filename to the viewer."""
        out_html = os.path.join(self.temp_dir.name, "main_filename.html")
        main([
            self.app_js,
            "-t", "stepCpu",
            "-o", out_html,
        ])
        self.assertTrue(os.path.exists(out_html))
        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()

        data = _extract_embedded_data(content)
        self.assertEqual(data["filename"], "app.js")
        self.assertEqual(data["source_file"], self.app_js)
        self.assertIn("app.js", content)

    def test_generate_html_composite_mode_detected_from_compounds(self):
        """Validates that generate_html automatically detects composite mode from net.compounds."""
        comp_net = PetriNet()
        p0 = comp_net.add_place("p0", "start", initial_tokens=1)
        t0 = comp_net.add_transition("t0", "run()")
        comp_net.add_arc(p0, t0)
        comp_net.add_compound(
            id="compound_worker",
            label="worker()",
            function_name="worker",
            file="worker.py",
            parent=None,
        )

        html_content = generate_html(comp_net, title="Composite Overview")
        self.assertIn("Composite Overview", html_content)
        self.assertIn("Composite Petri Net View", html_content)
        self.assertIn("Fully expanded composite Petri net", html_content)

        data = _extract_embedded_data(html_content)
        self.assertEqual(data["mode"], "composite")
        self.assertEqual(data["fold_steps"], [])
        self.assertEqual(data["final_sm"], 0.0)
        self.assertIn("composite_net", data)
        self.assertIn("compounds", data)
        self.assertEqual(len(data["compounds"]), 1)
        self.assertEqual(data["compounds"][0]["id"], "compound_worker")

        # Pre-computed fold playback controls are omitted/hidden
        self.assertIn('<div class="controls" id="fold-controls" style="display: none;">', html_content)

    def test_generate_html_mode_labels_and_descriptions(self):
        """Validates that generate_html injects appropriate MODE_LABEL and MODE_DESC."""
        # 1. Static no-fold net
        static_net = PetriNet()
        static_html = generate_html(static_net)
        self.assertIn("Petri Net View", static_html)
        self.assertIn("Interactive Petri net graph representation.", static_html)

        # 2. Fold result
        from code2petri.fold import fold_net
        net = PetriNet()
        p0 = net.add_place("p0", "start", initial_tokens=1)
        t0 = net.add_transition("t0", "step1")
        p1 = net.add_place("p1", "mid")
        t1 = net.add_transition("t1", "step2")
        p2 = net.add_place("p2", "end")
        net.add_arc(p0, t0)
        net.add_arc(t0, p1)
        net.add_arc(p1, t1)
        net.add_arc(t1, p2)
        fold_res = fold_net(net)
        fold_html = generate_html(fold_res)
        self.assertIn("Fold Reduction View", fold_html)
        self.assertIn("Interactive step playback of ProM-aligned structural reductions.", fold_html)

    def test_net_to_elements_preserves_hierarchy_and_enclosing_function(self):
        """Validates that netToElements in template.html maps parent and enclosing_function to Cytoscape data."""
        import subprocess
        net_to_elements_fn = _extract_template_net_to_elements()

        node_script = f"""
{net_to_elements_fn}

const net = {{
  compounds: [
    {{ id: 'c1', label: 'fn1()', function_name: 'fn1', file: 'a.py', parent: null }}
  ],
  places: [
    {{ id: 'p1', label: 'p1', parent: 'c1', enclosing_function: 'fn1' }}
  ],
  transitions: [
    {{ id: 't1', label: 't1', parent: 'c1', enclosing_function: 'fn1' }}
  ],
  arcs: []
}};

const elements = netToElements(net);
const pElem = elements.find(e => e.data && e.data.id === 'p1');
const tElem = elements.find(e => e.data && e.data.id === 't1');
const cElem = elements.find(e => e.data && e.data.id === 'c1');

if (!pElem || pElem.data.parent !== 'c1' || pElem.data.enclosing_function !== 'fn1') {{
  throw new Error('Place failed: ' + JSON.stringify(pElem));
}}
if (!tElem || tElem.data.parent !== 'c1' || tElem.data.enclosing_function !== 'fn1') {{
  throw new Error('Transition failed: ' + JSON.stringify(tElem));
}}
if (!cElem || cElem.data.is_compound !== true || cElem.data.composite_preassembled !== true) {{
  throw new Error('Compound failed: ' + JSON.stringify(cElem));
}}
console.log('PASS');
"""
        proc = subprocess.run(["node", "-e", node_script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_headless_tap_handler_ignores_preassembled_compounds(self):
        """A preassembled function container opens inspection without expanding or rendering."""
        html = _read_template_html()
        match = re.search(r"cy\.on\('tap', 'node', function\(evt\) \{.*?\n      \}\);", html, re.DOTALL)
        self.assertIsNotNone(match)
        script = f"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
{_extract_template_net_to_elements()}
const payload = {{}};
const expandedNodes = new Map();
const calleeNetsMap = {{ helper: {{ places: [], transitions: [], arcs: [] }} }};
let currentStep = 0, renderCalls = 0, inspectCalls = 0;
function renderStep() {{ renderCalls += 1; }}
function openInspector() {{ inspectCalls += 1; }}
function performViewerAction(label, operation) {{ return operation(); }}
const net = {{ compounds: [{{ id: 'preassembled', function_name: 'helper', label: 'helper()' }}], places: [], transitions: [], arcs: [] }};
const cy = cytoscape({{ elements: netToElements(net) }});
{match.group(0)}
cy.getElementById('preassembled').emit('tap');
if (renderCalls !== 0 || inspectCalls !== 1 || expandedNodes.size !== 0) {{
  throw new Error('Preassembled compound was expanded instead of inspected');
}}
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_resolved_call_colors_follow_four_hierarchy_levels(self):
        script = _extract_template_net_to_elements() + r"""
const net = {
  compounds: [
    { id: 'a', function_name: 'a' },
    { id: 'b', function_name: 'b', parent: 'a' },
    { id: 'c', function_name: 'c', parent: 'b' }
  ], places: [], arcs: [], transitions: [
    { id: 't0', label: 'outer()', resolved: true },
    { id: 't1', label: 'one()', resolved: true, parent: 'a' },
    { id: 't2', label: 'two()', resolved: true, parent: 'b' },
    { id: 't3', label: 'three()', resolved: true, parent: 'c' },
    { id: 'unknown', label: 'external()', resolved: false, parent: 'c' }
  ]
};
const nodes = netToElements(net);
for (let depth = 0; depth < 4; depth++) {
  const node = nodes.find(item => item.data.id === 't' + depth);
  if (!node.classes.split(/\s+/).includes('resolved-depth-' + (depth % 3))) {
    throw new Error('Wrong call color class at depth ' + depth);
  }
}
const unresolved = nodes.find(item => item.data.id === 'unknown');
if (!unresolved.classes.includes('unresolved') || unresolved.classes.includes('resolved-depth-')) {
  throw new Error('Unresolved call received resolved-call presentation');
}
"""
        result = _run_node_script(script)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_nested_compound_nodes_hierarchy_and_depth_classes(self):
        """Validates that netToElements sorts compounds topologically, assigns depth and depth classes."""
        import subprocess

        net_to_elements_js = _extract_template_net_to_elements()

        node_script = f"""
{net_to_elements_js}

// Compounds provided out of order across depth 0..8, including equal-depth siblings.
const compounds = [];
for (let depth = 8; depth >= 0; depth--) {{
  compounds.push({{ id: 'c_' + depth, function_name: 'level' + depth,
    parent: depth ? 'c_' + (depth - 1) : null, file: 'a.py' }});
}}
compounds.push({{ id: 'c_4_sibling', function_name: 'sibling', parent: 'c_3', file: 'a.py' }});
const net = {{ compounds, places: [], transitions: [], arcs: [] }};

const elements = netToElements(net);

const byId = id => elements.find(e => e.data && e.data.id === id);
const palette = ['depth-0', 'depth-1', 'depth-2'];
for (let depth = 0; depth <= 8; depth++) {{
  const compound = byId('c_' + depth);
  if (!compound || compound.data.depth !== depth || !compound.classes.split(/\\s+/).includes(palette[depth % 3])) {{
    throw new Error('semantic depth/palette failed at ' + depth + ': ' + JSON.stringify(compound));
  }}
  if (depth && compound.data.parent !== 'c_' + (depth - 1)) throw new Error('parent changed at ' + depth);
  if (depth) {{
    const parent = byId('c_' + (depth - 1));
    if (compound.classes.includes('collapsed-compound')) throw new Error('expanded compound was collapsed');
    if (parent && compound.classes.split(/\\s+/).includes(parent.classes.split(/\\s+/).find(name => palette.includes(name)))) {{
      throw new Error('adjacent parent and child share a palette color at ' + depth);
    }}
  }}
}}
if (byId('c_4').classes !== byId('c_4_sibling').classes) throw new Error('same-depth siblings differ');
if (byId('c_0').data.label !== 'level0()' || byId('c_8').data.label !== 'level8()') throw new Error('Readable labels failed');
for (let depth = 0; depth < 8; depth++) {{
  if (elements.indexOf(byId('c_' + depth)) > elements.indexOf(byId('c_' + (depth + 1)))) throw new Error('Topological ordering failed');
}}

// Resilience test: circular parent references must not crash recursion
const cyclicNet = {{
  compounds: [
    {{ id: 'c_a', function_name: 'a', parent: 'c_b' }},
    {{ id: 'c_b', function_name: 'b', parent: 'c_a' }}
  ]
}};
const cyclicElements = netToElements(cyclicNet);
if (cyclicElements.length !== 2) throw new Error('Cyclic net failed');

console.log('PASS');
"""
        proc = subprocess.run(["node", "-e", node_script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_nested_compounds_css_styling_distinguishable(self):
        """Validates that template.html defines distinct depth styles and adequate compound padding."""
        template_path = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "code2petri", "viewer", "template.html")
        )
        with open(template_path, "r", encoding="utf-8") as f:
            html = f.read()

        # Distinct selectors for depths
        self.assertIn("node.compound.depth-0", html)
        self.assertIn("node.compound.depth-1", html)
        self.assertIn("node.compound.depth-2", html)
        self.assertNotIn("node.compound.depth-3", html)

    def test_cli_end_to_end_3_level_nested_calls_html(self):
        """Validates that CLI generates 3 levels of nested compound containers on load."""
        code = (
            "def leaf():\n"
            "    z = 1\n"
            "\n"
            "def middle():\n"
            "    leaf()\n"
            "\n"
            "def outer():\n"
            "    middle()\n"
            "\n"
            "def run():\n"
            "    outer()\n"
        )
        src_file = os.path.join(self.temp_dir.name, "nested_3_levels.py")
        with open(src_file, "w", encoding="utf-8") as f:
            f.write(code)

        out_html = os.path.join(self.temp_dir.name, "nested_3_levels.html")
        main([
            src_file,
            "-t", "run",
            "--context", self.temp_dir.name,
            "-o", out_html,
        ])
        self.assertTrue(os.path.exists(out_html))
        with open(out_html, "r", encoding="utf-8") as f:
            content = f.read()

        data = _extract_embedded_data(content)
        self.assertEqual(data["mode"], "composite")

        compounds = data.get("compounds", [])
        self.assertEqual(len(compounds), 3)

        c_outer = next((c for c in compounds if c["function_name"] == "outer"), None)
        c_mid = next((c for c in compounds if c["function_name"] == "middle"), None)
        c_leaf = next((c for c in compounds if c["function_name"] == "leaf"), None)

        self.assertIsNotNone(c_outer)
        self.assertIsNotNone(c_mid)
        self.assertIsNotNone(c_leaf)

        # Hierarchy validation: outer has no parent, middle's parent is outer, leaf's parent is middle
        self.assertIsNone(c_outer.get("parent"))
        self.assertEqual(c_mid.get("parent"), c_outer["id"])
        self.assertEqual(c_leaf.get("parent"), c_mid["id"])

    def test_nested_compound_nodes_cytoscape_dagre_layout_no_overlap(self):
        """Validates that Cytoscape Dagre layout executes on nested compounds without node overlaps."""
        import subprocess

        net_to_elements_js = _extract_template_net_to_elements()

        node_script = f"""
const Module = require('module');
const originalRequire = Module.prototype.require;
const dagre = require('./code2petri/viewer/vendor/dagre.min.js');
Module.prototype.require = function(path) {{
  if (path === 'dagre') return dagre;
  return originalRequire.apply(this, arguments);
}};

const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const cytoscapeDagre = require('./code2petri/viewer/vendor/cytoscape-dagre.js');
cytoscape.use(cytoscapeDagre);

{net_to_elements_js}

const net = {{
  compounds: [
    {{ id: 'c_outer', function_name: 'outer', parent: null, file: 'a.py' }},
    {{ id: 'c_middle', function_name: 'middle', parent: 'c_outer', file: 'a.py' }},
    {{ id: 'c_leaf', function_name: 'leaf', parent: 'c_middle', file: 'a.py' }}
  ],
  places: [
    {{ id: 'p_out', label: 'start', parent: 'c_outer' }},
    {{ id: 'p_mid', label: 'p_mid', parent: 'c_middle' }},
    {{ id: 'p_leaf', label: 'p_leaf', parent: 'c_leaf' }}
  ],
  transitions: [
    {{ id: 't_out', label: 'call_mid()', parent: 'c_outer' }},
    {{ id: 't_mid', label: 'call_leaf()', parent: 'c_middle' }},
    {{ id: 't_leaf', label: 'compute()', parent: 'c_leaf' }}
  ],
  arcs: [
    {{ source: 'p_out', target: 't_out' }},
    {{ source: 't_out', target: 'p_mid' }},
    {{ source: 'p_mid', target: 't_mid' }},
    {{ source: 't_mid', target: 'p_leaf' }},
    {{ source: 'p_leaf', target: 't_leaf' }}
  ]
}};

const elements = netToElements(net);
const cy = cytoscape({{
  elements: elements
}});

const layout = cy.layout({{
  name: 'dagre',
  rankDir: 'TB',
  nodeDimensionsIncludeLabels: true,
  spacingFactor: 1.15,
  rankSep: 40,
  nodeSep: 35,
  padding: 30
}});
layout.run();

// 1. Verify parent hierarchy in Cytoscape
const cOuter = cy.getElementById('c_outer');
const cMid = cy.getElementById('c_middle');
const cLeaf = cy.getElementById('c_leaf');

if (!cMid.parent().same(cOuter)) {{
  throw new Error('c_middle parent should be c_outer');
}}
if (!cLeaf.parent().same(cMid)) {{
  throw new Error('c_leaf parent should be c_middle');
}}

// 2. Verify compound node bounding boxes (containment without overlap or clipping)
const bbOuter = cOuter.boundingBox();
const bbMid = cMid.boundingBox();
const bbLeaf = cLeaf.boundingBox();

if (bbLeaf.w <= 0 || bbLeaf.h <= 0 || bbMid.w <= 0 || bbMid.h <= 0 || bbOuter.w <= 0 || bbOuter.h <= 0) {{
  throw new Error('Invalid compound bounding boxes');
}}
if (bbLeaf.x1 < bbMid.x1 || bbLeaf.x2 > bbMid.x2 || bbLeaf.y1 < bbMid.y1 || bbLeaf.y2 > bbMid.y2) {{
  throw new Error('c_leaf not enclosed in c_middle bounding box: leaf=' + JSON.stringify(bbLeaf) + ', mid=' + JSON.stringify(bbMid));
}}
if (bbMid.x1 < bbOuter.x1 || bbMid.x2 > bbOuter.x2 || bbMid.y1 < bbOuter.y1 || bbMid.y2 > bbOuter.y2) {{
  throw new Error('c_middle not enclosed in c_outer bounding box: mid=' + JSON.stringify(bbMid) + ', outer=' + JSON.stringify(bbOuter));
}}

// 3. Verify all leaf nodes have non-overlapping distinct positions
const nodeIds = ['p_out', 't_out', 'p_mid', 't_mid', 'p_leaf', 't_leaf'];
const positions = nodeIds.map(id => ({{ id: id, pos: cy.getElementById(id).position() }}));

for (let i = 0; i < positions.length; i++) {{
  for (let j = i + 1; j < positions.length; j++) {{
    const a = positions[i];
    const b = positions[j];
    const dist = Math.hypot(a.pos.x - b.pos.x, a.pos.y - b.pos.y);
    if (dist < 25) {{
      throw new Error('Nodes ' + a.id + ' and ' + b.id + ' are too close (overlap): dist=' + dist);
    }}
  }}
}}

console.log('PASS');
"""
        proc = subprocess.run(["node", "-e", node_script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_input_remapping_and_inspector_elements_in_template(self):
        """Validates that template.html contains right/middle button pan bindings, wheel zoom, and inspector markup."""
        html = _read_template_html()

        # Input remapping: middle and right button pan, wheel zoom
        self.assertIn("MOUSE_BUTTON_MIDDLE", html)
        self.assertIn("MOUSE_BUTTON_RIGHT", html)
        self.assertIn("PAN_BUTTON_MASKS", html)
        self.assertIn("contextmenu", html)
        self.assertIn("wheel", html)

        # Inspector panel markup and key field IDs
        self.assertIn('id="inspector-panel"', html)
        self.assertIn('id="inspector-label"', html)
        self.assertIn('id="inspector-tau"', html)
        self.assertIn('id="inspector-type"', html)
        self.assertIn('id="inspector-line"', html)
        self.assertIn('id="inspector-close"', html)

    def test_docked_sidebar_can_be_hidden_and_recalled_at_the_canvas_edge(self):
        """The generated viewer exposes an accessible edge control for its docked sidebar."""
        html = _read_template_html()

        self.assertIn('#main-container {\n      --inspector-sidebar-width: 320px;\n      flex: 1;', html)
        self.assertIn('#cy {\n      flex: 1;', html)
        self.assertIn('#inspector-panel {\n      flex: 0 0 var(--inspector-sidebar-width);', html)
        self.assertIn('#main-container.sidebar-hidden #sidebar-visibility-toggle', html)
        self.assertIn('id="sidebar-visibility-toggle" type="button" title="Hide Sidebar"', html)
        self.assertIn('aria-controls="inspector-panel" aria-expanded="true"', html)
        self.assertIn('function setDockedSidebarVisible(visible, options)', html)
        self.assertIn('inspectorPanel.inert = !visible;', html)
        self.assertIn('<aside id="inspector-panel"', html)
        self.assertIn('id="inspector-empty"', html)
        self.assertIn('Select a transition or component to inspect it.', html)
        self.assertNotIn('class="inspector-panel hud-popover" style="display: none;"', html)
        self.assertIn('background: #ffffff;', html)

    def test_place_left_click_inspects_without_moving_or_folding(self):
        """Tapping a place inspects it without moving or modifying the graph."""
        html = _read_template_html()
        net_to_elements_js = _extract_template_net_to_elements()

        m_inspect = re.search(r'function getInspectorData\(node\) \{.*?\n      function closeInspector\(\) \{.*?\n      \}', html, re.DOTALL)
        self.assertIsNotNone(m_inspect, "Could not extract inspector functions from template.html")
        inspector_js = m_inspect.group(0)

        m_tap = re.search(r'cy\.on\(\'tap\', \'node\', function\(evt\) \{(.*?)\n      \}\);', html, re.DOTALL)
        self.assertIsNotNone(m_tap, "Could not extract cy.on('tap', 'node') from template.html")
        tap_handler_js = m_tap.group(0)

        node_script = f"""
let reductionOutcome = null;
let dockedSidebarVisible = true;
const document = {{ getElementById: () => null }};
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');

{net_to_elements_js}

// Mock DOM elements for inspector
const inspectorPanel = {{ style: {{ display: 'flex' }} }};
const inspectorEmpty = {{ style: {{ display: 'block' }} }};
const inspectorContent = {{ style: {{ display: 'none' }} }};
const inspectorLabel = {{ textContent: '' }};
const inspectorType = {{ textContent: '' }};
const inspectorTau = {{ textContent: '' }};
const inspectorLine = {{ textContent: '' }};

{inspector_js}

const net = {{
  places: [
    {{ id: 'p0', label: 'start' }}
  ],
  transitions: [
    {{ id: 't0', label: 'step()' }}
  ],
  arcs: [
    {{ source: 'p0', target: 't0' }}
  ]
}};

const expandedNodes = new Map();
const calleeNetsMap = {{}};
const currentStep = 0;
function renderStep() {{}}

const cy = cytoscape({{
  elements: netToElements(net),
  userPanningEnabled: false
}});

{tap_handler_js}

const initialPan = Object.assign({{}}, cy.pan());
const initialZoom = cy.zoom();

// Tap place node
const p0 = cy.getElementById('p0');
p0.emit('tap');

// Verify viewport has not moved
const panAfter = cy.pan();
const zoomAfter = cy.zoom();
if (panAfter.x !== initialPan.x || panAfter.y !== initialPan.y) {{
  throw new Error('Panning changed when tapping place: ' + JSON.stringify(panAfter));
}}
if (zoomAfter !== initialZoom) {{
  throw new Error('Zoom changed when tapping place');
}}

// A place tap opens its own details without changing graph structure.
if (inspectorPanel.style.display !== 'flex' || inspectorEmpty.style.display !== 'none' || inspectorContent.style.display !== 'block' || inspectorLabel.textContent !== 'start') {{
  throw new Error('Place tap did not inspect the selected place');
}}
if (cy.nodes().length !== 2 || cy.edges().length !== 1) throw new Error('Place tap changed graph structure');
expandedNodes.set('t0', {{}});
cy.getElementById('t0').emit('tap');
if (inspectorLabel.textContent !== 'step()' || !expandedNodes.has('t0') || cy.nodes().length !== 2) throw new Error('Expanded call tap did not inspect without collapsing');

console.log('PASS');
"""
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_transition_and_component_left_click_updates_docked_inspector_headless(self):
        """Inspecting and clearing nodes updates all sidebar metadata without moving the camera."""
        html = _read_template_html()
        net_to_elements_js = _extract_template_net_to_elements()

        m_inspect = re.search(r'function getInspectorData\(node\) \{.*?\n      function closeInspector\(\) \{.*?\n      \}', html, re.DOTALL)
        self.assertIsNotNone(m_inspect, "Could not extract inspector functions from template.html")
        inspector_js = m_inspect.group(0)

        m_tap = re.search(r'cy\.on\(\'tap\', \'node\', function\(evt\) \{(.*?)\n      \}\);', html, re.DOTALL)
        self.assertIsNotNone(m_tap, "Could not extract cy.on('tap', 'node') from template.html")
        tap_handler_js = m_tap.group(0)

        node_script = f"""
let reductionOutcome = null;
const document = {{ getElementById: () => null }};
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');

{net_to_elements_js}

// Mock DOM elements for inspector
const inspectorPanel = {{ style: {{ display: 'flex' }} }};
const inspectorEmpty = {{ style: {{ display: 'block' }} }};
const inspectorContent = {{ style: {{ display: 'none' }} }};
const inspectorLabel = {{ textContent: '' }};
const inspectorId = {{ textContent: '' }};
const inspectorType = {{ textContent: '' }};
const inspectorTau = {{ textContent: '' }};
const inspectorOmega = {{ textContent: '' }};
const inspectorLine = {{ textContent: '' }};
const inspectorSm = {{ textContent: '' }};
let dockedSidebarVisible = true;

{inspector_js}

const net = {{
  compounds: [
    {{ id: 'c_outer', function_name: 'outer', parent: null, file: 'test.py' }}
  ],
  places: [
    {{ id: 'p0', label: 'start' }}
  ],
  transitions: [
    {{ id: 't_atomic', label: 'compute()', line_number: 42, parent: 'c_outer' }},
    {{ id: 't_C1', label: 't_C1', metadata: {{ opaque: true, component_type: 'Sequence', tau: 3.5, omega: 1.25 }} }}
  ],
  arcs: []
}};

const expandedNodes = new Map();
const calleeNetsMap = {{}};
const currentStep = 0;
function renderStep() {{}}

const cy = cytoscape({{
  elements: netToElements(net),
  userPanningEnabled: false
}});
cy.viewport({{ zoom: 1.75, pan: {{ x: 32, y: -18 }} }});
const cameraBefore = {{ zoom: cy.zoom(), pan: Object.assign({{}}, cy.pan()) }};

{tap_handler_js}

// 1. Tap atomic transition
const tAtomic = cy.getElementById('t_atomic');
tAtomic.emit('tap');

if (inspectorPanel.style.display !== 'flex' || inspectorEmpty.style.display !== 'none' || inspectorContent.style.display !== 'block') {{
  throw new Error('Docked inspector did not replace its empty state');
}}
if (inspectorId.textContent !== 't_atomic') throw new Error('ID failed: ' + inspectorId.textContent);
if (inspectorLabel.textContent !== 'compute()') {{
  throw new Error('Label failed for atomic transition: ' + inspectorLabel.textContent);
}}
if (inspectorTau.textContent !== '1.0') {{
  throw new Error('Tau failed for atomic transition: ' + inspectorTau.textContent);
}}
if (inspectorOmega.textContent !== '—') throw new Error('Omega empty value failed: ' + inspectorOmega.textContent);
if (!inspectorType.textContent.includes('Transition')) {{
  throw new Error('Type failed for atomic transition: ' + inspectorType.textContent);
}}
if (inspectorLine.textContent !== '42') {{
  throw new Error('Line failed for atomic transition: ' + inspectorLine.textContent);
}}

// 2. Tap opaque component transition
const tOpaque = cy.getElementById('t_C1');
tOpaque.emit('tap');

if (inspectorPanel.style.display !== 'flex') {{
  throw new Error('Inspector failed to open for opaque transition');
}}
if (inspectorLabel.textContent !== 't_C1') {{
  throw new Error('Label failed for opaque transition: ' + inspectorLabel.textContent);
}}
if (inspectorTau.textContent !== '3.5') {{
  throw new Error('Tau failed for opaque transition: ' + inspectorTau.textContent);
}}
if (inspectorOmega.textContent !== '1.25') {{
  throw new Error('Omega failed for opaque transition: ' + inspectorOmega.textContent);
}}
if (inspectorType.textContent !== 'Sequence') {{
  throw new Error('Component type failed for opaque transition: ' + inspectorType.textContent);
}}
if (inspectorLine.textContent !== '—') {{
  throw new Error('Line failed for opaque transition without line_number: ' + inspectorLine.textContent);
}}

// 3. Tap compound container node
const cOuter = cy.getElementById('c_outer');
cOuter.emit('tap');

if (inspectorPanel.style.display !== 'flex') {{
  throw new Error('Inspector failed to open for compound node');
}}
if (inspectorLabel.textContent !== 'outer()') {{
  throw new Error('Label failed for compound node: ' + inspectorLabel.textContent);
}}
if (!inspectorType.textContent.includes('Compound')) {{
  throw new Error('Type failed for compound node: ' + inspectorType.textContent);
}}
if (inspectorTau.textContent !== '—') {{
  throw new Error('Tau failed for compound node: expected —, got ' + inspectorTau.textContent);
}}

// 4. Close inspector
closeInspector();
if (inspectorPanel.style.display !== 'flex' || inspectorEmpty.style.display !== 'block' || inspectorContent.style.display !== 'none') {{
  throw new Error('Clearing inspection hid the docked sidebar or left stale content visible');
}}
if (selectedInspectorNode !== null) throw new Error('Clearing inspection retained a stale node');
if (cy.zoom() !== cameraBefore.zoom || cy.pan().x !== cameraBefore.pan.x || cy.pan().y !== cameraBefore.pan.y) {{
  throw new Error('Inspecting or clearing a node changed the camera');
}}

console.log('PASS');
"""
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_right_and_middle_mouse_drag_pan_and_wheel_zoom_headless(self):
        """Validates right/middle drag pans canvas, left click does not pan, and wheel zooms canvas."""
        html = _read_template_html()

        # Extract canvas drag and wheel handlers
        m_pan = re.search(r'// Canvas drag panning via Middle Mouse Button and Right Mouse Button.*?(?=// Inspector panel DOM elements)', html, re.DOTALL)
        self.assertIsNotNone(m_pan, "Could not extract panning handlers from template.html")
        panning_handlers_js = m_pan.group(0)

        node_script = f"""
const windowListeners = {{}};
global.addEventListener = (event, fn) => {{
  if (!windowListeners[event]) windowListeners[event] = [];
  windowListeners[event].push(fn);
}};
global.window = global;

const listeners = {{}};
const mockContainer = {{
  style: {{ cursor: '' }},
  getBoundingClientRect: () => ({{ left: 0, top: 0, width: 800, height: 600 }}),
  addEventListener: (event, fn) => {{
    if (!listeners[event]) listeners[event] = [];
    listeners[event].push(fn);
  }}
}};

global.document = {{
  getElementById: (id) => {{
    if (id === 'cy') return mockContainer;
    return null;
  }}
}};

const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');

const cy = cytoscape({{
  elements: [
    {{ group: 'nodes', data: {{ id: 'n1' }} }}
  ],
  userPanningEnabled: false
}});

{panning_handlers_js}

const initialPan = Object.assign({{}}, cy.pan());
const initialZoom = cy.zoom();

// 1. Left-click mousedown + move: must NOT trigger pan
listeners['mousedown'].forEach(fn => fn({{
  button: 0,
  clientX: 100,
  clientY: 100,
  preventDefault: () => {{}}
}}));
windowListeners['mousemove'].forEach(fn => fn({{
  clientX: 150,
  clientY: 150,
  buttons: 1
}}));

if (cy.pan().x !== initialPan.x || cy.pan().y !== initialPan.y) {{
  throw new Error('Left-click triggered panning: ' + JSON.stringify(cy.pan()));
}}

// 2. Right-click drag (button 2, mask 2): MUST pan by dx=50, dy=30
listeners['mousedown'].forEach(fn => fn({{
  button: 2,
  clientX: 100,
  clientY: 100,
  preventDefault: () => {{}}
}}));
windowListeners['mousemove'].forEach(fn => fn({{
  clientX: 150,
  clientY: 130,
  buttons: 2
}}));
windowListeners['mouseup'].forEach(fn => fn({{
  button: 2,
  buttons: 0
}}));

const panAfterRight = Object.assign({{}}, cy.pan());
if (panAfterRight.x !== initialPan.x + 50 || panAfterRight.y !== initialPan.y + 30) {{
  throw new Error('Right-click drag failed to pan: expected (' + (initialPan.x + 50) + ',' + (initialPan.y + 30) + '), got ' + JSON.stringify(panAfterRight));
}}

// 3. Middle-click drag (button 1, mask 4): MUST pan by dx=-20, dy=-10
listeners['mousedown'].forEach(fn => fn({{
  button: 1,
  clientX: 200,
  clientY: 200,
  preventDefault: () => {{}}
}}));
windowListeners['mousemove'].forEach(fn => fn({{
  clientX: 180,
  clientY: 190,
  buttons: 4
}}));
windowListeners['mouseup'].forEach(fn => fn({{
  button: 1,
  buttons: 0
}}));

const panAfterMiddle = Object.assign({{}}, cy.pan());
if (panAfterMiddle.x !== panAfterRight.x - 20 || panAfterMiddle.y !== panAfterRight.y - 10) {{
  throw new Error('Middle-click drag failed to pan: expected (' + (panAfterRight.x - 20) + ',' + (panAfterRight.y - 10) + '), got ' + JSON.stringify(panAfterMiddle));
}}

// 4. Wheel zoom: zooming in increases zoom level
listeners['wheel'].forEach(fn => fn({{
  deltaY: -100,
  clientX: 400,
  clientY: 300,
  preventDefault: () => {{}}
}}));

if (cy.zoom() <= initialZoom) {{
  throw new Error('Wheel zoom failed: initial=' + initialZoom + ', after=' + cy.zoom());
}}

console.log('PASS');
"""
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


    def test_place_contractible_sequence_styling_in_template(self):
        """Verifies template.html includes contractible place CSS styling in green."""
        html = _read_template_html()
        self.assertIn("node.place.contractible", html)
        self.assertIn("#3fb950", html)

    def test_place_nodes_eligible_for_sequence_contraction_colored_green_headless(self):
        """Validates that intermediate sequence places receive .contractible class on load via Live Fold Reduction."""
        net_literal = """{
  places: [
    { id: 'p_start', label: 'start', initial_tokens: 1 },
    { id: 'p_mid', label: 'mid', initial_tokens: 0 },
    { id: 'p_end', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 'step1()' },
    { id: 't2', label: 'step2()' }
  ],
  arcs: [
    { source: 'p_start', target: 't1' },
    { source: 't1', target: 'p_mid' },
    { source: 'p_mid', target: 't2' },
    { source: 't2', target: 'p_end' }
  ]
}"""
        test_logic = """
const pStart = cy.getElementById('p_start');
const pMid = cy.getElementById('p_mid');
const pEnd = cy.getElementById('p_end');

if (pStart.hasClass('contractible')) {
  throw new Error('p_start should NOT be contractible (has tokens)');
}
if (!pMid.hasClass('contractible')) {
  throw new Error('p_mid MUST be contractible (1 -> 1 -> 1 sequence)');
}
if (pEnd.hasClass('contractible')) {
  throw new Error('p_end should NOT be contractible (sink place)');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_left_click_eligible_place_contracts_sequence_headless(self):
        """Validates left-clicking an eligible place performs Live Fold Reduction (Single-Place Contraction) into an opaque component."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'start', initial_tokens: 1 },
    { id: 'p1', label: 'mid', initial_tokens: 0 },
    { id: 'p2', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 'first()' },
    { id: 't2', label: 'second()' }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't2' },
    { source: 't2', target: 'p2' }
  ]
}"""
        test_logic = """
// Tap eligible place p1
const p1 = cy.getElementById('p1');
if (!p1.hasClass('contractible')) {
  throw new Error('p1 was not marked contractible before tap');
}

p1.emit('tap');
hudBtnFoldPlace.click();

// Verify consumed nodes removed
if (cy.getElementById('p1').length !== 0) {
  throw new Error('p1 was not removed after Live Fold Reduction (Single-Place Contraction)');
}
if (cy.getElementById('t1').length !== 0) {
  throw new Error('t1 was not removed after Live Fold Reduction (Single-Place Contraction)');
}
if (cy.getElementById('t2').length !== 0) {
  throw new Error('t2 was not removed after Live Fold Reduction (Single-Place Contraction)');
}

// Verify opaque component created with default omega = 0.0, tau = 1.0 + 1.0 = 2.0
const c01 = cy.getElementById('c_01');
if (c01.length === 0) {
  throw new Error('Opaque component c_01 was not created');
}
if (c01.data('tau') !== 2.0) {
  throw new Error('Expected tau 2.0, got ' + c01.data('tau'));
}
if (c01.data('omega') !== 0.0) {
  throw new Error('Expected omega 0.0, got ' + c01.data('omega'));
}
if (c01.data('component_type') !== 'Sequence') {
  throw new Error('Expected component_type Sequence, got ' + c01.data('component_type'));
}
if (c01.data('is_opaque') !== true) {
  throw new Error('Expected is_opaque true');
}

// Verify boundary arcs rewired
const inEdges = c01.incomers('edge');
if (inEdges.length !== 1 || inEdges[0].source().id() !== 'p0') {
  throw new Error('Incomers to c_01 not rewired from p0');
}
const outEdges = c01.outgoers('edge');
if (outEdges.length !== 1 || outEdges[0].target().id() !== 'p2') {
  throw new Error('Outgoers from c_01 not rewired to p2');
}

// Verify consumed subnet storage for local unfold
const sub = c01.data('consumedSubnet') || c01.data('consumedSubgraph');
if (!sub) {
  throw new Error('c_01 missing consumedSubnet');
}
if (sub.consumedPlaceId !== 'p1') {
  throw new Error('consumedSubnet wrong placeId: ' + sub.consumedPlaceId);
}
if (sub.consumedTransIds[0] !== 't1' || sub.consumedTransIds[1] !== 't2') {
  throw new Error('consumedSubnet wrong transIds: ' + JSON.stringify(sub.consumedTransIds));
}
if (sub.nodes.length !== 3) {
  throw new Error('consumedSubnet nodes length expected 3, got ' + sub.nodes.length);
}
if (sub.internalEdges.length !== 2) {
  throw new Error('consumedSubnet internalEdges length expected 2, got ' + sub.internalEdges.length);
}

// Verify inspector panel opened on newly created component
if (inspectorPanel.style.display !== 'flex') {
  throw new Error('Inspector panel did not open for c_01');
}
if (inspectorTau.textContent !== '2.0') {
  throw new Error('Inspector tau expected 2.0, got ' + inspectorTau.textContent);
}
if (inspectorType.textContent !== 'Sequence') {
  throw new Error('Inspector type expected Sequence, got ' + inspectorType.textContent);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_sequence_contraction_tau_and_omega_match_python_fold_engine(self):
        """Validates that Live Fold Reduction (Single-Place Contraction) calculations match Python fold_single_place_contraction."""
        from code2petri.model import PetriNet
        from code2petri.fold import fold_single_place_contraction, FoldConfig

        # 1. Python calculation with custom weights under default FoldConfig (sequence omega = 0.0)
        py_net = PetriNet()
        p0 = py_net.add_place(id="p0", label="start", initial_tokens=1)
        p1 = py_net.add_place(id="p1", label="mid", initial_tokens=0)
        p2 = py_net.add_place(id="p2", label="end", initial_tokens=0)

        t1 = py_net.add_transition(id="t1", label="op1", metadata={"tau": 2.5})
        t2 = py_net.add_transition(id="t2", label="op2", metadata={"tau": 1.75})

        py_net.add_arc(p0, t1)
        py_net.add_arc(t1, p1)
        py_net.add_arc(p1, t2)
        py_net.add_arc(t2, p2)

        py_folded, py_step = fold_single_place_contraction(py_net, step_number=1, config=FoldConfig())
        self.assertIsNotNone(py_step)
        expected_tau = py_step.tau  # 0.0 + 2.5 + 1.75 = 4.25
        expected_omega = py_step.omega  # 0.0
        expected_sm = py_step.running_sm  # 4.25

        # 2. JS calculation
        net_literal = """{
  places: [
    { id: 'p0', label: 'start', initial_tokens: 1 },
    { id: 'p1', label: 'mid', initial_tokens: 0 },
    { id: 'p2', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 'op1', tau: 2.5, metadata: { tau: 2.5 } },
    { id: 't2', label: 'op2', tau: 1.75, metadata: { tau: 1.75 } }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't2' },
    { source: 't2', target: 'p2' }
  ]
}"""
        test_logic = """
const p1 = cy.getElementById('p1');
const res = foldEngine.executeSinglePlaceContraction(p1);

if (!res.success) {
  throw new Error('Live Fold Reduction (Single-Place Contraction) failed: ' + res.message);
}

const c01 = cy.getElementById('c_01');
const result = {
  tau: c01.data('tau'),
  omega: c01.data('omega'),
  running_sm: foldEngine.calculateSMScore()
};

console.log(JSON.stringify(result));
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_data = json.loads(proc.stdout.strip())

        self.assertEqual(js_data["tau"], expected_tau)
        self.assertEqual(js_data["omega"], expected_omega)
        self.assertEqual(js_data["running_sm"], expected_sm)

    def test_place_contractible_choice_styling_in_template(self):
        """Verifies template.html contains CSS rules styling choice-contractible places in amber (#d29922)."""
        html = _read_template_html()
        self.assertIn("node.place.contractible-choice", html)
        self.assertIn("#d29922", html)

    def test_place_nodes_eligible_for_choice_reduction_colored_amber_headless(self):
        """Validates that place nodes eligible for Live Fold Reduction (Choice) are assigned the amber contractible-choice class."""
        net_literal = """{
  places: [
    { id: 'p_split', label: 'branch', initial_tokens: 0 },
    { id: 'p_join', label: 'merge', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 'branch_a()' },
    { id: 't2', label: 'branch_b()' }
  ],
  arcs: [
    { source: 'p_split', target: 't1' },
    { source: 't1', target: 'p_join' },
    { source: 'p_split', target: 't2' },
    { source: 't2', target: 'p_join' }
  ]
}"""
        test_logic = """
const pSplit = cy.getElementById('p_split');
const pJoin = cy.getElementById('p_join');

if (!pSplit.hasClass('contractible-choice')) {
  throw new Error('p_split was not assigned contractible-choice class');
}
if (!pSplit.hasClass('contractible')) {
  throw new Error('p_split was not assigned contractible class');
}
if (pSplit.hasClass('contractible-sequence')) {
  throw new Error('p_split should not have contractible-sequence class');
}

if (pJoin.hasClass('contractible') || pJoin.hasClass('contractible-choice')) {
  throw new Error('p_join should not be marked contractible');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_left_click_eligible_place_contracts_choice_headless(self):
        """Validates that left-clicking an eligible choice place executes Live Fold Reduction (Choice), preserving split and join places."""
        net_literal = """{
  places: [
    { id: 'p_split', label: 'split_pt', initial_tokens: 0 },
    { id: 'p_merge', label: 'merge_pt', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't_left', label: 'take_left()' },
    { id: 't_right', label: 'take_right()' }
  ],
  arcs: [
    { source: 'p_split', target: 't_left' },
    { source: 't_left', target: 'p_merge' },
    { source: 'p_split', target: 't_right' },
    { source: 't_right', target: 'p_merge' }
  ]
}"""
        test_logic = """
// Tap eligible place p_split
const pSplit = cy.getElementById('p_split');
if (!pSplit.hasClass('contractible-choice')) {
  throw new Error('p_split was not marked contractible-choice before tap');
}

pSplit.emit('tap');
hudBtnFoldPlace.click();

// Verify parallel transitions were removed
if (cy.getElementById('t_left').length !== 0) {
  throw new Error('t_left was not removed after Live Fold Reduction (Choice)');
}
if (cy.getElementById('t_right').length !== 0) {
  throw new Error('t_right was not removed after Live Fold Reduction (Choice)');
}

// Verify split and join places REMAINDER on the canvas
if (cy.getElementById('p_split').length !== 1) {
  throw new Error('p_split should remain on canvas after Live Fold Reduction (Choice)');
}
if (cy.getElementById('p_merge').length !== 1) {
  throw new Error('p_merge should remain on canvas after Live Fold Reduction (Choice)');
}

// Verify opaque component created
const c01 = cy.getElementById('c_01');
if (c01.length === 0) {
  throw new Error('Opaque component c_01 was not created');
}
// Default tau = 1.0 each -> sum = 2.0 -> tau = 1.5 * 2.0 = 3.0
if (c01.data('tau') !== 3.0) {
  throw new Error('Expected tau 3.0, got ' + c01.data('tau'));
}
// omega = 1.0 * (2.0 * 0.5) = 1.0
if (c01.data('omega') !== 1.0) {
  throw new Error('Expected omega 1.0, got ' + c01.data('omega'));
}
if (c01.data('component_type') !== 'Choice') {
  throw new Error('Expected component_type Choice, got ' + c01.data('component_type'));
}
if (c01.data('is_opaque') !== true) {
  throw new Error('Expected is_opaque true');
}

// Verify boundary arcs between p_split -> c_01 -> p_merge
const inEdges = c01.incomers('edge');
if (inEdges.length !== 1 || inEdges[0].source().id() !== 'p_split') {
  throw new Error('Incomer to c_01 not from p_split');
}
const outEdges = c01.outgoers('edge');
if (outEdges.length !== 1 || outEdges[0].target().id() !== 'p_merge') {
  throw new Error('Outgoer from c_01 not to p_merge');
}

// Verify consumed subnet storage for local unfold
const sub = c01.data('consumedSubnet') || c01.data('consumedSubgraph');
if (!sub) {
  throw new Error('c_01 missing consumedSubnet');
}
if (sub.sourcePlaceId !== 'p_split' || sub.targetPlaceId !== 'p_merge') {
  throw new Error('consumedSubnet wrong source/target place: ' + sub.sourcePlaceId + ' -> ' + sub.targetPlaceId);
}
if (sub.consumedTransIds[0] !== 't_left' || sub.consumedTransIds[1] !== 't_right') {
  throw new Error('consumedSubnet wrong transIds: ' + JSON.stringify(sub.consumedTransIds));
}
if (sub.nodes.length !== 2) {
  throw new Error('consumedSubnet nodes length expected 2, got ' + sub.nodes.length);
}
if (sub.internalEdges.length !== 4) {
  throw new Error('consumedSubnet internalEdges length expected 4, got ' + sub.internalEdges.length);
}

// Verify inspector panel opened on newly created choice component
if (inspectorPanel.style.display !== 'flex') {
  throw new Error('Inspector panel did not open for c_01');
}
if (inspectorTau.textContent !== '3.0') {
  throw new Error('Inspector tau expected 3.0, got ' + inspectorTau.textContent);
}
if (inspectorType.textContent !== 'Choice') {
  throw new Error('Inspector type expected Choice, got ' + inspectorType.textContent);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_choice_contraction_tau_and_omega_match_python_fold_engine(self):
        """Validates that Live Fold Reduction (Choice) calculations match Python fold_choice."""
        from code2petri.model import PetriNet
        from code2petri.fold import fold_choice, FoldConfig

        # 1. Python calculation with custom weights
        py_net = PetriNet()
        p_split = py_net.add_place(id="p_split", label="split", initial_tokens=0)
        p_merge = py_net.add_place(id="p_merge", label="merge", initial_tokens=0)

        t1 = py_net.add_transition(id="t1", label="branch1", metadata={"tau": 2.5})
        t2 = py_net.add_transition(id="t2", label="branch2", metadata={"tau": 3.5})

        py_net.add_arc(p_split, t1)
        py_net.add_arc(t1, p_merge)
        py_net.add_arc(p_split, t2)
        py_net.add_arc(t2, p_merge)

        py_folded, py_step = fold_choice(py_net, step_number=1, config=FoldConfig(choice=1.0))
        self.assertIsNotNone(py_step)
        expected_tau = py_step.tau
        expected_omega = py_step.omega
        expected_sm = py_step.running_sm

        self.assertEqual(expected_tau, 9.0)
        self.assertEqual(expected_omega, 3.0)
        self.assertEqual(expected_sm, 9.0)

        # 2. JS calculation
        net_literal = """{
  places: [
    { id: 'p_split', label: 'split', initial_tokens: 0 },
    { id: 'p_merge', label: 'merge', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 'branch1', tau: 2.5, metadata: { tau: 2.5 } },
    { id: 't2', label: 'branch2', tau: 3.5, metadata: { tau: 3.5 } }
  ],
  arcs: [
    { source: 'p_split', target: 't1' },
    { source: 't1', target: 'p_merge' },
    { source: 'p_split', target: 't2' },
    { source: 't2', target: 'p_merge' }
  ]
}"""
        test_logic = """
const pSplit = cy.getElementById('p_split');
const res = foldEngine.executeChoiceContraction(pSplit);

if (!res.success) {
  throw new Error('Live Fold Reduction (Choice) failed: ' + res.message);
}

const c01 = cy.getElementById('c_01');
const result = {
  tau: c01.data('tau'),
  omega: c01.data('omega'),
  running_sm: foldEngine.calculateSMScore()
};

console.log(JSON.stringify(result));
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_data = json.loads(proc.stdout.strip())

        self.assertEqual(js_data["tau"], expected_tau)
        self.assertEqual(js_data["omega"], expected_omega)
        self.assertEqual(js_data["running_sm"], expected_sm)

    def test_place_contractible_while_styling_in_template(self):
        """Verifies template.html includes contractible place CSS styling in purple for while loops."""
        html = _read_template_html()
        self.assertIn("node.place.contractible-while", html)
        self.assertIn("#bc8cff", html)
        self.assertIn("double", html)

    def test_place_nodes_eligible_for_while_loop_reduction_colored_purple_headless(self):
        """Validates that while loop head places receive .contractible-while class on load via Live Fold Reduction."""
        net_literal = """{
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 },
    { id: 'p_loop', label: 'loop_head', initial_tokens: 0 },
    { id: 'p_out', label: 'out', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't_src', label: 'enter', tau: 2.0 },
    { id: 't_loop', label: 'body', tau: 3.0 },
    { id: 't_snk', label: 'exit', tau: 1.0 }
  ],
  arcs: [
    { source: 'p_in', target: 't_src' },
    { source: 't_src', target: 'p_loop' },
    { source: 'p_loop', target: 't_loop' },
    { source: 't_loop', target: 'p_loop' },
    { source: 'p_loop', target: 't_snk' },
    { source: 't_snk', target: 'p_out' }
  ]
}"""
        test_logic = """
const pLoop = cy.getElementById('p_loop');
const pIn = cy.getElementById('p_in');
const pOut = cy.getElementById('p_out');

if (!pLoop.hasClass('contractible')) {
  throw new Error('p_loop should have contractible class');
}
if (!pLoop.hasClass('contractible-while')) {
  throw new Error('p_loop should have contractible-while class');
}
if (pLoop.hasClass('contractible-sequence')) {
  throw new Error('p_loop should not have contractible-sequence class');
}
if (pLoop.hasClass('contractible-choice')) {
  throw new Error('p_loop should not have contractible-choice class');
}
if (pIn.hasClass('contractible') || pOut.hasClass('contractible')) {
  throw new Error('p_in or p_out should not be contractible');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_left_click_eligible_place_contracts_while_headless(self):
        """Validates that left-clicking a while loop head place executes Live Fold Reduction (While Loop)."""
        net_literal = """{
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 },
    { id: 'p_loop', label: 'loop_head', initial_tokens: 0 },
    { id: 'p_out', label: 'out', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't_src', label: 'enter', tau: 2.0 },
    { id: 't_loop', label: 'body', tau: 3.0 },
    { id: 't_snk', label: 'exit', tau: 1.0 }
  ],
  arcs: [
    { source: 'p_in', target: 't_src' },
    { source: 't_src', target: 'p_loop' },
    { source: 'p_loop', target: 't_loop' },
    { source: 't_loop', target: 'p_loop' },
    { source: 'p_loop', target: 't_snk' },
    { source: 't_snk', target: 'p_out' }
  ]
}"""
        test_logic = """
const pLoop = cy.getElementById('p_loop');

// Simulate left-click on p_loop
pLoop.emit('tap');
hudBtnFoldPlace.click();

// Verify consumed nodes removed: p_loop, t_loop, t_src, t_snk
if (cy.getElementById('p_loop').length !== 0) {
  throw new Error('p_loop should have been removed after Live Fold Reduction (While Loop)');
}
if (cy.getElementById('t_loop').length !== 0) {
  throw new Error('t_loop should have been removed after Live Fold Reduction (While Loop)');
}
if (cy.getElementById('t_src').length !== 0) {
  throw new Error('t_src should have been removed after Live Fold Reduction (While Loop)');
}
if (cy.getElementById('t_snk').length !== 0) {
  throw new Error('t_snk should have been removed after Live Fold Reduction (While Loop)');
}

// Verify boundary places remain
if (cy.getElementById('p_in').length !== 1) {
  throw new Error('p_in should remain on canvas after while fold');
}
if (cy.getElementById('p_out').length !== 1) {
  throw new Error('p_out should remain on canvas after while fold');
}

// Verify opaque component created
const c01 = cy.getElementById('c_01');
if (c01.length === 0) {
  throw new Error('Opaque component c_01 was not created');
}

// ProM formula: tau_new = tau(t_src) + tau(t_snk) + 2.0 * tau(t_loop) = 2.0 + 1.0 + 2.0 * 3.0 = 9.0
if (c01.data('tau') !== 9.0) {
  throw new Error('Expected tau 9.0, got ' + c01.data('tau'));
}
// omega = (cfg.loop / 3.0) * tau(t_loop) = 1.0 * 3.0 = 3.0
if (c01.data('omega') !== 3.0) {
  throw new Error('Expected omega 3.0, got ' + c01.data('omega'));
}
if (c01.data('component_type') !== 'While') {
  throw new Error('Expected component_type While, got ' + c01.data('component_type'));
}
if (c01.data('is_opaque') !== true) {
  throw new Error('Expected is_opaque true');
}

// Verify boundary arcs between p_in -> c_01 -> p_out
const inEdges = c01.incomers('edge');
if (inEdges.length !== 1 || inEdges[0].source().id() !== 'p_in') {
  throw new Error('Incomer to c_01 not from p_in');
}
const outEdges = c01.outgoers('edge');
if (outEdges.length !== 1 || outEdges[0].target().id() !== 'p_out') {
  throw new Error('Outgoer from c_01 not to p_out');
}

// Verify consumed subnet storage for local unfold
const sub = c01.data('consumedSubnet') || c01.data('consumedSubgraph');
if (!sub) {
  throw new Error('c_01 missing consumedSubnet');
}
if (sub.consumedPlaceId !== 'p_loop') {
  throw new Error('consumedSubnet wrong placeId: ' + sub.consumedPlaceId);
}
if (sub.t_loop_id !== 't_loop' || sub.t_src_id !== 't_src' || sub.t_snk_id !== 't_snk') {
  throw new Error('consumedSubnet wrong transition IDs: ' + JSON.stringify(sub));
}
if (sub.nodes.length !== 4) {
  throw new Error('consumedSubnet nodes length expected 4, got ' + sub.nodes.length);
}
if (sub.internalEdges.length !== 4) {
  throw new Error('consumedSubnet internalEdges length expected 4, got ' + sub.internalEdges.length);
}

// Verify inspector panel opened on newly created while component
if (inspectorPanel.style.display !== 'flex') {
  throw new Error('Inspector panel did not open for c_01');
}
if (inspectorTau.textContent !== '9.0') {
  throw new Error('Inspector tau expected 9.0, got ' + inspectorTau.textContent);
}
if (inspectorType.textContent !== 'While') {
  throw new Error('Inspector type expected While, got ' + inspectorType.textContent);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_while_contraction_tau_and_omega_match_python_fold_engine(self):
        """Validates that Live Fold Reduction (While Loop) calculations match Python fold_while."""
        from code2petri.model import PetriNet
        from code2petri.fold import fold_while, FoldConfig

        # 1. Python calculation
        py_net = PetriNet()
        p_in = py_net.add_place("p_in", initial_tokens=1)
        p_loop = py_net.add_place("p_loop", initial_tokens=0)
        p_out = py_net.add_place("p_out", initial_tokens=0)

        t_src = py_net.add_transition("t_src", metadata={"tau": 1.5})
        t_loop = py_net.add_transition("t_loop", metadata={"tau": 2.5})
        t_snk = py_net.add_transition("t_snk", metadata={"tau": 3.5})

        py_net.add_arc(p_in, t_src)
        py_net.add_arc(t_src, p_loop)
        py_net.add_arc(p_loop, t_loop)
        py_net.add_arc(t_loop, p_loop)
        py_net.add_arc(p_loop, t_snk)
        py_net.add_arc(t_snk, p_out)

        py_folded, py_step = fold_while(py_net, step_number=1, config=FoldConfig())
        self.assertIsNotNone(py_step)
        expected_tau = py_step.tau
        expected_omega = py_step.omega
        expected_sm = py_step.running_sm

        self.assertEqual(expected_tau, 10.0)  # 1.5 + 3.5 + 2.0 * 2.5 = 10.0
        self.assertEqual(expected_omega, 2.5)  # (3.0 / 3.0) * 2.5 = 2.5
        self.assertEqual(expected_sm, 10.0)

        # 2. JS calculation
        net_literal = """{
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 },
    { id: 'p_loop', label: 'loop_head', initial_tokens: 0 },
    { id: 'p_out', label: 'out', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't_src', label: 'enter', tau: 1.5, metadata: { tau: 1.5 } },
    { id: 't_loop', label: 'body', tau: 2.5, metadata: { tau: 2.5 } },
    { id: 't_snk', label: 'exit', tau: 3.5, metadata: { tau: 3.5 } }
  ],
  arcs: [
    { source: 'p_in', target: 't_src' },
    { source: 't_src', target: 'p_loop' },
    { source: 'p_loop', target: 't_loop' },
    { source: 't_loop', target: 'p_loop' },
    { source: 'p_loop', target: 't_snk' },
    { source: 't_snk', target: 'p_out' }
  ]
}"""
        test_logic = """
const pLoop = cy.getElementById('p_loop');
const res = foldEngine.executeWhileContraction(pLoop);

if (!res.success) {
  throw new Error('Live Fold Reduction (While Loop) failed: ' + res.message);
}

const c01 = cy.getElementById('c_01');
const result = {
  tau: c01.data('tau'),
  omega: c01.data('omega'),
  running_sm: foldEngine.calculateSMScore()
};

console.log(JSON.stringify(result));
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_data = json.loads(proc.stdout.strip())

        self.assertEqual(js_data["tau"], expected_tau)
        self.assertEqual(js_data["omega"], expected_omega)
        self.assertEqual(js_data["running_sm"], expected_sm)

    def test_sese_bidirectional_reachability_valid_subnet_headless(self):
        """Verifies that SESE infrastructure computes bidirectional reachability and finds valid SESE subnets."""
        net_literal = """{
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 },
    { id: 'p_src', label: 'source_place', initial_tokens: 0 },
    { id: 'p1', label: 'branch1_place', initial_tokens: 0 },
    { id: 'p2', label: 'branch2_place', initial_tokens: 0 },
    { id: 'p_snk', label: 'sink_place', initial_tokens: 0 },
    { id: 'p_out', label: 'out', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't0', label: 't0' },
    { id: 't1', label: 't1' },
    { id: 't2', label: 't2' },
    { id: 't3', label: 't3' },
    { id: 't4', label: 't4' },
    { id: 't5', label: 't5' }
  ],
  arcs: [
    { source: 'p_in', target: 't0' },
    { source: 't0', target: 'p_src' },
    { source: 'p_src', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't3' },
    { source: 't3', target: 'p_snk' },
    { source: 'p_src', target: 't2' },
    { source: 't2', target: 'p2' },
    { source: 'p2', target: 't4' },
    { source: 't4', target: 'p_snk' },
    { source: 'p_snk', target: 't5' },
    { source: 't5', target: 'p_out' }
  ]
}"""
        test_logic = """
const sese = foldEngine.sese || new SESEInfrastructure(cy);

// 1. isReachable tests
if (!sese.isReachable('p_src', 'p_snk')) {
  throw new Error('p_snk should be reachable from p_src');
}
if (sese.isReachable('p_snk', 'p_src')) {
  throw new Error('p_src should NOT be reachable from p_snk');
}

// 2. forward & backward reachability
const fwd = sese.forwardReachability('p_src', 'p_snk');
const bwd = sese.backwardReachability('p_snk', 'p_src');

const expected = ['p_src', 't1', 'p1', 't3', 't2', 'p2', 't4', 'p_snk'];
if (fwd.size !== expected.length || bwd.size !== expected.length) {
  throw new Error(`Reachability size mismatch: fwd=${fwd.size}, bwd=${bwd.size}, expected=${expected.length}`);
}
for (const id of expected) {
  if (!fwd.has(id)) throw new Error(`fwd missing ${id}`);
  if (!bwd.has(id)) throw new Error(`bwd missing ${id}`);
}

// 3. findSESENodes test
const seseNodes = sese.findSESENodes('p_src', 'p_snk');
if (!seseNodes) {
  throw new Error('findSESENodes should return valid node set for (p_src, p_snk)');
}
if (seseNodes.size !== expected.length) {
  throw new Error(`findSESENodes returned ${seseNodes.size} nodes, expected ${expected.length}`);
}

// 4. Non-SESE pair (p_src, p1) should return null (p1 is internal branch, fwd != bwd)
const invalidPair = sese.findSESENodes('p_src', 'p1');
if (invalidPair !== null) {
  throw new Error('(p_src, p1) is not SESE and should return null');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_sese_boundary_invariant_exclusion_headless(self):
        """Verifies that nodes violating the SESE boundary invariant (external in/out leaks) are rejected."""
        # 0. Baseline: without leaks, forms valid SESE
        net_valid = _make_sese_test_net()
        test_logic_valid = """
const sese = foldEngine.sese || new SESEInfrastructure(cy);
const res = sese.findSESENodes('p_src', 'p_snk');
if (!res || res.size !== 5) {
  throw new Error('Valid base subnet should form SESE of size 5');
}
console.log('PASS');
"""
        script0 = _setup_live_fold_test_harness(net_valid, test_logic_valid)
        proc0 = _run_node_script(script0)
        self.assertEqual(proc0.returncode, 0, f"Node script failed: {proc0.stderr}")
        self.assertIn("PASS", proc0.stdout)

        # 1. Leak INTO internal node from outside
        net_leak_in = _make_sese_test_net(leak_in=True)
        test_logic_in = """
const sese = foldEngine.sese || new SESEInfrastructure(cy);
const res = sese.findSESENodes('p_src', 'p_snk');
// Leak-in arc from t_leak_in -> p1 causes bwd to expand to external nodes, so fwd != bwd
if (res !== null) {
  throw new Error('Subnet with external leak in should not form SESE');
}
console.log('PASS');
"""
        script1 = _setup_live_fold_test_harness(net_leak_in, test_logic_in)
        proc1 = _run_node_script(script1)
        self.assertEqual(proc1.returncode, 0, f"Node script failed: {proc1.stderr}")
        self.assertIn("PASS", proc1.stdout)

        # 2. Leak OUT of internal node to outside
        net_leak_out = _make_sese_test_net(leak_out=True)
        test_logic_out = """
const sese = foldEngine.sese || new SESEInfrastructure(cy);
const res = sese.findSESENodes('p_src', 'p_snk');
if (res !== null) {
  throw new Error('Subnet with external leak out should not form SESE');
}
console.log('PASS');
"""
        script2 = _setup_live_fold_test_harness(net_leak_out, test_logic_out)
        proc2 = _run_node_script(script2)
        self.assertEqual(proc2.returncode, 0, f"Node script failed: {proc2.stderr}")
        self.assertIn("PASS", proc2.stdout)

    def test_sese_symmetry_multiplier_matches_python_fold_engine(self):
        """Verifies that symmetry multiplier (diffP, diffT) matches Python NetTopology.calculate_symmetry_multiplier."""
        from code2petri.model import PetriNet
        from code2petri.fold import NetTopology

        # 1. Python model
        py_net = PetriNet()
        p_src = py_net.add_place("p_src")
        p1 = py_net.add_place("p1")
        p2 = py_net.add_place("p2")
        p_join = py_net.add_place("p_join")
        p_snk = py_net.add_place("p_snk")

        t1 = py_net.add_transition("t1")
        t2 = py_net.add_transition("t2")
        t_split = py_net.add_transition("t_split")
        t_snk = py_net.add_transition("t_snk")

        py_net.add_arc(p_src, t1)
        py_net.add_arc(p_src, t2)
        py_net.add_arc(t1, p1)
        py_net.add_arc(t2, p2)
        py_net.add_arc(p1, t_split)
        py_net.add_arc(p2, t_split)
        py_net.add_arc(t_split, p_join)
        py_net.add_arc(p_join, t_snk)
        py_net.add_arc(t_snk, p_snk)

        topo = NetTopology(py_net)
        comp_nodes = {"p_src", "p1", "p2", "p_join", "p_snk", "t1", "t2", "t_split", "t_snk"}
        place_nodes = {"p_src", "p1", "p2", "p_join", "p_snk"}
        trans_nodes = {"t1", "t2", "t_split", "t_snk"}

        py_diff_p_full = topo.calculate_symmetry_multiplier(comp_nodes, place_nodes, use_subnet_degrees=False)
        py_diff_t_full = topo.calculate_symmetry_multiplier(comp_nodes, trans_nodes, use_subnet_degrees=False)
        py_diff_p_subnet = topo.calculate_symmetry_multiplier(comp_nodes, place_nodes, use_subnet_degrees=True)
        py_diff_t_subnet = topo.calculate_symmetry_multiplier(comp_nodes, trans_nodes, use_subnet_degrees=True)

        # 2. JS calculation
        net_literal = """{
  places: [
    { id: 'p_src', label: 'p_src' },
    { id: 'p1', label: 'p1' },
    { id: 'p2', label: 'p2' },
    { id: 'p_join', label: 'p_join' },
    { id: 'p_snk', label: 'p_snk' }
  ],
  transitions: [
    { id: 't1', label: 't1' },
    { id: 't2', label: 't2' },
    { id: 't_split', label: 't_split' },
    { id: 't_snk', label: 't_snk' }
  ],
  arcs: [
    { source: 'p_src', target: 't1' },
    { source: 'p_src', target: 't2' },
    { source: 't1', target: 'p1' },
    { source: 't2', target: 'p2' },
    { source: 'p1', target: 't_split' },
    { source: 'p2', target: 't_split' },
    { source: 't_split', target: 'p_join' },
    { source: 'p_join', target: 't_snk' },
    { source: 't_snk', target: 'p_snk' }
  ]
}"""
        test_logic = """
const sese = foldEngine.sese || new SESEInfrastructure(cy);
const allNodes = ['p_src', 'p1', 'p2', 'p_join', 'p_snk', 't1', 't2', 't_split', 't_snk'];

const full = sese.calculateSubnetSymmetry(allNodes, false);
const subnet = sese.calculateSubnetSymmetry(allNodes, true);
const defSubnet = sese.calculateSubnetSymmetry(allNodes);

console.log(JSON.stringify({ full, subnet, defSubnet }));
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_res = json.loads(proc.stdout.strip())

        self.assertEqual(js_res["full"]["diffP"], py_diff_p_full)
        self.assertEqual(js_res["full"]["diffT"], py_diff_t_full)
        self.assertEqual(js_res["subnet"]["diffP"], py_diff_p_subnet)
        self.assertEqual(js_res["subnet"]["diffT"], py_diff_t_subnet)
        self.assertEqual(js_res["defSubnet"]["diffP"], py_diff_p_subnet)
        self.assertEqual(js_res["defSubnet"]["diffT"], py_diff_t_subnet)

    def test_sese_performance_large_composite_net_headless(self):
        """Validates that SESE detection runs efficiently (<50ms) on a Composite Net with 200+ nodes."""
        net_literal = """{
  places: [],
  transitions: [],
  arcs: []
}"""
        test_logic = """
const sese = foldEngine.sese || new SESEInfrastructure(cy);

// Dynamically construct a 240-node composite pipeline in Cytoscape
// 40 sequential stages, each stage has 2 places and 4 transitions
for (let stage = 0; stage < 40; stage++) {
  const pIn = 'stage_' + stage + '_in';
  const pOut = 'stage_' + stage + '_out';
  const tA = 'stage_' + stage + '_ta';
  const tB = 'stage_' + stage + '_tb';
  const pMidA = 'stage_' + stage + '_pmida';
  const pMidB = 'stage_' + stage + '_pmidb';

  cy.add([
    { group: 'nodes', data: { id: pIn }, classes: 'place' },
    { group: 'nodes', data: { id: pOut }, classes: 'place' },
    { group: 'nodes', data: { id: pMidA }, classes: 'place' },
    { group: 'nodes', data: { id: pMidB }, classes: 'place' },
    { group: 'nodes', data: { id: tA }, classes: 'transition' },
    { group: 'nodes', data: { id: tB }, classes: 'transition' }
  ]);

  cy.add([
    { group: 'edges', data: { id: `e_${stage}_1`, source: pIn, target: tA }, classes: 'arc' },
    { group: 'edges', data: { id: `e_${stage}_2`, source: tA, target: pMidA }, classes: 'arc' },
    { group: 'edges', data: { id: `e_${stage}_3`, source: pMidA, target: pOut }, classes: 'arc' },
    { group: 'edges', data: { id: `e_${stage}_4`, source: pIn, target: tB }, classes: 'arc' },
    { group: 'edges', data: { id: `e_${stage}_5`, source: tB, target: pMidB }, classes: 'arc' },
    { group: 'edges', data: { id: `e_${stage}_6`, source: pMidB, target: pOut }, classes: 'arc' }
  ]);

  if (stage > 0) {
    const prevOut = 'stage_' + (stage - 1) + '_out';
    const linkT = 'link_' + stage;
    cy.add({ group: 'nodes', data: { id: linkT }, classes: 'transition' });
    cy.add([
      { group: 'edges', data: { id: `link_e1_${stage}`, source: prevOut, target: linkT }, classes: 'arc' },
      { group: 'edges', data: { id: `link_e2_${stage}`, source: linkT, target: pIn }, classes: 'arc' }
    ]);
  }
}

const totalNodes = cy.nodes().length;
if (totalNodes < 200) {
  throw new Error(`Graph has only ${totalNodes} nodes, expected >= 200`);
}

const start = Date.now();
// Evaluate SESE across 40 stages
for (let stage = 0; stage < 40; stage++) {
  const pIn = 'stage_' + stage + '_in';
  const pOut = 'stage_' + stage + '_out';
  const seseSet = sese.findSESENodes(pIn, pOut);
  if (!seseSet) {
    throw new Error(`Failed to find SESE nodes for stage ${stage}`);
  }
}
const elapsed = Date.now() - start;

if (elapsed > 100) {
  throw new Error(`Performance too slow: took ${elapsed}ms for 40 SESE evaluations on ${totalNodes} nodes`);
}

console.log(`PASS: evaluated 40 SESE subnets on ${totalNodes} nodes in ${elapsed}ms`);
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


    MARKED_GRAPH_NET_JSON = """{
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 },
    { id: 'p1', label: 'branch1', initial_tokens: 0 },
    { id: 'p2', label: 'branch2', initial_tokens: 0 },
    { id: 'p_out', label: 'out', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't_src', label: 'fork()', tau: 2.0, metadata: { tau: 2.0 } },
    { id: 't_snk', label: 'join()', tau: 3.0, metadata: { tau: 3.0 } }
  ],
  arcs: [
    { source: 'p_in', target: 't_src' },
    { source: 't_src', target: 'p1' },
    { source: 't_src', target: 'p2' },
    { source: 'p1', target: 't_snk' },
    { source: 'p2', target: 't_snk' },
    { source: 't_snk', target: 'p_out' }
  ]
}"""

    STATE_MACHINE_NET_JSON = """{
  places: [
    { id: 'p_src', label: 'src', initial_tokens: 1 },
    { id: 'p_mid1', label: 'mid1', initial_tokens: 0 },
    { id: 'p_mid2', label: 'mid2', initial_tokens: 0 },
    { id: 'p_snk', label: 'snk', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.5, metadata: { tau: 1.5 } },
    { id: 't2', label: 't2', tau: 2.5, metadata: { tau: 2.5 } },
    { id: 't3', label: 't3', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't4', label: 't4', tau: 2.0, metadata: { tau: 2.0 } },
    { id: 't5', label: 't5', tau: 3.0, metadata: { tau: 3.0 } }
  ],
  arcs: [
    { source: 'p_src', target: 't1' },
    { source: 'p_src', target: 't3' },
    { source: 't1', target: 'p_mid1' },
    { source: 't3', target: 'p_mid2' },
    { source: 'p_mid1', target: 't2' },
    { source: 'p_mid1', target: 't5' },
    { source: 't5', target: 'p_mid2' },
    { source: 'p_mid2', target: 't4' },
    { source: 't2', target: 'p_snk' },
    { source: 't4', target: 'p_snk' }
  ]
}"""

    WELL_STRUCTURED_NET_JSON = """{
  places: [
    { id: 'pw1', label: 'pw1', initial_tokens: 1 },
    { id: 'pw2', label: 'pw2', initial_tokens: 0 },
    { id: 'pw3', label: 'pw3', initial_tokens: 0 },
    { id: 'pw4', label: 'pw4', initial_tokens: 0 },
    { id: 'pw5', label: 'pw5', initial_tokens: 0 }
  ],
  transitions: [
    { id: 'tw1', label: 'tw1', tau: 1.5, metadata: { tau: 1.5 } },
    { id: 'tw2', label: 'tw2', tau: 2.5, metadata: { tau: 2.5 } },
    { id: 'tw3', label: 'tw3', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 'tw4', label: 'tw4', tau: 2.0, metadata: { tau: 2.0 } }
  ],
  arcs: [
    { source: 'pw1', target: 'tw1' },
    { source: 'tw1', target: 'pw2' },
    { source: 'pw2', target: 'tw2' },
    { source: 'pw2', target: 'tw3' },
    { source: 'tw2', target: 'pw3' },
    { source: 'tw3', target: 'pw4' },
    { source: 'pw3', target: 'tw4' },
    { source: 'pw4', target: 'tw4' },
    { source: 'tw4', target: 'pw5' }
  ]
}"""

    def test_marked_graph_and_state_machine_styling_in_template(self):
        """Verifies template.html includes contractible CSS styling for marked graph and state machine."""
        html = _read_template_html()
        self.assertIn("node.transition.contractible-marked-graph", html)
        self.assertIn("#58a6ff", html)
        self.assertIn("node.place.contractible-state-machine", html)
        self.assertIn("#f0883e", html)

    def test_marked_graph_detection_and_highlighting_headless(self):
        """Validates that boundary transitions of marked graph SESE subnets receive .contractible-marked-graph class."""
        test_logic = """
const tSrc = cy.getElementById('t_src');
const tSnk = cy.getElementById('t_snk');
const p1 = cy.getElementById('p1');
const p2 = cy.getElementById('p2');
const pIn = cy.getElementById('p_in');
const pOut = cy.getElementById('p_out');

if (!tSrc.hasClass('contractible') || !tSrc.hasClass('contractible-marked-graph')) {
  throw new Error('t_src should have contractible and contractible-marked-graph classes');
}
if (!tSnk.hasClass('contractible') || !tSnk.hasClass('contractible-marked-graph')) {
  throw new Error('t_snk should have contractible and contractible-marked-graph classes');
}

if (p1.hasClass('contractible') || p2.hasClass('contractible')) {
  throw new Error('Internal places p1/p2 should not be contractible');
}
if (pIn.hasClass('contractible') || pOut.hasClass('contractible')) {
  throw new Error('Boundary places p_in/p_out should not be contractible');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self.MARKED_GRAPH_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_marked_graph_reduction_and_python_parity_headless(self):
        """Validates that Live Fold Reduction (Marked Graph) collapses subnet with tau/omega matching Python fold_marked_graph."""
        from code2petri.model import PetriNet
        from code2petri.fold import fold_marked_graph, FoldConfig

        # 1. Python calculation
        py_net = PetriNet()
        p_in = py_net.add_place("p_in", initial_tokens=1)
        p1 = py_net.add_place("p1", initial_tokens=0)
        p2 = py_net.add_place("p2", initial_tokens=0)
        p_out = py_net.add_place("p_out", initial_tokens=0)
        t_src = py_net.add_transition("t_src", metadata={"tau": 2.0})
        t_snk = py_net.add_transition("t_snk", metadata={"tau": 3.0})

        py_net.add_arc(p_in, t_src)
        py_net.add_arc(t_src, p1)
        py_net.add_arc(t_src, p2)
        py_net.add_arc(p1, t_snk)
        py_net.add_arc(p2, t_snk)
        py_net.add_arc(t_snk, p_out)

        py_folded, py_step = fold_marked_graph(py_net, step_number=1, config=FoldConfig(marked_graph=2.0))
        self.assertIsNotNone(py_step)
        expected_tau = py_step.tau
        expected_omega = py_step.omega
        expected_sm = py_step.running_sm

        # 2. JS calculation
        test_logic = """
const tSrc = cy.getElementById('t_src');
const res = foldEngine.executeMarkedGraphContraction(tSrc);

if (!res.success) {
  throw new Error('Marked Graph contraction failed: ' + res.message);
}

// Verify consumed nodes removed: t_src, t_snk, p1, p2
['t_src', 't_snk', 'p1', 'p2'].forEach(function(id) {
  if (cy.getElementById(id).length !== 0) {
    throw new Error(`Node ${id} was not removed after Marked Graph contraction`);
  }
});

// Verify boundary places remain
if (cy.getElementById('p_in').length !== 1 || cy.getElementById('p_out').length !== 1) {
  throw new Error('Boundary places p_in / p_out should remain on canvas');
}

// Verify opaque component created
const c01 = cy.getElementById('c_01');
if (c01.length === 0) {
  throw new Error('Opaque component c_01 was not created');
}
if (c01.data('component_type') !== 'MarkedGraph') {
  throw new Error('Expected component_type MarkedGraph, got ' + c01.data('component_type'));
}
if (c01.data('is_opaque') !== true) {
  throw new Error('Expected is_opaque true');
}

// Verify boundary arcs between p_in -> c_01 -> p_out
const inEdges = c01.incomers('edge');
if (inEdges.length !== 1 || inEdges[0].source().id() !== 'p_in') {
  throw new Error('Incomer to c_01 not from p_in');
}
const outEdges = c01.outgoers('edge');
if (outEdges.length !== 1 || outEdges[0].target().id() !== 'p_out') {
  throw new Error('Outgoer from c_01 not to p_out');
}

// Verify consumed subnet storage
const sub = c01.data('consumedSubnet');
if (!sub) throw new Error('Missing consumedSubnet on c_01');
if (sub.sourceId !== 't_src' || sub.sinkId !== 't_snk') {
  throw new Error(`consumedSubnet invalid source/sink: ${sub.sourceId}..${sub.sinkId}`);
}
if (sub.nodes.length !== 4) {
  throw new Error(`consumedSubnet nodes length expected 4, got ${sub.nodes.length}`);
}
if (sub.internalEdges.length !== 4) {
  throw new Error(`consumedSubnet internalEdges length expected 4, got ${sub.internalEdges.length}`);
}

const result = {
  tau: c01.data('tau'),
  omega: c01.data('omega'),
  running_sm: foldEngine.calculateSMScore()
};
console.log(JSON.stringify(result));
"""
        node_script = _setup_live_fold_test_harness(self.MARKED_GRAPH_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_data = json.loads(proc.stdout.strip())

        self.assertEqual(js_data["tau"], expected_tau)
        self.assertEqual(js_data["omega"], expected_omega)
        self.assertEqual(js_data["running_sm"], expected_sm)

    def test_state_machine_detection_and_highlighting_headless(self):
        """Validates that boundary places of State Machine SESE subnets receive .contractible-state-machine class."""
        test_logic = """
const pSrc = cy.getElementById('p_src');
const pSnk = cy.getElementById('p_snk');
const pMid1 = cy.getElementById('p_mid1');
const pMid2 = cy.getElementById('p_mid2');

if (!pSrc.hasClass('contractible') || !pSrc.hasClass('contractible-state-machine')) {
  throw new Error('p_src should have contractible and contractible-state-machine classes');
}
if (!pSnk.hasClass('contractible') || !pSnk.hasClass('contractible-state-machine')) {
  throw new Error('p_snk should have contractible and contractible-state-machine classes');
}

if (pMid1.hasClass('contractible') || pMid2.hasClass('contractible')) {
  throw new Error('Internal places p_mid1/p_mid2 should not be contractible');
}

cy.nodes('.transition').forEach(function(t) {
  if (t.hasClass('contractible')) {
    throw new Error('Transition ' + t.id() + ' should not be marked contractible');
  }
});

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self.STATE_MACHINE_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_state_machine_reduction_and_python_parity_headless(self):
        """Validates that Live Fold Reduction (State Machine) preserves boundary places with tau/omega matching Python."""
        from code2petri.model import PetriNet
        from code2petri.fold import fold_state_machine, FoldConfig

        # 1. Python model
        py_net = PetriNet()
        p_src = py_net.add_place("p_src", initial_tokens=1)
        p_mid1 = py_net.add_place("p_mid1", initial_tokens=0)
        p_mid2 = py_net.add_place("p_mid2", initial_tokens=0)
        p_snk = py_net.add_place("p_snk", initial_tokens=0)
        t1 = py_net.add_transition("t1", metadata={"tau": 1.5})
        t2 = py_net.add_transition("t2", metadata={"tau": 2.5})
        t3 = py_net.add_transition("t3", metadata={"tau": 1.0})
        t4 = py_net.add_transition("t4", metadata={"tau": 2.0})
        t5 = py_net.add_transition("t5", metadata={"tau": 3.0})

        py_net.add_arc(p_src, t1)
        py_net.add_arc(p_src, t3)
        py_net.add_arc(t1, p_mid1)
        py_net.add_arc(t3, p_mid2)
        py_net.add_arc(p_mid1, t2)
        py_net.add_arc(p_mid1, t5)
        py_net.add_arc(t5, p_mid2)
        py_net.add_arc(p_mid2, t4)
        py_net.add_arc(t2, p_snk)
        py_net.add_arc(t4, p_snk)

        py_folded, py_step = fold_state_machine(py_net, step_number=1, config=FoldConfig(state_machine=2.0))
        self.assertIsNotNone(py_step)
        expected_tau = py_step.tau
        expected_omega = py_step.omega
        expected_sm = py_step.running_sm

        # 2. JS model
        test_logic = """
const pSrc = cy.getElementById('p_src');
const res = foldEngine.executeStateMachineContraction(pSrc);

if (!res.success) {
  throw new Error('State Machine contraction failed: ' + res.message);
}

// Verify boundary places REMAINDER on canvas
if (cy.getElementById('p_src').length !== 1 || cy.getElementById('p_snk').length !== 1) {
  throw new Error('Boundary places p_src / p_snk should remain on canvas');
}

// Verify internal nodes removed: t1..t5, p_mid1, p_mid2
['t1', 't2', 't3', 't4', 't5', 'p_mid1', 'p_mid2'].forEach(function(id) {
  if (cy.getElementById(id).length !== 0) {
    throw new Error(`Internal node ${id} was not removed after State Machine contraction`);
  }
});

// Verify opaque component created
const c01 = cy.getElementById('c_01');
if (c01.length === 0) {
  throw new Error('Opaque component c_01 was not created');
}
if (c01.data('component_type') !== 'StateMachine') {
  throw new Error('Expected component_type StateMachine, got ' + c01.data('component_type'));
}
if (c01.data('is_opaque') !== true) {
  throw new Error('Expected is_opaque true');
}

// Verify boundary arcs between p_src -> c_01 -> p_snk
const inEdges = c01.incomers('edge');
if (inEdges.length !== 1 || inEdges[0].source().id() !== 'p_src') {
  throw new Error('Incomer to c_01 not from p_src');
}
const outEdges = c01.outgoers('edge');
if (outEdges.length !== 1 || outEdges[0].target().id() !== 'p_snk') {
  throw new Error('Outgoer from c_01 not to p_snk');
}

// Verify consumed subnet storage
const sub = c01.data('consumedSubnet');
if (!sub) throw new Error('Missing consumedSubnet on c_01');
if (sub.sourceId !== 'p_src' || sub.sinkId !== 'p_snk') {
  throw new Error(`consumedSubnet invalid source/sink: ${sub.sourceId}..${sub.sinkId}`);
}
if (sub.nodes.length !== 7) {
  throw new Error(`consumedSubnet nodes length expected 7, got ${sub.nodes.length}`);
}

const result = {
  tau: c01.data('tau'),
  omega: c01.data('omega'),
  running_sm: foldEngine.calculateSMScore()
};
console.log(JSON.stringify(result));
"""
        node_script = _setup_live_fold_test_harness(self.STATE_MACHINE_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_data = json.loads(proc.stdout.strip())

        self.assertEqual(js_data["tau"], expected_tau)
        self.assertEqual(js_data["omega"], expected_omega)
        self.assertEqual(js_data["running_sm"], expected_sm)

    def test_marked_graph_and_state_machine_tap_interaction_headless(self):
        """Validates that left-clicking boundary nodes triggers marked graph or state machine reduction and inspector."""
        # 1. Tap on marked graph boundary transition strictly opens HUD, where button triggers fold (P3)
        test_logic_mg = """
const tSrc = cy.getElementById('t_src');
tSrc.emit('tap', { target: tSrc });

if (inspectorPanel.style.display !== 'flex') {
  throw new Error('Inspector panel did not open upon tapping t_src');
}
if (!hudBtnContractMg || hudBtnContractMg.style.display === 'none') {
  throw new Error('Contract Marked Graph button should be visible in HUD');
}

// Explicit action click in HUD (P3)
hudBtnContractMg.click();

const c01 = cy.getElementById('c_01');
if (c01.length === 0) throw new Error('c_01 was not created upon contracting marked graph');
if (c01.data('component_type') !== 'MarkedGraph') throw new Error('Expected MarkedGraph component');

if (inspectorPanel.style.display !== 'flex') {
  throw new Error('Inspector panel did not open for MarkedGraph');
}
if (inspectorType.textContent !== 'MarkedGraph') {
  throw new Error('Inspector type expected MarkedGraph, got ' + inspectorType.textContent);
}

console.log('PASS');
"""
        node_script_mg = _setup_live_fold_test_harness(self.MARKED_GRAPH_NET_JSON, test_logic_mg)
        proc_mg = _run_node_script(node_script_mg)
        self.assertEqual(proc_mg.returncode, 0, f"Node script failed: {proc_mg.stderr}")
        self.assertIn("PASS", proc_mg.stdout)

        # 2. Tap on state machine boundary place
        test_logic_sm = """
const pSrc = cy.getElementById('p_src');
pSrc.emit('tap');
hudBtnFoldPlace.click();

const c01 = cy.getElementById('c_01');
if (c01.length === 0) throw new Error('c_01 was not created upon tapping p_src');
if (c01.data('component_type') !== 'StateMachine') throw new Error('Expected StateMachine component');

if (inspectorPanel.style.display !== 'flex') {
  throw new Error('Inspector panel did not open for StateMachine');
}
if (inspectorType.textContent !== 'StateMachine') {
  throw new Error('Inspector type expected StateMachine, got ' + inspectorType.textContent);
}

console.log('PASS');
"""
        node_script_sm = _setup_live_fold_test_harness(self.STATE_MACHINE_NET_JSON, test_logic_sm)
        proc_sm = _run_node_script(node_script_sm)
        self.assertEqual(proc_sm.returncode, 0, f"Node script failed: {proc_sm.stderr}")
        self.assertIn("PASS", proc_sm.stdout)

    def test_well_structured_styling_in_template(self):
        """Verifies template.html includes contractible CSS styling for well-structured SESE."""
        html = _read_template_html()
        self.assertIn("node.place.contractible-well-structured", html)
        self.assertIn("#26a69a", html)

    def test_well_structured_detection_and_highlighting_headless(self):
        """Validates that boundary places of Well-Structured SESE subnets receive .contractible-well-structured class."""
        test_logic = """
const pw1 = cy.getElementById('pw1');
const pw5 = cy.getElementById('pw5');
const pw2 = cy.getElementById('pw2');
const pw3 = cy.getElementById('pw3');
const pw4 = cy.getElementById('pw4');

if (!pw1.hasClass('contractible') || !pw1.hasClass('contractible-well-structured')) {
  throw new Error('pw1 should have contractible and contractible-well-structured classes');
}
if (!pw5.hasClass('contractible') || !pw5.hasClass('contractible-well-structured')) {
  throw new Error('pw5 should have contractible and contractible-well-structured classes');
}

if (pw2.hasClass('contractible') || pw3.hasClass('contractible') || pw4.hasClass('contractible')) {
  throw new Error('Internal places pw2/pw3/pw4 should not be contractible');
}

cy.nodes('.transition').forEach(function(t) {
  if (t.hasClass('contractible')) {
    throw new Error('Transition ' + t.id() + ' should not be marked contractible');
  }
});

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self.WELL_STRUCTURED_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_well_structured_reduction_and_python_parity_headless(self):
        """Validates that Live Fold Reduction (Well-Structured SESE) preserves boundary places with tau/omega matching Python."""
        from code2petri.model import PetriNet
        from code2petri.fold import fold_well_structured, FoldConfig

        # 1. Python model
        py_net = PetriNet()
        pw1 = py_net.add_place("pw1", initial_tokens=1)
        pw2 = py_net.add_place("pw2", initial_tokens=0)
        pw3 = py_net.add_place("pw3", initial_tokens=0)
        pw4 = py_net.add_place("pw4", initial_tokens=0)
        pw5 = py_net.add_place("pw5", initial_tokens=0)
        tw1 = py_net.add_transition("tw1", metadata={"tau": 1.5})
        tw2 = py_net.add_transition("tw2", metadata={"tau": 2.5})
        tw3 = py_net.add_transition("tw3", metadata={"tau": 1.0})
        tw4 = py_net.add_transition("tw4", metadata={"tau": 2.0})

        py_net.add_arc(pw1, tw1)
        py_net.add_arc(tw1, pw2)
        py_net.add_arc(pw2, tw2)
        py_net.add_arc(pw2, tw3)
        py_net.add_arc(tw2, pw3)
        py_net.add_arc(tw3, pw4)
        py_net.add_arc(pw3, tw4)
        py_net.add_arc(pw4, tw4)
        py_net.add_arc(tw4, pw5)

        py_folded, py_step = fold_well_structured(py_net, step_number=1, config=FoldConfig(well_structured=2.0))
        self.assertIsNotNone(py_step)
        expected_tau = py_step.tau
        expected_omega = py_step.omega
        expected_sm = py_step.running_sm

        # 2. JS model
        test_logic = """
const pw1 = cy.getElementById('pw1');
const res = foldEngine.executeWellStructuredContraction(pw1);

if (!res.success) {
  throw new Error('Well-Structured contraction failed: ' + res.message);
}

// Verify boundary places REMAINDER on canvas
if (cy.getElementById('pw1').length !== 1 || cy.getElementById('pw5').length !== 1) {
  throw new Error('Boundary places pw1 / pw5 should remain on canvas');
}

// Verify internal nodes removed: tw1..tw4, pw2..pw4
['tw1', 'tw2', 'tw3', 'tw4', 'pw2', 'pw3', 'pw4'].forEach(function(id) {
  if (cy.getElementById(id).length !== 0) {
    throw new Error(`Internal node ${id} was not removed after Well-Structured contraction`);
  }
});

// Verify opaque component created
const c01 = cy.getElementById('c_01');
if (c01.length === 0) {
  throw new Error('Opaque component c_01 was not created');
}
if (c01.data('component_type') !== 'WellStructured') {
  throw new Error('Expected component_type WellStructured, got ' + c01.data('component_type'));
}
if (c01.data('is_opaque') !== true) {
  throw new Error('Expected is_opaque true');
}

// Verify boundary arcs between pw1 -> c_01 -> pw5
const inEdges = c01.incomers('edge');
if (inEdges.length !== 1 || inEdges[0].source().id() !== 'pw1') {
  throw new Error('Incomer to c_01 not from pw1');
}
const outEdges = c01.outgoers('edge');
if (outEdges.length !== 1 || outEdges[0].target().id() !== 'pw5') {
  throw new Error('Outgoer from c_01 not to pw5');
}

// Verify consumed subnet storage
const sub = c01.data('consumedSubnet');
if (!sub) throw new Error('Missing consumedSubnet on c_01');
if (sub.sourceId !== 'pw1' || sub.sinkId !== 'pw5') {
  throw new Error(`consumedSubnet invalid source/sink: ${sub.sourceId}..${sub.sinkId}`);
}
if (sub.nodes.length !== 7) {
  throw new Error(`consumedSubnet nodes length expected 7, got ${sub.nodes.length}`);
}

const result = {
  tau: c01.data('tau'),
  omega: c01.data('omega'),
  running_sm: foldEngine.calculateSMScore()
};
console.log(JSON.stringify(result));
"""
        node_script = _setup_live_fold_test_harness(self.WELL_STRUCTURED_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_data = json.loads(proc.stdout.strip())

        self.assertEqual(js_data["tau"], expected_tau)
        self.assertEqual(js_data["omega"], expected_omega)
        self.assertEqual(js_data["running_sm"], expected_sm)

    def test_well_structured_tap_interaction_headless(self):
        """Validates that left-clicking boundary place triggers well-structured reduction and inspector."""
        test_logic_ws = """
const pw1 = cy.getElementById('pw1');
pw1.emit('tap');
hudBtnFoldPlace.click();

const c01 = cy.getElementById('c_01');
if (c01.length === 0) throw new Error('c_01 was not created upon tapping pw1');
if (c01.data('component_type') !== 'WellStructured') throw new Error('Expected WellStructured component');

if (inspectorPanel.style.display !== 'flex') {
  throw new Error('Inspector panel did not open for WellStructured');
}
if (inspectorType.textContent !== 'WellStructured') {
  throw new Error('Inspector type expected WellStructured, got ' + inspectorType.textContent);
}

console.log('PASS');
"""
        node_script_ws = _setup_live_fold_test_harness(self.WELL_STRUCTURED_NET_JSON, test_logic_ws)
        proc_ws = _run_node_script(node_script_ws)
        self.assertEqual(proc_ws.returncode, 0, f"Node script failed: {proc_ws.stderr}")
        self.assertIn("PASS", proc_ws.stdout)

    def test_well_structured_rejects_pt_handle_and_internal_cycle_headless(self):
        """Validates that SESE subnets with PT/TP handles or internal cycles are rejected from well-structured reduction."""
        test_cases = [
            (
                "PT handle",
                """{
  places: [
    { id: 'pw1', label: 'pw1', initial_tokens: 1 },
    { id: 'pw2', label: 'pw2', initial_tokens: 0 },
    { id: 'pw3', label: 'pw3', initial_tokens: 0 },
    { id: 'pw5', label: 'pw5', initial_tokens: 0 }
  ],
  transitions: [
    { id: 'tw1', label: 'tw1', tau: 1.0 },
    { id: 'tw2', label: 'tw2', tau: 1.0 },
    { id: 'tw4', label: 'tw4', tau: 1.0 }
  ],
  arcs: [
    { source: 'pw1', target: 'tw1' },
    { source: 'tw1', target: 'pw2' },
    { source: 'pw2', target: 'tw2' },
    { source: 'pw2', target: 'tw4' },
    { source: 'tw2', target: 'pw3' },
    { source: 'pw3', target: 'tw4' },
    { source: 'tw4', target: 'pw5' }
  ]
}""",
            ),
            (
                "internal cycle",
                """{
  places: [
    { id: 'pw1', label: 'pw1', initial_tokens: 1 },
    { id: 'pw2', label: 'pw2', initial_tokens: 0 },
    { id: 'pw3', label: 'pw3', initial_tokens: 0 },
    { id: 'pw4', label: 'pw4', initial_tokens: 0 },
    { id: 'pw5', label: 'pw5', initial_tokens: 0 }
  ],
  transitions: [
    { id: 'tw1', label: 'tw1', tau: 1.0 },
    { id: 'tw2', label: 'tw2', tau: 1.0 },
    { id: 'tw3', label: 'tw3', tau: 1.0 },
    { id: 'tw4', label: 'tw4', tau: 1.0 }
  ],
  arcs: [
    { source: 'pw1', target: 'tw1' },
    { source: 'tw1', target: 'pw2' },
    { source: 'pw2', target: 'tw2' },
    { source: 'pw2', target: 'tw3' },
    { source: 'tw2', target: 'pw3' },
    { source: 'tw3', target: 'pw4' },
    { source: 'pw3', target: 'tw4' },
    { source: 'pw4', target: 'tw4' },
    { source: 'tw4', target: 'pw5' },
    { source: 'tw4', target: 'pw2' }
  ]
}""",
            ),
        ]

        for desc, net_json in test_cases:
            with self.subTest(topology=desc):
                test_logic = f"""
const cands = foldEngine.detectWellStructured();
if (cands.length !== 0) {{
  throw new Error('Expected 0 well-structured candidates on {desc} net, got ' + cands.length);
}}
console.log('PASS');
"""
                node_script = _setup_live_fold_test_harness(net_json, test_logic)
                proc = _run_node_script(node_script)
                self.assertEqual(proc.returncode, 0, f"Node script failed for {desc}: {proc.stderr}")
                self.assertIn("PASS", proc.stdout)

    def test_well_structured_custom_config_respected_headless(self):
        """Validates that LiveFoldReductionEngine respects custom well_structured multiplier option matching Python."""
        from code2petri.model import PetriNet
        from code2petri.fold import fold_well_structured, FoldConfig

        # 1. Python model with well_structured=5.0
        py_net = PetriNet()
        pw1 = py_net.add_place("pw1", initial_tokens=1)
        pw2 = py_net.add_place("pw2", initial_tokens=0)
        pw3 = py_net.add_place("pw3", initial_tokens=0)
        pw4 = py_net.add_place("pw4", initial_tokens=0)
        pw5 = py_net.add_place("pw5", initial_tokens=0)
        tw1 = py_net.add_transition("tw1", metadata={"tau": 1.5})
        tw2 = py_net.add_transition("tw2", metadata={"tau": 2.5})
        tw3 = py_net.add_transition("tw3", metadata={"tau": 1.0})
        tw4 = py_net.add_transition("tw4", metadata={"tau": 2.0})

        py_net.add_arc(pw1, tw1)
        py_net.add_arc(tw1, pw2)
        py_net.add_arc(pw2, tw2)
        py_net.add_arc(pw2, tw3)
        py_net.add_arc(tw2, pw3)
        py_net.add_arc(tw3, pw4)
        py_net.add_arc(pw3, tw4)
        py_net.add_arc(pw4, tw4)
        py_net.add_arc(tw4, pw5)

        py_folded, py_step = fold_well_structured(py_net, step_number=1, config=FoldConfig(well_structured=5.0))
        self.assertIsNotNone(py_step)
        expected_tau = py_step.tau
        expected_omega = py_step.omega

        # 2. JS model with custom engine config { well_structured: 5.0 }
        test_logic = """
const customEngine = new LiveFoldReductionEngine(cy, { well_structured: 5.0 });
const cands = customEngine.detectWellStructured();
if (cands.length !== 1) {
  throw new Error('Expected 1 well-structured candidate, got ' + cands.length);
}
const res = customEngine.executeWellStructuredContraction(cands[0]);
if (!res.success) {
  throw new Error('Well-Structured contraction failed: ' + res.message);
}
const c01 = cy.getElementById('c_01');
const result = {
  tau: c01.data('tau'),
  omega: c01.data('omega')
};
console.log(JSON.stringify(result));
"""
        node_script = _setup_live_fold_test_harness(self.WELL_STRUCTURED_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_data = json.loads(proc.stdout.strip())

        self.assertEqual(js_data["tau"], expected_tau)
        self.assertEqual(js_data["omega"], expected_omega)

    UNSTRUCTURED_IRREDUCIBLE_NET_JSON = """{
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 },
    { id: 'p1', label: 'p1', initial_tokens: 0 },
    { id: 'p2', label: 'p2', initial_tokens: 0 },
    { id: 'p_out', label: 'out', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't2', label: 't2', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't3', label: 't3', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't4', label: 't4', tau: 1.0, metadata: { tau: 1.0 } }
  ],
  arcs: [
    { source: 'p_in', target: 't1' },
    { source: 'p_in', target: 't2' },
    { source: 't1', target: 'p1' },
    { source: 't2', target: 'p2' },
    { source: 'p1', target: 't3' },
    { source: 'p2', target: 't3' },
    { source: 'p1', target: 't4' },
    { source: 't3', target: 'p_out' },
    { source: 't4', target: 'p2' }
  ]
}"""

    UNSTRUCTURED_KNOT_NET_JSON = """{
  places: [
    { id: 'p_start', label: 'start', initial_tokens: 1 },
    { id: 'p_knot_in', label: 'knot_in', initial_tokens: 0 },
    { id: 'p_k1', label: 'k1', initial_tokens: 0 },
    { id: 'p_k2', label: 'k2', initial_tokens: 0 },
    { id: 'p_knot_out', label: 'knot_out', initial_tokens: 0 },
    { id: 'p_end', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't_head', label: 'head', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't1', label: 't1', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't2', label: 't2', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't3', label: 't3', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't4', label: 't4', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't_tail', label: 'tail', tau: 1.0, metadata: { tau: 1.0 } }
  ],
  arcs: [
    { source: 'p_start', target: 't_head' },
    { source: 't_head', target: 'p_knot_in' },
    { source: 'p_knot_in', target: 't1' },
    { source: 'p_knot_in', target: 't2' },
    { source: 't1', target: 'p_k1' },
    { source: 't2', target: 'p_k2' },
    { source: 'p_k1', target: 't3' },
    { source: 'p_k2', target: 't3' },
    { source: 'p_k1', target: 't4' },
    { source: 't3', target: 'p_knot_out' },
    { source: 't4', target: 'p_k2' },
    { source: 'p_knot_out', target: 't_tail' },
    { source: 't_tail', target: 'p_end' }
  ]
}"""

    UNSTRUCTURED_SINGLE_PLACE_NET_JSON = """{
  places: [
    { id: 'p0', label: 'p0', initial_tokens: 1 }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0, metadata: { tau: 1.0 } },
    { id: 't2', label: 't2', tau: 1.0, metadata: { tau: 1.0 } }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p0' },
    { source: 'p0', target: 't2' },
    { source: 't2', target: 'p0' }
  ]
}"""

    def test_unstructured_styling_in_template(self):
        """Verifies template.html includes contractible CSS styling for unstructured components."""
        html = _read_template_html()
        self.assertIn("node.place.contractible-unstructured", html)
        self.assertIn("#e06c75", html)

    def test_unstructured_detection_and_highlighting_headless(self):
        """Validates that boundary places of Unstructured components receive .contractible-unstructured class."""
        test_logic = """
const pIn = cy.getElementById('p_in');
const pOut = cy.getElementById('p_out');
const p1 = cy.getElementById('p1');
const p2 = cy.getElementById('p2');

if (!pIn.hasClass('contractible') || !pIn.hasClass('contractible-unstructured')) {
  throw new Error('p_in should have contractible and contractible-unstructured classes');
}
if (!pOut.hasClass('contractible') || !pOut.hasClass('contractible-unstructured')) {
  throw new Error('p_out should have contractible and contractible-unstructured classes');
}

if (p1.hasClass('contractible') || p2.hasClass('contractible')) {
  throw new Error('Internal places p1/p2 should not be contractible');
}

cy.nodes('.transition').forEach(function(t) {
  if (t.hasClass('contractible')) {
    throw new Error('Transition ' + t.id() + ' should not be marked contractible');
  }
});

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self.UNSTRUCTURED_IRREDUCIBLE_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unstructured_minimal_knot_isolation_headless(self):
        """Validates that Live Fold Reduction isolates minimal SESE knot, leaving surrounding control flow reducible."""
        test_logic = """
const cands = foldEngine.detectUnstructured();
if (cands.length !== 1) {
  throw new Error('Expected exactly 1 unstructured candidate for minimal knot, got ' + cands.length);
}
const knotCand = cands[0];
if (knotCand.sourceId !== 'p_knot_in' || knotCand.sinkId !== 'p_knot_out') {
  throw new Error(`Expected knot between p_knot_in..p_knot_out, got ${knotCand.sourceId}..${knotCand.sinkId}`);
}

// Execute unstructured knot contraction
const res = foldEngine.executeUnstructuredContraction(knotCand);
if (!res.success) {
  throw new Error('Unstructured knot contraction failed: ' + res.message);
}

// Verify internal knot nodes removed: t1, t2, t3, t4, p_k1, p_k2
['t1', 't2', 't3', 't4', 'p_k1', 'p_k2'].forEach(function(id) {
  if (cy.getElementById(id).length !== 0) {
    throw new Error(`Internal knot node ${id} was not removed after contraction`);
  }
});

// Verify surrounding structured nodes remain on canvas
['p_start', 't_head', 'p_knot_in', 'p_knot_out', 't_tail', 'p_end'].forEach(function(id) {
  if (cy.getElementById(id).length !== 1) {
    throw new Error(`Surrounding control flow node ${id} should remain on canvas`);
  }
});

// Verify opaque component created with ProM penalty formula
const c01 = cy.getElementById('c_01');
if (c01.length === 0) throw new Error('Opaque component c_01 was not created');
if (c01.data('component_type') !== 'Unstructured') throw new Error('Expected component_type Unstructured');
if (c01.data('tau') !== 160.0) throw new Error('Expected tau 160.0, got ' + c01.data('tau'));
if (c01.data('omega') !== 156.0) throw new Error('Expected omega 156.0, got ' + c01.data('omega'));

// Verify boundary arcs between p_knot_in -> c_01 -> p_knot_out
const inEdges = c01.incomers('edge');
if (inEdges.length !== 1 || inEdges[0].source().id() !== 'p_knot_in') {
  throw new Error('Incomer to c_01 not from p_knot_in');
}
const outEdges = c01.outgoers('edge');
if (outEdges.length !== 1 || outEdges[0].target().id() !== 'p_knot_out') {
  throw new Error('Outgoer from c_01 not to p_knot_out');
}

// Surrounding control flow is now eligible for subsequent structured reductions:
// 1. Fold sequence at p_knot_in
const pIn = cy.getElementById('p_knot_in');
if (foldEngine.getFoldType(pIn) !== 'sequence') {
  throw new Error('p_knot_in should be eligible for sequence reduction, got: ' + foldEngine.getFoldType(pIn));
}
const resPIn = foldEngine.executeSinglePlaceContraction(pIn);
if (!resPIn.success) throw new Error('Failed to fold sequence at p_knot_in: ' + resPIn.message);

// 2. Fold sequence at p_knot_out
const pOut = cy.getElementById('p_knot_out');
if (foldEngine.getFoldType(pOut) !== 'sequence') {
  throw new Error('p_knot_out should be eligible for sequence reduction, got: ' + foldEngine.getFoldType(pOut));
}
const resPOut = foldEngine.executeSinglePlaceContraction(pOut);
if (!resPOut.success) throw new Error('Failed to fold sequence at p_knot_out: ' + resPOut.message);

// Verify fully reduced to single transition connecting p_start to p_end
const finalTrans = cy.nodes('.transition');
if (finalTrans.length !== 1) {
  throw new Error('Expected exactly 1 transition after sequence folding, got ' + finalTrans.length);
}
if (finalTrans[0].data('tau') !== 162.0) {
  throw new Error('Expected final tau 162.0 (1.0 + 160.0 + 1.0), got ' + finalTrans[0].data('tau'));
}
const finalPlaces = cy.nodes('.place').map(p => p.id());
if (finalPlaces.length !== 2 || !finalPlaces.includes('p_start') || !finalPlaces.includes('p_end')) {
  throw new Error('Expected remaining places [p_start, p_end], got ' + JSON.stringify(finalPlaces));
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self.UNSTRUCTURED_KNOT_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unstructured_knot_python_parity_headless(self):
        """Validates that Live Fold Reduction (Unstructured) tau/omega calculations match Python fold_unstructured."""
        from code2petri.model import PetriNet
        from code2petri.fold import fold_unstructured, FoldConfig

        # 1. Python calculation on the knot topology
        py_net = PetriNet()
        p_start = py_net.add_place("p_start", initial_tokens=1)
        p_knot_in = py_net.add_place("p_knot_in")
        p_k1 = py_net.add_place("p_k1")
        p_k2 = py_net.add_place("p_k2")
        p_knot_out = py_net.add_place("p_knot_out")
        p_end = py_net.add_place("p_end")

        t_head = py_net.add_transition("t_head")
        t1 = py_net.add_transition("t1")
        t2 = py_net.add_transition("t2")
        t3 = py_net.add_transition("t3")
        t4 = py_net.add_transition("t4")
        t_tail = py_net.add_transition("t_tail")

        py_net.add_arc(p_start, t_head)
        py_net.add_arc(t_head, p_knot_in)
        py_net.add_arc(p_knot_in, t1)
        py_net.add_arc(p_knot_in, t2)
        py_net.add_arc(t1, p_k1)
        py_net.add_arc(t2, p_k2)
        py_net.add_arc(p_k1, t3)
        py_net.add_arc(p_k2, t3)
        py_net.add_arc(p_k1, t4)
        py_net.add_arc(t3, p_knot_out)
        py_net.add_arc(t4, p_k2)
        py_net.add_arc(p_knot_out, t_tail)
        py_net.add_arc(t_tail, p_end)

        py_folded, py_step = fold_unstructured(py_net, step_number=1, config=FoldConfig())
        self.assertIsNotNone(py_step)
        expected_tau = py_step.tau
        expected_omega = py_step.omega

        # 2. JS calculation
        test_logic = """
const knotCand = foldEngine.detectUnstructured()[0];
const res = foldEngine.executeUnstructuredContraction(knotCand);
if (!res.success) throw new Error('Unstructured contraction failed: ' + res.message);
const c01 = cy.getElementById('c_01');
const result = {
  tau: c01.data('tau'),
  omega: c01.data('omega')
};
console.log(JSON.stringify(result));
"""
        node_script = _setup_live_fold_test_harness(self.UNSTRUCTURED_KNOT_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_data = json.loads(proc.stdout.strip())

        self.assertEqual(js_data["tau"], expected_tau)
        self.assertEqual(js_data["omega"], expected_omega)

    def test_unstructured_global_fallback_rejects_identical_boundaries_headless(self):
        """A one-place loop cannot be collapsed with the same place as source and sink."""
        test_logic = """
const rejections = [];
const cands = foldEngine.detectUnstructured(null, rejections);
if (cands.length !== 0) throw new Error('Unsafe one-place fallback was offered');
if (!rejections.some(reason => reason.includes('distinct structural source and sink'))) {
  throw new Error('Expected a specific source/sink rejection reason, got ' + JSON.stringify(rejections));
}
const before = JSON.stringify(cy.elements().jsons());
const stepCounter = foldEngine.stepCounter;
const result = foldEngine.executeUnstructuredContraction('p0');
if (result.success) throw new Error('Unsafe one-place fallback executed');
if (foldEngine.stepCounter !== stepCounter || JSON.stringify(cy.elements().jsons()) !== before) {
  throw new Error('Refused fallback changed graph state or allocated a component ID');
}
console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self.UNSTRUCTURED_SINGLE_PLACE_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unstructured_candidate_revalidated_before_execution_headless(self):
        """Stale internal candidates are refused before the viewer mutates or advances IDs."""
        test_logic = """
const candidate = foldEngine.detectUnstructured()[0];
if (!candidate) throw new Error('Expected an initially eligible knot');
cy.add({ group: 'nodes', data: { id: 'p_exit', label: 'p_exit', initial_tokens: 0 }, position: { x: 900, y: 900 }, classes: 'place' });
cy.add({ group: 'edges', data: { id: 'stale_crossing', source: 't1', target: 'p_exit', weight: 1 }, classes: 'arc' });
const before = JSON.stringify(cy.elements().jsons());
const stepCounter = foldEngine.stepCounter;
const result = foldEngine.executeUnstructuredContraction(candidate);
if (result.success || !result.message.includes('crossing outgoing interface')) {
  throw new Error('Stale candidate was not rejected with an interface reason: ' + result.message);
}
if (foldEngine.stepCounter !== stepCounter || JSON.stringify(cy.elements().jsons()) !== before) {
  throw new Error('Refusal changed graph state or allocated a component ID');
}
console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self.UNSTRUCTURED_IRREDUCIBLE_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unstructured_custom_config_respected_headless(self):
        """Validates that LiveFoldReductionEngine respects custom unstructured Fold Config penalty weight matching Python."""
        from code2petri.model import PetriNet
        from code2petri.fold import fold_unstructured, FoldConfig

        # 1. Python calculation on a valid single-exit unstructured knot.
        py_net = PetriNet()
        p_start = py_net.add_place("p_start", initial_tokens=1)
        p_in = py_net.add_place("p_knot_in")
        p1 = py_net.add_place("p_k1")
        p2 = py_net.add_place("p_k2")
        p_out = py_net.add_place("p_knot_out")
        p_end = py_net.add_place("p_end")
        head = py_net.add_transition("t_head")
        t1 = py_net.add_transition("t1")
        t2 = py_net.add_transition("t2")
        t3 = py_net.add_transition("t3")
        t4 = py_net.add_transition("t4")
        tail = py_net.add_transition("t_tail")
        for source, target in [
            (p_start, head), (head, p_in), (p_in, t1), (p_in, t2),
            (t1, p1), (t2, p2), (p1, t3), (p2, t3), (p1, t4),
            (t3, p_out), (t4, p2), (p_out, tail), (tail, p_end),
        ]:
            py_net.add_arc(source, target)

        py_folded, py_step = fold_unstructured(py_net, step_number=1, config=FoldConfig(unstructured=14.0))
        self.assertIsNotNone(py_step)
        expected_tau = py_step.tau
        expected_omega = py_step.omega

        # 2. JS calculation with custom engine config { unstructured: 14.0 }
        test_logic = """
const customEngine = new LiveFoldReductionEngine(cy, { unstructured: 14.0 });
const cands = customEngine.detectUnstructured();
if (cands.length !== 1) {
  throw new Error('Expected 1 unstructured candidate, got ' + cands.length);
}
const res = customEngine.executeUnstructuredContraction(cands[0]);
if (!res.success) {
  throw new Error('Unstructured contraction failed: ' + res.message);
}
const c01 = cy.getElementById('c_01');
const result = {
  tau: c01.data('tau'),
  omega: c01.data('omega')
};
console.log(JSON.stringify(result));
"""
        node_script = _setup_live_fold_test_harness(self.UNSTRUCTURED_KNOT_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        js_data = json.loads(proc.stdout.strip())

        self.assertEqual(js_data["tau"], expected_tau)
        self.assertEqual(js_data["omega"], expected_omega)

    def test_unstructured_tap_interaction_headless(self):
        """Validates that a Place-Centric Fold Trigger on an eligible boundary place executes Unstructured reduction and opens inspector."""
        test_logic = """
const pIn = cy.getElementById('p_in');
pIn.emit('tap');
hudBtnFoldPlace.click();

const c01 = cy.getElementById('c_01');
if (c01.length === 0) throw new Error('c_01 was not created upon tapping p_in');
if (c01.data('component_type') !== 'Unstructured') throw new Error('Expected Unstructured component');

if (inspectorPanel.style.display !== 'flex') {
  throw new Error('Inspector panel did not open for Unstructured component');
}
if (inspectorType.textContent !== 'Unstructured') {
  throw new Error('Inspector type expected Unstructured, got ' + inspectorType.textContent);
}
if (inspectorTau.textContent !== '160.0') {
  throw new Error('Inspector tau expected 160.0, got ' + inspectorTau.textContent);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self.UNSTRUCTURED_IRREDUCIBLE_NET_JSON, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unstructured_trivial_net_rejected_headless(self):
        """Validates that trivial workflow nets with <= 1 transition return 0 unstructured candidates."""
        net_literal = """{
  places: [
    { id: 'p_in', label: 'in', initial_tokens: 1 },
    { id: 'p_out', label: 'out', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0 }
  ],
  arcs: [
    { source: 'p_in', target: 't1' },
    { source: 't1', target: 'p_out' }
  ]
}"""
        test_logic = """
const cands = foldEngine.detectUnstructured();
if (cands.length !== 0) {
  throw new Error('Expected 0 unstructured candidates on trivial net, got ' + cands.length);
}
console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    # =========================================================================
    # Ticket 39: Viewer Collapsed Compound State Tests
    # =========================================================================

    def test_collapsed_compound_automatic_transition_headless(self):
        """Criterion 1: When all internal nodes of an inlined function compound node are reduced to a single component, the container transitions to the Collapsed Compound State automatically."""
        net_literal = """{
  compounds: [
    { id: 'compound_auth', function_name: 'auth', label: 'auth()' }
  ],
  places: [
    { id: 'p_start', label: 'start', initial_tokens: 0 },
    { id: 'p_mid', label: 'mid', initial_tokens: 0, parent: 'compound_auth' },
    { id: 'p_end', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't_caller_src', label: 'caller_src', tau: 1.0 },
    { id: 't1', label: 't1', tau: 1.0, parent: 'compound_auth' },
    { id: 't2', label: 't2', tau: 1.0, parent: 'compound_auth' },
    { id: 't_caller_snk', label: 'caller_snk', tau: 1.0 }
  ],
  arcs: [
    { source: 't_caller_src', target: 'p_start' },
    { source: 'p_start', target: 't1' },
    { source: 't1', target: 'p_mid' },
    { source: 'p_mid', target: 't2' },
    { source: 't2', target: 'p_end' },
    { source: 'p_end', target: 't_caller_snk' }
  ]
}"""
        test_logic = """
const compAuth = cy.getElementById('compound_auth');
if (compAuth.hasClass('collapsed-compound')) {
  throw new Error('compound_auth should NOT be collapsed initially');
}
if (foldEngine.isFunctionFoldedIntoSingleComponent('compound_auth')) {
  throw new Error('compound_auth should NOT report single component folded initially');
}

// Fold internal place p_mid
const pMid = cy.getElementById('p_mid');
const res = foldEngine.executeSinglePlaceContraction(pMid);
if (!res.success) {
  throw new Error('Failed to fold p_mid: ' + res.message);
}

if (!res.isCompoundCollapsed) {
  throw new Error('res.isCompoundCollapsed should be true');
}
if (!compAuth.hasClass('collapsed-compound')) {
  throw new Error('compound_auth should now have class collapsed-compound');
}
if (!foldEngine.isFunctionFoldedIntoSingleComponent('compound_auth')) {
  throw new Error('isFunctionFoldedIntoSingleComponent should be true');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_collapsed_compound_label_formatting_and_renaming_headless(self):
        """Criterion 2: The collapsed container displays the label function_name (c_XX) where c_XX is the component identifier, updating when renamed."""
        net_literal = """{
  compounds: [
    { id: 'compound_calculate_tax', function_name: 'calculate_tax', label: 'calculate_tax()' }
  ],
  places: [
    { id: 'p_mid', label: 'mid', initial_tokens: 0, parent: 'compound_calculate_tax' }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0, parent: 'compound_calculate_tax' },
    { id: 't2', label: 't2', tau: 1.0, parent: 'compound_calculate_tax' }
  ],
  arcs: [
    { source: 't1', target: 'p_mid' },
    { source: 'p_mid', target: 't2' }
  ]
}"""
        test_logic = """
const pMid = cy.getElementById('p_mid');
const res = foldEngine.executeSinglePlaceContraction(pMid);
const comp = cy.getElementById('compound_calculate_tax');

if (comp.data('collapsed_label') !== 'calculate_tax (c_01)') {
  throw new Error('Expected label calculate_tax (c_01), got ' + comp.data('collapsed_label'));
}
if (comp.data('label') !== 'calculate_tax (c_01)') {
  throw new Error('Expected data(label) calculate_tax (c_01), got ' + comp.data('label'));
}
if (comp.data('collapsed_opaque_id') !== 'c_01') {
  throw new Error('Expected collapsed_opaque_id c_01, got ' + comp.data('collapsed_opaque_id'));
}

// Rename component
foldEngine.renameNode('c_01', 'tax_core');
if (comp.data('collapsed_label') !== 'calculate_tax (tax_core)') {
  throw new Error('Expected renamed label calculate_tax (tax_core), got ' + comp.data('collapsed_label'));
}
if (comp.data('label') !== 'calculate_tax (tax_core)') {
  throw new Error('Expected renamed data(label) calculate_tax (tax_core), got ' + comp.data('label'));
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_collapsed_compound_internal_nodes_hidden_headless(self):
        """Criterion 3: The internal nodes are hidden, leaving only the closed container visible on the canvas."""
        net_literal = """{
  compounds: [
    { id: 'compound_auth', function_name: 'auth', label: 'auth()' }
  ],
  places: [
    { id: 'p_mid', label: 'mid', initial_tokens: 0, parent: 'compound_auth' }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0, parent: 'compound_auth' },
    { id: 't2', label: 't2', tau: 1.0, parent: 'compound_auth' }
  ],
  arcs: [
    { source: 't1', target: 'p_mid' },
    { source: 'p_mid', target: 't2' }
  ]
}"""
        test_logic = """
const pMid = cy.getElementById('p_mid');
foldEngine.executeSinglePlaceContraction(pMid);
const c01 = cy.getElementById('c_01');

if (!c01.hasClass('collapsed-child')) {
  throw new Error('c_01 must have class collapsed-child');
}
if (!c01.data('is_collapsed_child')) {
  throw new Error('c_01 must have is_collapsed_child true');
}
if (c01.data('label') !== '') {
  throw new Error('c_01 label must be empty string, got: ' + c01.data('label'));
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

        # Also verify stylesheet definitions in template.html
        html = _read_template_html()
        self.assertIn("node.collapsed-child, node.compound.collapsed-compound > node", html)
        self.assertIn("'opacity': 0", html)
        self.assertIn("'pointer-events': 'none'", html)
        self.assertIn("'background-opacity': 0", html)

    def test_collapsed_compound_visual_distinction_headless(self):
        """Criterion 4: A Collapsed Compound State is visually distinct from a plain opaque transition."""
        html = _read_template_html()
        # Verify plain opaque transition styling
        self.assertIn("node.transition.opaque", html)
        self.assertIn("'border-style': 'dashed'", html)
        self.assertIn("'border-color': '#111111'", html)

        # Verify collapsed compound styling: roundrectangle folder, solid warm amber border, golden background
        self.assertIn("node.compound.collapsed-compound, node.collapsed-compound", html)
        self.assertIn("'shape': 'roundrectangle'", html)
        self.assertIn("'background-color': 'rgba(210, 153, 34, 0.15)'", html)
        self.assertIn("'border-color': '#d29922'", html)
        self.assertIn("'border-style': 'solid'", html)
        self.assertIn("'label': 'data(collapsed_label)'", html)
        self.assertIn("'color': '#b07d17'", html)

    def test_collapsed_compound_boundary_folding_headless(self):
        """Validates that a Collapsed Compound container unblocks surrounding caller boundary place contractions."""
        net_literal = """{
  compounds: [
    { id: 'compound_auth', function_name: 'auth', label: 'auth()' }
  ],
  places: [
    { id: 'p_start', label: 'start', initial_tokens: 0 },
    { id: 'p_mid', label: 'mid', initial_tokens: 0, parent: 'compound_auth' },
    { id: 'p_end', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't_caller_src', label: 'caller_src', tau: 1.0 },
    { id: 't1', label: 't1', tau: 1.0, parent: 'compound_auth' },
    { id: 't2', label: 't2', tau: 1.0, parent: 'compound_auth' },
    { id: 't_caller_snk', label: 'caller_snk', tau: 1.0 }
  ],
  arcs: [
    { source: 't_caller_src', target: 'p_start' },
    { source: 'p_start', target: 't1' },
    { source: 't1', target: 'p_mid' },
    { source: 'p_mid', target: 't2' },
    { source: 't2', target: 'p_end' },
    { source: 'p_end', target: 't_caller_snk' }
  ]
}"""
        test_logic = """
const pStart = cy.getElementById('p_start');

// Initially, p_start cannot fold because compound_auth is not reduced to single component
const preCheck = foldEngine.canContractPlace(pStart);
if (preCheck.ok) {
  throw new Error('p_start should NOT be contractible before compound_auth is collapsed');
}

// Fold internal place p_mid
const pMid = cy.getElementById('p_mid');
const res = foldEngine.executeSinglePlaceContraction(pMid);
if (!res.success) throw new Error('p_mid fold failed');

// Now compound_auth is collapsed, p_start CAN fold!
const postCheck = foldEngine.canContractPlace(pStart);
if (!postCheck.ok) {
  throw new Error('p_start should now be contractible, but failed: ' + postCheck.reason);
}

// Execute fold on p_start
const foldCaller = foldEngine.executeSinglePlaceContraction(pStart);
if (!foldCaller.success) {
  throw new Error('p_start fold failed: ' + foldCaller.message);
}

// Verify compound_auth was pruned since its only child was consumed into the higher component
if (cy.getElementById('compound_auth').inside()) {
  throw new Error('compound_auth should be pruned after its only child is consumed');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_collapsed_compound_inspector_tap_headless(self):
        """Validates that tapping a Collapsed Compound container opens the inspector displaying its collapsed label, type, and tau."""
        net_literal = """{
  compounds: [
    { id: 'compound_auth', function_name: 'auth', label: 'auth()' }
  ],
  places: [
    { id: 'p_mid', label: 'mid', initial_tokens: 0, parent: 'compound_auth' }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0, parent: 'compound_auth' },
    { id: 't2', label: 't2', tau: 1.0, parent: 'compound_auth' }
  ],
  arcs: [
    { source: 't1', target: 'p_mid' },
    { source: 'p_mid', target: 't2' }
  ]
}"""
        test_logic = """
const pMid = cy.getElementById('p_mid');
foldEngine.executeSinglePlaceContraction(pMid);

const compAuth = cy.getElementById('compound_auth');
compAuth.emit('tap');

if (inspectorPanel.style.display !== 'flex') {
  throw new Error('Inspector panel did not open on tapping collapsed compound');
}
if (inspectorLabel.textContent !== 'auth (c_01)') {
  throw new Error('Expected inspectorLabel auth (c_01), got ' + inspectorLabel.textContent);
}
if (inspectorType.textContent !== 'Collapsed Compound') {
  throw new Error('Expected inspectorType Collapsed Compound, got ' + inspectorType.textContent);
}
if (inspectorTau.textContent !== '2.0') {
  throw new Error('Expected inspectorTau 2.0, got ' + inspectorTau.textContent);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_single_place_contraction_prunes_place_parent_compound_headless(self):
        """Validates that executeSinglePlaceContraction prunes parentPlace compound container if all its children are consumed."""
        net_literal = """{
  compounds: [
    { id: 'c_place_only', function_name: 'place_helper', label: 'place_helper()' }
  ],
  places: [
    { id: 'p_mid', label: 'mid', initial_tokens: 0, parent: 'c_place_only' }
  ],
  transitions: [
    { id: 't_src', label: 'src', tau: 1.0 },
    { id: 't_snk', label: 'snk', tau: 1.0 }
  ],
  arcs: [
    { source: 't_src', target: 'p_mid' },
    { source: 'p_mid', target: 't_snk' }
  ]
}"""
        test_logic = """
const pMid = cy.getElementById('p_mid');
const cPlaceOnly = cy.getElementById('c_place_only');
if (!cPlaceOnly.inside()) throw new Error('c_place_only should exist initially');

const res = foldEngine.executeSinglePlaceContraction(pMid);
if (!res || !res.success) throw new Error('executeSinglePlaceContraction failed');

// c_place_only had only p_mid as child, which was consumed into c_01
if (cy.getElementById('c_place_only').inside()) {
  throw new Error('c_place_only should be pruned after p_mid is consumed');
}

// Check that c_place_only is recorded in consumedCompounds of the fold step
const step = res.step;
if (!step.consumedCompounds || !step.consumedCompounds.some(c => c.data.id === 'c_place_only')) {
  throw new Error('c_place_only should be in consumedCompounds');
}

// Unfold and verify c_place_only is restored
const c01 = cy.getElementById('c_01');
const unfoldRes = foldEngine.executeComponentLocalUnfold(c01);
if (!unfoldRes || !unfoldRes.success) throw new Error('executeComponentLocalUnfold failed');

if (!cy.getElementById('c_place_only').inside()) {
  throw new Error('c_place_only should be restored upon unfold');
}
if (!cy.getElementById('p_mid').inside()) {
  throw new Error('p_mid should be restored upon unfold');
}
if (cy.getElementById('p_mid').data('parent') !== 'c_place_only') {
  throw new Error('p_mid should have parent c_place_only upon unfold');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unfold_opaque_component_right_click_headless(self):
        """Ticket 40 Acceptance Criteria 1: Right-clicking an opaque component restores the nodes and edges it consumed."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'start', initial_tokens: 1 },
    { id: 'p1', label: 'p1', initial_tokens: 0 },
    { id: 'p2', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0 },
    { id: 't2', label: 't2', tau: 1.0 }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't2' },
    { source: 't2', target: 'p2' }
  ]
}"""
        test_logic = """
const p1 = cy.getElementById('p1');
const foldRes = foldEngine.executeSinglePlaceContraction(p1);
if (!foldRes.success) throw new Error('Initial fold failed');

const c01 = cy.getElementById('c_01');
if (!c01 || c01.length === 0) throw new Error('c_01 not found after fold');

// Test executeComponentLocalUnfold directly to verify domain vocabulary
const unfoldRes = foldEngine.executeComponentLocalUnfold(c01);
if (!unfoldRes.success) throw new Error('executeComponentLocalUnfold failed: ' + unfoldRes.reason);
if (unfoldRes.type !== 'opaque_transition') {
  throw new Error('Expected domain type opaque_transition, got ' + unfoldRes.type);
}
if (unfoldRes.opaqueId !== 'c_01' || unfoldRes.unfoldedOpaqueId !== 'c_01') {
  throw new Error('Expected opaqueId c_01, got ' + unfoldRes.opaqueId);
}

// c_01 should be removed
if (cy.getElementById('c_01').inside()) {
  throw new Error('c_01 should be removed after unfold');
}

// Original nodes must be restored
['p1', 't1', 't2'].forEach(function(id) {
  const n = cy.getElementById(id);
  if (!n || !n.inside()) throw new Error('Expected node ' + id + ' to be restored');
});

// SM score should be restored to 2.0
const sm = foldEngine.calculateSMScore();
if (sm !== 2.0) {
  throw new Error('Expected SM score 2.0 after unfold, got ' + sm);
}

// Re-fold and test cxttap (right-click) triggering
const refoldRes = foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!refoldRes.success) throw new Error('Refold failed');
const c01_again = cy.getElementById('c_01');
c01_again.emit('cxttap');
if (cy.getElementById('c_01').inside()) {
  throw new Error('c_01 should be removed after cxttap right click');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unfold_collapsed_compound_right_click_headless(self):
        """Ticket 40 Acceptance Criteria 2: Right-clicking a Collapsed Compound State reopens the compound to its fully expanded internal state."""
        net_literal = """{
  compounds: [
    { id: 'compound_calc', function_name: 'calc', label: 'calc()' }
  ],
  places: [
    { id: 'p0', label: 'start', initial_tokens: 1 },
    { id: 'p1', label: 'p1', initial_tokens: 0, parent: 'compound_calc' },
    { id: 'p2', label: 'p2', initial_tokens: 0, parent: 'compound_calc' },
    { id: 'p3', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0, parent: 'compound_calc' },
    { id: 't2', label: 't2', tau: 1.0, parent: 'compound_calc' },
    { id: 't3', label: 't3', tau: 1.0, parent: 'compound_calc' }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't2' },
    { source: 't2', target: 'p2' },
    { source: 'p2', target: 't3' },
    { source: 't3', target: 'p3' }
  ]
}"""
        test_logic = """
// Fold p1 into c_01
const fold1 = foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!fold1.success) throw new Error('fold1 failed');

// Fold p2 into c_02, which reduces compound_calc into single opaque component c_02
const fold2 = foldEngine.executeSinglePlaceContraction(cy.getElementById('p2'));
if (!fold2.success) throw new Error('fold2 failed');

const comp = cy.getElementById('compound_calc');
if (!comp.hasClass('collapsed-compound')) {
  throw new Error('compound_calc should be collapsed');
}
if (comp.data('label') !== 'calc (c_02)') {
  throw new Error('Expected label calc (c_02), got ' + comp.data('label'));
}

// Right click on the collapsed compound
comp.emit('cxttap');

// Verify compound is reopened to fully expanded state
if (comp.hasClass('collapsed-compound')) {
  throw new Error('compound_calc should no longer have collapsed-compound class');
}
if (comp.data('label') !== 'calc()') {
  throw new Error('Expected restored label calc(), got ' + comp.data('label'));
}

// All original internal nodes must be present and belong to compound_calc
['p1', 'p2', 't1', 't2', 't3'].forEach(function(id) {
  const n = cy.getElementById(id);
  if (!n || !n.inside()) throw new Error('Expected restored node ' + id);
  if (n.data('parent') !== 'compound_calc') {
    throw new Error('Expected node ' + id + ' parent to be compound_calc, got ' + n.data('parent'));
  }
});

// No opaque components should remain in compound_calc
const remainingOpaques = cy.nodes().filter(n => n.data('parent') === 'compound_calc' && (n.data('is_opaque') || n.hasClass('component')));
if (remainingOpaques.length > 0) {
  throw new Error('Compound still contains opaque components after full reopen: ' + remainingOpaques.map(n => n.id()));
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unfold_boundary_arcs_restored_headless(self):
        """Ticket 40 Acceptance Criteria 3: Arc connections at the boundary are correctly restored to original elements."""
        net_literal = """{
  places: [
    { id: 'p_pre', label: 'pre', initial_tokens: 1 },
    { id: 'p_mid', label: 'mid', initial_tokens: 0 },
    { id: 'p_post', label: 'post', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't_src', label: 'src', tau: 1.0 },
    { id: 't_snk', label: 'snk', tau: 1.0 }
  ],
  arcs: [
    { id: 'arc_in', source: 'p_pre', target: 't_src' },
    { id: 'arc_mid_1', source: 't_src', target: 'p_mid' },
    { id: 'arc_mid_2', source: 'p_mid', target: 't_snk' },
    { id: 'arc_out', source: 't_snk', target: 'p_post' }
  ]
}"""
        test_logic = """
const pMid = cy.getElementById('p_mid');
foldEngine.executeSinglePlaceContraction(pMid);

// Verify folded boundary arcs
const edgesAfterFold = cy.edges();
const inEdgeFolded = edgesAfterFold.filter(e => e.source().id() === 'p_pre' && e.target().id() === 'c_01');
const outEdgeFolded = edgesAfterFold.filter(e => e.source().id() === 'c_01' && e.target().id() === 'p_post');
if (inEdgeFolded.length !== 1 || outEdgeFolded.length !== 1) {
  throw new Error('Folded boundary edges missing');
}

// Unfold
const c01 = cy.getElementById('c_01');
c01.emit('cxttap');

// Check boundary arcs restored to original t_src and t_snk
const edgesAfterUnfold = cy.edges();
const restoredIn = edgesAfterUnfold.filter(e => e.source().id() === 'p_pre' && e.target().id() === 't_src');
const restoredOut = edgesAfterUnfold.filter(e => e.source().id() === 't_snk' && e.target().id() === 'p_post');
const restoredMidIn = edgesAfterUnfold.filter(e => e.source().id() === 't_src' && e.target().id() === 'p_mid');
const restoredMidOut = edgesAfterUnfold.filter(e => e.source().id() === 'p_mid' && e.target().id() === 't_snk');

if (restoredIn.length !== 1) throw new Error('Boundary in-arc p_pre -> t_src not restored');
if (restoredOut.length !== 1) throw new Error('Boundary out-arc t_snk -> p_post not restored');
if (restoredIn[0].id() !== 'arc_in') {
  throw new Error('Expected restored boundary in-arc ID arc_in, got ' + restoredIn[0].id());
}
if (restoredOut[0].id() !== 'arc_out') {
  throw new Error('Expected restored boundary out-arc ID arc_out, got ' + restoredOut[0].id());
}
if (restoredMidIn.length !== 1) throw new Error('Internal arc t_src -> p_mid not restored');
if (restoredMidOut.length !== 1) throw new Error('Internal arc p_mid -> t_snk not restored');

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unfold_isolation_from_other_folded_components_headless(self):
        """Ticket 40 Acceptance Criteria 4: Other folded components on the canvas are not affected by the unfold operation."""
        net_literal = """{
  compounds: [
    { id: 'compound_1', function_name: 'f1', label: 'f1()' },
    { id: 'compound_2', function_name: 'f2', label: 'f2()' }
  ],
  places: [
    { id: 'p0', label: 'p0', initial_tokens: 1 },
    { id: 'p1', label: 'p1', initial_tokens: 0, parent: 'compound_1' },
    { id: 'p2', label: 'p2', initial_tokens: 0 },
    { id: 'p3', label: 'p3', initial_tokens: 0, parent: 'compound_2' },
    { id: 'p4', label: 'p4', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0, parent: 'compound_1' },
    { id: 't2', label: 't2', tau: 1.0, parent: 'compound_1' },
    { id: 't3', label: 't3', tau: 1.0, parent: 'compound_2' },
    { id: 't4', label: 't4', tau: 1.0, parent: 'compound_2' }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't2' },
    { source: 't2', target: 'p2' },
    { source: 'p2', target: 't3' },
    { source: 't3', target: 'p3' },
    { source: 'p3', target: 't4' },
    { source: 't4', target: 'p4' }
  ]
}"""
        test_logic = """
// Fold both places
foldEngine.executeSinglePlaceContraction(cy.getElementById('p1')); // creates c_01 in compound_1
foldEngine.executeSinglePlaceContraction(cy.getElementById('p3')); // creates c_02 in compound_2

const comp1 = cy.getElementById('compound_1');
const comp2 = cy.getElementById('compound_2');
if (!comp1.hasClass('collapsed-compound') || !comp2.hasClass('collapsed-compound')) {
  throw new Error('Both compounds should be collapsed');
}

// Right-click only compound_1
comp1.emit('cxttap');

// compound_1 should be reopened
if (comp1.hasClass('collapsed-compound')) {
  throw new Error('compound_1 should be reopened');
}
if (!cy.getElementById('p1').inside() || !cy.getElementById('t1').inside() || !cy.getElementById('t2').inside()) {
  throw new Error('compound_1 elements not restored');
}

// compound_2 MUST remain completely folded!
if (!comp2.hasClass('collapsed-compound')) {
  throw new Error('compound_2 must remain in collapsed-compound state');
}
if (comp2.data('label') !== 'f2 (c_02)') {
  throw new Error('compound_2 label changed unexpectedly: ' + comp2.data('label'));
}
const c02 = cy.getElementById('c_02');
if (!c02 || !c02.inside()) {
  throw new Error('c_02 should still exist inside compound_2');
}
if (cy.getElementById('p3').inside() || cy.getElementById('t3').inside() || cy.getElementById('t4').inside()) {
  throw new Error('compound_2 internal nodes should NOT be restored');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unfold_restored_elements_eligible_for_refold_headless(self):
        """Ticket 40 Acceptance Criteria 5: After unfold, restored elements are selectable and eligible for further fold operations."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'start', initial_tokens: 1 },
    { id: 'p1', label: 'p1', initial_tokens: 0 },
    { id: 'p2', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0 },
    { id: 't2', label: 't2', tau: 1.0 }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't2' },
    { source: 't2', target: 'p2' }
  ]
}"""
        test_logic = """
// Fold
foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));

// Unfold via cxttap
cy.getElementById('c_01').emit('cxttap');

const restoredP1 = cy.getElementById('p1');
const restoredT1 = cy.getElementById('t1');
const restoredT2 = cy.getElementById('t2');

// Selectable check
if (!restoredP1.selectable() || !restoredT1.selectable() || !restoredT2.selectable()) {
  throw new Error('Restored elements must be selectable');
}

// Fold eligibility check
const canFold = foldEngine.canContractPlace(restoredP1);
if (!canFold.ok) {
  throw new Error('Restored place p1 should be eligible for contraction: ' + canFold.reason);
}

// Perform fold again (refold)
const refoldRes = foldEngine.executeSinglePlaceContraction(restoredP1);
if (!refoldRes.success) {
  throw new Error('Refolding p1 failed: ' + refoldRes.message);
}
if (!refoldRes.node || !refoldRes.node.inside()) {
  throw new Error('Refolded node not inside cy');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unfold_drag_pan_does_not_trigger_unfold_headless(self):
        """Validates that right-clicking during or after canvas drag-panning does not trigger an unfold."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'start', initial_tokens: 1 },
    { id: 'p1', label: 'p1', initial_tokens: 0 },
    { id: 'p2', label: 'end', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0 },
    { id: 't2', label: 't2', tau: 1.0 }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't2' },
    { source: 't2', target: 'p2' }
  ]
}"""
        test_logic = """
foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));

const c01 = cy.getElementById('c_01');
if (!c01.inside()) throw new Error('c_01 missing');

// Simulate dragging state
hasDragged = true;

// Emit cxttap while hasDragged is true
c01.emit('cxttap');

// c_01 should NOT have unfolded because hasDragged was true
if (!cy.getElementById('c_01').inside()) {
  throw new Error('c_01 should NOT unfold when hasDragged is true');
}

// Reset dragging state
hasDragged = false;
c01.emit('cxttap');

// Now c_01 should unfold
if (cy.getElementById('c_01').inside()) {
  throw new Error('c_01 should unfold when hasDragged is false');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unfold_nested_compound_isolation_headless(self):
        """Ticket 40 Review Finding: Unfolding an outer compound does not cascade into nested sub-compounds."""
        net_literal = """{
  compounds: [
    { id: 'compound_outer', function_name: 'outer', label: 'outer()' },
    { id: 'compound_inner', function_name: 'inner', label: 'inner()', parent: 'compound_outer' }
  ],
  places: [
    { id: 'p_out0', label: 'out0', initial_tokens: 1, parent: 'compound_outer' },
    { id: 'p_out1', label: 'out1', initial_tokens: 0, parent: 'compound_outer' },
    { id: 'p_out2', label: 'out2', initial_tokens: 0, parent: 'compound_outer' },
    { id: 'p_in0', label: 'in0', initial_tokens: 0, parent: 'compound_inner' },
    { id: 'p_in1', label: 'in1', initial_tokens: 0, parent: 'compound_inner' },
    { id: 'p_in2', label: 'in2', initial_tokens: 0, parent: 'compound_inner' }
  ],
  transitions: [
    { id: 't_out1', label: 'tout1', tau: 1.0, parent: 'compound_outer' },
    { id: 't_out2', label: 'tout2', tau: 1.0, parent: 'compound_outer' },
    { id: 't_in1', label: 'tin1', tau: 1.0, parent: 'compound_inner' },
    { id: 't_in2', label: 'tin2', tau: 1.0, parent: 'compound_inner' }
  ],
  arcs: [
    { source: 'p_out0', target: 't_out1' },
    { source: 't_out1', target: 'p_out1' },
    { source: 'p_out1', target: 't_out2' },
    { source: 't_out2', target: 'p_out2' },
    { source: 'p_in0', target: 't_in1' },
    { source: 't_in1', target: 'p_in1' },
    { source: 'p_in1', target: 't_in2' },
    { source: 't_in2', target: 'p_in2' }
  ]
}"""
        test_logic = """
// 1. Fold inside inner compound
const foldIn = foldEngine.executeSinglePlaceContraction(cy.getElementById('p_in1'));
if (!foldIn.success) throw new Error('Inner fold failed: ' + foldIn.message);

const compInner = cy.getElementById('compound_inner');
const c01 = cy.getElementById('c_01');
if (!c01 || !c01.inside()) throw new Error('c_01 missing in inner compound');

// 2. Fold inside outer compound
const foldOut = foldEngine.executeSinglePlaceContraction(cy.getElementById('p_out1'));
if (!foldOut.success) throw new Error('Outer fold failed: ' + foldOut.message);

const c02 = cy.getElementById('c_02');
if (!c02 || !c02.inside()) throw new Error('c_02 missing in outer compound');

// 3. Unfold the outer compound specifically (simulating a collapsed compound state with nested compound)
const compOuter = cy.getElementById('compound_outer');
compOuter.addClass('collapsed-compound');
compOuter.data('collapsed_opaque_id', 'c_02');
const unfoldOuterRes = foldEngine.executeComponentLocalUnfold(compOuter);
if (!unfoldOuterRes.success) throw new Error('Unfolding outer compound failed: ' + unfoldOuterRes.reason);

// 4. Verify outer compound direct elements are restored
['p_out1', 't_out1', 't_out2'].forEach(function(id) {
  const n = cy.getElementById(id);
  if (!n || !n.inside()) throw new Error('Expected node ' + id + ' to be restored in outer compound');
  if (n.data('parent') !== 'compound_outer') {
    throw new Error('Expected ' + id + ' parent to be compound_outer, got ' + n.data('parent'));
  }
});
if (cy.getElementById('c_02').inside()) {
  throw new Error('c_02 should be removed after unfolding outer compound');
}

// 5. CRITICAL: Inner compound MUST NOT have cascaded - c_01 must remain folded!
if (!cy.getElementById('c_01').inside()) {
  throw new Error('c_01 in inner compound was erroneously unfolded by outer unfold!');
}
if (cy.getElementById('p_in1').inside() || cy.getElementById('t_in1').inside() || cy.getElementById('t_in2').inside()) {
  throw new Error('Inner compound internal elements should NOT have been restored');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unfold_corrupt_opaque_node_fails_safely_headless(self):
        """Ticket 40 Review Finding: Corrupt opaque nodes without consumedSubnet fail safely without infinite loop."""
        net_literal = """{
  places: [{ id: 'p0', label: 'start', initial_tokens: 1 }],
  transitions: [{ id: 't0', label: 't0', tau: 1.0 }],
  arcs: [{ source: 'p0', target: 't0' }]
}"""
        test_logic = """
// 1. Standalone corrupt opaque node
cy.add({
  group: 'nodes',
  data: { id: 'c_corrupt', is_opaque: true }
});

const res1 = foldEngine.executeComponentLocalUnfold('c_corrupt');
if (res1.success) {
  throw new Error('Expected corrupt opaque unfold to fail, but succeeded');
}
if (!res1.reason || !res1.reason.includes('Failed to unfold opaque transition')) {
  throw new Error('Unexpected failure reason: ' + res1.reason);
}

// 2. Corrupt opaque child inside a collapsed compound
cy.add({
  group: 'nodes',
  data: { id: 'comp_corrupt', is_collapsed_compound: true },
  classes: 'compound collapsed-compound'
});
cy.add({
  group: 'nodes',
  data: { id: 'c_corrupt_child', parent: 'comp_corrupt', is_opaque: true }
});

const res2 = foldEngine.executeComponentLocalUnfold('comp_corrupt');
if (res2.success) {
  throw new Error('Expected corrupt compound child unfold to fail, but succeeded');
}
if (!res2.reason || !res2.reason.includes('Failed to unfold internal opaque transition')) {
  throw new Error('Unexpected failure reason for compound: ' + res2.reason);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_docked_inspector_dom_elements_in_template(self):
        """Verifies template.html contains docked inspector metadata, rename, and action controls."""
        html = _read_template_html()
        self.assertIn('<aside id="inspector-panel"', html)
        self.assertIn('id="inspector-empty"', html)
        self.assertIn('id="inspector-content"', html)
        self.assertIn('id="hud-input-label"', html)
        self.assertIn('id="hud-btn-save"', html)
        self.assertIn('id="inspector-id"', html)
        self.assertIn('id="inspector-tau"', html)
        self.assertIn('id="inspector-omega"', html)
        self.assertIn('id="inspector-type"', html)
        self.assertIn('id="inspector-line"', html)
        self.assertIn('id="hud-btn-unfold"', html)
        self.assertIn('stat-pill', html)
        self.assertIn('Node Inspector', html)
        self.assertIn('Name:', html)

    def test_docked_inspector_replaces_empty_state_on_left_click_headless(self):
        """Validates that left-clicking a transition fills the shown docked sidebar."""
        net_literal = """{
  places: [{ id: 'p0', label: 'p0' }],
  transitions: [{ id: 't0', label: 'ComputeStep', tau: 2.0 }],
  arcs: [{ source: 'p0', target: 't0' }]
}"""
        test_logic = """
const t0 = cy.getElementById('t0');
if (inspectorPanel.style.display !== 'flex' || inspectorEmpty.style.display !== 'block') {
  throw new Error('Docked inspector empty state should be visible initially');
}

// Simulate left-click on transition
t0.emit('tap', { target: t0 });

if (inspectorPanel.style.display !== 'flex' || inspectorEmpty.style.display !== 'none' || inspectorContent.style.display !== 'block') {
  throw new Error('Docked inspector should replace its empty state on left-click');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_hud_displays_compact_stat_pills_headless(self):
        """Validates that HUD displays tau weight, component type, and line number in stat pills."""
        net_literal = """{
  places: [{ id: 'p0', label: 'p0' }, { id: 'p1', label: 'p1' }, { id: 'p2', label: 'p2' }],
  transitions: [
    { id: 't0', label: 'StepAlpha', tau: 3.5, line_number: 42 },
    { id: 't1', label: 'StepBeta', tau: 1.0, line_number: 50 }
  ],
  arcs: [
    { source: 'p0', target: 't0' },
    { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' },
    { source: 't1', target: 'p2' }
  ]
}"""
        test_logic = """
const t0 = cy.getElementById('t0');
t0.emit('tap', { target: t0 });

if (inspectorTau.textContent !== '3.5') {
  throw new Error(`Expected tau '3.5', got '${inspectorTau.textContent}'`);
}
if (inspectorType.textContent !== 'Atomic Transition') {
  throw new Error(`Expected type 'Atomic Transition', got '${inspectorType.textContent}'`);
}
if (inspectorLine.textContent !== '42') {
  throw new Error(`Expected line '42', got '${inspectorLine.textContent}'`);
}

// Contract p1 and test opaque component stat pills (pass element ref per P3)
foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
const comp = cy.nodes('[is_opaque]').first();
if (comp.length === 0) throw new Error('Expected contracted opaque component node');

openInspector(comp);
if (inspectorType.textContent !== 'Sequence') {
  throw new Error(`Expected component type 'Sequence', got '${inspectorType.textContent}'`);
}
if (!inspectorTau.textContent || inspectorTau.textContent === '—') {
  throw new Error(`Expected valid tau for component, got '${inspectorTau.textContent}'`);
}
if (inspectorLine.textContent === '—' || !inspectorLine.textContent) {
  throw new Error(`Expected non-dash line number for folded component, got '${inspectorLine.textContent}'`);
}
if (inspectorLine.textContent !== '42–50') {
  throw new Error(`Expected folded component line number '42–50', got '${inspectorLine.textContent}'`);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_hud_contains_editable_text_field_prefilled_headless(self):
        """Validates that HUD contains an editable text field pre-filled with the node's current label."""
        net_literal = """{
  places: [{ id: 'p0', label: 'p0' }],
  transitions: [{ id: 't0', label: 'MyWorkerTransition', tau: 1.0 }],
  arcs: [{ source: 'p0', target: 't0' }]
}"""
        test_logic = """
const t0 = cy.getElementById('t0');
t0.emit('tap', { target: t0 });

if (inspectorInput.value !== 'MyWorkerTransition') {
  throw new Error(`Expected inspectorInput pre-filled with 'MyWorkerTransition', got '${inspectorInput.value}'`);
}
if (inspectorLabel.textContent !== 'MyWorkerTransition') {
  throw new Error(`Expected inspectorLabel 'MyWorkerTransition', got '${inspectorLabel.textContent}'`);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_hud_saving_new_name_updates_canvas_immediately_headless(self):
        """Validates that saving a new name in HUD updates the node's label on the canvas immediately."""
        net_literal = """{
  places: [{ id: 'p0', label: 'p0' }],
  transitions: [{ id: 't0', label: 'OldLabel', tau: 1.0 }],
  arcs: [{ source: 'p0', target: 't0' }]
}"""
        test_logic = """
const t0 = cy.getElementById('t0');
t0.emit('tap', { target: t0 });

// Edit name and trigger save
inspectorInput.value = 'SemanticCustomLabel';
inspectorSaveBtn.click();

if (t0.data('label') !== 'SemanticCustomLabel') {
  throw new Error(`Expected node label on canvas to be 'SemanticCustomLabel', got '${t0.data('label')}'`);
}
if (t0.data('custom_name') !== 'SemanticCustomLabel') {
  throw new Error(`Expected node custom_name to be 'SemanticCustomLabel', got '${t0.data('custom_name')}'`);
}
if (inspectorLabel.textContent !== 'SemanticCustomLabel') {
  throw new Error(`Expected inspectorLabel 'SemanticCustomLabel', got '${inspectorLabel.textContent}'`);
}

// Collapsed compound test: add compound with single opaque child
cy.add({
  group: 'nodes',
  data: { id: 'c_parent', is_compound: true, function_name: 'processItem' },
  classes: 'compound'
});
cy.add({
  group: 'nodes',
  data: { id: 'c_child', parent: 'c_parent', is_opaque: true, label: 'c_child' }
});

foldEngine._updateCollapsedCompoundStates();
const parentCompound = cy.getElementById('c_parent');
if (!foldEngine.isCollapsedCompound(parentCompound)) {
  throw new Error('c_parent should be a collapsed compound');
}

openInspector(parentCompound);
inspectorInput.value = 'CustomProcessBanner';
inspectorSaveBtn.click();

if (parentCompound.data('label') !== 'CustomProcessBanner') {
  throw new Error(`Expected parent compound label 'CustomProcessBanner', got '${parentCompound.data('label')}'`);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_docked_inspector_clears_when_clicking_canvas_background_headless(self):
        """The sidebar returns to its empty state on background click and discards draft text."""
        net_literal = """{
  places: [{ id: 'p0', label: 'p0' }],
  transitions: [{ id: 't0', label: 't0', tau: 1.0 }],
  arcs: [{ source: 'p0', target: 't0' }]
}"""
        test_logic = """
const t0 = cy.getElementById('t0');
const p0 = cy.getElementById('p0');

// 1. Open HUD
t0.emit('tap', { target: t0 });
if (inspectorPanel.style.display !== 'flex') {
  throw new Error('HUD should be open');
}

// 2. Type uncommitted text into input
inspectorInput.value = 'UncommittedDraft';

// 3. Click uncontractible place - HUD should NOT close (P4)
p0.emit('tap', { target: p0 });
if (inspectorPanel.style.display !== 'flex') {
  throw new Error('HUD should remain open when tapping uncontractible place node');
}

// 4. Click canvas background - sidebar should clear and discard uncommitted text (P2)
cy.emit('tap', { target: cy });
if (inspectorPanel.style.display !== 'flex' || inspectorEmpty.style.display !== 'block' || inspectorContent.style.display !== 'none') {
  throw new Error('Docked inspector should show its empty state after clicking canvas background');
}
if (inspectorInput.value !== '') {
  throw new Error(`Expected draft input to be cleared, got '${inspectorInput.value}'`);
}
if (t0.data('label') !== 't0') {
  throw new Error(`Expected node label untouched as 't0', got '${t0.data('label')}'`);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_renamed_component_retains_custom_label_after_unfold_and_refold_headless(self):
        """Validates that a renamed component retains its custom label after being unfolded and re-folded."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'p0' },
    { id: 'p1', label: 'p1' },
    { id: 'p2', label: 'p2' }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0 },
    { id: 't2', label: 't2', tau: 2.0 }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't2' },
    { source: 't2', target: 'p2' }
  ]
}"""
        test_logic = """
// 1. Contract p1 (Single-Place Contraction, passing node per P3)
const resFold1 = foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!resFold1.success) {
  throw new Error('Initial contraction failed: ' + resFold1.reason);
}

let comp = cy.nodes('[is_opaque]').first();
if (comp.length === 0) throw new Error('Contracted component not found');
const origCompId = comp.id();

// 2. Inspect through the browser-visible node interaction and rename the component
comp.emit('tap', { target: comp });
inspectorInput.value = 'CustomFoldedSeq';
inspectorSaveBtn.click();

if (comp.data('label') !== 'CustomFoldedSeq') {
  throw new Error(`Expected renamed label 'CustomFoldedSeq', got '${comp.data('label')}'`);
}
if (comp.data('custom_name') !== 'CustomFoldedSeq') {
  throw new Error(`Expected custom_name 'CustomFoldedSeq', got '${comp.data('custom_name')}'`);
}

// 3. Use the applicable docked-sidebar action to unfold the component
comp.emit('tap', { target: comp });
if (hudBtnUnfold.style.display === 'none') {
  throw new Error('Component-Local Unfold action should be visible for an opaque component');
}
hudBtnUnfold.click();

const p1Restored = cy.getElementById('p1');
if (!p1Restored.inside()) {
  throw new Error('Expected p1 to be restored inside canvas');
}

// 4. Re-fold p1 (passing node per P3)
const resFold2 = foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!resFold2.success) {
  throw new Error('Re-contraction failed: ' + resFold2.reason);
}

const comp2 = cy.nodes('[is_opaque]').first();
if (comp2.length === 0) throw new Error('Re-contracted component not found');

if (comp2.data('label') !== 'CustomFoldedSeq') {
  throw new Error(`Expected re-folded component to retain custom label 'CustomFoldedSeq', but got '${comp2.data('label')}'`);
}
if (comp2.data('custom_name') !== 'CustomFoldedSeq') {
  throw new Error(`Expected re-folded component custom_name 'CustomFoldedSeq', got '${comp2.data('custom_name')}'`);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_renaming_one_component_does_not_affect_adjacent_fold_headless(self):
        """Validates that renaming one component does not bleed onto an adjacent component sharing a boundary place (P5)."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'p0' },
    { id: 'p1', label: 'p1' },
    { id: 'p2', label: 'p2' },
    { id: 'p3', label: 'p3' }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0 },
    { id: 't2', label: 't2', tau: 1.0 },
    { id: 't3', label: 't3', tau: 1.0 }
  ],
  arcs: [
    { source: 'p0', target: 't1' },
    { source: 't1', target: 'p1' },
    { source: 'p1', target: 't2' },
    { source: 't2', target: 'p2' },
    { source: 'p2', target: 't3' },
    { source: 't3', target: 'p3' }
  ]
}"""
        test_logic = """
// 1. Contract p1 into component 1
const res1 = foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!res1.success) throw new Error('Contract p1 failed: ' + res1.reason);
const comp1 = cy.getElementById(res1.node.id());

// 2. Rename component 1 to 'FirstStage'
openInspector(comp1);
inspectorInput.value = 'FirstStage';
inspectorSaveBtn.click();
if (comp1.data('label') !== 'FirstStage') throw new Error('comp1 label mismatch');

// 3. Contract p2 into component 2
const res2 = foldEngine.executeSinglePlaceContraction(cy.getElementById('p2'));
if (!res2.success) throw new Error('Contract p2 failed: ' + res2.reason);
const comp2 = cy.getElementById(res2.node.id());

// Assert comp2 does NOT inherit comp1's custom label
if (comp2.data('label') === 'FirstStage') {
  throw new Error('comp2 should NOT inherit comp1 custom label');
}

// 4. Unfold comp2 and re-fold p2
const resUnfold2 = foldEngine.executeComponentLocalUnfold(comp2);
if (!resUnfold2.success) throw new Error('Unfold comp2 failed');
const resRefold2 = foldEngine.executeSinglePlaceContraction(cy.getElementById('p2'));
if (!resRefold2.success) throw new Error('Re-fold p2 failed');
const comp2Refolded = cy.getElementById(resRefold2.node.id());

if (comp2Refolded.data('label') === 'FirstStage') {
  throw new Error('Re-folded comp2 should NOT have label FirstStage');
}

// 5. Unfold comp1 and re-fold p1 - comp1 MUST retain 'FirstStage'
const resUnfold1 = foldEngine.executeComponentLocalUnfold(comp1);
if (!resUnfold1.success) throw new Error('Unfold comp1 failed');
const resRefold1 = foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!resRefold1.success) throw new Error('Re-fold p1 failed');
const comp1Refolded = cy.getElementById(resRefold1.node.id());

if (comp1Refolded.data('label') !== 'FirstStage') {
  throw new Error(`Expected comp1 re-folded to retain 'FirstStage', got '${comp1Refolded.data('label')}'`);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    # =========================================================================
    # Ticket 42 — Viewer: Client-Side PNML Export
    # =========================================================================

    def test_export_pnml_button_visible_in_toolbar(self):
        """Validates that an 'Export PNML' button is visible in the viewer toolbar across modes (Ticket 42)."""
        # 1. Static no-fold net
        static_net = PetriNet()
        static_net.add_place("p0", "start", initial_tokens=1)
        static_net.add_transition("t0", "run")
        static_html = generate_html(static_net)
        self.assertIn('id="viewer-toolbar"', static_html)
        self.assertIn('id="btn-export-pnml"', static_html)
        self.assertIn('Export PNML', static_html)

        # 2. Fold mode net
        from code2petri.fold import fold_net
        fold_res = fold_net(static_net)
        fold_html = generate_html(fold_res)
        self.assertIn('id="viewer-toolbar"', fold_html)
        self.assertIn('id="btn-export-pnml"', fold_html)
        self.assertIn('Export PNML', fold_html)

        # 3. Composite net
        comp_net = PetriNet()
        comp_net.add_place("p0", "start", initial_tokens=1)
        comp_net.add_transition("t0", "run()")
        comp_net.add_compound(id="compound_worker", label="worker()", function_name="worker", file="worker.py")
        composite_html = generate_html(comp_net)
        self.assertIn('id="viewer-toolbar"', composite_html)
        self.assertIn('id="btn-export-pnml"', composite_html)
        self.assertIn('Export PNML', composite_html)

    def _run_pnml_export_test(self, net_literal, test_logic):
        """Helper to run a Node test script that outputs ___XML_START___...___XML_END___ and parse the PNML XML (S3)."""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

        m = re.search(r'___XML_START___(.*?)___XML_END___', proc.stdout, re.DOTALL)
        self.assertIsNotNone(m, f"Could not extract PNML XML from stdout: {proc.stdout}")
        xml_content = m.group(1).strip()
        root = ET.fromstring(xml_content)
        return root, xml_content, proc

    def test_client_side_pnml_export_unfolded_headless(self):
        """Validates that serializeToPnml emits valid ISO/IEC 15909-2 PNML for an unreduced net."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'start_state', initial_tokens: 1 },
    { id: 'p1', label: 'end_state', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't0', label: 'execute_calc', tau: 2.5, line_number: 42 }
  ],
  arcs: [
    { source: 'p0', target: 't0', weight: 1 },
    { source: 't0', target: 'p1', weight: 1 }
  ]
}"""
        test_logic = """
const xml = serializeToPnml(cy, 'TestPipeline');
console.log('___XML_START___' + xml + '___XML_END___');
console.log('PASS');
"""
        root, xml_content, proc = self._run_pnml_export_test(net_literal, test_logic)
        self.assertTrue(root.tag.endswith("pnml"))

        # Check net type
        net_el = root.find("{http://www.pnml.org/version-2009/grammar/pnml}net")
        self.assertIsNotNone(net_el)
        self.assertEqual(net_el.attrib.get("type"), "http://www.pnml.org/version-2009/grammar/ptnet")

        # Places
        places = [p for p in net_el.iter() if p.tag.endswith("place")]
        self.assertEqual(len(places), 2)
        place_ids = {p.attrib.get("id") for p in places}
        self.assertEqual(place_ids, {"p0", "p1"})

        # p0 should have initialMarking = 1
        p0_el = next(p for p in places if p.attrib.get("id") == "p0")
        init_mark = [el for el in p0_el.iter() if el.tag.endswith("initialMarking")]
        self.assertEqual(len(init_mark), 1)
        self.assertEqual(init_mark[0].find("{http://www.pnml.org/version-2009/grammar/pnml}text").text, "1")

        # p1 should not have initialMarking
        p1_el = next(p for p in places if p.attrib.get("id") == "p1")
        init_mark_p1 = [el for el in p1_el.iter() if el.tag.endswith("initialMarking")]
        self.assertEqual(len(init_mark_p1), 0)

        # Transitions
        transitions = [t for t in net_el.iter() if t.tag.endswith("transition")]
        self.assertEqual(len(transitions), 1)
        t0_el = transitions[0]
        self.assertEqual(t0_el.attrib.get("id"), "t0")
        t0_name = t0_el.find("{http://www.pnml.org/version-2009/grammar/pnml}name")
        self.assertIsNotNone(t0_name)
        self.assertEqual(t0_name.find("{http://www.pnml.org/version-2009/grammar/pnml}text").text, "execute_calc")

        # Arcs
        arcs = [a for a in net_el.iter() if a.tag.endswith("arc")]
        self.assertEqual(len(arcs), 2)
        arc_pairs = {(a.attrib.get("source"), a.attrib.get("target")) for a in arcs}
        self.assertEqual(arc_pairs, {("p0", "t0"), ("t0", "p1")})

    def test_client_side_pnml_export_carries_incomplete_status(self):
        net_literal = """{
  places: [
    { id: 'p_start', label: 'start', initial_tokens: 1 },
    { id: 'p_return', label: 'return' },
    { id: 'p_exception', label: 'exception' }
  ],
  transitions: [
    { id: 't_return', label: 'return', tau: 1 },
    { id: 't_raise', label: 'raise', tau: 1 }
  ],
  arcs: [
    { source: 'p_start', target: 't_return' },
    { source: 't_return', target: 'p_return' },
    { source: 'p_start', target: 't_raise' },
    { source: 't_raise', target: 'p_exception' }
  ]
}"""
        test_logic = """
const xml = serializeToPnml(cy, 'Incomplete', {
  reductionOutcome: 'incomplete', finalSmAvailable: false,
  accumulatedReductionWeight: 22, incompleteReason: 'Two exit places remain.'
});
console.log('___XML_START___' + xml + '___XML_END___');
console.log('PASS');
"""
        root, _, _ = self._run_pnml_export_test(net_literal, test_logic)
        net_el = root.find("{http://www.pnml.org/version-2009/grammar/pnml}net")
        place_ids = {place.attrib.get("id") for place in net_el.iter() if place.tag.endswith("place")}
        self.assertEqual(place_ids, {"p_start", "p_return", "p_exception"})
        properties = {
            prop.attrib.get("name"): prop.attrib.get("value")
            for prop in net_el.iter()
            if prop.tag.endswith("property")
        }
        self.assertEqual(properties["reduction_outcome"], "incomplete")
        self.assertEqual(properties["final_sm_available"], "false")
        self.assertEqual(properties["accumulated_reduction_weight"], "22")
        self.assertEqual(properties["incomplete_reason"], "Two exit places remain.")

    def test_client_side_pnml_export_after_live_fold_reduction_headless(self):
        """Validates that PNML export accurately reflects live fold reductions (Ticket 42)."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'p0', initial_tokens: 1 },
    { id: 'p1', label: 'p1' },
    { id: 'p2', label: 'p2' }
  ],
  transitions: [
    { id: 't0', label: 'step1', tau: 1.0, line_number: 10 },
    { id: 't1', label: 'step2', tau: 2.0, line_number: 20 }
  ],
  arcs: [
    { source: 'p0', target: 't0' },
    { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' },
    { source: 't1', target: 'p2' }
  ]
}"""
        test_logic = """
// 1. Contract p1 (Single-Place Contraction)
const res = foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!res.success) throw new Error('Contraction failed: ' + res.reason);

// 2. Export to PNML
const xml = serializeToPnml(cy, 'FoldedNet');
console.log('___XML_START___' + xml + '___XML_END___');
console.log('PASS');
"""
        root, xml_content, proc = self._run_pnml_export_test(net_literal, test_logic)
        net_el = root.find("{http://www.pnml.org/version-2009/grammar/pnml}net")

        # Places: p1 must be gone; p0 and p2 remain
        places = [p for p in net_el.iter() if p.tag.endswith("place")]
        place_ids = {p.attrib.get("id") for p in places}
        self.assertEqual(place_ids, {"p0", "p2"})

        # Transitions: t0 and t1 must be gone; opaque component c_01 created
        transitions = [t for t in net_el.iter() if t.tag.endswith("transition")]
        self.assertEqual(len(transitions), 1)
        comp_t = transitions[0]
        self.assertEqual(comp_t.attrib.get("id"), "c_01")

        # P4: Unrenamed component node exports on-screen label 'c_01', not internal composite expression
        t_name = comp_t.find("{http://www.pnml.org/version-2009/grammar/pnml}name").find("{http://www.pnml.org/version-2009/grammar/pnml}text").text
        self.assertEqual(t_name, "c_01")

        # P2: Standard PNML by default does not include proprietary toolspecific metadata
        toolspecific = [p for p in comp_t.iter() if p.tag.endswith("toolspecific")]
        self.assertEqual(len(toolspecific), 0)

        # Arcs: p0 -> c_01 and c_01 -> p2
        arcs = [a for a in net_el.iter() if a.tag.endswith("arc")]
        self.assertEqual(len(arcs), 2)
        arc_pairs = {(a.attrib.get("source"), a.attrib.get("target")) for a in arcs}
        self.assertEqual(arc_pairs, {("p0", "c_01"), ("c_01", "p2")})

    def test_client_side_pnml_export_with_renamed_component_node_headless(self):
        """Validates that renamed component nodes export with their user-assigned label, not the auto-generated c_XX ID (Ticket 42)."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'p0', initial_tokens: 1 },
    { id: 'p1', label: 'p1' },
    { id: 'p2', label: 'p2' }
  ],
  transitions: [
    { id: 't0', label: 'step1', tau: 1.0 },
    { id: 't1', label: 'step2', tau: 1.0 }
  ],
  arcs: [
    { source: 'p0', target: 't0' },
    { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' },
    { source: 't1', target: 'p2' }
  ]
}"""
        test_logic = """
// 1. Contract p1
const res = foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!res.success) throw new Error('Contraction failed');
const comp = cy.getElementById(res.node.id());

// 2. Rename component node via inspector
openInspector(comp);
inspectorInput.value = 'UserDefinedProcessStep';
inspectorSaveBtn.click();

if (comp.data('label') !== 'UserDefinedProcessStep') {
  throw new Error('Component rename failed');
}

// 3. Export PNML
const xml = serializeToPnml(cy, 'RenamedExport');
console.log('___XML_START___' + xml + '___XML_END___');
console.log('PASS');
"""
        root, xml_content, proc = self._run_pnml_export_test(net_literal, test_logic)
        net_el = root.find("{http://www.pnml.org/version-2009/grammar/pnml}net")

        transitions = [t for t in net_el.iter() if t.tag.endswith("transition")]
        self.assertEqual(len(transitions), 1)
        t_el = transitions[0]
        self.assertEqual(t_el.attrib.get("id"), "c_01")

        # Name text MUST be the user-assigned label, NOT auto-generated c_01
        name_text = t_el.find("{http://www.pnml.org/version-2009/grammar/pnml}name").find("{http://www.pnml.org/version-2009/grammar/pnml}text").text
        self.assertEqual(name_text, "UserDefinedProcessStep")

    def test_client_side_pnml_export_collapsed_compound_container_headless(self):
        """Validates that a collapsed compound container exports its visible label on screen (Ticket 42, P1)."""
        net_literal = """{
  compounds: [
    { id: 'compound_calculate_tax', function_name: 'calculate_tax', label: 'calculate_tax()' }
  ],
  places: [
    { id: 'p_mid', label: 'mid', initial_tokens: 0, parent: 'compound_calculate_tax' }
  ],
  transitions: [
    { id: 't1', label: 't1', tau: 1.0, parent: 'compound_calculate_tax' },
    { id: 't2', label: 't2', tau: 1.0, parent: 'compound_calculate_tax' }
  ],
  arcs: [
    { source: 't1', target: 'p_mid' },
    { source: 'p_mid', target: 't2' }
  ]
}"""
        test_logic = """
// 1. Contract p_mid which reduces compound into a single collapsed container
const res = foldEngine.executeSinglePlaceContraction(cy.getElementById('p_mid'));
if (!res.success) throw new Error('Contraction failed');
const comp = cy.getElementById('compound_calculate_tax');
if (!comp.hasClass('collapsed-compound')) {
  throw new Error('Expected compound to have collapsed-compound class');
}

// 2. Export PNML
const xml = serializeToPnml(cy, 'CollapsedCompoundExport');
console.log('___XML_START___' + xml + '___XML_END___');
console.log('PASS');
"""
        root, xml_content, proc = self._run_pnml_export_test(net_literal, test_logic)
        net_el = root.find("{http://www.pnml.org/version-2009/grammar/pnml}net")

        # Compound container itself is not an exported Petri net node, only the internal reduced transition is
        transitions = [t for t in net_el.iter() if t.tag.endswith("transition")]
        self.assertEqual(len(transitions), 1)
        comp_t = transitions[0]
        self.assertEqual(comp_t.attrib.get("id"), "c_01")

        # P1: Label must reflect the collapsed compound container's visible label: 'calculate_tax (c_01)'
        name_text = comp_t.find("{http://www.pnml.org/version-2009/grammar/pnml}name").find("{http://www.pnml.org/version-2009/grammar/pnml}text").text
        self.assertEqual(name_text, "calculate_tax (c_01)")

    def test_client_side_pnml_export_triggers_client_side_export_headless(self):
        """Validates that clicking the Export PNML button triggers a client-side .pnml export (Ticket 42, S1)."""
        net_literal = """{
  places: [{ id: 'p0', label: 'p0', initial_tokens: 1 }, { id: 'p1', label: 'p1' }],
  transitions: [{ id: 't0', label: 't0', tau: 1.0 }],
  arcs: [{ source: 'p0', target: 't0' }, { source: 't0', target: 'p1' }]
}"""
        test_logic = """
// Click Export PNML button
btnExportPnml.click();

if (!downloadedFilename) {
  throw new Error('downloadedFilename was not set');
}
if (!downloadedFilename.endsWith('.pnml')) {
  throw new Error('Expected download filename to end with .pnml, got: ' + downloadedFilename);
}
if (!lastCreatedBlob || !lastCreatedBlob.content) {
  throw new Error('No Blob content was generated');
}
if (!lastCreatedBlob.content.includes('<pnml') || !lastCreatedBlob.content.includes('</pnml>')) {
  throw new Error('Blob content is not valid PNML');
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_client_side_pnml_export_valid_prom_grammar(self):
        """Validates that exported PNML satisfies ProM ISO/IEC 15909-2 grammar invariants (Ticket 42)."""
        net_literal = """{
  places: [
    { id: 'p0', label: 'p0', initial_tokens: 1 },
    { id: 'p1', label: 'p1' },
    { id: 'p2', label: 'p2' }
  ],
  transitions: [
    { id: 't0', label: 't0', tau: 1.0 },
    { id: 't1', label: 't1', tau: 1.0 }
  ],
  arcs: [
    { source: 'p0', target: 't0' },
    { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' },
    { source: 't1', target: 'p2' }
  ]
}"""
        test_logic = """
foldEngine.executeSinglePlaceContraction(cy.getElementById('p1'));
const xml = serializeToPnml(cy, 'ProMNet');
console.log('___XML_START___' + xml + '___XML_END___');
console.log('PASS');
"""
        root, xml_content, proc = self._run_pnml_export_test(net_literal, test_logic)

        # Root namespace
        self.assertTrue(root.tag.startswith("{http://www.pnml.org/version-2009/grammar/pnml}"))

        net_el = root.find("{http://www.pnml.org/version-2009/grammar/pnml}net")
        self.assertIsNotNone(net_el)
        self.assertEqual(net_el.attrib.get("type"), "http://www.pnml.org/version-2009/grammar/ptnet")

        page_el = net_el.find("{http://www.pnml.org/version-2009/grammar/pnml}page")
        self.assertIsNotNone(page_el)

        # Check bipartite constraint: Arcs must connect Place <-> Transition only
        place_ids = {p.attrib.get("id") for p in page_el.findall("{http://www.pnml.org/version-2009/grammar/pnml}place")}
        trans_ids = {t.attrib.get("id") for t in page_el.findall("{http://www.pnml.org/version-2009/grammar/pnml}transition")}

        # Ensure no overlap between place and transition IDs
        self.assertEqual(len(place_ids.intersection(trans_ids)), 0)

        for arc in page_el.findall("{http://www.pnml.org/version-2009/grammar/pnml}arc"):
            src = arc.attrib.get("source")
            tgt = arc.attrib.get("target")
            is_p_to_t = (src in place_ids and tgt in trans_ids)
            is_t_to_p = (src in trans_ids and tgt in place_ids)
            self.assertTrue(is_p_to_t or is_t_to_p, f"Arc {src} -> {tgt} violates bipartite Petri net property")

    # =========================================================================
    # Ticket 48 — Save Session as a Fold State Snapshot
    # =========================================================================

    def test_exception_opacity_session_round_trip_and_invalid_value(self):
        """Open Session keeps the opacity preference and rejects malformed values."""
        script = r"""
const { parseFoldStateSnapshot, serializeFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const saved = {
  schemaVersion: 1, snapshotType: 'code2petri-fold-state', elements: [],
  engine: { stepCounter: 0, cfg: {}, rememberedCustomNames: [] },
  viewport: { zoom: 1, pan: { x: 0, y: 0 } },
  document: { title: 'example', sourceFile: '/src/example.py', filename: 'example.py',
    functionName: '(global)', mode: 'no-fold', originalNet: { places: [], transitions: [], arcs: [] },
    compounds: [], foldSteps: [], calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 } }
};
const old = parseFoldStateSnapshot(saved);
if (old.document.exceptionOpacity !== 1) throw new Error('Legacy session must show exceptions');
old.document.exceptionOpacity = 0.7;
const cy = { elements: () => ({ jsons: () => old.elements }), zoom: () => old.viewport.zoom, pan: () => old.viewport.pan };
const engine = { stepCounter: old.engine.stepCounter, cfg: old.engine.cfg, rememberedCustomNames: new Map(old.engine.rememberedCustomNames) };
const reopened = parseFoldStateSnapshot(serializeFoldStateSnapshot({ cy, engine, document: old.document }));
if (reopened.document.exceptionOpacity !== 0.7) throw new Error('Dimmed preference did not survive save/open');
const invalidBoundary = JSON.parse(JSON.stringify(saved));
invalidBoundary.elements.push({ group: 'nodes', data: { id: 'p0', type: 'Place', metadata: { boundary_role: 'ordinary_end' } }, classes: 'place' });
try { parseFoldStateSnapshot(invalidBoundary); throw new Error('accepted invalid boundary role'); }
catch (error) {
  if (!String(error.message).includes('boundary_role')) throw error;
}
const invalidAlternative = JSON.parse(JSON.stringify(saved));
invalidAlternative.elements.push({ group: 'nodes', data: { id: 't1', type: 'Transition', metadata: { exception_alternative: true, exception_alternative_of: 42 } }, classes: 'transition' });
try { parseFoldStateSnapshot(invalidAlternative); throw new Error('accepted invalid exception owner'); }
catch (error) {
  if (!String(error.message).includes('exception_alternative')) throw error;
}
const conflictingAlternative = JSON.parse(JSON.stringify(saved));
conflictingAlternative.elements.push({ group: 'nodes', data: { id: 't1', type: 'Transition', exception_alternative: true, exception_alternative_of: 't2', metadata: { exception_alternative: true, exception_alternative_of: 't3' } }, classes: 'transition' });
try { parseFoldStateSnapshot(conflictingAlternative); throw new Error('accepted contradictory exception owners'); }
catch (error) {
  if (!String(error.message).includes('exception_alternative')) throw error;
}
const invalidTypedExit = JSON.parse(JSON.stringify(saved));
invalidTypedExit.elements.push({ group: 'nodes', data: { id: 't1', type: 'Transition', metadata: { boundary_exit: { scope: 'wrong', role: 'guessed' } } }, classes: 'transition' });
try { parseFoldStateSnapshot(invalidTypedExit); throw new Error('accepted invalid typed exit'); }
catch (error) {
  if (!String(error.message).includes('boundary_exit')) throw error;
}
for (const value of [null, 0, 0.8, '0.7', true]) {
  const invalid = JSON.parse(JSON.stringify(saved));
  invalid.document.exceptionOpacity = value;
  try { parseFoldStateSnapshot(invalid); throw new Error('accepted invalid preference'); }
  catch (error) {
    if (!String(error.message).includes('document.exceptionOpacity')) throw error;
  }
}
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('PASS', proc.stdout)

    def test_save_session_button_visible_in_generated_viewer(self):
        """The generated offline viewer exposes Save Session in every viewer mode."""
        net = PetriNet()
        net.add_place("p0", "start", initial_tokens=1)
        net.add_transition("t0", "run")

        html_content = generate_html(net, title="Order Flow")

        self.assertIn('id="btn-save-session"', html_content)
        self.assertIn('Save Session', html_content)
        self.assertIn("btnSaveSession.addEventListener('click'", html_content)

    def test_fold_state_snapshot_download_preserves_live_and_restoration_state(self):
        """Saving after fold/rename/unfold captures resumable state without mutating the viewer."""
        script = r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { LiveFoldReductionEngine } = require('./code2petri/viewer/engine/reduction_engine.js');
const { serializeFoldStateSnapshot, downloadFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');

const cy = cytoscape({ elements: [
  { group: 'nodes', data: { id: 'p0', type: 'Place' }, classes: 'place', position: { x: 0, y: 0 } },
  { group: 'nodes', data: { id: 'p1', type: 'Place' }, classes: 'place', position: { x: 100, y: 20 } },
  { group: 'nodes', data: { id: 'p2', type: 'Place' }, classes: 'place', position: { x: 200, y: 40 } },
  { group: 'nodes', data: { id: 'p3', type: 'Place' }, classes: 'place', position: { x: 300, y: 60 } },
  { group: 'nodes', data: { id: 't0', type: 'Transition', tau: 1 }, classes: 'transition' },
  { group: 'nodes', data: { id: 't1', type: 'Transition', tau: 1 }, classes: 'transition' },
  { group: 'nodes', data: { id: 't2', type: 'Transition', tau: 1 }, classes: 'transition' },
  { group: 'edges', data: { id: 'a0', source: 'p0', target: 't0' } },
  { group: 'edges', data: { id: 'a1', source: 't0', target: 'p1' } },
  { group: 'edges', data: { id: 'a2', source: 'p1', target: 't1' } },
  { group: 'edges', data: { id: 'a3', source: 't1', target: 'p2' } },
  { group: 'edges', data: { id: 'a4', source: 'p2', target: 't2' } },
  { group: 'edges', data: { id: 'a5', source: 't2', target: 'p3' } }
] });
const engine = new LiveFoldReductionEngine(cy, { choice: 1.25, loop: 4.5 });

const first = engine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!first.success) throw new Error('first fold failed: ' + first.reason);
engine.renameNode(first.node, 'Validate Order');
const unfolded = engine.executeComponentLocalUnfold(first.node);
if (!unfolded.success) throw new Error('unfold failed: ' + unfolded.reason);
const second = engine.executeSinglePlaceContraction(cy.getElementById('p1'));
if (!second.success) throw new Error('second fold failed: ' + second.reason);
const third = engine.executeSinglePlaceContraction(cy.getElementById('p2'));
if (!third.success) throw new Error('nested fold failed: ' + third.reason);

const liveComponent = third.node;
liveComponent.position({ x: 412.5, y: 207.25 });
liveComponent.select();
cy.add({
  group: 'nodes',
  data: {
    id: 'compound_checkout', label: 'checkout()', function_name: 'checkout',
    is_compound: true, is_collapsed_compound: true, collapsed_opaque_id: liveComponent.id()
  },
  classes: 'compound collapsed-compound',
  position: { x: 360, y: 160 }
});
cy.zoom(1.75);
cy.pan({ x: 83, y: -41 });

const documentContext = {
  title: 'Order Flow', sourceFile: '/src/orders.py', filename: 'orders.py',
  functionName: 'process_order', mode: 'composite',
  returnMetadata: {
    function_name: 'process_order', source_file: '/src/orders.py', qualified_name: 'process_order',
    definition_location: { line: 4, column: 0 }, analysis_status: 'complete', declared: null,
    inferred: [{ expression: 'a:b', type: 'str', provenance: 'direct_literal', role: 'call_result',
      source_location: { line: 5, column: 4 }, expression_location: { line: 5, column: 11 },
      evidence: [{ expression: 'x = "a:b"', type: 'str', provenance: 'local_assignment',
        source_location: { line: 4, column: 2 } }] }]
  },
  originalNet: { places: [{ id: 'p0' }], transitions: [{ id: 't0' }], arcs: [] },
  compounds: [{ id: 'compound_process_order', function_name: 'process_order' }],
  foldSteps: [{ component_type: 'Sequence' }], finalSm: 9.5, fullyReducible: true,
  calleeNets: { helper: { places: [], transitions: [], arcs: [] } },
  expandedNodes: [['call_helper', { calleeName: 'helper' }]],
  playback: { currentStep: 1, totalSteps: 1 }
};

const graphBefore = JSON.stringify(cy.elements().jsons());
const viewportBefore = { zoom: cy.zoom(), pan: Object.assign({}, cy.pan()) };
const selectedBefore = cy.$(':selected').map(n => n.id());
const snapshot = serializeFoldStateSnapshot({ cy, engine, document: documentContext });

if (snapshot.schemaVersion !== 1 || snapshot.snapshotType !== 'code2petri-fold-state') throw new Error('wrong schema identity');
if (snapshot.engine.stepCounter !== 3) throw new Error('step counter not retained');
if (snapshot.engine.cfg.choice !== 1.25 || snapshot.engine.cfg.loop !== 4.5) throw new Error('Fold Config not retained');
if (!snapshot.engine.rememberedCustomNames.some(entry => entry[1] === 'Validate Order')) throw new Error('remembered name missing');
if (snapshot.viewport.zoom !== 1.75 || snapshot.viewport.pan.x !== 83 || snapshot.viewport.pan.y !== -41) throw new Error('viewport missing');
if (snapshot.document.functionName !== 'process_order' || snapshot.document.sourceFile !== '/src/orders.py') throw new Error('identity missing');
if (!snapshot.document.returnMetadata || snapshot.document.returnMetadata.inferred[0].expression !== 'a:b' ||
    snapshot.document.returnMetadata.inferred[0].expression_location.column !== 11 ||
    snapshot.document.returnMetadata.inferred[0].evidence[0].expression !== 'x = "a:b"') {
  throw new Error('separate return expression evidence missing');
}
if (!snapshot.document.originalNet || !snapshot.document.calleeNets.helper || snapshot.document.playback.currentStep !== 1) throw new Error('context missing');
const savedLive = snapshot.elements.find(el => el.group === 'nodes' && el.data.id === liveComponent.id());
if (!savedLive) throw new Error('live component missing');
if (savedLive.position.x !== 412.5 || savedLive.position.y !== 207.25) throw new Error('position missing');
if (typeof savedLive.data.tau !== 'number' || typeof savedLive.data.omega !== 'number') throw new Error('weights or penalties missing');
if (!savedLive.data.consumedSubnet || !savedLive.data.consumedSubnet.nodes.some(n => n.data && n.data.consumedSubnet)) {
  throw new Error('nested consumed subnet missing');
}
const savedCompound = snapshot.elements.find(el => el.group === 'nodes' && el.data.id === 'compound_checkout');
if (!savedCompound || !savedCompound.classes.includes('collapsed-compound') || !savedCompound.data.is_collapsed_compound) {
  throw new Error('Collapsed Compound State missing');
}
if (JSON.stringify(cy.elements().jsons()) !== graphBefore) throw new Error('saving mutated graph');
if (cy.zoom() !== viewportBefore.zoom || cy.pan().x !== viewportBefore.pan.x || cy.pan().y !== viewportBefore.pan.y) throw new Error('saving mutated viewport');
if (JSON.stringify(cy.$(':selected').map(n => n.id())) !== JSON.stringify(selectedBefore)) throw new Error('saving mutated selection');

let blob = null;
let filename = null;
global.Blob = function(parts, options) { this.content = parts.join(''); this.type = options.type; blob = this; };
const download = downloadFoldStateSnapshot({
  cy, engine, document: documentContext,
  htmlFilename: '/reports/Generated Diagram.html',
  downloadBlob: function(createdBlob, createdFilename) { blob = createdBlob; filename = createdFilename; }
});
const parsed = JSON.parse(download.json);
if (filename !== 'Generated Diagram_session_save.json') throw new Error('wrong filename: ' + filename);
if (!blob || blob.type !== 'application/json;charset=utf-8') throw new Error('wrong Blob type');
if (parsed.elements.length !== snapshot.elements.length) throw new Error('download payload differs');
if (download.json.includes('CLIENT-SIDE APPLICATION LOGIC') || download.json.includes('<script')) throw new Error('viewer code leaked');
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_python_root_return_metadata_is_embedded_and_saved(self):
        """The production Python-to-viewer path carries return evidence into sessions."""
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "returns.py")
            html_path = os.path.join(temp_dir, "returns.html")
            with open(source_path, "w", encoding="utf-8") as source_file:
                source_file.write("def answer() -> 'Unknown':\n    value = 1\n    return f'item:{value}'\n")
            result = code2petri(
                source_path, output_file=html_path, target_function="answer", fold=True
            )
            with open(html_path, encoding="utf-8") as html_file:
                html_content = html_file.read()

        embedded = _extract_embedded_data(html_content)
        metadata = embedded["document"]["return_metadata"]
        self.assertEqual(metadata["declared"]["expression"], "'Unknown'")
        self.assertEqual(metadata["inferred"][0]["type"], "str")
        self.assertEqual(metadata["inferred"][0]["expression"], "f'item:{value}'")
        self.assertEqual(metadata["inferred"][0]["source_location"]["line"], 3)
        self.assertEqual(metadata["inferred"][0]["evidence"][0]["expression"], "value = 1")
        self.assertEqual(result.initial_net.to_dict()["return_metadata"], metadata)
        self.assertIn("info-return-metadata", html_content)
        self.assertIn("Declared:", html_content)
        self.assertIn("Observed return expression: ') + evidence.expression", html_content)

    def test_python_generator_roles_are_embedded_and_cloned_with_the_folded_net(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "generator.py")
            html_path = os.path.join(temp_dir, "generator.html")
            with open(source_path, "w", encoding="utf-8") as source_file:
                source_file.write(
                    "from typing import Generator\n"
                    "def values() -> Generator[int, None, str]:\n"
                    "    yield 1\n"
                    "    return 'done'\n"
                )
            result = code2petri(source_path, output_file=html_path, target_function="values", fold=True)
            with open(html_path, encoding="utf-8") as html_file:
                embedded = _extract_embedded_data(html_file.read())

        metadata = embedded["document"]["return_metadata"]
        self.assertEqual(metadata["function_kind"], "generator")
        self.assertEqual(metadata["roles"]["yielded"]["inferred_types"], ["int"])
        self.assertEqual(metadata["roles"]["completion"]["inferred_types"], ["str"])
        self.assertEqual(result.initial_net.to_dict()["return_metadata"], metadata)
        self.assertEqual(result.initial_net.clone().to_dict()["return_metadata"], metadata)

    def test_javascript_generator_roles_are_embedded_and_saved_with_the_folded_net(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "generator.js")
            html_path = os.path.join(temp_dir, "generator.html")
            with open(source_path, "w", encoding="utf-8") as source_file:
                source_file.write(
                    "/** @yields {string} */\n"
                    "function* values() { yield 'item'; return 1; }\n"
                )
            result = code2petri(source_path, output_file=html_path, target_function="values", fold=True)
            with open(html_path, encoding="utf-8") as html_file:
                html_content = html_file.read()
            embedded = _extract_embedded_data(html_content)

        metadata = embedded["document"]["return_metadata"]
        self.assertEqual(metadata["function_kind"], "generator")
        self.assertEqual(metadata["roles"]["yielded"]["inferred_types"], ["string"])
        self.assertEqual(metadata["roles"]["completion"]["inferred_types"], ["number"])
        self.assertEqual(result.initial_net.to_dict()["return_metadata"], metadata)
        self.assertIn("Yielded items", html_content)
        self.assertIn("Completion value", html_content)

    def test_python_partial_return_coverage_is_embedded_with_separate_observations(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "partial.py")
            html_path = os.path.join(temp_dir, "partial.html")
            with open(source_path, "w", encoding="utf-8") as source_file:
                source_file.write(
                    "def answer(flag):\n"
                    "    if flag:\n"
                    "        return 1\n"
                    "    else:\n"
                    "        return missing()\n"
                )
            result = code2petri(source_path, output_file=html_path, target_function="answer", fold=True)
            with open(html_path, encoding="utf-8") as html_file:
                html_content = html_file.read()
        metadata = _extract_embedded_data(html_content)["document"]["return_metadata"]
        self.assertEqual(metadata["analysis_status"], "unknown")
        self.assertEqual(metadata["inferred_types"], [])
        self.assertEqual(metadata["observed_types"], ["int"])
        self.assertEqual(metadata["observed"][0]["expression"], "1")
        self.assertEqual(result.initial_net.to_dict()["return_metadata"], metadata)
        self.assertIn("Observed types (partial)", html_content)

    def test_python_global_return_metadata_is_not_applicable_in_viewer_data(self):
        """Global synthetic wrappers keep a distinct not-applicable analysis status."""
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "module.py")
            html_path = os.path.join(temp_dir, "module.html")
            with open(source_path, "w", encoding="utf-8") as source_file:
                source_file.write("print('hello')\n")
            code2petri(source_path, output_file=html_path, target_function="(global)", fold=True)
            with open(html_path, encoding="utf-8") as html_file:
                html_content = html_file.read()
        metadata = _extract_embedded_data(html_content)["document"]["return_metadata"]
        self.assertEqual(metadata["analysis_status"], "not_applicable")
        self.assertEqual(metadata["function_name"], "Global Scope")

    def test_javascript_root_return_metadata_is_embedded_and_saved(self):
        """The production JavaScript-to-viewer path retains JSDoc and direct return evidence."""
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "returns.js")
            html_path = os.path.join(temp_dir, "returns.html")
            with open(source_path, "w", encoding="utf-8") as source_file:
                source_file.write("/** @returns {Mystery<Thing>} documented */\nfunction answer() { const value = 1; return `item:${value}`; }\n")
            result = code2petri(
                source_path, output_file=html_path, target_function="answer", fold=True
            )
            with open(html_path, encoding="utf-8") as html_file:
                html_content = html_file.read()

        metadata = _extract_embedded_data(html_content)["document"]["return_metadata"]
        self.assertEqual(metadata["declared"]["expression"], "Mystery<Thing>")
        self.assertEqual(metadata["declared"]["provenance"], "jsdoc")
        self.assertEqual(metadata["inferred"][0]["expression"], "`item:${value}`")
        self.assertEqual(metadata["inferred"][0]["type"], "string")
        self.assertEqual(metadata["inferred"][0]["source_location"]["line"], 2)
        self.assertEqual(metadata["inferred"][0]["evidence"][0]["expression"], "const value = 1;")
        self.assertEqual(result.initial_net.to_dict()["return_metadata"], metadata)
        self.assertIn("Declared:", html_content)

    def test_called_function_return_metadata_is_referenced_by_call_transition_in_viewer(self):
        """The production HTML path gives resolved calls a stable shared return record."""
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "called.py")
            html_path = os.path.join(temp_dir, "called.html")
            composite_path = os.path.join(temp_dir, "called-composite.html")
            with open(source_path, "w", encoding="utf-8") as source_file:
                source_file.write(
                    "def answer() -> 'Answer':\n"
                    "    return 'x:y'\n"
                    "\n"
                    "def caller():\n"
                    "    answer()\n"
                )
            result = code2petri(
                source_path, output_file=html_path, target_function="caller", fold=True
            )
            composite_result = code2petri(
                source_path, output_file=composite_path, target_function="caller",
                context=[source_path], fold=False,
            )
            with open(html_path, encoding="utf-8") as html_file:
                html_content = html_file.read()
            with open(composite_path, encoding="utf-8") as html_file:
                composite_html = html_file.read()

        embedded = _extract_embedded_data(html_content)
        viewer_net = embedded["initial_net"]
        call_transition = next(
            transition for transition in viewer_net["transitions"]
            if transition.get("metadata", {}).get("resolved_to") == "answer"
        )
        function_ref = call_transition["metadata"]["function_ref"]
        record = viewer_net["function_metadata_registry"][function_ref]
        self.assertEqual(record["qualified_name"], "answer")
        self.assertEqual(record["source_file"], os.path.abspath(source_path))
        self.assertEqual(record["declared"]["expression"], "'Answer'")
        self.assertEqual(record["inferred"][0]["expression"], "'x:y'")
        self.assertEqual(result.initial_net.to_dict()["function_metadata_registry"],
                         viewer_net["function_metadata_registry"])
        self.assertIn('id="inspector-function-return-content"', html_content)
        self.assertIn("Inferred type at this return:", html_content)
        self.assertIn("functionRef = node.data('function_ref')", html_content)
        net_to_elements = _extract_template_net_to_elements()
        node_script = f"""
let payload = {{}};
let calleeNetsMap = {{}};
let expandedNodes = new Map();
function findBoundaryPlaces() {{ return {{ sourcePlaceId: null, sinkPlaceId: null }}; }}
{net_to_elements}
const elements = netToElements({json.dumps(viewer_net)});
const callNode = elements.find(element => element.group === 'nodes' && element.data.id === {json.dumps(call_transition['id'])});
if (!callNode || callNode.data.function_ref !== {json.dumps(function_ref)}) throw new Error('call node lost its function reference');
console.log('PASS');
"""
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

        composite_data = _extract_embedded_data(composite_html)
        composite_net = composite_data["composite_net"]
        compound = next(item for item in composite_net["compounds"] if item["function_name"] == "answer")
        self.assertEqual(compound["function_ref"], function_ref)
        composite_elements_script = f"""
let payload = {{}};
let calleeNetsMap = {{}};
let expandedNodes = new Map();
function findBoundaryPlaces() {{ return {{ sourcePlaceId: null, sinkPlaceId: null }}; }}
{net_to_elements}
const elements = netToElements({json.dumps(composite_net)});
const functionNode = elements.find(element => element.group === 'nodes' && element.data.id === {json.dumps(compound['id'])});
if (!functionNode || functionNode.data.function_ref !== {json.dumps(function_ref)}) throw new Error('function compound lost its return reference');
console.log('PASS');
"""
        proc = _run_node_script(composite_elements_script)
        self.assertEqual(proc.returncode, 0, f"Composite Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_javascript_assigned_functions_keep_owner_jsdoc_and_expression_text(self):
        """JSDoc attaches only to its declaration and unknown expressions keep their source text."""
        source = '''/** @returns {WrongOwner} */
const ignored = 0;

/** @return {Alias<Item>} */
const expressionArrow = () => ({ value: "x:y" });

/** @returns {DocType} */
const blockArrow = () => { return; };

/** @returns {FunctionType} */
const functionValue = function () { return "ok"; };

/** @returns {Alias<Item>} */
const literalArrow = () => 42;

/** @returns {unknown} */
function unknownDocumented() { return compute({ a: 1 }); }

function nullResult() { return null; }

function fallsThrough() { const value = 1; }

/** @returns {Promise<number>} */
async function asyncValue() { return 1; }

/** @returns {number} */
function* generatorValue() { return 2; }

class Box {
  /** @returns {MethodType} */
  value() { return 3; }
}

function outer() { function nested() { return false; } return "outer"; }
'''
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "assigned.js")
            with open(source_path, "w", encoding="utf-8") as source_file:
                source_file.write(source)
            for target, declared, inferred_expression, inferred_type, status in [
                ("expressionArrow", "Alias<Item>", '{ value: "x:y" }', "object", "complete"),
                ("blockArrow", "DocType", "undefined", "undefined", "complete"),
                ("functionValue", "FunctionType", '"ok"', "string", "complete"),
                ("literalArrow", "Alias<Item>", "42", "number", "complete"),
                ("unknownDocumented", "unknown", "compute({ a: 1 })", "unknown", "unknown"),
                ("nullResult", None, "null", "null", "complete"),
                ("fallsThrough", None, "implicit fall-through", "undefined", "complete"),
                ("Box.value", "MethodType", "3", "number", "complete"),
                ("outer", None, '"outer"', "string", "complete"),
            ]:
                html_path = os.path.join(temp_dir, target.replace(".", "_") + ".html")
                result = code2petri(source_path, output_file=html_path, target_function=target)
                with open(html_path, encoding="utf-8") as html_file:
                    metadata = _extract_embedded_data(html_file.read())["document"]["return_metadata"]
                actual_declared = metadata["declared"]
                self.assertEqual(None if actual_declared is None else actual_declared["expression"], declared)
                self.assertEqual(metadata["analysis_status"], status)
                self.assertEqual(metadata["inferred"][0]["expression"], inferred_expression)
                self.assertEqual(metadata["inferred"][0]["type"], inferred_type)
                self.assertEqual(result.initial_net.to_dict()["return_metadata"], metadata)

            global_html = os.path.join(temp_dir, "global.html")
            global_result = code2petri(source_path, output_file=global_html, target_function="(global)")
            with open(global_html, encoding="utf-8") as html_file:
                global_metadata = _extract_embedded_data(html_file.read())["document"]["return_metadata"]
            self.assertEqual(global_metadata["function_name"], "Global Scope")
            self.assertEqual(global_metadata["analysis_status"], "not_applicable")
            self.assertEqual(global_result.to_dict()["return_metadata"], global_metadata)

            for target, declared in [("asyncValue", "Promise<number>"), ("generatorValue", "number")]:
                html_path = os.path.join(temp_dir, target + ".html")
                result = code2petri(source_path, output_file=html_path, target_function=target)
                with open(html_path, encoding="utf-8") as html_file:
                    metadata = _extract_embedded_data(html_file.read())["document"]["return_metadata"]
                declaration = metadata["declared"]
                if target == "asyncValue":
                    declaration = metadata["roles"]["immediate"]["declared"]
                    self.assertEqual(metadata["roles"]["awaited"]["declared"]["expression"], "number")
                self.assertEqual(declaration["expression"], declared)
                self.assertEqual(metadata["analysis_status"], "unknown")
                self.assertEqual(metadata["inferred"], [])
                self.assertEqual(result.initial_net.to_dict()["return_metadata"], metadata)


    _SIMPLE_SEQUENCE_NET_LITERAL = """{
  places: [
    { id: 'p0', label: 'p0' },
    { id: 'p1', label: 'p1' },
    { id: 'p2', label: 'p2' }
  ],
  transitions: [
    { id: 't0', label: 't0', tau: 1.0 },
    { id: 't1', label: 't1', tau: 1.0 }
  ],
  arcs: [
    { source: 'p0', target: 't0' },
    { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' },
    { source: 't1', target: 'p2' }
  ]
}"""

    def test_template_min_zoom_allows_deep_zoom_out(self):
        """Validates that template.html configures minZoom <= 0.001 to allow seeing large nets in full."""
        html = _read_template_html()
        m = re.search(r'minZoom:\s*([0-9.]+)', html)
        self.assertIsNotNone(m, "minZoom setting not found in template.html")
        min_zoom = float(m.group(1))
        self.assertLessEqual(min_zoom, 0.001, f"Expected minZoom <= 0.001 for large graphs, got {min_zoom}")

    def test_large_net_autofit_zooms_below_point_two_without_clamping_headless(self):
        """Validates that opening a large net allows cy.fit() on initial load to zoom below 0.2 without clamping (Ticket 44)."""
        node_script = """
const Module = require('module');
const originalRequire = Module.prototype.require;
const dagre = require('./code2petri/viewer/vendor/dagre.min.js');
Module.prototype.require = function(path) {
  if (path === 'dagre') return dagre;
  return originalRequire.apply(this, arguments);
};

const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const cytoscapeDagre = require('./code2petri/viewer/vendor/cytoscape-dagre.js');
cytoscape.use(cytoscapeDagre);

// Construct a long sequential pipeline of 100 places and transitions
const elements = [];
for (let i = 0; i < 100; i++) {
  elements.push({ group: 'nodes', data: { id: 'p' + i }, classes: 'place' });
  elements.push({ group: 'nodes', data: { id: 't' + i }, classes: 'transition' });
  elements.push({ group: 'edges', data: { id: 'e_pt_' + i, source: 'p' + i, target: 't' + i } });
  if (i > 0) {
    elements.push({ group: 'edges', data: { id: 'e_tp_' + i, source: 't' + (i - 1), target: 'p' + i } });
  }
}

const cy = cytoscape({
  elements: elements,
  minZoom: 0.001,
  maxZoom: 3.5
});

cy.layout({
  name: 'dagre',
  rankDir: 'TB',
  nodeDimensionsIncludeLabels: true,
  spacingFactor: 1.15,
  rankSep: 40,
  nodeSep: 35,
  padding: 30
}).run();

cy.fit(null, 30);

const fittedZoom = cy.zoom();
if (fittedZoom >= 0.2) {
  throw new Error(`Expected large graph fitted zoom to be < 0.2, got ${fittedZoom}`);
}
if (fittedZoom < 0.001) {
  throw new Error(`Fitted zoom fell below minZoom (0.001): ${fittedZoom}`);
}

console.log('PASS: ' + fittedZoom);
"""
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS:", proc.stdout)

    def test_handle_fold_reduction_preserves_camera_viewport(self):
        """Validates that handleFoldReduction preserves camera zoom and anchors the component node to clicked place screen pos."""
        test_logic = """
cy.zoom(1.85);
cy.pan({ x: 120, y: -75 });
const initialZoom = cy.zoom();
const initialPan = Object.assign({}, cy.pan());

const p1 = cy.getElementById('p1');
const p1PosBefore = Object.assign({}, p1.position());

const foldSuccess = handleFoldReduction(p1, 'sequence');
if (!foldSuccess) throw new Error('handleFoldReduction failed');

const postZoom = cy.zoom();
const postPan = cy.pan();
if (Math.abs(postZoom - initialZoom) > 1e-4) {
  throw new Error(`Expected zoom to be preserved (${initialZoom}), got ${postZoom}`);
}

const c01 = cy.getElementById('c_01');
if (!c01 || c01.length === 0) throw new Error('Could not find folded component c_01');
const c01Pos = c01.position();

// Screen position invariance: screenPos = nodePos * zoom + pan
const p1ScreenX = p1PosBefore.x * initialZoom + initialPan.x;
const p1ScreenY = p1PosBefore.y * initialZoom + initialPan.y;
const c01ScreenX = c01Pos.x * postZoom + postPan.x;
const c01ScreenY = c01Pos.y * postZoom + postPan.y;

if (Math.abs(c01ScreenX - p1ScreenX) > 1.0) {
  throw new Error(`Screen X position anchor shifted: expected ${p1ScreenX}, got ${c01ScreenX}`);
}
if (Math.abs(c01ScreenY - p1ScreenY) > 1.0) {
  throw new Error(`Screen Y position anchor shifted: expected ${p1ScreenY}, got ${c01ScreenY}`);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self._SIMPLE_SEQUENCE_NET_LITERAL, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_handle_right_click_unfold_preserves_camera_viewport(self):
        """Validates that handleRightClickUnfold preserves both camera zoom and pan without resetting to fit default."""
        test_logic = """
cy.zoom(2.15);
cy.pan({ x: 60, y: -120 });
const initialZoom = cy.zoom();
const initialPan = Object.assign({}, cy.pan());

const p1 = cy.getElementById('p1');
handleFoldReduction(p1, 'sequence');
const comp = cy.getElementById('c_01');
if (!comp || comp.length === 0) throw new Error('Could not find folded component c_01');

const unfoldSuccess = handleRightClickUnfold(comp);
if (!unfoldSuccess) throw new Error('handleRightClickUnfold failed');

const postZoom = cy.zoom();
const postPan = cy.pan();
if (Math.abs(postZoom - initialZoom) > 1e-4) {
  throw new Error(`Expected zoom to be preserved on unfold (${initialZoom}), got ${postZoom}`);
}
if (Math.abs(postPan.x - initialPan.x) > 1e-4 || Math.abs(postPan.y - initialPan.y) > 1e-4) {
  throw new Error(`Expected pan to be preserved on unfold (${JSON.stringify(initialPan)}), got ${JSON.stringify(postPan)}`);
}

console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(self._SIMPLE_SEQUENCE_NET_LITERAL, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)



class TestCalledFunctionChoiceBoundary(unittest.TestCase):
    @staticmethod
    def _boundary_net(direction, transitions_override=None):
        transitions_override = transitions_override or ""
        if direction == 'split':
            return """{
  compounds: [
    { id: 'caller', label: 'caller()' },
    { id: 'fn', label: 'called()', function_name: 'called', parent: 'caller' }
  ],
  places: [
    { id: 'p_entry', parent: 'caller', label: 'entry', initial_tokens: 1 },
    { id: 'p_trigger', parent: 'fn', label: 'split' },
    { id: 'p_exit', parent: 'caller', label: 'exit' },
    { id: 'p_after', parent: 'caller', label: 'after' }
  ],
  transitions: [
    { id: 't_before', parent: 'fn', label: 'before()' },
    { id: 't1', parent: 'fn', label: 'left()' },
    { id: 't2', parent: 'fn', label: 'right()' },
    { id: 't_unrelated', parent: 'caller', label: 'unrelated()' }
    %s
  ],
  arcs: [
    { source: 'p_entry', target: 't_before' }, { source: 't_before', target: 'p_trigger' },
    { source: 'p_trigger', target: 't1' }, { source: 't1', target: 'p_exit' },
    { source: 'p_trigger', target: 't2' }, { source: 't2', target: 'p_exit' },
    { source: 'p_exit', target: 't_unrelated' }, { source: 't_unrelated', target: 'p_after' }
  ]
}""" % transitions_override
        return """{
  compounds: [
    { id: 'caller', label: 'caller()' },
    { id: 'fn', label: 'called()', function_name: 'called', parent: 'caller' }
  ],
  places: [
    { id: 'p_entry', parent: 'caller', label: 'entry', initial_tokens: 1 },
    { id: 'p_trigger', parent: 'fn', label: 'merge' },
    { id: 'p_exit', parent: 'caller', label: 'exit' },
    { id: 'p_after', parent: 'caller', label: 'after' }
  ],
  transitions: [
    { id: 't1', parent: 'fn', label: 'left()' },
    { id: 't2', parent: 'fn', label: 'right()' },
    { id: 't_after', parent: 'fn', label: 'after()' },
    { id: 't_unrelated', parent: 'caller', label: 'unrelated()' }
    %s
  ],
  arcs: [
    { source: 'p_entry', target: 't1' }, { source: 't1', target: 'p_trigger' },
    { source: 'p_entry', target: 't2' }, { source: 't2', target: 'p_trigger' },
    { source: 'p_trigger', target: 't_after' }, { source: 't_after', target: 'p_exit' },
    { source: 'p_exit', target: 't_unrelated' }, { source: 't_unrelated', target: 'p_after' }
  ]
}""" % transitions_override

    def test_internal_split_and_merge_places_fold_through_individual_trigger(self):
        for direction in ('split', 'merge'):
            with self.subTest(direction=direction):
                test_logic = """
const trigger = cy.getElementById('p_trigger');
if (!trigger.hasClass('contractible-choice')) throw new Error('shared-boundary trigger was not highlighted');
cy.zoom(1.4);
cy.pan({ x: 27, y: -13 });
trigger.emit('tap');
hudBtnFoldPlace.click();
if (cy.getElementById('t1').length || cy.getElementById('t2').length) throw new Error('Choice transitions were not folded');
if (!cy.getElementById('p_entry').length || !cy.getElementById('p_exit').length) throw new Error('Caller boundaries were consumed');
if (cy.getElementById('p_entry').data('initial_tokens') !== 1) throw new Error('Caller boundary tokens changed');
if (!cy.getElementById('t_unrelated').length || !cy.getElementById('p_after').length) throw new Error('Unrelated caller path was consumed');
const component = cy.getElementById('c_01');
if (!component.length || component.data('parent') !== 'fn') throw new Error('Choice component lost function containment');
if (cy.zoom() !== 1.4 || cy.pan().x !== 27 || cy.pan().y !== -13) throw new Error('Individual fold changed viewport');
console.log('PASS');
"""
                proc = _run_node_script(_setup_live_fold_test_harness(self._boundary_net(direction), test_logic))
                self.assertEqual(proc.returncode, 0, f"{direction} individual fold failed: {proc.stderr}")
                self.assertIn("PASS", proc.stdout)

    def test_batch_fold_uses_the_same_internal_split_and_merge_eligibility(self):
        for direction in ('split', 'merge'):
            with self.subTest(direction=direction):
                test_logic = """
const trigger = cy.getElementById('p_trigger');
if (!trigger.hasClass('contractible-choice')) throw new Error('batch trigger was not highlighted');
const result = foldEngine.executeBatchFold(['p_trigger', 'missing']);
if (result.folded.length !== 1 || result.folded[0].foldType !== 'choice' || result.skipped.length !== 1) {
  throw new Error('Unexpected batch result: ' + JSON.stringify(result));
}
if (!cy.getElementById('p_entry').length || !cy.getElementById('p_exit').length) throw new Error('Batch fold consumed caller boundaries');
if (cy.getElementById('p_entry').data('initial_tokens') !== 1) throw new Error('Batch fold changed caller boundary tokens');
if (!cy.getElementById('t_unrelated').length || !cy.getElementById('p_after').length) throw new Error('Batch fold consumed unrelated caller path');
console.log('PASS');
"""
                proc = _run_node_script(_setup_live_fold_test_harness(self._boundary_net(direction), test_logic))
                self.assertEqual(proc.returncode, 0, f"{direction} batch fold failed: {proc.stderr}")
                self.assertIn("PASS", proc.stdout)

    def test_collapsed_sibling_or_caller_transition_cannot_join_a_choice_bundle(self):
        for foreign_transition, foreign_parent in [('sibling()', 'sibling'), ('caller()', 'caller')]:
            with self.subTest(parent=foreign_parent):
                extra_compound = "{ id: 'sibling', label: 'sibling()', parent: 'caller' }," if foreign_parent == 'sibling' else ''
                net = self._boundary_net(
                    'split',
                    ",\n    { id: 't_foreign', parent: '%s', label: '%s' }" % (foreign_parent, foreign_transition),
                )
                if extra_compound:
                    net = net.replace("{ id: 'fn', label: 'called()', function_name: 'called' }", extra_compound + "\n    { id: 'fn', label: 'called()', function_name: 'called' }")
                net = net.replace("{ source: 'p_trigger', target: 't2' }, { source: 't2', target: 'p_exit' }", "{ source: 'p_trigger', target: 't2' }, { source: 't2', target: 'p_exit' },\n    { source: 'p_trigger', target: 't_foreign' }, { source: 't_foreign', target: 'p_exit' }")
                test_logic = f"""
cy.getElementById('caller').addClass('collapsed-compound');
cy.getElementById('{foreign_parent}').addClass('collapsed-compound');
const result = foldEngine.executeBatchFold(['p_trigger']);
if (result.folded.length !== 0 || result.skipped.length !== 1) throw new Error('Mixed-parent bundle was accepted: ' + JSON.stringify(result));
if (!cy.getElementById('t1').length || !cy.getElementById('t2').length || !cy.getElementById('t_foreign').length) throw new Error('Rejected bundle mutated the graph');
console.log('PASS');
"""
                proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
                self.assertEqual(proc.returncode, 0, f"{foreign_parent} containment check failed: {proc.stderr}")
                self.assertIn("PASS", proc.stdout)

    def test_single_place_in_active_function_can_fold_next_to_collapsed_child_function(self):
        net_literal = """{
  compounds: [
    { id: 'active_fn', label: 'reset()', function_name: 'reset' },
    { id: 'child_fn', label: 'Player.reset()', function_name: 'Player.reset', parent: 'active_fn' }
  ],
  places: [
    { id: 'p_start', parent: 'active_fn', label: 'start' },
    { id: 'p_middle', parent: 'active_fn', label: 'middle' },
    { id: 'p_end', parent: 'active_fn', label: 'end' }
  ],
  transitions: [
    { id: 't_before', parent: 'active_fn', label: 'before()' },
    { id: 't_collapsed_child', parent: 'child_fn', label: 'Player.reset()' }
  ],
  arcs: [
    { source: 'p_start', target: 't_before' }, { source: 't_before', target: 'p_middle' },
    { source: 'p_middle', target: 't_collapsed_child' }, { source: 't_collapsed_child', target: 'p_end' }
  ]
}"""
        test_logic = """
cy.getElementById('child_fn').addClass('collapsed-compound');
const active = cy.getElementById('active_fn');
if (foldEngine.isFunctionFoldedIntoSingleComponent(active)) throw new Error('Active function unexpectedly collapsed before trigger');
if (foldEngine.getFoldType(cy.getElementById('p_middle')) !== 'sequence') throw new Error('Active function place was not eligible');
const result = foldEngine.executeSinglePlaceContraction(cy.getElementById('p_middle'));
if (!result.success) throw new Error('Active function place failed to fold: ' + result.message);
if (cy.getElementById('p_middle').length) throw new Error('Folded place remained in graph');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net_literal, test_logic))
        self.assertEqual(proc.returncode, 0, f"Active function boundary contraction failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_fold_entire_function_sidebar_action_completes_both_boundary_directions(self):
        for direction in ('split', 'merge'):
            with self.subTest(direction=direction):
                test_logic = f"""
const DAGRE_LAYOUT_OPTIONS = {{ name: 'dagre' }};
let layoutCount = 0;
cy.layout = function() {{ layoutCount++; return {{ run: function() {{}} }}; }};
cy.zoom(1.4);
cy.pan({{ x: 27, y: -13 }});
const compound = cy.getElementById('fn');
openInspector(compound);
if (hudBtnFoldEntireFunction.style.display !== 'block') throw new Error('Sidebar fold action was hidden');
hudBtnFoldEntireFunction.click();
if (!compound.hasClass('collapsed-compound')) throw new Error('Function did not collapse');
if (!inspectorActionResult.textContent.includes('fully collapsed')) throw new Error('Sidebar did not report completion');
if (layoutCount !== 1) throw new Error('Expected one final layout, got ' + layoutCount);
if (cy.zoom() !== 1.4 || cy.pan().x !== 27 || cy.pan().y !== -13) throw new Error('Function action changed viewport');
if (!cy.getElementById('p_entry').length || !cy.getElementById('p_exit').length) throw new Error('Caller boundary was consumed');
if (cy.getElementById('p_entry').data('initial_tokens') !== 1) throw new Error('Function fold changed caller boundary tokens');
if (!cy.getElementById('t_unrelated').length || !cy.getElementById('p_after').length) throw new Error('Function fold consumed unrelated caller path');
console.log('PASS');
"""
                proc = _run_node_script(_setup_live_fold_test_harness(self._boundary_net(direction), test_logic))
                self.assertEqual(proc.returncode, 0, f"{direction} sidebar fold failed: {proc.stderr}")
                self.assertIn("PASS", proc.stdout)

    def test_save_open_continue_and_nested_unfold_after_called_function_choice(self):
        net_literal = """{
  compounds: [
    { id: 'caller', label: 'caller()' },
    { id: 'fn', label: 'called()', function_name: 'called', parent: 'caller' }
  ],
  places: [
    { id: 'p_entry', parent: 'caller', label: 'entry' },
    { id: 'p_trigger', parent: 'fn', label: 'split' },
    { id: 'p1', parent: 'fn', label: 'left middle' },
    { id: 'p2', parent: 'fn', label: 'right middle' },
    { id: 'p_exit', parent: 'caller', label: 'exit' }
  ],
  transitions: [
    { id: 't_before', parent: 'fn', label: 'before()' },
    { id: 't1', parent: 'fn', label: 'left first()' },
    { id: 't1b', parent: 'fn', label: 'left second()' },
    { id: 't2', parent: 'fn', label: 'right first()' },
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
        test_logic = r"""
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const branchFolds = foldEngine.executeBatchFold(['p1', 'p2']);
if (branchFolds.folded.length !== 2) throw new Error('Could not fold both branches before saving');
const documentContext = {
  title: 'Called Function', sourceFile: '/src/caller.js', filename: 'caller.js', functionName: 'caller', mode: 'fold',
  originalNet: net, compounds: net.compounds, foldSteps: [], calleeNets: {}, expandedNodes: [],
  playback: { currentStep: 0, totalSteps: 0 }
};
const snapshot = parseFoldStateSnapshot(serializeFoldStateSnapshot({ cy, engine: foldEngine, document: documentContext }));
const resumedCy = cytoscape({ elements: snapshot.elements });
const resumedEngine = new LiveFoldReductionEngine(resumedCy);
resumedEngine.cfg = snapshot.engine.cfg;
resumedEngine.stepCounter = snapshot.engine.stepCounter;
resumedEngine.rememberedCustomNames = new Map(snapshot.engine.rememberedCustomNames);
const resumedFold = resumedEngine.executeFoldEntireFunction('fn');
if (!resumedFold.success || !resumedFold.complete) throw new Error('Restored function could not continue folding: ' + resumedFold.message);
const nextId = resumedFold.folded[resumedFold.folded.length - 1].componentId;
if (!nextId || nextId === branchFolds.folded[0].componentId || nextId === branchFolds.folded[1].componentId) {
  throw new Error('Resumed component ID collided with an existing component');
}
const finalComponent = resumedCy.getElementById(nextId);
const unfoldedFunction = resumedEngine.executeComponentLocalUnfold(finalComponent);
if (!unfoldedFunction.success) throw new Error('Could not unfold the function component: ' + unfoldedFunction.reason);
for (const id of ['p_entry', 'p_trigger', 'p1', 'p2', 'p_exit', 't_before', 't1', 't1b', 't2', 't2b']) {
  if (!resumedCy.getElementById(id).length) throw new Error('Original topology missing after nested unfold: ' + id);
}
if (resumedCy.edges().length !== 10) throw new Error('Original connections were not restored');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net_literal, test_logic))
        self.assertEqual(proc.returncode, 0, f"Session continuation/unfold failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


class TestBatchPlaceFold(unittest.TestCase):
    _STATE_MACHINE_NET = """{
  places: [
    { id: 'p_src', label: 'src', initial_tokens: 1 },
    { id: 'p_mid1', label: 'mid1', initial_tokens: 0 },
    { id: 'p_mid2', label: 'mid2', initial_tokens: 0 },
    { id: 'p_snk', label: 'snk', initial_tokens: 0 }
  ],
  transitions: [
    { id: 't1', tau: 1.5 }, { id: 't2', tau: 2.5 }, { id: 't3', tau: 1.0 },
    { id: 't4', tau: 2.0 }, { id: 't5', tau: 3.0 }
  ],
  arcs: [
    { source: 'p_src', target: 't1' }, { source: 'p_src', target: 't3' },
    { source: 't1', target: 'p_mid1' }, { source: 't3', target: 'p_mid2' },
    { source: 'p_mid1', target: 't2' }, { source: 'p_mid1', target: 't5' },
    { source: 't5', target: 'p_mid2' }, { source: 'p_mid2', target: 't4' },
    { source: 't2', target: 'p_snk' }, { source: 't4', target: 'p_snk' }
  ]
}"""

    def test_generated_viewer_exposes_batch_action_for_selected_places(self):
        net = PetriNet()
        net.add_place("p0", "start")
        net.add_transition("t0", "first")
        net.add_place("p1", "middle")
        net.add_transition("t1", "second")
        net.add_place("p2", "end")

        html_content = generate_html(net)

        self.assertIn("boxSelectionEnabled: true", html_content)
        self.assertIn('id="btn-fold-selected-places"', html_content)
        self.assertIn("cy.nodes('.place:selected')", html_content)
        self.assertIn("selectedPlaceCount >= 2", html_content)
        self.assertIn("foldEngine.executeBatchFold(selectedPlaceIds)", html_content)
        self.assertIn("DAGRE_LAYOUT_OPTIONS, { fit: false, animate: false }", html_content)

    def test_selected_place_button_folds_once_and_preserves_camera(self):
        html = _read_template_html()
        match = re.search(
            r"function getSelectedPlaceIds\(\) \{.*?(?=      function getFoldStateDocumentContext)",
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(match, "Could not find the generated viewer batch-selection controls")

        net_literal = """{
  places: [
    { id: 'p0', label: 'start' },
    { id: 'p1', label: 'middle' },
    { id: 'p2', label: 'end' }
  ],
  transitions: [
    { id: 't0', label: 'first' },
    { id: 't1', label: 'second' }
  ],
  arcs: [
    { source: 'p0', target: 't0' },
    { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' },
    { source: 't1', target: 'p2' }
  ]
}"""
        test_logic = f"""
const selectionFoldControls = {{ style: {{ display: 'none' }} }};
const batchFoldResult = {{ textContent: '' }};
const DAGRE_LAYOUT_OPTIONS = {{ name: 'dagre' }};
let layoutCount = 0;
cy.layout = function() {{ layoutCount++; return {{ run: function() {{}} }}; }};
cy.zoom(1.75);
cy.pan({{ x: 23, y: -17 }});
const btnFoldSelectedPlaces = {{
  textContent: '',
  listeners: {{}},
  addEventListener: function(name, listener) {{ this.listeners[name] = listener; }}
}};
{match.group(0)}
cy.getElementById('p0').select();
cy.getElementById('p1').select();
if (selectionFoldControls.style.display !== 'block') {{
  throw new Error('Batch action did not appear for two selected places');
}}
if (!btnFoldSelectedPlaces.textContent.includes('2')) {{
  throw new Error('Batch action did not report selected place count');
}}
performViewerAction = function(label, operation, shouldCommit) {{
  return viewerActionHistory.perform(label, operation, shouldCommit);
}};
btnFoldSelectedPlaces.listeners.click({{ stopPropagation: function() {{}} }});
if (cy.getElementById('p1').length !== 0) throw new Error('Selected contractible place did not fold');
if (viewerActionHistory.undoStack.length !== 1) throw new Error('A successful batch should commit one history entry');
if (!batchFoldResult.textContent.includes('Folded 1 place')) throw new Error('Success should be shown after the batch history commit');
if (layoutCount !== 1) throw new Error('Expected one final layout, got ' + layoutCount);
if (cy.zoom() !== 1.75 || cy.pan().x !== 23 || cy.pan().y !== -17) {{
  throw new Error('Batch fold changed zoom or pan');
}}
if (!batchFoldResult.textContent.includes('p0')) throw new Error('Skipped place was not reported');
console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_history_capture_failure_does_not_leave_a_success_result_visible(self):
        net_literal = """{
  places: [
    { id: 'p0', label: 'start' },
    { id: 'p1', label: 'middle' },
    { id: 'p2', label: 'end' }
  ],
  transitions: [ { id: 't0' }, { id: 't1' } ],
  arcs: [
    { source: 'p0', target: 't0' }, { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' }, { source: 't1', target: 'p2' }
  ]
}"""
        test_logic = r"""
const selectionFoldControls = { style: { display: 'none' } };
const batchFoldResult = { textContent: '' };
const btnFoldSelectedPlaces = { textContent: '', style: {}, addEventListener() {} };
const DAGRE_LAYOUT_OPTIONS = { name: 'dagre' };
cy.layout = function() { return { run() {} }; };
const selected = cy.getElementById('p0');
const foldable = cy.getElementById('p1');
selected.select();
foldable.select();
if (JSON.stringify(getSelectedPlaceIds()) !== JSON.stringify(['p0', 'p1'])) {
  throw new Error('test selection did not reach the generated handler: ' + JSON.stringify(getSelectedPlaceIds()));
}
performViewerAction = function(label, operation, shouldCommit) {
  return viewerActionHistory.perform(label, operation, shouldCommit);
};
const capture = viewerActionHistory._capture.bind(viewerActionHistory);
let captureCalls = 0;
viewerActionHistory._capture = function() {
  captureCalls++;
  if (captureCalls === 2) throw new Error('injected post-fold snapshot failure');
  return capture();
};
let escapedFailure = false;
try {
  handleBatchPlaceFold();
} catch (_) {
  escapedFailure = true;
}
if (escapedFailure || captureCalls !== 2) throw new Error('the post-fold history failure was not handled by the sidebar: ' + captureCalls);
if (cy.getElementById('p1').length !== 1 || cy.nodes('.component').length !== 0) {
  throw new Error('the graph should roll back when the history snapshot fails');
}
if (!/failed/i.test(batchFoldResult.textContent) || /Folded \d+ places?/.test(batchFoldResult.textContent)) {
  throw new Error('the sidebar should replace provisional success with a failure message: ' + batchFoldResult.textContent);
}
if (viewerActionHistory.undoStack.length !== 0) throw new Error('a failed fold must not be added to history');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net_literal, test_logic))
        self.assertEqual(proc.returncode, 0, f"Batch fold rollback status failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_batch_history_snapshot_skips_duplicate_legacy_restoration_alias(self):
        script = r"""
const { ViewerActionHistory } = require('./code2petri/viewer/engine/action_history.js');
let payloadReads = 0;
const restoration = { nodes: [] };
Object.defineProperty(restoration, 'payload', {
  enumerable: true,
  get() { payloadReads++; return { size: 128 }; }
});
const element = {
  group: 'nodes',
  data: { id: 'owner', consumedSubnet: restoration, consumedSubgraph: restoration },
  classes: 'transition component'
};
const cy = { elements: () => ({ jsons: () => [element] }) };
const history = new ViewerActionHistory({ cy });
const captured = history._capture().elements[0];
if (payloadReads !== 1) throw new Error('a duplicate restoration alias was traversed more than once: ' + payloadReads);
if (Object.prototype.hasOwnProperty.call(captured.data, 'consumedSubgraph')) throw new Error('legacy alias remained in history');
if (captured.data.consumedSubnet.payload.size !== 128) throw new Error('canonical restoration data was lost');
if (element.data.consumedSubgraph !== restoration) throw new Error('history capture mutated the live graph');
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"History alias canonicalization failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_history_snapshot_reuses_unchanged_restoration_and_copies_mutations(self):
        script = r"""
const { ViewerActionHistory } = require('./code2petri/viewer/engine/action_history.js');
const subnet = { nodes: [{ data: { id: 'nested', label: 'before' } }] };
const element = { group: 'nodes', data: { id: 'owner', consumedSubnet: subnet } };
const cy = { elements: () => ({ jsons: () => [element] }) };
const history = new ViewerActionHistory({ cy });
const first = history._capture().elements[0].data.consumedSubnet;
const second = history._capture().elements[0].data.consumedSubnet;
if (first !== second) throw new Error('an unchanged restoration subnet was copied again');
subnet.nodes[0].data.label = 'after';
const third = history._capture().elements[0].data.consumedSubnet;
if (third === second) throw new Error('a mutated restoration subnet reused a stale snapshot');
if (third.nodes[0].data.label !== 'after') throw new Error('the changed restoration data was not captured');
if (second.nodes[0].data.label !== 'before') throw new Error('a later live mutation changed an earlier snapshot');
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Restoration snapshot reuse failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_large_44_place_batch_reports_and_restores_one_history_action(self):
        net_literal = """(() => {
  const places = [], transitions = [], arcs = [];
  for (let i = 0; i < 46; i++) places.push({ id: 'p' + i });
  for (let i = 0; i < 45; i++) {
    transitions.push({ id: 't' + i });
    arcs.push({ source: 'p' + i, target: 't' + i }, { source: 't' + i, target: 'p' + (i + 1) });
  }
  return { places, transitions, arcs };
})()"""
        test_logic = r"""
const selectionFoldControls = { style: { display: 'none' } };
const batchFoldResult = { textContent: '' };
const btnFoldSelectedPlaces = { textContent: '', style: {}, addEventListener() {} };
const DAGRE_LAYOUT_OPTIONS = { name: 'dagre' };
cy.layout = function() { return { run() {} }; };
const selectedIds = Array.from({ length: 44 }, (_, index) => 'p' + (index + 1));
selectedIds.forEach(id => cy.getElementById(id).select());
if (getSelectedPlaceIds().length !== 44) throw new Error('the 44 selected places were not captured');
performViewerAction = function(label, operation, shouldCommit) {
  return viewerActionHistory.perform(label, operation, shouldCommit);
};
const before = viewerActionHistory._capture().elements;
const result = handleBatchPlaceFold();
const after = viewerActionHistory._capture().elements;
if (!result || result.folded.length !== 44 || result.skipped.length !== 0) {
  throw new Error('the large batch did not fold all selected places: ' + JSON.stringify(result));
}
if (!batchFoldResult.textContent.includes('Folded 44 places')) throw new Error('the committed batch result was not shown');
if (JSON.stringify(before) === JSON.stringify(after)) throw new Error('the successful batch did not change the graph');
if (viewerActionHistory.undoStack.length !== 1) throw new Error('the large batch should use one history entry');
if (!viewerActionHistory.undo()) throw new Error('the complete batch could not be undone');
if (JSON.stringify(viewerActionHistory._capture().elements) !== JSON.stringify(before)) {
  throw new Error('Undo did not restore the original 44-place selection graph');
}
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net_literal, test_logic))
        self.assertEqual(proc.returncode, 0, f"Large batch history acceptance failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_batch_fold_evaluates_original_place_ids_once_and_skips_invalid_ids(self):
        net_literal = """{
  places: [
    { id: 'p0', label: 'start' },
    { id: 'p1', label: 'middle' },
    { id: 'p2', label: 'end' }
  ],
  transitions: [
    { id: 't0', label: 'first' },
    { id: 't1', label: 'second' }
  ],
  arcs: [
    { source: 'p0', target: 't0' },
    { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' },
    { source: 't1', target: 'p2' }
  ]
}"""
        test_logic = """
const result = foldEngine.executeBatchFold(['missing-place', 't0', 'p1']);
if (!result || result.folded.length !== 1 || result.skipped.length !== 2) {
  throw new Error('Expected one fold and two skips: ' + JSON.stringify(result));
}
if (result.folded[0].placeId !== 'p1' || result.folded[0].foldType !== 'sequence') {
  throw new Error('Unexpected folded trigger: ' + JSON.stringify(result.folded[0]));
}
if (result.skipped[0].placeId !== 'missing-place' || result.skipped[1].placeId !== 't0') {
  throw new Error('Original trigger order was not retained');
}
if (cy.getElementById('p1').length !== 0) {
  throw new Error('The selected contractible place was not folded');
}
console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_batch_fold_executes_registered_structural_place_reduction(self):
        test_logic = """
const result = foldEngine.executeBatchFold(['p_src']);
if (!result.success || result.folded.length !== 1 || result.folded[0].foldType !== 'state_machine') {
  throw new Error('Expected batch folding to execute the registered state-machine fold: ' + JSON.stringify(result));
}
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(self._STATE_MACHINE_NET, test_logic))
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_fold_entire_function_reaches_structural_place_reduction(self):
        net = self._STATE_MACHINE_NET.replace(
            "places: [", "compounds: [{ id: 'caller' }, { id: 'fn', parent: 'caller', label: 'fn()', function_name: 'fn' }],\n  places: ["
        ).replace("label: 'src',", "label: 'src', parent: 'caller',")
        for node_id in ['p_mid1', 'p_mid2']:
            net = net.replace("id: '" + node_id + "', label:", "id: '" + node_id + "', parent: 'fn', label:")
        net = net.replace("id: 'p_snk', label:", "id: 'p_snk', parent: 'caller', label:")
        for transition_id in ['t1', 't2', 't3', 't4', 't5']:
            net = net.replace("id: '" + transition_id + "',", "id: '" + transition_id + "', parent: 'fn',")
        test_logic = """
const result = foldEngine.executeFoldEntireFunction('fn');
if (!result.success || !result.folded.some(function(item) { return item.foldType === 'state_machine'; })) {
  throw new Error('Full-function folding stopped before the structural reduction: ' + JSON.stringify(result));
}
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_scoped_structural_function_fold_ignores_unrelated_elementary_reduction(self):
        net = self._STATE_MACHINE_NET.replace(
            "places: [",
            "compounds: [{ id: 'caller' }, { id: 'fn', parent: 'caller' }, { id: 'sibling' }],\n  places: ["
        )
        for node_id in ['p_mid1', 'p_mid2']:
            net = net.replace("id: '" + node_id + "', label:", "id: '" + node_id + "', parent: 'fn', label:")
        for transition_id in ['t1', 't2', 't3', 't4', 't5']:
            net = net.replace("id: '" + transition_id + "',", "id: '" + transition_id + "', parent: 'fn',")
        net = net.replace("id: 'p_src', label:", "id: 'p_src', parent: 'caller', label:")
        net = net.replace("id: 'p_snk', label:", "id: 'p_snk', parent: 'caller', label:")
        net = net.replace(
            "    { id: 'p_snk', parent: 'caller', label: 'snk', initial_tokens: 0 }\n  ],",
            "    { id: 'p_snk', parent: 'caller', label: 'snk', initial_tokens: 0 },\n"
            "    { id: 'q0', parent: 'sibling' }, { id: 'q1', parent: 'sibling' }, { id: 'q2', parent: 'sibling' }\n  ],"
        )
        net = net.replace(
            "    { id: 't4', parent: 'fn', tau: 2.0 }, { id: 't5', parent: 'fn', tau: 3.0 }\n  ],",
            "    { id: 't4', parent: 'fn', tau: 2.0 }, { id: 't5', parent: 'fn', tau: 3.0 },\n"
            "    { id: 'q_before', parent: 'sibling' }, { id: 'q_after', parent: 'sibling' }\n  ],"
        )
        net = net.replace(
            "  arcs: [",
            "  arcs: [\n"
            "    { source: 'q0', target: 'q_before' }, { source: 'q_before', target: 'q1' },\n"
            "    { source: 'q1', target: 'q_after' }, { source: 'q_after', target: 'q2' },"
        )
        test_logic = r"""
if (!foldEngine.hasElementaryReductions()) throw new Error('Fixture must retain an unrelated elementary reduction');
const result = foldEngine.executeFoldEntireFunction('fn');
if (!result.complete || !result.folded.some(item => item.foldType === 'state_machine') ||
    !cy.getElementById('fn').hasClass('collapsed-compound')) {
  throw new Error('Function button did not complete the scoped structural reduction: ' + JSON.stringify(result));
}
if (!cy.getElementById('p_src').length || !cy.getElementById('p_snk').length) throw new Error('Caller-owned anchors were consumed');
if (!cy.getElementById('q1').length || !foldEngine.canSinglePlaceContract(cy.getElementById('q1')).ok) throw new Error('The unrelated sibling fold changed');

const triggerGraph = cytoscape({ elements: netToElements(net) });
const triggerEngine = new LiveFoldReductionEngine(triggerGraph);
const trigger = triggerGraph.getElementById('p_mid1');
if (triggerEngine.getFoldType(trigger, 'fn') !== 'state_machine') throw new Error('Function-local structural trigger was blocked by the sibling');
const scoped = triggerEngine.executeBatchFold(['p_mid1'], 'fn');
if (!scoped.success || scoped.folded[0].foldType !== 'state_machine') throw new Error('The scoped place trigger did not execute its validated candidate');
triggerGraph.destroy();

const staleGraph = cytoscape({ elements: netToElements(net) });
const staleEngine = new LiveFoldReductionEngine(staleGraph);
staleGraph.getElementById('p_mid1').move({ parent: 'sibling' });
const stale = staleEngine.executeBatchFold(['p_mid1'], 'fn');
if (stale.success || stale.folded.length || staleGraph.getElementById('p_mid1').length === 0) {
  throw new Error('A stale function trigger escaped containment revalidation: ' + JSON.stringify(stale));
}
staleGraph.destroy();
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Scoped structural folding failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_scoped_structural_candidate_allows_unconsumed_function_children(self):
        net = self._STATE_MACHINE_NET.replace(
            "places: [",
            "compounds: [{ id: 'caller' }, { id: 'fn', parent: 'caller' }],\n  places: ["
        )
        for node_id in ['p_mid1', 'p_mid2']:
            net = net.replace("id: '" + node_id + "', label:", "id: '" + node_id + "', parent: 'fn', label:")
        for transition_id in ['t1', 't2', 't3', 't4', 't5']:
            net = net.replace("id: '" + transition_id + "',", "id: '" + transition_id + "', parent: 'fn',")
        net = net.replace("id: 'p_src', label:", "id: 'p_src', parent: 'caller', label:")
        net = net.replace("id: 'p_snk', label:", "id: 'p_snk', parent: 'caller', label:")
        net = net.replace(
            "    { id: 'p_snk', parent: 'caller', label: 'snk', initial_tokens: 0 }\n  ],",
            "    { id: 'p_snk', parent: 'caller', label: 'snk', initial_tokens: 0 },\n"
            "    { id: 'p_unused', parent: 'fn', label: 'unrelated' }\n  ],"
        )
        test_logic = r"""
const trigger = cy.getElementById('p_mid1');
if (foldEngine.getFoldType(trigger, 'fn') !== 'state_machine') {
  throw new Error('Unconsumed function children blocked a contained structural candidate');
}
const result = foldEngine.executeBatchFold(['p_mid1'], 'fn');
if (!result.success || result.folded[0].foldType !== 'state_machine') {
  throw new Error('Scoped candidate was not executable: ' + JSON.stringify(result));
}
if (!cy.getElementById('p_unused').length || !cy.getElementById('fn').length) {
  throw new Error('Scoped reduction consumed unrelated function content');
}
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Contained structural candidate was rejected: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_scoped_fold_trigger_does_not_fall_back_to_a_global_candidate(self):
        html = _read_template_html()
        match = re.search(
            r"function handleFoldReduction\(node, fallbackType\) \{.*?(?=      // Cursor feedback on hover)",
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(match, "Could not find the generated viewer's fold trigger handler")
        script = f"""
let lookups = [];
const foldEngine = {{ getFoldType: function(node, scopeId) {{
  lookups.push(scopeId || null);
  return scopeId ? null : 'unstructured';
}} }};
{match.group(0)}
const node = {{ data: function(name) {{ return name === 'function_fold_scope' ? 'fn' : null; }} }};
if (handleFoldReduction(node, 'sequence') !== false) throw new Error('Invalid scoped trigger unexpectedly executed');
if (lookups.length !== 1 || lookups[0] !== 'fn') throw new Error('Scoped trigger retried an unscoped candidate: ' + JSON.stringify(lookups));
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Scoped trigger fell back globally: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_scoped_marked_graph_place_trigger_gets_visible_type_styling(self):
        html = _read_template_html()
        match = re.search(
            r"function updateFoldableHighlights\(\) \{.*?(?=      const foldEngine =)",
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(match, "Could not find generated-viewer foldable highlighting")
        script = f"""
const place = {{
  classes: new Set(['place']), values: {{ id: 'p1' }},
  id: function() {{ return 'p1'; }},
  hasClass: function(name) {{ return this.classes.has(name); }},
  addClass: function(name) {{ name.split(/\\s+/).forEach(value => this.classes.add(value)); }},
  removeClass: function(name) {{ name.split(/\\s+/).forEach(value => this.classes.delete(value)); }},
  data: function(name, value) {{ if (arguments.length > 1) this.values[name] = value; return this.values[name]; }},
  removeData: function(name) {{ delete this.values[name]; }}
}};
const fn = {{ length: 1, hasClass: function(name) {{ return name === 'compound'; }} }};
const cy = {{ nodes: function(selector) {{ return {{ forEach: function(callback) {{ if (selector === '.place') callback(place); }} }}; }}, getElementById: function(id) {{ return id === 'fn' ? fn : null; }} }};
const foldEngine = {{
  _updateCollapsedCompoundStates: function() {{}},
  getActiveStructuralCandidates: function() {{ return {{}}; }},
  _getNodeAncestors: function() {{ return ['p1', 'fn']; }},
  getFoldType: function(node, scopeId) {{ return scopeId === 'fn' ? 'marked_graph' : null; }}
}};
const LiveFoldReductionEngine = {{
  FOLD_TYPE_REGISTRY: {{ marked_graph: {{ targetGroup: 'transition', className: 'contractible-marked-graph' }} }},
  ALL_PLACE_CONTRACTIBLE_CLASSES: ['contractible-sequence', 'contractible-choice', 'contractible-while', 'contractible-state-machine', 'contractible-well-structured', 'contractible-unstructured']
}};
{match.group(0)}
updateFoldableHighlights();
if (!place.hasClass('contractible') || !place.hasClass('contractible-marked-graph') || place.data('function_fold_scope') !== 'fn') {{
  throw new Error('Scoped Marked Graph place trigger has no visible type affordance');
}}
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Scoped Marked Graph trigger styling failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)
        self.assertIn("node.place.contractible-marked-graph", html)
        self.assertIn("node.place.contractible-marked-graph:selected", html)


class TestFoldEntireFunction(unittest.TestCase):
    def test_sese_candidate_scan_uses_a_fresh_adjacency_index(self):
        net = """{
  places: [{ id: 'p0' }, { id: 'p1' }, { id: 'p2' }],
  transitions: [{ id: 't0' }, { id: 't1' }],
  arcs: [
    { id: 'a0', source: 'p0', target: 't0' },
    { id: 'a1', source: 't0', target: 'p1' },
    { id: 'a2', source: 'p1', target: 't1' },
    { id: 'a3', source: 't1', target: 'p2' }
  ]
}"""
        test_logic = r"""
let neighborCollectionReads = 0;
cy.nodes().forEach(function(node) {
  const outgoers = node.outgoers;
  const incomers = node.incomers;
  node.outgoers = function() { neighborCollectionReads++; return outgoers.apply(this, arguments); };
  node.incomers = function() { neighborCollectionReads++; return incomers.apply(this, arguments); };
});
const firstScan = foldEngine.sese.findAllSESECandidates(['p0', 'p2'], 2);
if (!firstScan.some(function(candidate) { return candidate.sourceId === 'p0' && candidate.sinkId === 'p2'; })) {
  throw new Error('Adjacency-indexed discovery lost the known p0-to-p2 SESE candidate');
}
if (neighborCollectionReads !== 0) {
  throw new Error('Candidate enumeration repeatedly allocated Cytoscape neighbor collections: ' + neighborCollectionReads);
}
cy.getElementById('a3').remove();
const secondScan = foldEngine.sese.findAllSESECandidates(['p0', 'p2'], 2);
if (secondScan.some(function(candidate) { return candidate.sourceId === 'p0' && candidate.sinkId === 'p2'; })) {
  throw new Error('A later candidate scan reused stale adjacency after the graph changed');
}
if (neighborCollectionReads !== 0) {
  throw new Error('A fresh candidate scan fell back to Cytoscape neighbor collections');
}
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"SESE adjacency-index acceptance failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_saved_create_board_call_occurrences_fold_independently(self):
        net = """{
  compounds: [
    { id: 'compound_create_board', label: 'create_board()', function_name: 'create_board' },
    { id: 'compound_inline_create_board_t123', label: 'create_board()', function_name: 'create_board' }
  ],
  places: [{ id: 'p28' }, { id: 'p29' }, { id: 'p101' }, { id: 'p102' }],
  transitions: [
    { id: 'c_01', label: 'existing component', metadata: { opaque: true, tau: 1 } },
    { id: 'before_1' }, { id: 'inline_create_board__t1', label: \"return ['#']\", parent: 'compound_create_board' }, { id: 'after_1' },
    { id: 'before_2' }, { id: 'inline_create_board_t123__t1', label: \"return ['#']\", parent: 'compound_inline_create_board_t123' }, { id: 'after_2' }
  ],
  arcs: [
    { source: 'before_1', target: 'p28' }, { source: 'p28', target: 'inline_create_board__t1' }, { source: 'inline_create_board__t1', target: 'p29' }, { source: 'p29', target: 'after_1' },
    { source: 'before_2', target: 'p101' }, { source: 'p101', target: 'inline_create_board_t123__t1' }, { source: 'inline_create_board_t123__t1', target: 'p102' }, { source: 'p102', target: 'after_2' }
  ]
}"""
        test_logic = r"""
const first = cy.getElementById('compound_create_board');
const second = cy.getElementById('compound_inline_create_board_t123');
if (foldEngine.stepCounter !== 0 || first.hasClass('collapsed-compound') || second.hasClass('collapsed-compound')) throw new Error('Initial load created an implicit component');
for (const id of ['p28', 'p29', 'p101', 'p102']) {
  if (!cy.getElementById(id).hasClass('contractible')) throw new Error('Saved call boundary was not highlighted: ' + id);
}
const firstResult = foldEngine.executeFoldEntireFunction(first);
if (!firstResult.success || !firstResult.complete || !first.hasClass('collapsed-compound')) throw new Error('First saved call occurrence did not fold');
const firstComponent = cy.nodes().filter(n => n.data('parent') === 'compound_create_board')[0];
if (!firstComponent || firstComponent.id() === 'c_01' || !cy.getElementById('c_01').length) throw new Error('Component allocation collided with an existing saved ID');
if (second.hasClass('collapsed-compound') || !cy.getElementById('inline_create_board_t123__t1').length) throw new Error('Folding the first occurrence changed the second');
const secondResult = foldEngine.executeFoldEntireFunction(second);
if (!secondResult.success || !secondResult.complete || !second.hasClass('collapsed-compound')) throw new Error('Second saved call occurrence did not fold independently');
const secondComponent = cy.nodes().filter(n => n.data('parent') === 'compound_inline_create_board_t123')[0];
if (!secondComponent || secondComponent.id() === firstComponent.id() || secondComponent.id() === 'c_01') throw new Error('Call occurrences did not receive distinct component IDs');
if (!cy.getElementById('p28').length || !cy.getElementById('p29').length || !cy.getElementById('p101').length || !cy.getElementById('p102').length) throw new Error('Caller boundary places were consumed');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Saved call occurrence folding failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_boundary_places_fold_before_and_after_explicit_function_completion(self):
        net = """{
  compounds: [{ id: 'caller' }, { id: 'fn', function_name: 'create_board', parent: 'caller' }],
  places: [{ id: 'entry', parent: 'caller' }, { id: 'exit', parent: 'caller' }],
  transitions: [{ id: 'before', parent: 'caller' }, { id: 'body', parent: 'fn' }, { id: 'after', parent: 'caller' }],
  arcs: [{ source: 'before', target: 'entry' }, { source: 'entry', target: 'body' }, { source: 'body', target: 'exit' }, { source: 'exit', target: 'after' }]
}"""
        test_logic = r"""
for (const isExplicitlyFolded of [false, true]) {
  for (const boundaryId of ['entry', 'exit']) {
    const copy = cytoscape({ elements: netToElements(net) });
    const engine = new LiveFoldReductionEngine(copy);
    const fn = copy.getElementById('fn');
    if (isExplicitlyFolded) {
      const functionResult = engine.executeFoldEntireFunction(fn);
      if (!functionResult.success || !functionResult.complete) throw new Error('Could not prepare collapsed-function graph copy: ' + JSON.stringify(functionResult));
    }
    const boundary = copy.getElementById(boundaryId);
    if (engine.getFoldType(boundary) !== 'sequence') throw new Error('Boundary should be sequence-eligible: ' + isExplicitlyFolded + '/' + boundaryId);
    const result = engine.executeSinglePlaceContraction(boundary);
    if (!result.success) throw new Error('Boundary fold failed: ' + result.message);
    const unfolded = engine.executeComponentLocalUnfold(result.node);
    if (!unfolded.success) throw new Error('Boundary local unfold failed');
    const restoredFn = copy.getElementById('fn');
    const restoredBody = copy.getElementById(isExplicitlyFolded ? 'c_01' : 'body');
    if (isExplicitlyFolded) {
      if (!restoredFn.hasClass('collapsed-compound') || !restoredBody.length || !restoredBody.data('is_opaque')) throw new Error('Boundary unfold did not restore the collapsed prior state');
    } else if (restoredFn.hasClass('collapsed-compound') || !copy.getElementById('body').length || copy.getElementById('body').data('is_opaque')) {
      throw new Error('Boundary unfold did not restore the expanded prior state');
    }
    copy.destroy();
  }
}
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Boundary folding state round-trips failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_non_atomic_singleton_shapes_do_not_pass_the_atomic_guard(self):
        net = """{
  compounds: [{ id: 'caller' }, { id: 'multi', parent: 'caller' }, { id: 'nested', parent: 'caller' }],
  places: [{ id: 'entry', parent: 'caller' }, { id: 'exit', parent: 'caller' }, { id: 'nested_entry', parent: 'caller' }, { id: 'nested_exit', parent: 'caller' }, { id: 'single_place', parent: 'place_only' }],
  compounds: [{ id: 'caller' }, { id: 'multi', parent: 'caller' }, { id: 'nested', parent: 'caller' }, { id: 'place_only', parent: 'caller' }],
  transitions: [{ id: 'before_multi', parent: 'caller' }, { id: 'multi_body', parent: 'multi' }, { id: 'multi_extra', parent: 'multi' }, { id: 'after_multi', parent: 'caller' }, { id: 'nested_body', parent: 'nested' }, { id: 'before_nested', parent: 'caller' }, { id: 'after_nested', parent: 'caller' }],
  arcs: [
    { source: 'before_multi', target: 'entry' }, { source: 'entry', target: 'multi_body' }, { source: 'multi_body', target: 'exit' }, { source: 'exit', target: 'after_multi' },
    { source: 'nested_entry', target: 'nested_body' }, { source: 'nested_body', target: 'nested_exit' },
    { source: 'before_nested', target: 'nested_entry' }, { source: 'nested_exit', target: 'after_nested' }
  ]
}"""
        test_logic = r"""
if (foldEngine._ordinarySingletonTransition('multi')) throw new Error('Multi-transition function passed singleton guard');
if (foldEngine._ordinarySingletonTransition('place_only')) throw new Error('Singleton place passed transition guard');
if (foldEngine._ordinarySingletonTransition('caller')) throw new Error('Container with unresolved nested function passed singleton guard');
if (foldEngine.getFoldType(cy.getElementById('entry')) === 'sequence') throw new Error('Multi-transition function boundary was incorrectly enabled');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Non-atomic singleton guard failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_ordinary_singleton_nested_function_is_completed_by_outer_action(self):
        net = """{
  compounds: [
    { id: 'caller', label: 'caller()' },
    { id: 'outer', label: 'outer()', function_name: 'outer', parent: 'caller' },
    { id: 'inner', label: 'create_board()', function_name: 'create_board', parent: 'outer' }
  ],
  places: [{ id: 'caller_entry', parent: 'caller' }, { id: 'caller_exit', parent: 'caller' }, { id: 'outer_entry', parent: 'outer' }, { id: 'outer_exit', parent: 'outer' }],
  transitions: [{ id: 'outer_before', parent: 'outer' }, { id: 'inner_return', parent: 'inner', tau: 2 }, { id: 'outer_after', parent: 'outer' }],
  arcs: [
    { source: 'caller_entry', target: 'outer_before' }, { source: 'outer_before', target: 'outer_entry' },
    { source: 'outer_entry', target: 'inner_return' }, { source: 'inner_return', target: 'outer_exit' },
    { source: 'outer_exit', target: 'outer_after' }, { source: 'outer_after', target: 'caller_exit' }
  ]
}"""
        test_logic = r"""
const result = foldEngine.executeFoldEntireFunction('outer');
if (!result.success || !result.complete) throw new Error('Outer function action did not complete nested singleton: ' + JSON.stringify(result));
if (!result.folded.some(item => item.foldType === 'function_singleton')) throw new Error('Nested singleton completion was not recorded as progress');
if (!cy.getElementById('outer').hasClass('collapsed-compound')) throw new Error('Outer function did not collapse after nested completion');
if (!cy.getElementById('caller_entry').length || !cy.getElementById('caller_exit').length) throw new Error('Nested completion consumed caller boundaries');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Nested singleton completion failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_ordinary_singleton_function_is_boundary_eligible_and_reversibly_foldable(self):
        net = """{
  compounds: [
    { id: 'caller', label: 'caller()' },
    { id: 'fn', label: 'create_board()', function_name: 'create_board', parent: 'caller', function_ref: 'objects.py::create_board@28:0' }
  ],
  places: [
    { id: 'p_entry', label: 'entry', parent: 'caller' },
    { id: 'p_exit', label: 'exit', parent: 'caller' }
  ],
  transitions: [
    { id: 't_before', label: 'initialize()', parent: 'caller', tau: 1.25 },
    { id: 't_return', label: "return ['#']", raw_label: "return ['#']", parent: 'fn', tau: 2.5, metadata: { function_ref: 'objects.py::create_board@28:0' } },
    { id: 't_after', label: 'render()', parent: 'caller', tau: 3.0 }
  ],
  arcs: [
    { id: 'a0', source: 't_before', target: 'p_entry', weight: 2, custom: 'in' },
    { id: 'a1', source: 'p_entry', target: 't_return', weight: 3, custom: 'return-in' },
    { id: 'a2', source: 't_return', target: 'p_exit', weight: 4, custom: 'return-out' },
    { id: 'a3', source: 'p_exit', target: 't_after', weight: 5, custom: 'out' }
  ]
}"""
        test_logic = r"""
const fn = cy.getElementById('fn');
const entry = cy.getElementById('p_entry');
const exit = cy.getElementById('p_exit');
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
net.function_metadata_registry = {
  'objects.py::create_board@28:0': {
    function_name: 'create_board', source_file: '/src/objects.py', qualified_name: 'create_board',
    definition_location: { line: 28, column: 0 }, analysis_status: 'complete', declared: null,
    inferred: [], inferred_types: ['list'], observed: [], observed_types: []
  }
};
const documentContext = {
  title: 'create_board', sourceFile: '/src/objects.py', filename: 'objects.py', functionName: 'caller', mode: 'fold',
  originalNet: net, compounds: net.compounds, foldSteps: [], calleeNets: {}, expandedNodes: [],
  playback: { currentStep: 0, totalSteps: 0 }
};
const expandedSnapshot = parseFoldStateSnapshot(serializeFoldStateSnapshot({ cy, engine: foldEngine, document: documentContext }));
const expandedResume = cytoscape({ elements: expandedSnapshot.elements });
if (!expandedResume.getElementById('t_return').length || expandedResume.getElementById('fn').hasClass('collapsed-compound')) throw new Error('Expanded singleton save/open changed its state');
const expandedResumeEngine = new LiveFoldReductionEngine(expandedResume);
expandedResumeEngine.cfg = expandedSnapshot.engine.cfg;
expandedResumeEngine.stepCounter = expandedSnapshot.engine.stepCounter;
expandedResumeEngine.rememberedCustomNames = new Map(expandedSnapshot.engine.rememberedCustomNames);
const expandedResumeFold = expandedResumeEngine.executeFoldEntireFunction(expandedResume.getElementById('fn'));
if (!expandedResumeFold.success || expandedResumeEngine.getFoldType(expandedResume.getElementById('p_entry')) !== 'sequence') throw new Error('Expanded snapshot could not continue folding');
if (!expandedResumeEngine.executeSinglePlaceContraction(expandedResume.getElementById('p_entry')).success) throw new Error('Expanded snapshot could not continue with a caller Sequence fold');
expandedResume.destroy();
cy.getElementById('a1').data({ weight: 3, custom: 'return-in' });
cy.getElementById('a2').data({ weight: 4, custom: 'return-out' });
const originalSm = foldEngine.calculateSMScore();
if (!entry.hasClass('contractible') || !exit.hasClass('contractible')) throw new Error('Caller boundaries were not highlighted initially');
if (!cy.getElementById('t_return').length || cy.getElementById('t_return').data('is_opaque')) throw new Error('Initial return transition was not visible and ordinary');
if (fn.hasClass('collapsed-compound') || foldEngine.stepCounter !== 0) throw new Error('Initial highlight refresh changed the function representation');
if (foldEngine.isFunctionFoldedIntoSingleComponent(fn)) throw new Error('Expanded singleton was incorrectly treated as explicitly folded');
if (foldEngine.getFoldType(entry) !== 'sequence' || foldEngine.getFoldType(exit) !== 'sequence') throw new Error('Boundary places are not eligible for the usual Sequence action');
const completion = foldEngine.executeFoldEntireFunction(fn);
if (!completion.success || !completion.complete || completion.passes !== 0) throw new Error('Singleton completion failed: ' + JSON.stringify(completion));
if (!fn.hasClass('collapsed-compound') || !fn.data('label').includes('create_board (c_')) throw new Error('Function did not enter the brown component-style collapsed state');
if (cy.nodes().filter(n => n.data('parent') === 'fn').length !== 1) throw new Error('Expected one opaque child inside the function');
const component = cy.nodes().filter(n => n.data('parent') === 'fn')[0];
const componentId = component.id();
if (!component.data('is_opaque') || component.data('tau') !== 2.5 || component.data('omega') !== 0) throw new Error('Opaque child did not preserve weight and zero penalty');
if (!component.data('consumedSubnet') || !component.data('consumedSubnet').atomicFunctionCompletion) throw new Error('Missing atomic singleton restoration record');
if (!entry.inside() || !exit.inside() || !cy.getElementById('t_before').length || !cy.getElementById('t_after').length) throw new Error('Function completion changed caller graph elements');
if (foldEngine.calculateSMScore() !== originalSm) throw new Error('Singleton completion changed Structuredness Metric');
const completedSnapshot = parseFoldStateSnapshot(serializeFoldStateSnapshot({ cy, engine: foldEngine, document: documentContext }));
const resumedCy = cytoscape({ elements: completedSnapshot.elements });
const resumedEngine = new LiveFoldReductionEngine(resumedCy);
resumedEngine.cfg = completedSnapshot.engine.cfg;
resumedEngine.stepCounter = completedSnapshot.engine.stepCounter;
resumedEngine.rememberedCustomNames = new Map(completedSnapshot.engine.rememberedCustomNames);
const resumedFunction = resumedCy.getElementById('fn');
if (!resumedFunction.hasClass('collapsed-compound') || !resumedCy.getElementById(componentId).length) throw new Error('Completed singleton save/open changed its state');
const resumedUnfold = resumedEngine.executeComponentLocalUnfold(resumedFunction);
if (!resumedUnfold.success || resumedCy.getElementById('fn').hasClass('collapsed-compound') || !resumedCy.getElementById('t_return').length) throw new Error('Completed snapshot could not be locally unfolded');
if (resumedEngine.getFoldType(resumedCy.getElementById('p_entry')) !== 'sequence' || !resumedEngine.executeSinglePlaceContraction(resumedCy.getElementById('p_entry')).success) throw new Error('Completed snapshot could not continue folding after local unfold');
resumedCy.destroy();
const stepAfterFold = foldEngine.stepCounter;
const repeated = foldEngine.executeFoldEntireFunction(fn);
if (repeated.success || !repeated.complete || foldEngine.stepCounter !== stepAfterFold || cy.getElementById(componentId).length !== 1) throw new Error('Repeated function action was not a safe no-op');
const unfolded = foldEngine.executeComponentLocalUnfold(fn);
if (!unfolded.success || fn.hasClass('collapsed-compound')) throw new Error('Component-Local Unfold failed to restore expanded function');
const restored = cy.getElementById('t_return');
if (!restored.length || restored.data('function_ref') !== 'objects.py::create_board@28:0') throw new Error('Function reference metadata was not restored');
for (const [id, source, target, weight, custom] of [['a1','p_entry','t_return',3,'return-in'],['a2','t_return','p_exit',4,'return-out']]) {
  const arc = cy.getElementById(id);
  if (!arc.length || arc.data('source') !== source || arc.data('target') !== target || arc.data('weight') !== weight || arc.data('custom') !== custom) throw new Error('Original arc was not exactly restored: ' + id);
}
if (foldEngine._ordinarySingletonTransition(fn).id() !== 't_return') throw new Error('Restored function is not an ordinary singleton');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Ordinary singleton completion failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_ordinary_singleton_sidebar_action_and_boundary_sequence_unfold_preserve_prior_state(self):
        net = """{
  compounds: [{ id: 'caller', label: 'caller()' }, { id: 'fn', label: 'create_board()', function_name: 'create_board', parent: 'caller' }],
  places: [{ id: 'entry', parent: 'caller' }, { id: 'exit', parent: 'caller' }],
  transitions: [{ id: 'before', parent: 'caller' }, { id: 'body', parent: 'fn', tau: 1.75 }, { id: 'after', parent: 'caller' }],
  arcs: [{ source: 'before', target: 'entry' }, { source: 'entry', target: 'body' }, { source: 'body', target: 'exit' }, { source: 'exit', target: 'after' }]
}"""
        test_logic = f"""
const DAGRE_LAYOUT_OPTIONS = {{ name: 'dagre' }};
let layoutCount = 0;
cy.layout = function() {{ layoutCount++; return {{ run: function() {{}} }}; }};
cy.zoom(1.4); cy.pan({{ x: 27, y: -13 }});
const compound = cy.getElementById('fn');
openInspector(compound);
if (hudBtnFoldEntireFunction.style.display !== 'block') throw new Error('Singleton function action was hidden initially');
hudBtnFoldEntireFunction.click();
if (!compound.hasClass('collapsed-compound') || !inspectorActionResult.textContent.includes('fully collapsed')) throw new Error('Sidebar did not complete singleton function');
if (layoutCount !== 1 || cy.zoom() !== 1.4 || cy.pan().x !== 27 || cy.pan().y !== -13) throw new Error('Sidebar action did not preserve the viewport with one layout');
if (hudBtnFoldEntireFunction.style.display !== 'none') throw new Error('Fold action remained visible after completion');
const component = cy.nodes().filter(n => n.data('parent') === 'fn')[0];
const componentId = component.id();
const trigger = cy.getElementById('entry');
if (foldEngine.getFoldType(trigger) !== 'sequence') throw new Error('Entry was not eligible after explicit function folding');
const boundaryFold = foldEngine.executeSinglePlaceContraction(trigger);
if (!boundaryFold.success) throw new Error('Surrounding boundary Sequence fold failed: ' + boundaryFold.message);
const restoredBoundary = foldEngine.executeComponentLocalUnfold(cy.getElementById(boundaryFold.node.id()));
const restoredCompound = cy.getElementById('fn');
if (!restoredBoundary.success || !restoredCompound.hasClass('collapsed-compound') || !cy.getElementById(componentId).length) throw new Error('Boundary unfold did not restore the prior explicitly collapsed function state');
const functionUnfold = foldEngine.executeComponentLocalUnfold(restoredCompound);
if (!functionUnfold.success || cy.getElementById('fn').hasClass('collapsed-compound') || !cy.getElementById('body').length) throw new Error('Function unfold did not restore the ordinary singleton: ' + JSON.stringify({{result:functionUnfold, compound:cy.getElementById('fn').json(), children:cy.nodes().filter(n => n.data('parent') === 'fn').map(n => n.json())}}));
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Singleton sidebar/boundary behavior failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_compound_inspector_offers_action_and_reports_completion(self):
        html = _read_template_html()
        self.assertIn('id="hud-btn-fold-entire-function"', html)
        self.assertIn('id="inspector-action-result"', html)
        self.assertIn("foldEngine.executeFoldEntireFunction(compoundNode)", html)
        net_literal = """{
  compounds: [
    { id: 'function_process', function_name: 'process', label: 'process()' }
  ],
  places: [
    { id: 'p0', label: 'start' },
    { id: 'p1', label: 'middle', parent: 'function_process' },
    { id: 'p2', label: 'end' }
  ],
  transitions: [
    { id: 't0', label: 'first', parent: 'function_process' },
    { id: 't1', label: 'second', parent: 'function_process' }
  ],
  arcs: [
    { source: 'p0', target: 't0' },
    { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' },
    { source: 't1', target: 'p2' }
  ]
}"""
        test_logic = f"""
const DAGRE_LAYOUT_OPTIONS = {{ name: 'dagre' }};
let layoutCount = 0;
cy.layout = function() {{ layoutCount++; return {{ run: function() {{}} }}; }};
cy.zoom(1.5);
cy.pan({{ x: 31, y: -12 }});
const compound = cy.getElementById('function_process');
openInspector(compound);
if (hudBtnFoldEntireFunction.style.display !== 'block') throw new Error('Compound fold action was hidden');
hudBtnFoldEntireFunction.click();
if (!compound.hasClass('collapsed-compound')) throw new Error('Compound was not collapsed');
if (hudBtnFoldEntireFunction.style.display !== 'none') throw new Error('Completed compound action remained enabled');
if (!inspectorActionResult.textContent.includes('fully collapsed')) throw new Error('Completion was not reported');
if (layoutCount !== 1) throw new Error('Expected one final layout');
if (cy.zoom() !== 1.5 || cy.pan().x !== 31 || cy.pan().y !== -12) throw new Error('Camera changed');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net_literal, test_logic))
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_unresolved_call_reappears_orange_after_saved_function_unfold(self):
        net = """{
  compounds: [
    { id: 'caller', label: 'caller()' },
    { id: 'fn', label: 'load_plugin()', function_name: 'load_plugin', parent: 'caller' }
  ],
  places: [
    { id: 'p_entry', label: 'caller entry', parent: 'caller', initial_tokens: 1 },
    { id: 'p_exit', label: 'caller exit', parent: 'caller' }
  ],
  transitions: [
    { id: 't_unresolved', label: 'call: optional_plugin.run()', line_number: 42, parent: 'fn', resolved: false,
      metadata: { resolved: false, resolution_reason: 'No project definition was indexed' } }
  ],
  arcs: [
    { source: 'p_entry', target: 't_unresolved' },
    { source: 't_unresolved', target: 'p_exit' }
  ]
}"""
        test_logic = r"""
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const expectedReason = 'No project definition was indexed';
function assertUnresolvedOrangeCall(graph, stage) {
  const call = graph.getElementById('t_unresolved');
  if (!call.length) throw new Error(stage + ': unresolved call node is missing');
  if (call.data('label') !== 'call: optional_plugin.run() (line 42)' ||
      call.data('raw_label') !== 'call: optional_plugin.run()' ||
      call.data('line_number') !== 42) {
    throw new Error(stage + ': unresolved call identity, label, or source location changed');
  }
  if (call.data('resolved') !== false || !call.hasClass('transition') || !call.hasClass('unresolved') ||
      call.data('fillcolor') !== '#e65100') {
    throw new Error(stage + ': unresolved call lost its unresolved orange presentation');
  }
  const metadata = call.data('metadata') || {};
  if (metadata.resolved !== false || metadata.resolution_reason !== expectedReason) {
    throw new Error(stage + ': unresolved call resolution metadata changed: ' + JSON.stringify(metadata));
  }
}

assertUnresolvedOrangeCall(cy, 'before fold');
const fn = cy.getElementById('fn');
openInspector(fn);
if (hudBtnFoldEntireFunction.style.display !== 'block') throw new Error('Function fold action was hidden');
hudBtnFoldEntireFunction.click();
if (!fn.hasClass('collapsed-compound') || cy.getElementById('t_unresolved').length) {
  throw new Error('Function did not fold around the unresolved call: ' + inspectorActionResult.textContent +
    '; function classes=' + fn.classes() + '; call exists=' + Boolean(cy.getElementById('t_unresolved').length));
}

const documentContext = {
  title: 'load_plugin', sourceFile: '/src/plugins.py', filename: 'plugins.py', functionName: 'caller', mode: 'fold',
  originalNet: net, compounds: net.compounds, foldSteps: [], calleeNets: {}, expandedNodes: [],
  playback: { currentStep: 0, totalSteps: 0 }
};
const saved = parseFoldStateSnapshot(serializeFoldStateSnapshot({ cy, engine: foldEngine, document: documentContext }));
const resumedCy = cytoscape({ elements: saved.elements });
const resumedEngine = new LiveFoldReductionEngine(resumedCy);
resumedEngine.cfg = saved.engine.cfg;
resumedEngine.stepCounter = saved.engine.stepCounter;
resumedEngine.rememberedCustomNames = new Map(saved.engine.rememberedCustomNames);
const resumedFn = resumedCy.getElementById('fn');
if (!resumedFn.hasClass('collapsed-compound')) throw new Error('Saved function did not reopen collapsed');
const unfolded = resumedEngine.executeComponentLocalUnfold(resumedFn);
if (!unfolded.success || resumedFn.hasClass('collapsed-compound')) {
  throw new Error('Reopened function could not be locally unfolded: ' + JSON.stringify(unfolded));
}
assertUnresolvedOrangeCall(resumedCy, 'after save/open/unfold');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Unresolved-call fold/unfold restoration failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_fold_entire_function_repeats_until_compound_is_collapsed(self):
        net_literal = """{
  compounds: [
    { id: 'function_process', function_name: 'process', label: 'process()' }
  ],
  places: [
    { id: 'p0', label: 'start' },
    { id: 'p1', label: 'middle', parent: 'function_process' },
    { id: 'p2', label: 'end' }
  ],
  transitions: [
    { id: 't0', label: 'first', parent: 'function_process' },
    { id: 't1', label: 'second', parent: 'function_process' }
  ],
  arcs: [
    { source: 'p0', target: 't0' },
    { source: 't0', target: 'p1' },
    { source: 'p1', target: 't1' },
    { source: 't1', target: 'p2' }
  ]
}"""
        test_logic = """
const result = foldEngine.executeFoldEntireFunction('function_process');
const compound = cy.getElementById('function_process');
if (!result.success || !result.complete || result.folded.length !== 1) {
  throw new Error('Expected one local fold to complete the function: ' + JSON.stringify(result));
}
if (!compound.hasClass('collapsed-compound')) {
  throw new Error('Function compound did not enter its collapsed state');
}
if (result.passes < 1) throw new Error('No batch pass was run');
console.log('PASS');
"""
        node_script = _setup_live_fold_test_harness(net_literal, test_logic)
        proc = _run_node_script(node_script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_fused_function_entrance_loop_head_is_scoped_state_machine_and_reversible(self):
        net = """{
  compounds: [
    { id: 'caller', label: 'caller()' },
    { id: 'fn', label: 'isBoardFull()', function_name: 'isBoardFull', parent: 'caller' },
    { id: 'sibling', label: 'sibling()', parent: 'caller' }
  ],
  places: [
    { id: 'p80', label: 'caller boundary / loop head', parent: 'caller', initial_tokens: 1 },
    { id: 'p2', label: 'loop body', parent: 'fn', initial_tokens: 0 },
    { id: 'p85', label: 'caller exit', parent: 'caller', initial_tokens: 0 },
    { id: 'q0', parent: 'sibling' }, { id: 'q1', parent: 'sibling' }, { id: 'q2', parent: 'sibling' }
  ],
  transitions: [
    { id: 'merge_t93', label: 'caller merge', parent: 'caller', tau: 1 },
    { id: 'for_cell', label: 'for cell', parent: 'fn', tau: 1 },
    { id: 'else_loop', label: 'else / loop back', parent: 'fn', tau: 1 },
    { id: 'c_137', label: 'check_space ; return False', parent: 'fn', tau: 2.5 },
    { id: 'c_103', label: 'loop exit ; return True', parent: 'fn', tau: 1.5 },
    { id: 'after', label: 'caller continuation', parent: 'caller', tau: 1 },
    { id: 'sibling_before', parent: 'sibling', tau: 1 },
    { id: 'sibling_middle', parent: 'sibling', tau: 1 },
    { id: 'sibling_after', parent: 'sibling', tau: 1 }
  ],
  arcs: [
    { id: 'caller_in', source: 'merge_t93', target: 'p80' },
    { id: 'a_for_in', source: 'p80', target: 'for_cell' },
    { id: 'a_for_out', source: 'for_cell', target: 'p2' },
    { id: 'a_else_in', source: 'p2', target: 'else_loop' },
    { id: 'a_else_back', source: 'else_loop', target: 'p80' },
    { id: 'a_return_in', source: 'p2', target: 'c_137' },
    { id: 'a_return_out', source: 'c_137', target: 'p85' },
    { id: 'a_loop_exit_in', source: 'p80', target: 'c_103' },
    { id: 'a_loop_exit_out', source: 'c_103', target: 'p85' },
    { id: 'caller_out', source: 'p85', target: 'after' },
    { id: 'sibling_0', source: 'q0', target: 'sibling_before' },
    { id: 'sibling_1', source: 'sibling_before', target: 'q1' },
    { id: 'sibling_2', source: 'q1', target: 'sibling_middle' },
    { id: 'sibling_3', source: 'sibling_middle', target: 'q2' },
    { id: 'sibling_4', source: 'q2', target: 'sibling_after' }
  ]
}"""
        test_logic = f"""
const {{ serializeFoldStateSnapshot, parseFoldStateSnapshot }} = require('./code2petri/viewer/engine/session_snapshot.js');
const DAGRE_LAYOUT_OPTIONS = {{ name: 'dagre' }};
let layoutCount = 0;
cy.layout = function() {{ layoutCount++; return {{ run: function() {{}} }}; }};
cy.zoom(1.35);
cy.pan({{ x: 24, y: -17 }});
['caller_in', 'a_for_in', 'a_for_out', 'a_else_in', 'a_else_back', 'a_return_in', 'a_return_out', 'a_loop_exit_in', 'a_loop_exit_out', 'caller_out']
  .forEach(function(id, index) {{ cy.getElementById(id).data('weight', index + 1); }});

function canonical(value) {{
  if (Array.isArray(value)) return value.map(canonical);
  if (!value || typeof value !== 'object') return value;
  return Object.keys(value).sort().reduce(function(result, key) {{ result[key] = canonical(value[key]); return result; }}, {{}});
}}
function fingerprint(graph) {{
  return JSON.stringify(graph.elements().map(function(element) {{
    const data = Object.assign({{}}, element.data());
    delete data.function_fold_scope;
    const derivedTriggerClasses = new Set([
      'contractible', 'contractible-sequence', 'contractible-choice', 'contractible-while',
      'contractible-state-machine', 'contractible-well-structured', 'contractible-unstructured'
    ]);
    return canonical({{
      id: element.id(),
      group: element.isNode() ? 'nodes' : 'edges',
      data: data,
      classes: element.classes().filter(function(className) {{ return !derivedTriggerClasses.has(className); }}).join(' '),
      position: element.isNode() ? element.position() : undefined
    }});
  }}).sort(function(left, right) {{ return left.id.localeCompare(right.id); }}));
}}
const before = fingerprint(cy);
const originalSm = foldEngine.calculateSMScore();
const candidates = foldEngine.getActiveStructuralCandidates('fn');
const candidate = candidates.state_machine && candidates.state_machine[0];
if (!candidate) throw new Error('Scoped discovery did not recognize the fused entrance/loop-head State Machine');
if (candidate.tauSum !== 6 || candidate.tauNew !== 12 || candidate.omega !== 6) {{
  throw new Error('Scoped State Machine candidate changed its existing weight calculation: ' + JSON.stringify(candidate));
}}
const scopeFitNet = {{
  compounds: [{{ id: 'scope_caller' }}, {{ id: 'scope_fn', parent: 'scope_caller', function_name: 'scope_fn' }}],
  places: [
    {{ id: 'scope_entry', parent: 'scope_caller' }},
    {{ id: 'scope_intermediate', parent: 'scope_caller' }},
    {{ id: 'scope_exit', parent: 'scope_fn' }}
  ],
  transitions: [{{ id: 'scope_t1', parent: 'scope_fn' }}, {{ id: 'scope_t2', parent: 'scope_fn' }}],
  arcs: [
    {{ source: 'scope_entry', target: 'scope_t1' }}, {{ source: 'scope_t1', target: 'scope_intermediate' }},
    {{ source: 'scope_intermediate', target: 'scope_t2' }}, {{ source: 'scope_t2', target: 'scope_exit' }}
  ]
}};
const scopeFitEngine = new LiveFoldReductionEngine(cytoscape({{ elements: netToElements(scopeFitNet) }}));
const scopeFitResult = scopeFitEngine.executeFoldEntireFunction('scope_fn');
if (scopeFitResult.success || !scopeFitResult.message.includes("out-of-scope node 'scope_intermediate'")) {{
  throw new Error('Fold Entire Function did not surface its scope-fit rejection: ' + scopeFitResult.message);
}}
const tokenNet = JSON.parse(JSON.stringify(net));
tokenNet.arcs = tokenNet.arcs.filter(function(arc) {{ return arc.id !== 'caller_in'; }});
tokenNet.places.find(function(place) {{ return place.id === 'p80'; }}).initial_tokens = 0;
tokenNet.places.find(function(place) {{ return place.id === 'p2'; }}).initial_tokens = 1;
const tokenEngine = new LiveFoldReductionEngine(cytoscape({{ elements: netToElements(tokenNet) }}));
const findTokenCandidates = tokenEngine.sese.findAllScopedSESECandidates.bind(tokenEngine.sese);
tokenEngine.sese.findAllScopedSESECandidates = function(boundaryIds, allowedNodeIds, minTransitions) {{
  return findTokenCandidates(['p80', 'p85'], allowedNodeIds, minTransitions);
}};
const tokenResult = tokenEngine.executeFoldEntireFunction('fn');
if (tokenResult.success || !tokenResult.message.includes("token-bearing interior place 'p2'")) {{
  throw new Error('Fold Entire Function did not surface its component-validation rejection: ' + tokenResult.message);
}}
const nestedNet = JSON.parse(JSON.stringify(net));
nestedNet.compounds.push({{ id: 'protected_inner', parent: 'fn', function_name: 'inner' }});
nestedNet.places.find(function(place) {{ return place.id === 'p80'; }}).initial_tokens = 0;
nestedNet.places.find(function(place) {{ return place.id === 'p2'; }}).parent = 'protected_inner';
nestedNet.places.push({{ id: 'protected_inner_unused', parent: 'protected_inner', initial_tokens: 0 }});
nestedNet.arcs = nestedNet.arcs.filter(function(arc) {{ return arc.id !== 'caller_in'; }});
const nestedEngine = new LiveFoldReductionEngine(cytoscape({{ elements: netToElements(nestedNet) }}));
const findNestedCandidates = nestedEngine.sese.findAllScopedSESECandidates.bind(nestedEngine.sese);
nestedEngine.sese.findAllScopedSESECandidates = function(boundaryIds, allowedNodeIds, minTransitions) {{
  return findNestedCandidates(['p80', 'p85'], allowedNodeIds, minTransitions);
}};
const nestedResult = nestedEngine.executeFoldEntireFunction('fn');
if (nestedResult.success || !nestedResult.message.includes("partially consumes protected nested function 'protected_inner'")) {{
  throw new Error('Fold Entire Function did not surface its protected-boundary rejection: ' + nestedResult.message);
}}
if (foldEngine.hasElementaryReductions('fn')) throw new Error('Fixture unexpectedly has an eligible elementary reduction');
const expectedSm = Number((originalSm - candidate.tauSum + candidate.tauNew).toFixed(2));
const trigger = cy.getElementById('p2');
if (foldEngine.getFoldType(trigger, 'fn') !== 'state_machine' ||
    !trigger.hasClass('contractible-state-machine') || trigger.data('function_fold_scope') !== 'fn') {{
  throw new Error('Function-owned internal trigger did not expose the State Machine fold');
}}
if (!handleFoldReduction(trigger)) throw new Error('Generated viewer trigger did not execute the scoped reduction');
const triggerComponent = cy.getElementById('c_01');
if (!triggerComponent || triggerComponent.data('component_type') !== 'StateMachine') throw new Error('Trigger used a different structural class');
const triggerUnfold = handleRightClickUnfold(cy.getElementById('fn'));
if (!triggerUnfold || !triggerUnfold.success) throw new Error('Trigger fold could not be locally unfolded: ' + JSON.stringify({{ result: triggerUnfold, component: triggerComponent && triggerComponent.json() }}));
if (fingerprint(cy) !== before) throw new Error('Trigger fold/unfold did not exactly restore graph elements');

const callerIn = cy.getElementById('caller_in');
const callerOut = cy.getElementById('caller_out');
const functionNode = cy.getElementById('fn');
const viewportBeforeFunctionFold = {{ zoom: cy.zoom(), pan: Object.assign({{}}, cy.pan()) }};
openInspector(functionNode);
if (hudBtnFoldEntireFunction.style.display !== 'block') {{
  throw new Error('Generated viewer did not expose the Fold Entire Function button');
}}
hudBtnFoldEntireFunction.click();
if (!inspectorActionResult.textContent.includes('fully collapsed')) throw new Error('Function button did not report completion');
if (!functionNode.hasClass('collapsed-compound')) throw new Error('Completed function did not enter collapsed state');
if (cy.getElementById('p80').data('initial_tokens') !== 1 || cy.getElementById('p80').data('parent') !== 'caller' ||
    !cy.getElementById('p85').length || callerIn.data('source') !== 'merge_t93' || callerIn.data('target') !== 'p80' ||
    callerOut.data('source') !== 'p85' || callerOut.data('target') !== 'after') {{
  throw new Error('Caller anchors, token, hierarchy, or caller arcs changed');
}}
if (!cy.getElementById('q1').length || !foldEngine.canSinglePlaceContract(cy.getElementById('q1')).ok) {{
  throw new Error('Unrelated sibling content or its elementary fold changed');
}}
const foldedChild = cy.nodes().filter(function(node) {{ return node.data('parent') === 'fn'; }})[0];
if (!foldedChild || foldedChild.data('component_type') !== 'StateMachine' ||
    Math.abs(foldedChild.data('tau') - candidate.tauNew) > 1e-9 ||
    Math.abs(foldEngine.calculateSMScore() - expectedSm) > 1e-9) {{
  throw new Error('State Machine weight or Structuredness Metric calculation changed');
}}
if (hudBtnFoldEntireFunction.style.display !== 'none') throw new Error('Completed function button remained enabled');
if (cy.zoom() !== viewportBeforeFunctionFold.zoom || cy.pan().x !== viewportBeforeFunctionFold.pan.x ||
    cy.pan().y !== viewportBeforeFunctionFold.pan.y) throw new Error('Fold Entire Function changed the viewport');

const documentContext = {{
  title: 'isBoardFull', sourceFile: '/src/logic.py', filename: 'logic.py', functionName: 'isBoardFull', mode: 'fold',
  originalNet: net, compounds: net.compounds, foldSteps: [], calleeNets: {{}}, expandedNodes: [],
  playback: {{ currentStep: 0, totalSteps: 0 }}
}};
const saved = parseFoldStateSnapshot(serializeFoldStateSnapshot({{ cy, engine: foldEngine, document: documentContext }}));
if (saved.viewport.zoom !== viewportBeforeFunctionFold.zoom || saved.viewport.pan.x !== viewportBeforeFunctionFold.pan.x ||
    saved.viewport.pan.y !== viewportBeforeFunctionFold.pan.y) throw new Error('Saved session did not retain the viewport');
const resumedCy = cytoscape({{ elements: saved.elements }});
const resumedEngine = new LiveFoldReductionEngine(resumedCy);
resumedEngine.cfg = saved.engine.cfg;
resumedEngine.stepCounter = saved.engine.stepCounter;
resumedEngine.rememberedCustomNames = new Map(saved.engine.rememberedCustomNames);
if (!resumedCy.getElementById('fn').hasClass('collapsed-compound')) throw new Error('Saved function did not reopen collapsed');
const resumedUnfold = resumedEngine.executeComponentLocalUnfold(resumedCy.getElementById('fn'));
const resumedFingerprint = fingerprint(resumedCy);
if (!resumedUnfold.success || resumedFingerprint !== before) {{
  const expectedById = new Map(JSON.parse(before).map(function(item) {{ return [item.id, item]; }}));
  const actualById = new Map(JSON.parse(resumedFingerprint).map(function(item) {{ return [item.id, item]; }}));
  const differences = Array.from(new Set([...expectedById.keys(), ...actualById.keys()])).filter(function(id) {{
    return JSON.stringify(expectedById.get(id)) !== JSON.stringify(actualById.get(id));
  }}).slice(0, 8).map(function(id) {{ return {{ id: id, expected: expectedById.get(id), actual: actualById.get(id) }}; }});
  throw new Error('Saved function local unfold did not exactly restore the original graph: ' + JSON.stringify(differences));
}}
if (resumedCy.getElementById('p80').data('initial_tokens') !== 1 || !resumedCy.getElementById('q1').length) {{
  throw new Error('Save/open/unfold changed tokens or sibling hierarchy');
}}
const resumedFold = resumedEngine.executeFoldEntireFunction('fn');
if (!resumedFold.complete || !resumedFold.folded.some(function(item) {{ return item.foldType === 'state_machine'; }})) {{
  throw new Error('The reopened function could not continue folding');
}}

const leakyNet = JSON.parse(JSON.stringify(net));
leakyNet.places.push({{ id: 'escape_sink', parent: 'caller' }});
leakyNet.transitions.push({{ id: 'escape_to_caller', parent: 'caller' }});
leakyNet.arcs.push(
  {{ source: 'p2', target: 'escape_to_caller' }},
  {{ source: 'escape_to_caller', target: 'escape_sink' }}
);
const leakyCy = cytoscape({{ elements: netToElements(leakyNet) }});
const leakyEngine = new LiveFoldReductionEngine(leakyCy);
if (leakyEngine.detectStateMachines('fn').length !== 0) throw new Error('Scoped discovery accepted a candidate with an interior crossing edge');
const leakyBefore = fingerprint(leakyCy);
const leakyResult = leakyEngine.executeFoldEntireFunction('fn');
if (leakyResult.success || leakyResult.complete || fingerprint(leakyCy) !== leakyBefore) {{
  throw new Error('An unsafe scope crossing was forced through a function fold');
}}
if (!leakyResult.message.includes('interior node') || !leakyResult.message.includes('outside the candidate')) {{
  throw new Error('Function fold did not report why the crossing-edge candidate was rejected: ' + leakyResult.message);
}}
const fallbackNet = {{
  compounds: [{{ id: 'fallback_fn', function_name: 'fallback' }}],
  places: [{{ id: 'isolated', parent: 'fallback_fn', initial_tokens: 0 }}],
  transitions: [], arcs: []
}};
const fallbackCy = cytoscape({{ elements: netToElements(fallbackNet) }});
const fallbackEngine = new LiveFoldReductionEngine(fallbackCy);
const fallbackResult = fallbackEngine.executeFoldEntireFunction('fallback_fn');
if (fallbackResult.success || !fallbackResult.message.includes('no elementary reduction or contained SESE region')) {{
  throw new Error('Function fold did not explain when no candidate fits its scope: ' + fallbackResult.message);
}}
if (layoutCount < 2) throw new Error('Expected the generated trigger and Fold Entire Function layouts');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Fused entrance/loop-head fold failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


    def test_multiple_caller_continuations_explain_selected_function_scope(self):
        fixture_path = os.path.join(
            os.path.dirname(__file__),
            "fixtures",
            "dots_and_boxes_edge_for_move_scope.json",
        )
        with open(fixture_path, "r", encoding="utf-8") as fixture_file:
            fixture = json.load(fixture_file)
        net = json.dumps(fixture)
        test_logic = r"""
const first = foldEngine.executeFoldEntireFunction(net.scopeId);
if (first.success || first.complete) throw new Error('Unsupported two-exit interface was forced through a fold: ' + JSON.stringify(first));
if (!first.message.includes('multiple caller continuations') ||
    !first.message.includes('except_entry') || !first.message.includes('try_exit')) {
  throw new Error('Function result did not explain its own two-exit interface: ' + first.message);
}
if (first.message.includes('c_80')) throw new Error('Unrelated sibling candidate became the function explanation: ' + first.message);

const reordered = JSON.parse(JSON.stringify(net));
reordered.arcs.reverse();
reordered.transitions.reverse();
const reorderedCy = cytoscape({ elements: netToElements(reordered) });
const reorderedEngine = new LiveFoldReductionEngine(reorderedCy);
const second = reorderedEngine.executeFoldEntireFunction(net.scopeId);
if (second.message !== first.message) throw new Error('Candidate ordering changed the function-scope explanation: ' + second.message);
reorderedCy.destroy();
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Multiple-exit function scope report failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_external_exit_diagnostic_outranks_unrelated_sibling_candidate(self):
        fixture_path = os.path.join(
            os.path.dirname(__file__),
            "fixtures",
            "function_scope_external_exits.json",
        )
        with open(fixture_path, "r", encoding="utf-8") as fixture_file:
            fixture = json.load(fixture_file)
        net = json.dumps(fixture)
        test_logic = r"""
function assertExternalExitReason(result, expectedPhrase, expectedLabels) {
  if (result.success || result.complete) throw new Error('Unsupported multi-exit scope was folded: ' + JSON.stringify(result));
  if (!result.message.includes(expectedPhrase)) {
    throw new Error('Function result did not explain its external exits: ' + result.message);
  }
  for (const label of expectedLabels) {
    if (!result.message.includes(label)) throw new Error('Function result omitted ' + label + ': ' + result.message);
  }
  if (result.message.includes('c_41') || result.message.includes('out-of-scope node')) {
    throw new Error('An unrelated sibling candidate became the function explanation: ' + result.message);
  }
}

assertExternalExitReason(
  foldEngine.executeFoldEntireFunction('coerce_direct'),
  'multiple caller continuations',
  ['try_exit', 'except_entry']
);

const outerExceptionCy = cytoscape({ elements: netToElements(net) });
const outerExceptionEngine = new LiveFoldReductionEngine(outerExceptionCy);
assertExternalExitReason(
  outerExceptionEngine.executeFoldEntireFunction('coerce_outer_exception'),
  'multiple external continuations',
  ['normal_return', 'exception_end']
);
outerExceptionCy.destroy();
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"External-exit scope report failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_fresh_export_preserves_exception_alternatives_and_reports_scope_exits(self):
        fixture_path = os.path.join(
            os.path.dirname(__file__),
            "fixtures",
            "dots_and_boxes_edge_for_move_fresh.json",
        )
        with open(fixture_path, "r", encoding="utf-8") as fixture_file:
            fixture = json.load(fixture_file)

        place_by_id = {place["id"]: place for place in fixture["places"]}
        transition_by_id = {transition["id"]: transition for transition in fixture["transitions"]}
        exception_exit = next(place for place in place_by_id.values() if place.get("label") == "except_entry")
        normal_exit = next(place for place in place_by_id.values() if place.get("label") == "try_exit")
        outgoing = {}
        for arc in fixture["arcs"]:
            if arc["source"] in transition_by_id:
                outgoing.setdefault(arc["source"], set()).add(arc["target"])

        exception_sources = {
            transition_id
            for transition_id, targets in outgoing.items()
            if exception_exit["id"] in targets
        }
        normal_sources = {
            transition_id
            for transition_id, targets in outgoing.items()
            if normal_exit["id"] in targets
        }
        self.assertTrue(exception_sources, "Fresh inlining lost the caller exception continuation")
        self.assertTrue(normal_sources, "Fresh inlining lost the caller normal continuation")
        self.assertFalse(
            exception_sources & normal_sources,
            "A single fresh-export transition activates both caller continuations",
        )

        net = json.dumps(fixture)
        test_logic = r"""
const first = foldEngine.executeFoldEntireFunction(net.scopeId);
if (!first.success || first.complete || first.folded.length === 0) {
  throw new Error('Fresh export did not retain safe internal progress while stopping at its two-exit boundary: ' + JSON.stringify(first));
}
if (!first.message.includes('multiple caller continuations') ||
    !first.message.includes('except_entry') || !first.message.includes('try_exit')) {
  throw new Error('Fresh export result did not explain its own caller interface: ' + first.message);
}
const reordered = JSON.parse(JSON.stringify(net));
reordered.arcs.reverse();
reordered.transitions.reverse();
const reorderedCy = cytoscape({ elements: netToElements(reordered) });
const reorderedEngine = new LiveFoldReductionEngine(reorderedCy);
const second = reorderedEngine.executeFoldEntireFunction(net.scopeId);
if (second.message !== first.message) throw new Error('Fresh export candidate order changed its explanation: ' + second.message);
reorderedCy.destroy();
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(net, test_logic))
        self.assertEqual(proc.returncode, 0, f"Fresh export scope action failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


class TestFoldStateSnapshotValidation(unittest.TestCase):
    def test_reduction_outcome_snapshot_round_trip_and_validation(self):
        script = r"""
const { parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
function snapshot(reductionFields) {
  const document = Object.assign({
    title: 'Example', sourceFile: '/src/example.py', filename: 'example.py',
    functionName: 'answer', mode: 'fold',
    originalNet: { places: [], transitions: [], arcs: [] }, compounds: [], foldSteps: [],
    calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 }
  }, reductionFields || {});
  return { schemaVersion: 1, snapshotType: 'code2petri-fold-state', elements: [],
    engine: { stepCounter: 0, cfg: {}, rememberedCustomNames: [] },
    viewport: { zoom: 1, pan: { x: 0, y: 0 } }, document };
}
const legacy = parseFoldStateSnapshot(snapshot());
if (Object.prototype.hasOwnProperty.call(legacy.document, 'reductionOutcome')) {
  throw new Error('Legacy snapshot was assigned unsupported completion evidence');
}
const incomplete = parseFoldStateSnapshot(snapshot({
  finalSm: null, reductionOutcome: 'incomplete', finalSmAvailable: false,
  accumulatedReductionWeight: 22, incompleteReason: 'Two exit places remain.'
}));
if (incomplete.document.accumulatedReductionWeight !== 22 ||
    incomplete.document.reductionOutcome !== 'incomplete' || incomplete.document.finalSm !== null) {
  throw new Error('Incomplete reduction evidence did not round-trip');
}
const complete = parseFoldStateSnapshot(snapshot({
  finalSm: 13, reductionOutcome: 'completed_unstructured', finalSmAvailable: true,
  accumulatedReductionWeight: 13, incompleteReason: null
}));
if (complete.document.finalSm !== 13 || !complete.document.finalSmAvailable) {
  throw new Error('Completed reduction evidence did not round-trip');
}
for (const fields of [
  { finalSm: 0, reductionOutcome: 'incomplete', finalSmAvailable: false,
    accumulatedReductionWeight: 22, incompleteReason: 'Two exits remain.' },
  { finalSm: null, reductionOutcome: 'incomplete', finalSmAvailable: false,
    accumulatedReductionWeight: 22, incompleteReason: '' },
  { finalSm: null, reductionOutcome: 'completed_structured', finalSmAvailable: true,
    accumulatedReductionWeight: 13, incompleteReason: null },
  { finalSm: null, reductionOutcome: 'unknown', finalSmAvailable: false,
    accumulatedReductionWeight: NaN, incompleteReason: null }
]) {
  let rejected = false;
  try { parseFoldStateSnapshot(snapshot(fields)); }
  catch (error) { rejected = error.message.includes('Invalid Fold State Snapshot'); }
  if (!rejected) throw new Error('Malformed reduction outcome metadata was accepted');
}
console.log('PASS');
""";
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PASS", proc.stdout)

    def test_recovers_known_composite_null_score_browser_download(self):
        script = r"""
const fs = require('fs');
const crypto = require('crypto');
const { parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const filename = '.scratch/code2petri/exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/user-sessions/ui_session_save-7.json';
const bytes = fs.readFileSync(filename, 'utf8');
if (crypto.createHash('sha256').update(bytes).digest('hex') !==
    'dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf') {
  throw new Error('The retained failing browser download changed');
}
const source = JSON.parse(bytes);
const restored = parseFoldStateSnapshot(source);
if (source.document.finalSm !== null) throw new Error('Parser mutated its caller-owned input');
if (Object.prototype.hasOwnProperty.call(restored.document, 'finalSm')) {
  throw new Error('Known stray null finalSm was not normalized on the parser copy');
}
if (Object.prototype.hasOwnProperty.call(restored.document, 'reductionOutcome')) {
  throw new Error('Recovery invented completion evidence');
}
if (restored.elements.length !== 41 || restored.viewport.zoom !== 0.45 ||
    restored.viewport.pan.x !== 280 || restored.viewport.pan.y !== 40) {
  throw new Error('Recovered browser download lost graph or viewport data');
}
const legacy = JSON.parse(fs.readFileSync(
  '.scratch/code2petri/exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-session.json', 'utf8'));
const openedLegacy = parseFoldStateSnapshot(legacy);
if (Object.prototype.hasOwnProperty.call(openedLegacy.document, 'finalSm')) {
  throw new Error('A legacy composite session acquired final-score metadata');
}
const numericLegacy = JSON.parse(bytes);
numericLegacy.document.finalSm = 7;
const openedNumericLegacy = parseFoldStateSnapshot(numericLegacy);
if (openedNumericLegacy.document.finalSm !== 7 ||
    Object.prototype.hasOwnProperty.call(openedNumericLegacy.document, 'reductionOutcome')) {
  throw new Error('Legacy numeric score without completion evidence changed meaning');
}
for (const mutate of [
  doc => { doc.mode = 'fold'; },
  doc => { doc.final_sm = 2200; },
  doc => { doc.finalSmAvailable = false; },
  doc => { doc.final_sm_available = false; },
  doc => { doc.accumulatedReductionWeight = 22; },
  doc => { doc.accumulated_reduction_weight = 22; },
  doc => { doc.incompleteReason = 'Two exits remain.'; },
  doc => { doc.incomplete_reason = 'Two exits remain.'; },
  doc => { doc.reductionOutcome = 'unknown'; }
]) {
  const invalid = JSON.parse(bytes);
  mutate(invalid.document);
  let rejected = false;
  try { parseFoldStateSnapshot(invalid); }
  catch (error) { rejected = error.message.includes('Invalid Fold State Snapshot'); }
  if (!rejected) throw new Error('A snapshot outside the known compatibility signature was normalized');
}
const invalidGraph = JSON.parse(bytes);
invalidGraph.elements.find(element => element.group === 'edges').data.target = 'missing-node';
let malformedRejected = false;
try { parseFoldStateSnapshot(invalidGraph); }
catch (error) { malformedRejected = error.message.includes('graph edge references a missing node'); }
if (!malformedRejected) throw new Error('Normalization bypassed ordinary graph validation');
console.log('PASS');
""";
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PASS", proc.stdout)

    def test_return_metadata_validation_accepts_old_records_and_rejects_malformed(self):
        script = r"""
const { parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
function snapshot(returnMetadata) {
  const document = {
    title: 'Example', sourceFile: '/src/example.py', filename: 'example.py',
    functionName: 'answer', mode: 'fold',
    originalNet: { places: [], transitions: [], arcs: [] }, compounds: [], foldSteps: [],
    calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 }
  };
  if (returnMetadata !== undefined) document.returnMetadata = returnMetadata;
  return { schemaVersion: 1, snapshotType: 'code2petri-fold-state', elements: [],
    engine: { stepCounter: 0, cfg: {}, rememberedCustomNames: [] },
    viewport: { zoom: 1, pan: { x: 0, y: 0 } }, document };
}
const old = parseFoldStateSnapshot(snapshot());
if (old.document.returnMetadata !== undefined) throw new Error('Old snapshot acquired metadata');
const metadata = {
  function_name: 'answer', source_file: '/src/example.py', qualified_name: 'answer',
  definition_location: { line: 1, column: 0 }, analysis_status: 'complete', declared: null,
  inferred_types: ['str'], observed: [], observed_types: [],
  inferred: [{ expression: 'x:y', type: 'str', provenance: 'direct_literal', role: 'call_result',
    source_location: { line: 2, column: 4 }, expression_location: { line: 2, column: 11 },
    evidence: [{ expression: 'x = "a:b"', type: 'str', provenance: 'local_assignment',
      source_location: { line: 1, column: 4 } }] }]
};
const restoredMetadata = parseFoldStateSnapshot(snapshot(metadata)).document.returnMetadata;
if (restoredMetadata.inferred[0].expression !== 'x:y' ||
    restoredMetadata.inferred[0].expression_location.column !== 11 ||
    restoredMetadata.inferred[0].evidence[0].expression !== 'x = "a:b"') {
  throw new Error('New metadata did not survive parsing');
}
const partialMetadata = Object.assign({}, metadata, {
  analysis_status: 'unknown', inferred_types: [], observed_types: ['str'],
  observed: [metadata.inferred[0]]
});
const restoredPartial = parseFoldStateSnapshot(snapshot(partialMetadata)).document.returnMetadata;
if (restoredPartial.analysis_status !== 'unknown' || restoredPartial.observed_types[0] !== 'str' ||
    restoredPartial.observed[0].expression !== 'x:y') {
  throw new Error('Partial observations did not survive parsing');
}
const abnormalMetadata = Object.assign({}, metadata, {
  analysis_status: 'no_normal_return', inferred: [], inferred_types: [], observed: [], observed_types: []
});
if (parseFoldStateSnapshot(snapshot(abnormalMetadata)).document.returnMetadata.analysis_status !== 'no_normal_return') {
  throw new Error('No-normal-return status did not survive parsing');
}
const globalMetadata = Object.assign({}, metadata, {
  function_name: 'Global Scope', qualified_name: 'Global Scope',
  analysis_status: 'not_applicable', inferred: []
});
if (parseFoldStateSnapshot(snapshot(globalMetadata)).document.returnMetadata.analysis_status !== 'not_applicable') {
  throw new Error('Global Scope metadata did not round-trip');
}
const generatorMetadata = Object.assign({}, metadata, {
  function_kind: 'async_generator',
  roles: {
    immediate: { declared: null, analysis_status: 'complete', inferred: [], inferred_types: ['async_generator'], observed: [], observed_types: [] },
    yielded: { declared: null, analysis_status: 'unknown', inferred: [], inferred_types: [], observed: [], observed_types: ['number'] },
    completion: { declared: null, analysis_status: 'not_applicable', inferred: [], inferred_types: [], observed: [], observed_types: [] }
  }
});
const restoredGenerator = parseFoldStateSnapshot(snapshot(generatorMetadata)).document.returnMetadata;
if (restoredGenerator.roles.completion.analysis_status !== 'not_applicable' ||
    restoredGenerator.roles.yielded.observed_types[0] !== 'number') {
  throw new Error('Generator role metadata did not round-trip');
}
function registrySnapshot(registry, functionRef) {
  const value = snapshot();
  value.document.originalNet.function_metadata_registry = registry;
  if (functionRef !== undefined) value.document.originalNet.transitions = [
    { id: 't0', metadata: { function_ref: functionRef } }
  ];
  return value;
}
let rejected = false;
const functionRegistry = { 'answer@/src/example.py:1': metadata };
parseFoldStateSnapshot(registrySnapshot(functionRegistry, 'answer@/src/example.py:1'));
for (const bad of [
  registrySnapshot({ 'answer@/src/example.py:1': Object.assign({}, metadata, { definition_location: null }) }),
  registrySnapshot({ 'answer@/src/example.py:1': Object.assign({}, generatorMetadata, { roles: { yielded: {} } }) }),
  registrySnapshot(functionRegistry, 'missing@/src/example.py:1'),
  registrySnapshot(functionRegistry, '')
]) {
  rejected = false;
  try { parseFoldStateSnapshot(bad); }
  catch (error) { rejected = error.message.includes('Invalid Fold State Snapshot'); }
  if (!rejected) throw new Error('Malformed function registry or reference was accepted');
}
const asyncMetadata = Object.assign({}, metadata, {
  function_kind: 'async_function',
  roles: {
    immediate: { declared: null, analysis_status: 'complete', inferred: [], inferred_types: ['Promise'], observed: [], observed_types: [] },
    awaited: { declared: null, analysis_status: 'complete', inferred: [], inferred_types: ['number'], observed: [], observed_types: [] }
  }
});
if (parseFoldStateSnapshot(snapshot(asyncMetadata)).document.returnMetadata.roles.awaited.inferred_types[0] !== 'number') {
  throw new Error('Async role metadata did not round-trip');
}
rejected = false;
try { parseFoldStateSnapshot(snapshot(Object.assign({}, metadata, { inferred: 'bad' }))); }
catch (error) { rejected = error.message.includes('Invalid Fold State Snapshot'); }
if (!rejected) throw new Error('Malformed return metadata was accepted');
rejected = false;
try { parseFoldStateSnapshot(snapshot(Object.assign({}, generatorMetadata, { roles: { yielded: {} } }))); }
catch (error) { rejected = error.message.includes('Invalid Fold State Snapshot'); }
if (!rejected) throw new Error('Malformed generator role metadata was accepted');
console.log('PASS');
""";
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PASS", proc.stdout)

    def test_generated_viewer_wires_offline_open_without_relayout(self):
        from code2petri.viewer import _load_template

        html = _load_template()
        self.assertIn("reductionOutcome: reductionOutcome", html)
        self.assertRegex(
            html,
            r"reductionOutcome = typeof doc\.reductionOutcome === 'string'\s+\? doc\.reductionOutcome\s+"
            r": \(doc\.mode === 'fold' \? 'unknown' : null\);",
        )
        self.assertIn("const retainedNet = currentGraphToNet();", html)
        self.assertIn("const liveNet = hasReductionOutcome && typeof currentGraphToNet === 'function'", html)
        self.assertIn("calculateNetReductionWeight(reductionWeightNet)", html)
        self.assertIn('id="btn-open-session"', html)
        self.assertIn('id="input-open-session" type="file" accept=".json,.c2p,.html,.htm,.pnml,.xml,application/json,text/html,application/xml"', html)
        self.assertIn("const snapshot = isAnalysis ? analysisExportToSnapshot(input, isPnml) : parseFoldStateSnapshot(input)", html)
        restore_body = re.search(
            r"function restoreFoldStateSnapshot\(snapshot\) \{(.*?)(?=\n      if \(btnOpenSession)",
            html,
            re.S,
        )
        self.assertIsNotNone(restore_body)
        self.assertNotIn("applyLayout", restore_body.group(1))
        self.assertIn("restoreViewport(cy, snapshot.viewport.zoom, snapshot.viewport.pan)", restore_body.group(1))

    def test_open_rejects_invalid_fold_step_before_replacing_active_session(self):
        html = _read_template_html()
        open_handler = re.search(
            r"if \(btnOpenSession && inputOpenSession\) \{.*?(?=\n      if \(btnExportPnml)", html, re.S
        )
        self.assertIsNotNone(open_handler)
        script = r"""
const { parseFoldStateSnapshot: parseSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
let invalidSnapshot = JSON.stringify({
  schemaVersion: 1, snapshotType: 'code2petri-fold-state', elements: [],
  engine: { stepCounter: 0, cfg: {}, rememberedCustomNames: [] },
  viewport: { zoom: 1, pan: { x: 0, y: 0 } },
  document: {
    title: 'Bad', sourceFile: '', filename: '', functionName: '', mode: 'fold',
    originalNet: { places: [], transitions: [], arcs: [] }, compounds: [], foldSteps: [null],
    calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 1 }
  }
});
let activeGraph = 'previous-session';
let restoreCalls = 0;
let historyClearCalls = 0;
let shownError = '';
const btnOpenSession = { listeners: {}, addEventListener: function(name, callback) { this.listeners[name] = callback; }, click: function() {} };
const inputOpenSession = {
  listeners: {}, files: [{ name: 'bad.json' }], value: 'bad.json',
  addEventListener: function(name, callback) { this.listeners[name] = callback; }
};
global.FileReader = function() {
  this.readAsText = function() { this.result = invalidSnapshot; this.onload(); };
};
global.alert = function(message) { shownError = message; };
const parseFoldStateSnapshot = parseSnapshot;
const viewerActionHistory = { clear: () => { historyClearCalls++; } };
const restoreFoldStateSnapshot = () => { restoreCalls++; activeGraph = 'replacement'; viewerActionHistory.clear(); };
__OPEN_HANDLER__
inputOpenSession.listeners.change();
if (restoreCalls !== 0 || activeGraph !== 'previous-session' || historyClearCalls !== 0) throw new Error('Invalid session replaced the active graph or cleared history');
if (!shownError.includes('Invalid Fold State Snapshot')) throw new Error('Invalid session error was not shown');
const invalidNetSnapshot = JSON.parse(invalidSnapshot);
invalidNetSnapshot.document.foldSteps = [];
invalidNetSnapshot.document.playback = { currentStep: 0, totalSteps: 0 };
invalidNetSnapshot.document.originalNet.transitions = [null];
invalidSnapshot = JSON.stringify(invalidNetSnapshot);
shownError = '';
inputOpenSession.listeners.change();
if (restoreCalls !== 0 || activeGraph !== 'previous-session' || historyClearCalls !== 0) throw new Error('Invalid net entry replaced the active graph or cleared history');
if (!shownError.includes('Invalid Fold State Snapshot')) throw new Error('Invalid net entry error was not shown');
invalidNetSnapshot.document.originalNet.transitions = [];
invalidNetSnapshot.document.sidebarVisible = 'hidden';
invalidSnapshot = JSON.stringify(invalidNetSnapshot);
shownError = '';
inputOpenSession.listeners.change();
if (restoreCalls !== 0 || activeGraph !== 'previous-session' || historyClearCalls !== 0) throw new Error('Invalid sidebar state replaced the active graph or cleared history');
if (!shownError.includes('document.sidebarVisible')) throw new Error('Invalid sidebar state error was not shown');
delete invalidNetSnapshot.document.sidebarVisible;
invalidNetSnapshot.document.exceptionOpacity = 0.5;
invalidSnapshot = JSON.stringify(invalidNetSnapshot);
shownError = '';
inputOpenSession.listeners.change();
if (restoreCalls !== 0 || activeGraph !== 'previous-session' || historyClearCalls !== 0) throw new Error('Invalid exception view replaced the active graph or cleared history');
if (!shownError.includes('document.exceptionOpacity')) throw new Error('Invalid exception view error was not shown');
console.log('PASS');
""".replace('__OPEN_HANDLER__', open_handler.group(0))
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_saved_document_context_uses_active_function_identity(self):
        html = _read_template_html()
        context_match = re.search(
            r"function getFoldStateDocumentContext\(\) \{.*?(?=\n      if \(btnSaveSession)", html, re.S
        )
        self.assertIsNotNone(context_match)
        context_function = context_match.group(0).replace("{{TITLE_JSON}}", '"Fallback Title"')
        script = """
const activeDocument = { function_name: 'module.Processor.run', filename: 'processor.py', source_file: '/src/processor.py' };
const exceptionDisplay = { getOpacity: () => 1 };
const payload = { title: 'Processor', document: activeDocument, compounds: [] };
const dockedSidebarVisible = true;
const initialNet = { places: [], transitions: [], arcs: [] };
const foldSteps = [];
const totalSteps = 0;
const currentStep = 0;
const calleeNetsMap = {};
const expandedNodes = new Map();
let reductionOutcome = null;
const stepNets = [initialNet];
function calculateNetReductionWeight(net) { return (net.transitions || []).length; }
__CONTEXT_FUNCTION__
const context = getFoldStateDocumentContext();
if (context.functionName !== 'module.Processor.run') throw new Error('Snapshot lost the explicit active function identity');
if (Object.prototype.hasOwnProperty.call(context, 'finalSm')) throw new Error('No-score composite context wrote null finalSm');
payload.final_sm = undefined;
if (Object.prototype.hasOwnProperty.call(getFoldStateDocumentContext(), 'finalSm')) throw new Error('Undefined legacy score was serialized as null');
payload.final_sm = 7;
if (getFoldStateDocumentContext().finalSm !== 7) throw new Error('Legacy numeric score was dropped');
reductionOutcome = 'unknown';
payload.final_sm_available = false;
payload.incomplete_reason = null;
const unknownContext = getFoldStateDocumentContext();
if (unknownContext.finalSm !== null || unknownContext.finalSmAvailable !== false ||
    unknownContext.reductionOutcome !== 'unknown' || unknownContext.accumulatedReductionWeight !== 0) {
  throw new Error('Unknown outcome fields were not preserved');
}
reductionOutcome = 'incomplete';
payload.final_sm = null;
payload.incomplete_reason = 'Two exits remain.';
const incompleteContext = getFoldStateDocumentContext();
if (incompleteContext.finalSm !== null || incompleteContext.finalSmAvailable !== false ||
    incompleteContext.reductionOutcome !== 'incomplete' || incompleteContext.incompleteReason !== 'Two exits remain.' ||
    incompleteContext.accumulatedReductionWeight !== 0) {
  throw new Error('Incomplete outcome fields were not preserved');
}
payload.final_sm = 7;
payload.final_sm_available = true;
reductionOutcome = 'completed_structured';
const completedContext = getFoldStateDocumentContext();
if (completedContext.finalSm !== 7 || !completedContext.finalSmAvailable ||
    completedContext.reductionOutcome !== 'completed_structured') {
  throw new Error('Completed score fields were changed');
}
console.log('PASS');
""".replace("__CONTEXT_FUNCTION__", context_function)
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_saved_document_context_omits_score_when_reduction_outcome_is_undefined(self):
        html = _read_template_html()
        context_match = re.search(
            r"function getFoldStateDocumentContext\(\) \{.*?(?=\n      if \(btnSaveSession)", html, re.S
        )
        self.assertIsNotNone(context_match)
        context_function = context_match.group(0).replace("{{TITLE_JSON}}", '"Fallback Title"')
        script = r"""
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const activeDocument = {};
const payload = { mode: 'composite', final_sm: null, final_sm_available: false, compounds: [] };
const dockedSidebarVisible = true;
const initialNet = { places: [], transitions: [], arcs: [] };
const foldSteps = [];
const totalSteps = 0;
const currentStep = 0;
const calleeNetsMap = {};
const expandedNodes = new Map();
const exceptionDisplay = { getOpacity: () => 1, setOpacity() {} };
let reductionOutcome;
const stepNets = [initialNet];
function calculateNetReductionWeight(net) { return (net.transitions || []).length; }
__CONTEXT_FUNCTION__
const cy = {
  elements: () => ({ jsons: () => [] }),
  zoom: () => 1,
  pan: () => ({ x: 0, y: 0 })
};
const engine = { stepCounter: 0, cfg: {}, rememberedCustomNames: new Map() };
const documentContext = getFoldStateDocumentContext();
const snapshot = serializeFoldStateSnapshot({ cy, engine, document: documentContext });
const savedJson = JSON.stringify(snapshot);
const reopened = parseFoldStateSnapshot(savedJson);
if (Object.prototype.hasOwnProperty.call(reopened.document, 'finalSm') ||
    Object.prototype.hasOwnProperty.call(reopened.document, 'reductionOutcome')) {
  throw new Error('Outcome-free composite save invented score metadata');
}
console.log('PASS');
""".replace("__CONTEXT_FUNCTION__", context_function)
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_restore_replaces_graph_and_context_without_layout(self):
        html = _read_template_html()
        restore_match = re.search(
            r"function restoreFoldStateSnapshot\(snapshot\) \{.*?(?=\n      if \(btnOpenSession)",
            html,
            re.S,
        )
        self.assertIsNotNone(restore_match)
        script = r"""
const { parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const snapshot = parseFoldStateSnapshot({
  schemaVersion: 1, snapshotType: 'code2petri-fold-state',
  elements: [{ group: 'nodes', data: { id: 'restored' }, classes: 'place' }],
  engine: { stepCounter: 5, cfg: { sequence: 1, choice: 2, loop: 3 }, rememberedCustomNames: [['c_05', 'kept']] },
  viewport: { zoom: 1.5, pan: { x: 20, y: -8 } },
  document: {
    title: 'Restored Doc', sourceFile: '/src/restored.py', filename: 'restored.py', functionName: 'run', mode: 'composite', exceptionOpacity: 0.7,
    originalNet: { places: [{ id: 'start' }], transitions: [], arcs: [] },
    compounds: [], foldSteps: [], finalSm: 1, fullyReducible: true,
    calleeNets: { helper: { places: [], transitions: [], arcs: [] } }, expandedNodes: [],
    playback: { currentStep: 0, totalSteps: 0 }
  }
});
let graph = [{ data: { id: 'old' } }];
let viewport = { zoom: 2, pan: { x: 0, y: 0 } };
let layoutCount = 0;
let closedInspector = 0;
const restoreSequence = [];
const cy = {
  elements: () => ({ jsons: () => graph.slice(), remove: () => { graph = []; } }),
  add: (items) => { graph = graph.concat(items); },
  nodes: () => ({ unselect: () => {} })
};
const captureViewport = () => viewport;
const restoreViewport = (_, zoom, pan) => { restoreSequence.push('viewport'); viewport = { zoom, pan: { ...pan } }; };
let payload = {};
let initialNet = { places: [], transitions: [], arcs: [] };
let foldSteps = [];
let totalSteps = 0;
let currentStep = 0;
let stepNets = [];
let initialSm = 0;
let isFoldMode = false;
let restoredExceptionOpacity = null;
const exceptionDisplay = { setOpacity: value => { restoredExceptionOpacity = value; } };
let restoredSidebarVisible = null;
const setDockedSidebarVisible = (visible) => { restoreSequence.push('sidebar'); restoredSidebarVisible = visible; };
let historyClearCalls = 0;
const viewerActionHistory = { clear: () => { historyClearCalls += 1; } };
const calleeNetsMap = {};
const expandedNodes = new Map();
const foldEngine = { cfg: {}, stepCounter: 0, rememberedCustomNames: new Map(), calculateSMScore: () => 3.6 };
const foldControls = { style: {} }, badgeSm = { style: {} }, valSm = { textContent: '' };
const setActiveDocumentMetadata = (metadata) => { global.activeDocument = metadata; };
const closeInspector = () => { closedInspector++; };
const updateFoldableHighlights = () => {};
const updateBatchPlaceFoldControls = () => {};
const updateUI = () => {};
const updateScoreBadge = () => {};
global.document = { title: '', querySelector: () => ({ textContent: '' }) };
__RESTORE_FUNCTION__
restoreFoldStateSnapshot(snapshot);
if (graph.length !== 1 || graph[0].data.id !== 'restored') throw new Error('Graph was not replaced');
if (restoredExceptionOpacity !== 0.7) throw new Error('Exception opacity preference was not restored');
if (layoutCount !== 0) throw new Error('Restore unexpectedly ran a layout');
if (viewport.zoom !== 1.5 || viewport.pan.x !== 20 || viewport.pan.y !== -8) throw new Error('Viewport was not restored');
if (restoredSidebarVisible !== true || restoreSequence.join(',') !== 'sidebar,viewport') throw new Error('Old snapshot did not default to shown layout before restoring camera');
if (payload.title !== 'Restored Doc' || global.document.title !== 'Restored Doc - code2petri Viewer') throw new Error('Document identity was not restored');
if (reductionOutcome !== null) throw new Error('Composite session was assigned a fold completion outcome');
if (foldEngine.stepCounter !== 5 || foldEngine.cfg.choice !== 2 || !foldEngine.rememberedCustomNames.has('c_05')) throw new Error('Engine state was not restored');
if (initialNet.places[0].id !== 'start' || !calleeNetsMap.helper || closedInspector !== 1) throw new Error('Document context or inspector state was not restored');
if (historyClearCalls !== 1) throw new Error('Successful Open Session did not clear viewer action history');
console.log('PASS');
""".replace('__RESTORE_FUNCTION__', restore_match.group(0))
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_fold_save_open_continue_and_unfold_round_trip(self):
        script = _CANONICAL_SNAPSHOT_ASSERTION_JS + r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { LiveFoldReductionEngine } = require('./code2petri/viewer/engine/reduction_engine.js');
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const sourceElements = [];
for (let i = 0; i < 5; i++) {
  sourceElements.push({ group: 'nodes', data: { id: 'p' + i, type: 'Place', label: 'p' + i }, classes: 'place', position: { x: i * 100, y: 0 } });
}
for (let i = 0; i < 4; i++) {
  sourceElements.push({ group: 'nodes', data: { id: 't' + i, type: 'Transition', label: 't' + i, tau: 1.5 }, classes: 'transition' });
  sourceElements.push({ group: 'edges', data: { id: 'a' + (i * 2), source: 'p' + i, target: 't' + i, weight: 2 } });
  sourceElements.push({ group: 'edges', data: { id: 'a' + (i * 2 + 1), source: 't' + i, target: 'p' + (i + 1), weight: 2 } });
}
const cy1 = cytoscape({ elements: sourceElements });
const engine1 = new LiveFoldReductionEngine(cy1, { choice: 1.25, loop: 4.5 });
const first = engine1.executeSinglePlaceContraction(cy1.getElementById('p1'));
if (!first.success) throw new Error('initial fold failed');
engine1.renameNode(first.node, 'Semantic Inner Name');
const second = engine1.executeSinglePlaceContraction(cy1.getElementById('p2'));
if (!second.success) throw new Error('nested fold failed');
const doc = {
  title: 'Round Trip', sourceFile: '/src/round_trip.py', filename: 'round_trip.py', functionName: 'run', mode: 'composite',
  originalNet: { places: [], transitions: [], arcs: [] }, compounds: [], foldSteps: [],
  calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 }
};
const serialized = serializeFoldStateSnapshot({ cy: cy1, engine: engine1, document: doc });
const snapshot = parseFoldStateSnapshot(serialized);
function makeCompatibilityVariant(mode) {
  const variant = JSON.parse(JSON.stringify(serialized));
  function visit(value) {
    if (Array.isArray(value)) return value.forEach(visit);
    if (!value || typeof value !== 'object') return;
    if (value.group === 'nodes' && value.data && value.data.consumedSubnet) {
      if (mode === 'legacy' || (mode === 'mixed' && value.data.id === 'c_01')) {
        value.data.consumedSubgraph = value.data.consumedSubnet;
        delete value.data.consumedSubnet;
      } else if (mode === 'both') {
        value.data.consumedSubgraph = JSON.parse(JSON.stringify(value.data.consumedSubnet));
      }
    }
    Object.keys(value).forEach(key => visit(value[key]));
  }
  visit(variant);
  return variant;
}
for (const mode of ['legacy', 'both', 'mixed']) {
  const opened = parseFoldStateSnapshot(JSON.stringify(makeCompatibilityVariant(mode)));
  const resumedCy = cytoscape({ elements: opened.elements });
  const resumedEngine = new LiveFoldReductionEngine(resumedCy);
  resumedEngine.cfg = opened.engine.cfg;
  resumedEngine.stepCounter = opened.engine.stepCounter;
  resumedEngine.rememberedCustomNames = new Map(opened.engine.rememberedCustomNames);
  const resumedFold = resumedEngine.executeSinglePlaceContraction(resumedCy.getElementById('p3'));
  if (!resumedFold.success) throw new Error(mode + ' session could not continue folding: ' + resumedFold.reason);
  const resaved = serializeFoldStateSnapshot({ cy: resumedCy, engine: resumedEngine, document: doc });
  assertCanonicalSnapshot(resaved);
}
const cy2 = cytoscape({ elements: snapshot.elements });
const engine2 = new LiveFoldReductionEngine(cy2);
engine2.cfg = snapshot.engine.cfg;
engine2.stepCounter = snapshot.engine.stepCounter;
engine2.rememberedCustomNames = new Map(snapshot.engine.rememberedCustomNames);
const continued = engine2.executeSinglePlaceContraction(cy2.getElementById('p3'));
if (!continued.success) throw new Error('post-open folding failed: ' + continued.reason);
const continuedId = continued.node.id();
if (continuedId === second.node.id()) throw new Error('new component ID collided with restored component');
const openAgain = parseFoldStateSnapshot(serializeFoldStateSnapshot({ cy: cy2, engine: engine2, document: doc }));
const cy3 = cytoscape({ elements: openAgain.elements });
const engine3 = new LiveFoldReductionEngine(cy3);
engine3.cfg = openAgain.engine.cfg;
engine3.stepCounter = openAgain.engine.stepCounter;
engine3.rememberedCustomNames = new Map(openAgain.engine.rememberedCustomNames);
let component = cy3.getElementById(continuedId);
for (const expectedId of [continuedId, second.node.id(), first.node.id()]) {
  component = cy3.getElementById(expectedId);
  const result = engine3.executeComponentLocalUnfold(component);
  if (!result.success) throw new Error('component-local unfold failed for ' + expectedId + ': ' + result.reason);
}
if (cy3.getElementById('p1').length === 0 || cy3.getElementById('p2').length === 0 || cy3.getElementById('p3').length === 0) {
  throw new Error('nested original topology was not restored');
}
if (engine3.rememberedCustomNames.get(first.node.id()) !== 'Semantic Inner Name') {
  throw new Error('unfolded semantic name was not remembered');
}
console.log('PASS');
""";
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_deeply_nested_session_download_is_compact_and_lossless(self):
        """Ticket 51: production download keeps one restoration branch and unfolds all levels."""
        script = _CANONICAL_SNAPSHOT_ASSERTION_JS + r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { LiveFoldReductionEngine } = require('./code2petri/viewer/engine/reduction_engine.js');
const { downloadFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const elements = [];
for (let i = 0; i < 14; i++) {
  elements.push({ group: 'nodes', data: { id: 'p' + i, type: 'Place', label: 'p' + i }, classes: 'place', position: { x: i * 10, y: i } });
}
for (let i = 0; i < 13; i++) {
  elements.push({ group: 'nodes', data: { id: 't' + i, type: 'Transition', label: 't' + i, tau: 1.5, ...(i === 0 ? { function_ref: 'nested.generator' } : {}) }, classes: 'transition' });
  elements.push({ group: 'edges', data: { id: 'a' + (i * 2), source: 'p' + i, target: 't' + i, weight: 3 } });
  elements.push({ group: 'edges', data: { id: 'a' + (i * 2 + 1), source: 't' + i, target: 'p' + (i + 1), weight: 3 } });
}
const cy = cytoscape({ elements });
const engine = new LiveFoldReductionEngine(cy);
const documentContext = {
  title: 'Nested', sourceFile: '', filename: 'nested.pnml', functionName: '', mode: 'composite',
  originalNet: { places: [], transitions: [], arcs: [], function_metadata_registry: {
    'nested.generator': { function_name: 'items', source_file: '/src/nested.py', qualified_name: 'Nested.items',
      definition_location: { line: 12, column: 4 }, function_kind: 'generator', analysis_status: 'complete',
      declared: null, inferred_types: ['generator'], observed_types: [], inferred: [], observed: [],
      roles: {
        immediate: { declared: null, analysis_status: 'complete', inferred: [], inferred_types: ['generator'], observed: [], observed_types: [] },
        yielded: { declared: { expression: 'int', provenance: 'return_annotation', source_location: { line: 12, column: 20 } },
          analysis_status: 'complete', inferred: [{ expression: '1', type: 'int', provenance: 'direct_literal', role: 'yielded_item',
            source_location: { line: 13, column: 8 }, expression_location: { line: 13, column: 14 }, evidence: [] }],
          inferred_types: ['int'], observed: [], observed_types: [] },
        completion: { declared: null, analysis_status: 'complete', inferred: [], inferred_types: ['None'], observed: [], observed_types: [] }
      } }
  } }, compounds: [], foldSteps: [],
  returnMetadata: { function_name: 'items', source_file: '/src/nested.py', qualified_name: 'Nested.items',
    definition_location: { line: 12, column: 4 }, function_kind: 'generator', analysis_status: 'complete',
    declared: null, inferred_types: ['generator'], observed_types: [], inferred: [], observed: [],
    roles: { immediate: { declared: null, analysis_status: 'complete', inferred: [], inferred_types: ['generator'], observed: [], observed_types: [] },
      yielded: { declared: null, analysis_status: 'complete', inferred: [], inferred_types: ['int'], observed: [], observed_types: [] },
      completion: { declared: null, analysis_status: 'complete', inferred: [], inferred_types: ['None'], observed: [], observed_types: [] } } },
  calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 }
};
global.Blob = function(parts, options) { this.content = parts.join(''); this.type = options.type; };
const measurements = [];
let result = null;
for (let i = 1; i <= 12; i++) {
  const foldResult = engine.executeSinglePlaceContraction(cy.getElementById('p' + i));
  if (!foldResult.success) throw new Error('fold ' + i + ' failed: ' + foldResult.reason);
  if ([3, 6, 9, 12].includes(i)) {
    const startedAt = Date.now();
    result = downloadFoldStateSnapshot({ cy, engine, document: documentContext, downloadBlob: () => {} });
    measurements.push({ depth: i, bytes: Buffer.byteLength(result.json, 'utf8'), elapsedMs: Date.now() - startedAt });
  }
}
if (cy.nodes().length !== 3) throw new Error('expected 3 visible nodes, got ' + cy.nodes().length);
const bytes = Buffer.byteLength(result.json, 'utf8');
if (bytes >= 100 * 1024) throw new Error('nested download too large: ' + bytes + ' bytes');
if (measurements.length !== 4 || measurements.some(item => item.bytes >= 100 * 1024)) throw new Error('a smaller nested snapshot grew unexpectedly');
for (let i = 1; i < measurements.length; i++) {
  if (measurements[i].bytes > measurements[i - 1].bytes * 4) throw new Error('nested snapshot size grew recursively');
}
if (/\n\s+"/.test(result.json)) throw new Error('download JSON is indented');
assertCanonicalSnapshot(result.snapshot);
const restored = parseFoldStateSnapshot(result.json);
const cy2 = cytoscape({ elements: restored.elements });
const engine2 = new LiveFoldReductionEngine(cy2);
engine2.cfg = restored.engine.cfg;
engine2.stepCounter = restored.engine.stepCounter;
engine2.rememberedCustomNames = new Map(restored.engine.rememberedCustomNames);
for (let i = 12; i >= 1; i--) {
  const component = cy2.getElementById('c_' + String(i).padStart(2, '0'));
  const unfolded = engine2.executeComponentLocalUnfold(component);
  if (!unfolded.success) throw new Error('unfold ' + i + ' failed: ' + unfolded.reason);
}
if (cy2.nodes().length !== 27 || cy2.edges().length !== 26) throw new Error('original graph size was not restored');
const restoredRecord = restored.document.originalNet.function_metadata_registry['nested.generator'];
if (!restoredRecord || restoredRecord.roles.yielded.inferred[0].expression_location.column !== 14 ||
    restoredRecord.roles.yielded.declared.expression !== 'int' ||
    restored.document.returnMetadata.roles.completion.inferred_types[0] !== 'None' ||
    cy2.getElementById('t0').data('function_ref') !== 'nested.generator') {
  throw new Error('function metadata or its graph reference did not survive nested restoration');
}
for (let i = 0; i < 14; i++) if (cy2.getElementById('p' + i).length !== 1) throw new Error('missing p' + i);
for (let i = 0; i < 13; i++) {
  if (cy2.getElementById('t' + i).length !== 1) throw new Error('missing t' + i);
  if (cy2.getElementById('a' + (i * 2)).data('weight') !== 3 || cy2.getElementById('a' + (i * 2 + 1)).data('weight') !== 3) {
    throw new Error('edge metadata was not restored at ' + i);
  }
}
console.log('PASS ' + JSON.stringify(measurements));
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        print(proc.stdout.strip())
        self.assertRegex(proc.stdout, r"PASS \[\{\"depth\":3,\"bytes\":\d+,\"elapsedMs\":\d+\}")

    def test_snapshot_profile_separates_stages_across_900_node_shapes(self):
        """Record capture, encoding, Blob, initiation, and output size for three snapshot shapes."""
        script = r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { performance } = require('node:perf_hooks');
const { LiveFoldReductionEngine } = require('./code2petri/viewer/engine/reduction_engine.js');
const { serializeFoldStateSnapshot, downloadFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
function makeElements() {
  const elements = [];
  for (let i = 0; i < 14; i++) elements.push({ group: 'nodes', data: { id: 'p' + i, type: 'Place', label: 'p' + i }, classes: 'place' });
  for (let i = 0; i < 13; i++) {
    elements.push({ group: 'nodes', data: { id: 't' + i, type: 'Transition', label: 't' + i, tau: 1.5 }, classes: 'transition' });
    elements.push({ group: 'edges', data: { id: 'chain-' + (2 * i), source: 'p' + i, target: 't' + i, weight: 1 } });
    elements.push({ group: 'edges', data: { id: 'chain-' + (2 * i + 1), source: 't' + i, target: 'p' + (i + 1), weight: 1 } });
  }
  for (let i = 0; i < 873; i++) elements.push({ group: 'nodes', data: { id: 'x' + i, type: i % 2 ? 'Transition' : 'Place', label: 'x' + i } });
  for (let i = 0; i < 878; i++) elements.push({ group: 'edges', data: { id: 'extra-' + i, source: 'x' + (i % 873), target: 'x' + ((i + 1) % 873), weight: 1 } });
  return elements;
}
const documentContext = {
  title: '900 Node Profile', sourceFile: '', filename: 'profile.pnml', functionName: '', mode: 'composite',
  originalNet: { places: [], transitions: [], arcs: [] }, compounds: [], foldSteps: [],
  calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 }
};
function profile(shape, foldCount) {
  const cy = cytoscape({ elements: makeElements() });
  const engine = new LiveFoldReductionEngine(cy);
  for (let i = 1; i <= foldCount; i++) {
    const folded = engine.executeSinglePlaceContraction(cy.getElementById('p' + i));
    if (!folded.success) throw new Error(shape + ' setup failed at fold ' + i + ': ' + folded.reason);
  }
  let started = performance.now();
  const snapshot = serializeFoldStateSnapshot({ cy, engine, document: documentContext });
  const captureMs = performance.now() - started;
  started = performance.now();
  const json = JSON.stringify(snapshot);
  const encodingMs = performance.now() - started;
  started = performance.now();
  const blob = new Blob([json], { type: 'application/json;charset=utf-8' });
  const blobCreationMs = performance.now() - started;
  if (blob.size !== Buffer.byteLength(json, 'utf8')) throw new Error(shape + ' Blob byte count mismatch');
  let objectUrlCreatedAt = null;
  let downloadInitiationMs = null;
  global.URL = {
    createObjectURL() { objectUrlCreatedAt = performance.now(); return 'blob:' + shape; },
    revokeObjectURL() {}
  };
  global.document = {
    body: { appendChild() {}, removeChild() {} },
    createElement() {
      return { click() { downloadInitiationMs = performance.now() - objectUrlCreatedAt; } };
    }
  };
  global.setTimeout = () => 1;
  started = performance.now();
  const saved = downloadFoldStateSnapshot({ cy, engine, document: documentContext });
  const totalSaveMs = performance.now() - started;
  const byteLength = Buffer.byteLength(saved.json, 'utf8');
  if (byteLength !== blob.size) throw new Error(shape + ' saved JSON byte count changed');
  if (downloadInitiationMs === null) throw new Error(shape + ' did not reach the anchor click');
  return {
    shape,
    originalNodes: 900,
    visibleNodes: cy.nodes().length,
    bytes: byteLength,
    captureMs,
    encodingMs,
    blobCreationMs,
    downloadInitiationMs,
    totalSaveMs
  };
}
const results = [profile('fresh', 0), profile('folded', 1), profile('deeply-folded', 12)];
console.log(JSON.stringify(results));
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node profile failed: {proc.stderr}")
        profiles = json.loads(proc.stdout.strip())
        self.assertEqual([item["shape"] for item in profiles], ["fresh", "folded", "deeply-folded"])
        for item in profiles:
            self.assertEqual(item["originalNodes"], 900)
            self.assertGreater(item["bytes"], 0)
            for stage in ("captureMs", "encodingMs", "blobCreationMs", "downloadInitiationMs", "totalSaveMs"):
                self.assertGreaterEqual(item[stage], 0)
        print("Snapshot stage profile:", json.dumps(profiles, sort_keys=True))

    def test_snapshot_capture_normalizes_legacy_aliases_without_mutating_live_data(self):
        """Legacy-only and dual-field restoration records canonicalize on capture."""
        script = _CANONICAL_SNAPSHOT_ASSERTION_JS + r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const child = id => ({ group: 'nodes', data: { id }, classes: 'transition' });
const legacy = { nodes: [child('legacy-hidden')], internalEdges: [], boundaryInArcs: [], boundaryOutArcs: [] };
const canonical = { nodes: [child('canonical-hidden')], internalEdges: [], boundaryInArcs: [], boundaryOutArcs: [] };
const canonicalBoth = { nodes: [child('both-hidden')], internalEdges: [], boundaryInArcs: [], boundaryOutArcs: [] };
const nestedLegacy = { nodes: [{ group: 'nodes', data: { id: 'nested-owner', consumedSubgraph: { nodes: [child('deep-hidden')] } } }], internalEdges: [], boundaryInArcs: [], boundaryOutArcs: [] };
const cy = cytoscape({ elements: [
  { group: 'nodes', data: { id: 'legacy-owner', consumedSubgraph: legacy }, classes: 'transition' },
  { group: 'nodes', data: { id: 'canonical-owner', consumedSubnet: canonical }, classes: 'transition' },
  { group: 'nodes', data: { id: 'both-owner', consumedSubnet: canonicalBoth, consumedSubgraph: legacy }, classes: 'transition' },
  { group: 'nodes', data: { id: 'nested-owner-root', consumedSubnet: nestedLegacy, metadata: { consumedSubgraph: 'user metadata' } }, classes: 'transition' }
] });
const engine = { stepCounter: 0, cfg: {}, rememberedCustomNames: new Map() };
const documentContext = {
  title: 'Legacy', sourceFile: '', filename: 'legacy.pnml', functionName: '', mode: 'composite',
  originalNet: { places: [], transitions: [], arcs: [] }, compounds: [], foldSteps: [],
  calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 }
};
const snapshot = serializeFoldStateSnapshot({ cy, engine, document: documentContext });
const byId = id => snapshot.elements.find(el => el.data && el.data.id === id).data;
function findRestorableNode(value, id) {
  if (!value || typeof value !== 'object') return null;
  if (value.group === 'nodes' && value.data && value.data.id === id) return value.data;
  for (const key of Object.keys(value)) {
    const found = findRestorableNode(value[key], id);
    if (found) return found;
  }
  return null;
}
if (!byId('legacy-owner').consumedSubnet.nodes.some(n => n.data.id === 'legacy-hidden')) throw new Error('legacy-only history missing');
if (!byId('canonical-owner').consumedSubnet.nodes.some(n => n.data.id === 'canonical-hidden')) throw new Error('canonical-only history missing');
if (byId('both-owner').consumedSubnet.nodes[0].data.id !== 'both-hidden') throw new Error('canonical field did not take precedence');
if (Object.prototype.hasOwnProperty.call(byId('legacy-owner'), 'consumedSubgraph')) throw new Error('legacy field remained at top level');
const nestedOwner = findRestorableNode(snapshot, 'nested-owner');
if (!nestedOwner || Object.prototype.hasOwnProperty.call(nestedOwner, 'consumedSubgraph')) throw new Error('nested legacy field remained');
if (byId('nested-owner-root').metadata.consumedSubgraph !== 'user metadata') throw new Error('ordinary user metadata was rewritten');
if (!cy.getElementById('legacy-owner').data('consumedSubgraph')) throw new Error('live graph alias was mutated');
snapshot.elements.find(el => el.data.id === 'legacy-owner').data.consumedSubnet.nodes[0].data.id = 'snapshot-edit';
if (cy.getElementById('legacy-owner').data('consumedSubgraph').nodes[0].data.id !== 'legacy-hidden') throw new Error('snapshot is not detached from live graph');
function transformRestoration(value, mode, nestedOnly) {
  if (Array.isArray(value)) return value.forEach(item => transformRestoration(item, mode, nestedOnly));
  if (!value || typeof value !== 'object') return;
  if (value.group === 'nodes' && value.data) {
    const data = value.data;
    const isTarget = !nestedOnly || data.id === 'nested-owner';
    if (isTarget && Object.prototype.hasOwnProperty.call(data, 'consumedSubnet')) {
      if (mode === 'legacy') {
        data.consumedSubgraph = data.consumedSubnet;
        delete data.consumedSubnet;
      } else if (mode === 'both') {
        data.consumedSubgraph = legacy;
      }
    }
  }
  Object.keys(value).forEach(key => transformRestoration(value[key], mode, nestedOnly));
}
const legacyInput = JSON.parse(JSON.stringify(snapshot));
transformRestoration(legacyInput, 'legacy', false);
const bothInput = JSON.parse(JSON.stringify(snapshot));
transformRestoration(bothInput, 'both', false);
const mixedInput = JSON.parse(JSON.stringify(snapshot));
transformRestoration(mixedInput, 'legacy', true);
for (const input of [legacyInput, bothInput, mixedInput]) {
  const opened = parseFoldStateSnapshot(JSON.stringify(input));
  const reopenedCy = cytoscape({ elements: opened.elements });
  const resaved = serializeFoldStateSnapshot({ cy: reopenedCy, engine, document: documentContext });
  assertCanonicalSnapshot(resaved);
}
const bothParsed = parseFoldStateSnapshot(JSON.stringify(bothInput));
const bothNode = bothParsed.elements.find(element => element.data.id === 'canonical-owner').data;
if (bothNode.consumedSubnet.nodes[0].data.id !== 'canonical-hidden') throw new Error('canonical history lost precedence');
console.log('PASS');
""";
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_snapshot_parser_validates_graph_context_and_restorable_component_ids(self):
        script = r"""
const { parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const snapshot = {
  schemaVersion: 1,
  snapshotType: 'code2petri-fold-state',
  elements: [
    { group: 'nodes', data: { id: 'p0' }, classes: 'place' },
    { group: 'nodes', data: { id: 't0', consumedSubnet: {
      nodes: [{ group: 'nodes', data: { id: 'c_07', consumedSubnet: { nodes: [] } } }],
      internalEdges: [], boundaryInArcs: [], boundaryOutArcs: []
    } }, classes: 'transition' },
    { group: 'edges', data: { id: 'a0', source: 'p0', target: 't0' } }
  ],
  engine: {
    stepCounter: 1,
    cfg: { sequence: 0, choice: 1, loop: 3 },
    rememberedCustomNames: [['c_07', 'semantic name']]
  },
  viewport: { zoom: 1.5, pan: { x: 12, y: -4 } },
  document: {
    title: 'Flow', sourceFile: '/src/flow.py', filename: 'flow.py', functionName: 'run',
    mode: 'composite',
    originalNet: { places: [{ id: 'p0' }], transitions: [{ id: 't0' }], arcs: [] },
    compounds: [], foldSteps: [], finalSm: 1, fullyReducible: true,
    calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 }
  }
};
const parsed = parseFoldStateSnapshot(JSON.stringify(snapshot));
if (parsed.engine.stepCounter !== 7) throw new Error('Component allocation high-water mark was not restored');
if (parsed.document.functionName !== 'run' || parsed.elements.length !== 3) throw new Error('Snapshot context was lost');
let invalidRejected = false;
try {
  parseFoldStateSnapshot(JSON.stringify({ ...snapshot, schemaVersion: 2 }));
} catch (error) {
  invalidRejected = /version/i.test(error.message);
}
if (!invalidRejected) throw new Error('Unsupported version was accepted');
const dangling = JSON.parse(JSON.stringify(snapshot));
dangling.elements[2].data.target = 'missing-node';
let graphRejected = false;
try {
  parseFoldStateSnapshot(dangling);
} catch (error) {
  graphRejected = /edge|reference/i.test(error.message);
}
if (!graphRejected) throw new Error('Graph with a dangling edge was accepted');
const danglingRestore = JSON.parse(JSON.stringify(snapshot));
danglingRestore.elements[1].data.consumedSubnet.internalEdges.push({
  group: 'edges', data: { id: 'bad-restoration-edge', source: 'missing-node', target: 'c_07' }
});
let restorationRejected = false;
try {
  parseFoldStateSnapshot(danglingRestore);
} catch (error) {
  restorationRejected = /restoration record references/i.test(error.message);
}
if (!restorationRejected) throw new Error('Restoration record with a dangling edge was accepted');
const invalidGraphEvidence = JSON.parse(JSON.stringify(snapshot));
invalidGraphEvidence.elements[0].data.function_return_evidence = {
  expression: 42, type: 'list', provenance: 'test'
};
const invalidNetEvidence = JSON.parse(JSON.stringify(snapshot));
invalidNetEvidence.document.originalNet.transitions[0].metadata = {
  function_return_evidence: { expression: 'items', type: null, provenance: 'test' }
};
for (const invalidEvidenceSnapshot of [invalidGraphEvidence, invalidNetEvidence]) {
  let evidenceRejected = false;
  try { parseFoldStateSnapshot(invalidEvidenceSnapshot); } catch (error) {
    evidenceRejected = /function_return_evidence is invalid/.test(error.message);
  }
  if (!evidenceRejected) throw new Error('Malformed function return evidence was accepted');
}
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_present_canonical_restoration_field_takes_precedence_even_when_invalid(self):
        """A malformed canonical field must not be silently replaced by its legacy alias."""
        script = r"""
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { serializeFoldStateSnapshot, parseFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const legacy = { nodes: [], internalEdges: [], boundaryInArcs: [], boundaryOutArcs: [] };
const cy = cytoscape({ elements: [{
  group: 'nodes', data: { id: 'both-owner', consumedSubnet: null, consumedSubgraph: legacy }
}] });
const engine = { stepCounter: 0, cfg: {}, rememberedCustomNames: new Map() };
const documentContext = {
  title: 'Dual Field', sourceFile: '', filename: 'dual.pnml', functionName: '', mode: 'composite',
  originalNet: { places: [], transitions: [], arcs: [] }, compounds: [], foldSteps: [],
  calleeNets: {}, expandedNodes: [], playback: { currentStep: 0, totalSteps: 0 }
};
const snapshot = serializeFoldStateSnapshot({ cy, engine, document: documentContext });
const saved = snapshot.elements[0].data;
if (!Object.prototype.hasOwnProperty.call(saved, 'consumedSubnet') || saved.consumedSubnet !== null) {
  throw new Error('capture did not preserve the present canonical field');
}
if (Object.prototype.hasOwnProperty.call(saved, 'consumedSubgraph')) throw new Error('legacy alias was retained');
let rejected = false;
try { parseFoldStateSnapshot(JSON.stringify(snapshot)); } catch (error) {
  rejected = /Invalid Fold State Snapshot/.test(error.message);
}
if (!rejected) throw new Error('parser replaced malformed canonical data with legacy data');
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


class TestSessionDownloadLifecycle(unittest.TestCase):
    def test_production_download_helper_retains_independent_urls_and_cleans_up(self):
        """Actual helper clicks real mocked anchors and releases each URL after a bounded grace period."""
        script = r"""
const { downloadFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const callbacks = [];
const urls = new Map();
const removed = [];
const anchors = [];
global.setTimeout = (callback, delay) => { callbacks.push({ callback, delay }); return callbacks.length; };
global.Blob = function(parts, options) { this.bytes = parts.join(''); this.type = options.type; };
global.URL = {
  createObjectURL(blob) { const url = 'blob:' + (urls.size + 1); urls.set(url, blob.bytes); return url; },
  revokeObjectURL(url) { urls.delete(url); }
};
global.document = {
  body: {
    appendChild(anchor) { anchor.attached = true; },
    removeChild(anchor) { anchor.attached = false; removed.push(anchor); }
  },
  createElement(tag) {
    const anchor = { tagName: tag, click() { this.clickedUrl = this.href; this.clickedBytes = urls.get(this.href); } };
    anchors.push(anchor);
    return anchor;
  }
};
const cy = { elements: () => ({ jsons: () => [] }), zoom: () => 1, pan: () => ({ x: 0, y: 0 }) };
const engine = { stepCounter: 0, cfg: {}, rememberedCustomNames: new Map() };
const doc = { title: 'Rapid', sourceFile: '', filename: '', functionName: '', mode: 'no-fold' };
const one = downloadFoldStateSnapshot({ cy, engine, document: doc });
const two = downloadFoldStateSnapshot({ cy, engine, document: doc });
if (anchors.length !== 2 || anchors.some(a => !a.attached && !removed.includes(a))) throw new Error('anchor lifecycle incomplete');
if (anchors[0].clickedUrl === anchors[1].clickedUrl) throw new Error('downloads did not get independent URLs');
if (anchors[0].download !== one.filename || anchors[1].download !== two.filename) throw new Error('download filename missing');
for (const anchor of anchors) {
  if (!anchor.clickedBytes || JSON.stringify(JSON.parse(anchor.clickedBytes)) !== anchor.clickedBytes) throw new Error('incomplete or invalid downloaded bytes');
}
if (callbacks.length !== 2 || callbacks.some(item => item.delay < 1000 || item.delay > 60000)) throw new Error('cleanup is not bounded');
if (urls.size !== 2) throw new Error('URL revoked before browser had a grace period');
callbacks[0].callback();
if (urls.size !== 1 || !urls.has(anchors[1].clickedUrl)) throw new Error('one download cleanup interrupted another');
callbacks[1].callback();
if (urls.size !== 0 || removed.length !== 2) throw new Error('download resources leaked');
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_production_download_helper_reports_failures_and_cleans_partial_resources(self):
        script = r"""
const { downloadFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const revoked = [];
global.Blob = function(parts) { this.bytes = parts.join(''); };
global.URL = { createObjectURL: () => 'blob:failure', revokeObjectURL: url => revoked.push(url) };
let removed = 0;
global.document = {
  body: { appendChild() {}, removeChild() { removed++; } },
  createElement: () => ({ click() { throw new Error('blocked click'); } })
};
const cy = { elements: () => ({ jsons: () => [] }), zoom: () => 1, pan: () => ({ x: 0, y: 0 }) };
const engine = { stepCounter: 0, cfg: {}, rememberedCustomNames: new Map() };
const doc = { title: 'Failure', sourceFile: '', filename: '', functionName: '', mode: 'no-fold' };
let message = '';
try { downloadFoldStateSnapshot({ cy, engine, document: doc }); } catch (error) { message = error.message; }
if (message !== 'blocked click' || revoked[0] !== 'blob:failure' || removed !== 1) throw new Error('detectable helper failure was hidden or leaked resources');
let allocations = 0;
URL.createObjectURL = () => { allocations++; return 'blob:unreleased'; };
URL.revokeObjectURL = undefined;
let unsupported = '';
try { downloadFoldStateSnapshot({ cy, engine, document: doc }); } catch (error) { unsupported = error.message; }
if (!/cannot create a session download/i.test(unsupported) || allocations !== 0) throw new Error('helper allocated a URL without a cleanup capability');
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_nested_composite_session_open_save_open_recovery_lifecycle(self):
        html = _read_template_html()
        context_function = re.search(
            r"function getFoldStateDocumentContext\(\) \{.*?(?=\n      let savedSessionSignature)", html, re.S
        )
        save_handler = re.search(
            r"let savedSessionSignature = null;.*?(?=\n      function restoreFoldStateSnapshot)", html, re.S
        )
        restore_function = re.search(
            r"function restoreFoldStateSnapshot\(snapshot\) \{.*?(?=\n      if \(btnOpenSession)", html, re.S
        )
        open_handler = re.search(
            r"if \(btnOpenSession && inputOpenSession\) \{.*?(?=\n      if \(btnExportPnml)", html, re.S
        )
        component_unfold = re.search(
            r"function performComponentLocalUnfold\(node\) \{.*?(?=\n\n      function handleRightClickUnfold)", html, re.S
        )
        for extracted in [context_function, save_handler, restore_function, open_handler, component_unfold]:
            self.assertIsNotNone(extracted)

        script = r"""
const fs = require('fs');
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { LiveFoldReductionEngine } = require('./code2petri/viewer/engine/reduction_engine.js');
const { parseFoldStateSnapshot, downloadFoldStateSnapshot, serializeFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const { captureViewport, restoreViewport } = require('./code2petri/viewer/engine/viewport.js');
const nestedInput = fs.readFileSync(
  '.scratch/code2petri/exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-session.json', 'utf8');
const browserDownload = fs.readFileSync(
  '.scratch/code2petri/exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/user-sessions/ui_session_save-7.json', 'utf8');
const invalidScore = fs.readFileSync(
  '.scratch/code2petri/exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-score.json', 'utf8');
const cy = cytoscape({ headless: true, elements: [] });
const foldEngine = new LiveFoldReductionEngine(cy);
let payload = {};
let activeDocument = {};
let dockedSidebarVisible = true;
let initialNet = { places: [], transitions: [], arcs: [] };
let foldSteps = [];
let totalSteps = 0;
let currentStep = 0;
let stepNets = [];
let reductionOutcome = null;
let initialSm = 0;
let isFoldMode = false;
const calleeNetsMap = {};
const expandedNodes = new Map();
const exceptionDisplay = { getOpacity: () => 1, setOpacity() {} };
const foldControls = { style: {} };
const badgeSm = { style: {} };
const infoTitle = { textContent: '' };
const infoDesc = { textContent: '' };
let historyClearCount = 0;
const viewerActionHistory = {
  undoStack: [], redoStack: [],
  clear() { this.undoStack.length = 0; this.redoStack.length = 0; historyClearCount++; }
};
const headerTitle = { textContent: '' };
const savedDownloads = [];
const objectUrls = new Map();
let urlSequence = 0;
let shownErrors = [];
global.Blob = function(parts, options) { this.content = parts.join(''); this.type = options.type; };
global.URL = {
  createObjectURL(blob) { const url = 'blob:session-' + (++urlSequence); objectUrls.set(url, blob.content); return url; },
  revokeObjectURL(url) { objectUrls.delete(url); }
};
global.setTimeout = () => 1;
global.document = {
  title: '',
  body: { appendChild() {}, removeChild() {} },
  createElement() {
    return { href: '', download: '', click() { savedDownloads.push(objectUrls.get(this.href)); } };
  },
  querySelector(selector) { return selector === '.header-title' ? headerTitle : null; }
};
global.window = { location: { pathname: '/ui.html' } };
global.alert = message => shownErrors.push(message);
global.FileReader = function() {
  this.readAsText = file => { this.result = file.content; this.onload(); };
};
function mockButton() {
  return {
    listeners: {},
    addEventListener(name, callback) { this.listeners[name] = callback; },
    click() { if (this.listeners.click) this.listeners.click({ stopPropagation() {} }); }
  };
}
const btnSaveSession = mockButton();
const btnOpenSession = mockButton();
const inputOpenSession = {
  listeners: {}, files: [], value: '',
  addEventListener(name, callback) { this.listeners[name] = callback; },
  click() {}
};
function setActiveDocumentMetadata(value) { activeDocument = value; }
function setDockedSidebarVisible(value) { dockedSidebarVisible = value; }
function refreshCompoundDepthPresentation() {}
function updateUI() {}
function updateScoreBadge() {}
function closeInspector() {}
function updateFoldableHighlights() {}
function updateBatchPlaceFoldControls() {}
function clearViewerSearch() {}
function renderGraphElements(elements) { cy.elements().remove(); cy.add(elements); }
function calculateNetReductionWeight(net) {
  return (net.transitions || []).reduce((sum, transition) => sum + Number(transition.tau || 1), 0);
}
__CONTEXT_FUNCTION__
__SAVE_HANDLER__
__RESTORE_FUNCTION__
__OPEN_HANDLER__
__COMPONENT_UNFOLD__
function openBytes(bytes, filename) {
  inputOpenSession.files = [{ name: filename, content: bytes }];
  inputOpenSession.value = filename;
  inputOpenSession.listeners.change();
}
function saveBytes() {
  const count = savedDownloads.length;
  btnSaveSession.listeners.click({ stopPropagation() {} });
  if (savedDownloads.length !== count + 1 || typeof savedDownloads[count] !== 'string') {
    throw new Error('Save Session did not create a downloadable snapshot');
  }
  return savedDownloads[count];
}
function graphSignature() {
  return JSON.stringify(cy.elements().jsons().map(element => ({
    group: element.group,
    data: element.data,
    classes: element.classes,
    position: element.position
  })).sort((left, right) => (left.group + ':' + left.data.id).localeCompare(right.group + ':' + right.data.id)));
}
function assertNoScoreMetadata(documentContext, label) {
  const scoreFields = ['finalSm', 'reductionOutcome', 'finalSmAvailable', 'accumulatedReductionWeight', 'incompleteReason'];
  for (const key of scoreFields) {
    if (Object.prototype.hasOwnProperty.call(documentContext, key)) {
      throw new Error(label + ' contains stray score field ' + key);
    }
  }
}
function assertViewport(zoom, x, y, label) {
  if (cy.zoom() !== zoom || cy.pan().x !== x || cy.pan().y !== y) throw new Error(label + ' changed the camera');
}
openBytes(nestedInput, 'nested-session.json');
if (cy.elements().length !== 41 || reductionOutcome !== null || payload.final_sm_available !== false) {
  throw new Error('Original nested composite session did not open without score evidence');
}
const originalGraph = graphSignature();
assertViewport(0.45, 280, 40, 'Opening the source session');
if (cy.getElementById('t8').data('function_restoration').elements.length !== 12) {
  throw new Error('Original nested level0 restoration data did not open');
}
viewerActionHistory.undoStack.push({ label: 'keep on rejection' });
viewerActionHistory.redoStack.push({ label: 'keep redo on rejection' });
const clearsBeforeRejectedOpen = historyClearCount;
openBytes(invalidScore, 'invalid-score.json');
if (!shownErrors.some(message => message.includes('incomplete reduction cannot include a final SM')) ||
    graphSignature() !== originalGraph || historyClearCount !== clearsBeforeRejectedOpen ||
    viewerActionHistory.undoStack.length !== 1 || viewerActionHistory.redoStack.length !== 1 || inputOpenSession.value !== '') {
  throw new Error('Rejected score metadata changed the active session or its history');
}
assertViewport(0.45, 280, 40, 'Rejected Open Session');
const firstDownload = JSON.parse(saveBytes());
assertNoScoreMetadata(firstDownload.document, 'First save');
openBytes(JSON.stringify(firstDownload), 'new-session.json');
if (graphSignature() !== originalGraph) throw new Error('Open after Save changed graph, names, or positions');
assertViewport(0.45, 280, 40, 'Open after Save');
if (viewerActionHistory.undoStack.length || viewerActionHistory.redoStack.length) {
  throw new Error('Successful Open Session retained chronological history');
}
openBytes(browserDownload, 'ui_session_save-7.json');
if (shownErrors.length !== 1 || cy.elements().length !== 41 || graphSignature() !== originalGraph) {
  throw new Error('Known browser download was not recovered through Open Session');
}
assertViewport(0.45, 280, 40, 'Opening the recovered browser download');
if (Object.prototype.hasOwnProperty.call(payload, 'reduction_outcome') && payload.reduction_outcome !== null) {
  throw new Error('Recovered composite acquired a Reduction Outcome');
}
const restoredCall = cy.getElementById('t8');
if (!restoredCall.length || restoredCall.data('function_restoration').elements.length !== 12) {
  throw new Error('Recovered session lost retained level0() state');
}
const unfoldResult = performComponentLocalUnfold(restoredCall);
if (!unfoldResult || !unfoldResult.success || cy.getElementById('t8').length ||
    !cy.getElementById('compound_level0').length || !cy.getElementById('inline_level0__compound_level1').length) {
  throw new Error('Component-Local Unfold of level0() failed after recovery');
}
assertViewport(0.45, 280, 40, 'Component-Local Unfold after recovery');
const expandedGraph = graphSignature();
const secondDownload = JSON.parse(saveBytes());
assertNoScoreMetadata(secondDownload.document, 'Second save');
openBytes(JSON.stringify(secondDownload), 'continued-session.json');
if (graphSignature() !== expandedGraph || cy.elements().length !== 50) {
  throw new Error('Second Open lost the continued nested edit');
}
assertViewport(0.45, 280, 40, 'Second Open after continued edit');
if (shownErrors.length !== 1 || historyClearCount !== clearsBeforeRejectedOpen + 3) {
  throw new Error('Successful Open Session lifecycle did not clear history exactly once per open');
}
console.log('PASS');
""";
        script = script.replace("__CONTEXT_FUNCTION__", context_function.group(0).replace("{{TITLE_JSON}}", '"UI"'))
        script = script.replace("__SAVE_HANDLER__", save_handler.group(0))
        script = script.replace("__RESTORE_FUNCTION__", restore_function.group(0))
        script = script.replace("__OPEN_HANDLER__", open_handler.group(0))
        script = script.replace("__COMPONENT_UNFOLD__", component_unfold.group(0))
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Nested session lifecycle failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_incomplete_save_tracks_live_weight_after_local_unfold_and_reopen(self):
        html = _read_template_html()
        extracted = {
            'document_context': re.search(
                r"function getFoldStateDocumentContext\(\) \{.*?(?=\n      if \(btnSaveSession)", html, re.S
            ),
            'restore': re.search(
                r"function restoreFoldStateSnapshot\(snapshot\) \{.*?(?=\n      if \(btnOpenSession)", html, re.S
            ),
            'local_unfold': re.search(
                r"function performComponentLocalUnfold\(node\) \{.*?(?=\n\n      function handleRightClickUnfold)", html, re.S
            ),
            'current_graph': re.search(
                r"function currentGraphToNet\(\) \{.*?(?=\n      function buildCurrentGraphWithExpandedCall)", html, re.S
            ),
            'calculate_weight': re.search(
                r"function calculateNetReductionWeight\(net\) \{.*?(?=\n\n      function updateScoreBadge)", html, re.S
            ),
            'update_score': re.search(
                r"function updateScoreBadge\(net\) \{.*?(?=\n      const viewerSearchInput)", html, re.S
            )
        }
        for name, match in extracted.items():
            self.assertIsNotNone(match, f"Could not extract production {name} function")

        script = r"""
const fs = require('fs');
const cytoscape = require('./code2petri/viewer/vendor/cytoscape.min.js');
const { parseFoldStateSnapshot, serializeFoldStateSnapshot } = require('./code2petri/viewer/engine/session_snapshot.js');
const { captureViewport, restoreViewport } = require('./code2petri/viewer/engine/viewport.js');
const source = parseFoldStateSnapshot(fs.readFileSync('tests/fixtures/viewer_live_weight_incomplete.json', 'utf8'));
const cy = cytoscape({ headless: true, elements: [] });
const foldEngine = {
  cfg: {}, stepCounter: 0, rememberedCustomNames: new Map(),
  calculateSMScore: () => 0
};
let payload = {};
let activeDocument = {};
let dockedSidebarVisible = true;
let initialNet = { places: [], transitions: [], arcs: [] };
let foldSteps = [];
let totalSteps = 0;
let currentStep = 0;
let stepNets = [];
let reductionOutcome = null;
let initialSm = 0;
let isFoldMode = false;
const calleeNetsMap = {};
const expandedNodes = new Map();
const exceptionDisplay = { getOpacity: () => 1, setOpacity() {} };
const foldControls = { style: {} };
const badgeSm = { style: {}, classList: { add() {}, remove() {} } };
const labelSm = { textContent: '', style: {} };
const valSm = { textContent: '', style: {} };
const analysisStatus = { textContent: '', title: '', style: {} };
const labelAccumulated = { textContent: '', style: {} };
const valAccumulated = { textContent: '', style: {} };
const infoTitle = { textContent: '' };
const infoDesc = { textContent: '' };
const viewerActionHistory = { clear() {} };
function setActiveDocumentMetadata(value) { activeDocument = value; }
function setDockedSidebarVisible(value) { dockedSidebarVisible = value; }
function refreshCompoundDepthPresentation() {}
function updateUI() {}
function closeInspector() {}
function updateFoldableHighlights() {}
function updateBatchPlaceFoldControls() {}
function clearViewerSearch() {}
function renderGraphElements(elements) { cy.elements().remove(); cy.add(elements); }
global.document = { title: '', querySelector: () => ({ textContent: '' }) };
__DOCUMENT_CONTEXT__
__RESTORE__
__LOCAL_UNFOLD__
__CURRENT_GRAPH__
__CALCULATE_WEIGHT__
__UPDATE_SCORE__
restoreFoldStateSnapshot(source);
if (valAccumulated.textContent !== '1.0') throw new Error('Fixture did not start at accumulated weight 1.0');
const result = performComponentLocalUnfold(cy.getElementById('t_component'));
if (!result || !result.success || cy.getElementById('t_component').length || !cy.getElementById('t_inner').length) {
  throw new Error('Local unfold did not replace the retained component');
}
const liveWeight = calculateNetReductionWeight(currentGraphToNet());
if (liveWeight !== 7 || valAccumulated.textContent !== '7.0') {
  throw new Error('Unfolded graph and visible accumulated weight did not reach 7.0');
}
const saved = serializeFoldStateSnapshot({
  cy,
  engine: foldEngine,
  document: getFoldStateDocumentContext()
});
const reopened = parseFoldStateSnapshot(JSON.stringify(saved));
if (reopened.document.accumulatedReductionWeight !== liveWeight) {
  throw new Error('Saved accumulated weight did not match the live graph');
}
restoreFoldStateSnapshot(reopened);
const reopenedLiveWeight = calculateNetReductionWeight(currentGraphToNet());
if (reopenedLiveWeight !== liveWeight || valAccumulated.textContent !== '7.0') {
  throw new Error('Reopened graph and displayed accumulated weight did not match');
}
console.log('PASS');
""".replace('__DOCUMENT_CONTEXT__', extracted['document_context'].group(0).replace('{{TITLE_JSON}}', '"Fixture"'))
        for placeholder, key in (
            ('__RESTORE__', 'restore'),
            ('__LOCAL_UNFOLD__', 'local_unfold'),
            ('__CURRENT_GRAPH__', 'current_graph'),
            ('__CALCULATE_WEIGHT__', 'calculate_weight'),
            ('__UPDATE_SCORE__', 'update_score'),
        ):
            script = script.replace(placeholder, extracted[key].group(0))
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Live accumulated-weight round trip failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


class TestViewportModule(unittest.TestCase):
    """Unit tests for the modularized code2petri/viewer/engine/viewport.js module."""

    def test_engine_scripts_bundle_contains_viewport(self):
        """Verifies that _load_engine_scripts() includes the viewport module."""
        from code2petri.viewer import _load_engine_scripts, _load_template
        scripts = _load_engine_scripts()
        self.assertIn("Viewport Management Module for code2petri", scripts)
        self.assertIn("captureViewport", scripts)
        self.assertIn("computeAnchoredPan", scripts)
        self.assertIn("restoreViewport", scripts)

        template = _load_template()
        self.assertIn("Viewport Management Module for code2petri", template)

    def test_viewport_module_node_exports(self):
        """Verifies that viewport.js exports all expected functions under CommonJS / Node.js."""
        script = """
const vp = require('./code2petri/viewer/engine/viewport.js');
const expectedFns = [
  'captureViewport',
  'computeAnchoredPan',
  'restoreViewport'
];
for (const fn of expectedFns) {
  if (typeof vp[fn] !== 'function') {
    throw new Error(`Missing expected export function: ${fn}`);
  }
}
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


class TestViewerSearch(unittest.TestCase):
    SEARCH_NET = r"""{
      places: [
        { id: 'p_live', label: 'Visible [token]+', initial_tokens: 3 },
        { id: 'p_end', label: 'end', initial_tokens: 0 }
      ],
      transitions: [
        { id: 't_C_outer_a', label: 'Folded outer A', metadata: { opaque: true, tau: 12, component_type: 'Sequence' } },
        { id: 't_C_outer_b', label: 'Folded outer B', metadata: { opaque: true, tau: 7, component_type: 'Sequence' } },
        { id: 't_C_tile_call', label: 'Shared Call', parent: 'compound_tile', metadata: { opaque: true, tau: 4, component_type: 'Sequence' } },
        { id: 't_C_off_path', label: 'Off path', metadata: { opaque: true, tau: 5, component_type: 'Sequence' } }
      ],
      compounds: [
        { id: 'compound_tile', label: 'Shared Call (c_1)', function_name: 'shared_call' }
      ],
      arcs: [
        { id: 'e_outer_in', source: 'p_live', target: 't_C_outer_a', weight: 1 },
        { id: 'e_outer_out', source: 't_C_outer_a', target: 'p_end', weight: 1 }
      ]
    }"""

    SEARCH_SETUP_JS = r"""
function element(group, id, label, classes, data) {
  return {
    group,
    data: Object.assign({ id, label }, data || {}),
    classes: classes || ''
  };
}
function restoration(nodes, compounds) {
  return {
    componentType: 'Sequence', omega: 1, tau: 2,
    nodes: nodes || [], consumedCompounds: compounds || [],
    internalEdges: [], boundaryInArcs: [], boundaryOutArcs: []
  };
}
function arcRecord(edgeId, sourceId, targetId, originalSourceId, originalTargetId) {
  return {
    edgeId, sourceId, targetId, originalSourceId, originalTargetId,
    weight: 1, classes: 'arc', data: { id: edgeId, source: sourceId, target: targetId, weight: 1 }
  };
}
const nestedCompound = element('nodes', 'compound_hidden', 'worker A()', 'compound', {
  function_name: 'worker A', file: 'worker.py'
});
const deepTarget = element('nodes', 't_target_deep', 'Needle+[x]', 'transition', {
  raw_label: 'needle+[x]', type: 'Transition', line_number: 44,
  source_line: 44, enclosing_function: 'worker A'
});
const innerOwner = element('nodes', 't_C_inner_a', 'inner invoke worker A', 'transition opaque component', {
  raw_label: 'invoke worker A', type: 'Opaque Transition', is_opaque: true,
  tau: 6, component_type: 'Sequence', parent: 'compound_hidden'
});
innerOwner.data.consumedSubnet = Object.assign(restoration([deepTarget]), {
  boundaryInArcs: [arcRecord('e_outer_in', 'p_live', 't_C_inner_a', null, 't_target_deep')],
  boundaryOutArcs: [arcRecord('e_outer_out', 't_C_inner_a', 'p_end', 't_target_deep', null)]
});
const shallowTarget = element('nodes', 'p_target_shallow', 'Shallow Needle+[x]', 'place', {
  raw_label: 'Shallow Needle+[x]', custom_name: 'Special Alias +', type: 'Place', initial_tokens: 2, tokens: 2
});
const otherTarget = element('nodes', 'p_target_other', 'NEEDLE+[X]', 'place', {
  raw_label: 'NEEDLE+[X]', type: 'Place', initial_tokens: 0, tokens: 0, source_line: 71
});
const tileInterior = element('nodes', 'p_inside_tile', 'Tile interior', 'place', { raw_label: 'Tile interior' });
const offPathInterior = element('nodes', 'p_off_path_interior', 'Off path interior', 'place', { raw_label: 'Off path interior' });

cy.getElementById('t_C_outer_a').data({
  is_opaque: true,
  consumedSubnet: Object.assign(restoration([innerOwner, shallowTarget], [nestedCompound]), {
    boundaryInArcs: [arcRecord('e_outer_in', 'p_live', 't_C_outer_a', null, 't_C_inner_a')],
    boundaryOutArcs: [arcRecord('e_outer_out', 't_C_outer_a', 'p_end', 't_C_inner_a', null)]
  })
});
// The live engine emits two aliases for some folds; search must choose one record.
cy.getElementById('t_C_outer_a').data('consumedSubgraph', cy.getElementById('t_C_outer_a').data('consumedSubnet'));
cy.getElementById('t_C_outer_b').data({
  is_opaque: true,
  consumedSubgraph: restoration([otherTarget])
});
cy.getElementById('t_C_tile_call').data({
  is_opaque: true,
  is_collapsed_child: true,
  original_label: 'Shared Call',
  consumedSubnet: restoration([tileInterior])
});
cy.getElementById('t_C_tile_call').addClass('collapsed-child');
cy.getElementById('compound_tile').addClass('collapsed-compound');
cy.getElementById('compound_tile').data({
  is_collapsed_compound: true,
  collapsed_opaque_id: 't_C_tile_call',
  collapsed_label: 'Shared Call (c_1)'
});
cy.getElementById('t_C_outer_a').position({ x: 100, y: 100 });
cy.getElementById('t_C_outer_b').position({ x: 450, y: 100 });
cy.getElementById('t_C_off_path').position({ x: 800, y: 300 });
cy.getElementById('p_live').select();
"""

    def test_search_includes_stored_resolved_target_for_transitions(self):
        test_logic = self.SEARCH_SETUP_JS + r"""
const { ViewerGraphSearch } = require('./code2petri/viewer/engine/graph_search.js');
const transition = cy.getElementById('t_C_off_path');
transition.data({ label: 'Visible alias', raw_label: 'raw-alias', resolved_to: 'pkg.Target+[]' });
const search = new ViewerGraphSearch({ cy, engine: foldEngine });
const matches = search.findMatches('PKG.TARGET+[]');
if (!matches.some(item => item.nodeId === 't_C_off_path')) {
  throw new Error('transition search should include its stored resolved_to literally and case-insensitively');
}
if (matches.some(item => item.nodeId !== 't_C_off_path')) {
  throw new Error('resolved_to lookup should remain attached to its exact transition occurrence');
}
if (search.findMatches('pkg.Other+[]').some(item => item.nodeId === 't_C_off_path')) {
  throw new Error('search must read stored resolved_to rather than infer a target from the query');
}
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(self.SEARCH_NET, test_logic))
        self.assertEqual(proc.returncode, 0, f"Node resolved target search acceptance failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_search_finds_current_and_nested_occurrences_and_locates_without_graph_edits(self):
        generated_html = generate_html(PetriNet(), title="Search acceptance")
        self.assertTrue("class ViewerGraphSearch" in generated_html, "generated viewer must embed production search controller")

        test_logic = self.SEARCH_SETUP_JS + r"""
const { ViewerGraphSearch } = require('./code2petri/viewer/engine/graph_search.js');
const search = new ViewerGraphSearch({ cy, engine: foldEngine });
const snapshot = require('./code2petri/viewer/engine/session_snapshot.js');
const queryMatches = search.findMatches('needle+[x]');
if (queryMatches.length !== 3) throw new Error('literal substring search should find the visible and two hidden matching occurrences');
const hiddenDeep = queryMatches.find(item => item.nodeId === 't_target_deep');
const hiddenOther = queryMatches.find(item => item.nodeId === 'p_target_other');
const visibleShallow = queryMatches.find(item => item.nodeId === 'p_target_shallow');
if (!hiddenDeep || JSON.stringify(hiddenDeep.ownerPath) !== JSON.stringify(['t_C_outer_a', 't_C_inner_a'])) {
  throw new Error('nested result must retain its exact outer-to-inner restoration owners');
}
if (!hiddenOther || JSON.stringify(hiddenOther.ownerPath) !== JSON.stringify(['t_C_outer_b'])) {
  throw new Error('legacy-only restoration alias should be searchable once under its actual owner');
}
if (!visibleShallow || visibleShallow.visible !== false || hiddenDeep.sourceLocation.line !== 44) {
  throw new Error('restorable transition metadata and hidden status should be retained');
}
if (!search.findMatches('worker A').some(item => item.nodeId === 'compound_hidden')) {
  throw new Error('restorable function compounds should be searchable by their stored function name');
}
if (!search.findMatches('SPECIAL ALIAS +').some(item => item.nodeId === 'p_target_shallow')) {
  throw new Error('custom names should match literally without case sensitivity');
}
if (!search.findMatches('p_target_shallow').some(item => item.nodeId === 'p_target_shallow')) {
  throw new Error('node IDs should be searchable');
}
if (!search.findMatches('shared_call').some(item => item.nodeId === 'compound_tile')) {
  throw new Error('function names stored on visible function compounds should be searchable');
}
const tileMatch = search.findMatches('t_C_tile_call')[0];
if (!tileMatch || !tileMatch.visible || tileMatch.visibleNodeId !== 'compound_tile' || tileMatch.canReveal) {
  throw new Error('collapsed opaque child IDs should locate their visible tile without offering destructive Reveal');
}
const before = snapshot.serializeFoldStateSnapshot({
  cy, engine: foldEngine,
  document: {
    title: 'Search acceptance', sourceFile: '', filename: 'search.html', functionName: 'main',
    mode: 'no-fold', originalNet: { places: [], transitions: [], arcs: [], compounds: [] },
    compounds: [], foldSteps: [], calleeNets: {}, expandedNodes: [],
    playback: { currentStep: 0, totalSteps: 0 }
  }
});
const zoomBeforeLocate = 1.35;
cy.viewport({ zoom: zoomBeforeLocate, pan: { x: 21, y: -17 } });
const selectionBefore = cy.nodes(':selected').map(node => node.id());
const locateResult = search.locate(hiddenDeep.occurrenceId);
if (!locateResult.success || locateResult.visibleNodeId !== 't_C_outer_a') throw new Error('Locate should center the nearest visible restoration owner');
if (cy.zoom() !== zoomBeforeLocate) throw new Error('Locate must retain current zoom');
if (JSON.stringify(cy.nodes(':selected').map(node => node.id())) !== JSON.stringify(selectionBefore)) {
  throw new Error('Locate must not change graph selection');
}
if (!cy.getElementById('t_C_outer_a').hasClass('search-active')) throw new Error('Locate should use its separate highlight class');
const { ViewerActionHistory: HistoryForSearch } = require('./code2petri/viewer/engine/action_history.js');
const transientHistory = new HistoryForSearch({ cy });
const historicalClasses = transientHistory._capture().elements.map(item => item.classes || '').join(' ');
if (/search-(?:match|active)/.test(historicalClasses)) throw new Error('search highlights must stay out of action history graph state');
const after = snapshot.serializeFoldStateSnapshot({
  cy, engine: foldEngine,
  document: {
    title: 'Search acceptance', sourceFile: '', filename: 'search.html', functionName: 'main',
    mode: 'no-fold', originalNet: { places: [], transitions: [], arcs: [], compounds: [] },
    compounds: [], foldSteps: [], calleeNets: {}, expandedNodes: [],
    playback: { currentStep: 0, totalSteps: 0 }
  }
});
const persistedClasses = after.elements.map(item => item.classes || '').join(' ');
if (/search-(?:match|active)/.test(persistedClasses)) throw new Error('Save Session must omit transient search highlights');
function graphWithoutSearchClasses(elements) {
  return elements.map(item => {
    const copy = JSON.parse(JSON.stringify(item));
    copy.classes = String(copy.classes || '').split(/\s+/).filter(name => name !== 'search-match' && name !== 'search-active').join(' ');
    return copy;
  }).sort((a, b) => a.data.id.localeCompare(b.data.id));
}
if (JSON.stringify(graphWithoutSearchClasses(before.elements)) !== JSON.stringify(graphWithoutSearchClasses(after.elements))) {
  throw new Error('Locate must not mutate the graph or retained restoration state');
}
if (!snapshot.parseFoldStateSnapshot(JSON.stringify(after))) throw new Error('the current graph should remain a valid session snapshot');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(self.SEARCH_NET, test_logic))
        self.assertEqual(proc.returncode, 0, f"Node search acceptance failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_reveal_is_one_exact_reversible_action_and_rolls_back_mid_chain_failures(self):
        test_logic = self.SEARCH_SETUP_JS + r"""
const Module = require('module');
const originalRequire = Module.prototype.require;
const dagre = require('./code2petri/viewer/vendor/dagre.min.js');
Module.prototype.require = function(path) {
  if (path === 'dagre') return dagre;
  return originalRequire.apply(this, arguments);
};
cytoscape.use(require('./code2petri/viewer/vendor/cytoscape-dagre.js'));
Module.prototype.require = originalRequire;
const { ViewerGraphSearch } = require('./code2petri/viewer/engine/graph_search.js');
const { ViewerActionHistory: TestActionHistory } = require('./code2petri/viewer/engine/action_history.js');
const snapshot = require('./code2petri/viewer/engine/session_snapshot.js');
const layoutCalls = [];
const realLayout = cy.layout.bind(cy);
cy.layout = function(options) {
  layoutCalls.push(options);
  return realLayout(options);
};
function componentLocalUnfold(owner) {
  const viewportBefore = captureViewport(cy);
  const result = foldEngine.executeComponentLocalUnfold(owner);
  if (!result || !result.success) return false;
  cy.layout({ name: 'dagre', rankDir: 'TB', nodeDimensionsIncludeLabels: true,
    spacingFactor: 1.15, rankSep: 40, nodeSep: 35, padding: 30, fit: false, animate: false }).run();
  restoreViewport(cy, viewportBefore.zoom, viewportBefore.pan);
  return result;
}
const search = new ViewerGraphSearch({ cy, engine: foldEngine, unfoldComponent: componentLocalUnfold });
const query = 'needle+[x]';
function documentContext() {
  return {
    title: 'Reveal acceptance', sourceFile: '', filename: 'reveal.html', functionName: 'main',
    mode: 'no-fold', originalNet: { places: [], transitions: [], arcs: [], compounds: [] },
    compounds: [], foldSteps: [], calleeNets: {}, expandedNodes: [],
    playback: { currentStep: 0, totalSteps: 0 }
  };
}
function graphState() {
  return snapshot.serializeFoldStateSnapshot({ cy, engine: foldEngine, document: documentContext() }).elements
    .map(item => {
      const copy = JSON.parse(JSON.stringify(item));
      copy.classes = String(copy.classes || '').split(/\s+/).filter(name => name !== 'search-match' && name !== 'search-active').join(' ');
      return copy;
    })
    .sort((a, b) => a.data.id.localeCompare(b.data.id));
}
function refreshSearch() {
  const current = search.findMatches(query);
  const active = current.find(item => item.nodeId === 't_target_deep');
  search.applyHighlights(current, active ? active.occurrenceId : null);
}
const history = new TestActionHistory({
  cy,
  captureContext: () => ({
    stepCounter: foldEngine.stepCounter,
    cfg: foldEngine.cfg,
    rememberedCustomNames: Array.from(foldEngine.rememberedCustomNames.entries())
  }),
  restoreContext: state => {
    foldEngine.stepCounter = state.stepCounter;
    foldEngine.cfg = state.cfg;
    foldEngine.rememberedCustomNames = new Map(state.rememberedCustomNames);
  },
  captureUi: () => ({ selectionIds: cy.nodes(':selected').map(node => node.id()) }),
  restoreUi: state => {
    cy.nodes(':selected').unselect();
    (state.selectionIds || []).forEach(id => {
      const node = cy.getElementById(id);
      if (node.length) node.select();
    });
  },
  afterRestore: refreshSearch
});
const before = graphState();
const beforeSm = foldEngine.calculateSMScore();
const nestedMatch = search.findMatches(query).find(item => item.nodeId === 't_target_deep');
if (!nestedMatch) throw new Error('fixture must contain the nested target occurrence');
cy.viewport({ zoom: 1.6, pan: { x: 10, y: 20 } });
const locate = search.locate(nestedMatch.occurrenceId);
if (!locate.success || locate.visibleNodeId !== 't_C_outer_a') throw new Error('hidden result should Locate its outer visible owner');
const reveal = history.perform('Reveal search result', () => search.reveal(nestedMatch.occurrenceId));
if (!reveal.success || reveal.nodeId !== 't_target_deep') throw new Error('Reveal should restore the exact nested occurrence');
if (history.undoStack.length !== 1 || history.redoStack.length !== 0) throw new Error('the entire multi-level Reveal must be one history entry');
if (layoutCalls.length !== nestedMatch.ownerPath.length) throw new Error('Reveal should run the right-click layout after each owner unfolds');
if (layoutCalls.some(options => options.fit !== false || Object.prototype.hasOwnProperty.call(options, 'eles'))) {
  throw new Error('Reveal should use the right-click whole-graph layout without fitting the camera');
}
if (cy.getElementById('t_C_outer_a').length || cy.getElementById('t_C_inner_a').length) throw new Error('only the containing owner chain should unfold');
if (!cy.getElementById('t_C_outer_b').length || !cy.getElementById('t_C_off_path').length) throw new Error('off-path folded components must remain folded');
if (!cy.getElementById('t_C_off_path').length) throw new Error('full-graph layout must retain unrelated nodes');
const revealedMatch = search.findMatches(query).find(item => item.nodeId === 't_target_deep');
if (!revealedMatch || !revealedMatch.visible || revealedMatch.ownerPath.length !== 0) throw new Error('the exact target should now be visible in the live graph');
if (cy.zoom() !== 1.6) throw new Error('Reveal navigation must retain the current zoom');
if (cy.getElementById('e_outer_in').source().id() !== 'p_live' || cy.getElementById('e_outer_in').target().id() !== 't_target_deep') {
  throw new Error('nested boundary input arc should be restored to the exact target');
}
if (cy.getElementById('e_outer_out').source().id() !== 't_target_deep' || cy.getElementById('e_outer_out').target().id() !== 'p_end') {
  throw new Error('nested boundary output arc should be restored from the exact target');
}
if (cy.getElementById('p_target_shallow').data('tokens') !== 2) throw new Error('neighbor tokens should be restored with the immediate subnet');
if (Math.abs(foldEngine.calculateSMScore() - (beforeSm - 12 + 1)) > 1e-6) {
  throw new Error('SM should reflect the opened outer component and visible transition');
}
const after = graphState();
const saved = snapshot.serializeFoldStateSnapshot({ cy, engine: foldEngine, document: documentContext() });
const reopened = snapshot.parseFoldStateSnapshot(JSON.stringify(saved));
if (!reopened.elements.some(item => item.group === 'nodes' && item.data.id === 't_target_deep')) {
  throw new Error('Save Session should retain the revealed current graph');
}
function expectGraph(expected, name) {
  const actual = graphState();
  if (JSON.stringify(actual) !== JSON.stringify(expected)) throw new Error(name + ' should restore the exact graph and restoration records');
}
cy.viewport({ zoom: 2.15, pan: { x: -71, y: 43 } });
const userCamera = { zoom: cy.zoom(), pan: cy.pan() };
if (!history.undo()) throw new Error('one Undo should reverse the complete Reveal');
expectGraph(before, 'Undo');
const hiddenAgain = search.findMatches(query).find(item => item.nodeId === 't_target_deep');
if (!cy.getElementById('t_C_outer_a').length || !hiddenAgain || JSON.stringify(hiddenAgain.ownerPath) !== JSON.stringify(['t_C_outer_a', 't_C_inner_a'])) {
  throw new Error('Undo should reinstate the complete nested restoration path');
}
if (cy.zoom() !== userCamera.zoom || JSON.stringify(cy.pan()) !== JSON.stringify(userCamera.pan)) throw new Error('Undo should retain subsequent camera navigation');
cy.viewport({ zoom: 1.9, pan: { x: 27, y: -36 } });
const redoCamera = { zoom: cy.zoom(), pan: cy.pan() };
if (!history.redo()) throw new Error('one Redo should restore the exact Reveal');
expectGraph(after, 'Redo');
if (cy.zoom() !== redoCamera.zoom || JSON.stringify(cy.pan()) !== JSON.stringify(redoCamera.pan)) throw new Error('Redo should retain subsequent camera navigation');
if (!history.undo()) throw new Error('fixture should return to the pre-Reveal state for rollback acceptance');
expectGraph(before, 'second Undo');
const failureMatch = search.findMatches(query).find(item => item.nodeId === 't_target_deep');
const originalUnfold = foldEngine._unfoldSingleOpaqueTransition;
foldEngine._unfoldSingleOpaqueTransition = function(owner) {
  const result = originalUnfold.call(this, owner);
  return owner.id() === 't_C_inner_a' ? null : result;
};
let failureRaised = false;
try {
  history.perform('Failed Reveal', () => search.reveal(failureMatch.occurrenceId));
} catch (error) {
  failureRaised = /Failed to restore Folded Component/.test(error.message);
} finally {
  foldEngine._unfoldSingleOpaqueTransition = originalUnfold;
}
if (!failureRaised) throw new Error('an injected second-owner restore failure should be reported');
expectGraph(before, 'failed Reveal rollback');
if (history.undoStack.length !== 0 || history.redoStack.length !== 1) throw new Error('failed Reveal must preserve the existing Redo branch and history position');
if (!history.redo()) throw new Error('the preserved Redo branch should still work after a failed Reveal');
expectGraph(after, 'Redo after failure');
if (!history.undo()) throw new Error('fixture should undo before boundary-arc failure acceptance');
const originalArcUnfold = foldEngine._unfoldSingleOpaqueTransition;
foldEngine._unfoldSingleOpaqueTransition = function(owner) {
  const result = originalArcUnfold.call(this, owner);
  if (result && owner.id() === 't_C_inner_a') {
    const silentlySkippedArc = cy.getElementById('e_outer_in');
    if (silentlySkippedArc.length) silentlySkippedArc.remove();
  }
  return result;
};
let boundaryFailureRaised = false;
try {
  history.perform('Reveal missing boundary arc', () => search.reveal(failureMatch.occurrenceId));
} catch (error) {
  boundaryFailureRaised = /could not reconnect boundary arc e_outer_in/.test(error.message);
} finally {
  foldEngine._unfoldSingleOpaqueTransition = originalArcUnfold;
}
if (!boundaryFailureRaised) throw new Error('a silently skipped boundary arc must fail Reveal validation');
expectGraph(before, 'missing boundary arc rollback');
if (history.undoStack.length !== 0 || history.redoStack.length !== 1) throw new Error('missing boundary arc failure must preserve history position');
if (!history.redo()) throw new Error('the pre-existing Redo branch must survive missing boundary arc failure');
expectGraph(after, 'Redo after boundary arc failure');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(self.SEARCH_NET, test_logic))
        self.assertEqual(proc.returncode, 0, f"Node Reveal acceptance failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_reveal_uses_whole_graph_layout_for_each_component_path_step(self):
        test_logic = self.SEARCH_SETUP_JS + r"""
const Module = require('module');
const originalRequire = Module.prototype.require;
const dagre = require('./code2petri/viewer/vendor/dagre.min.js');
Module.prototype.require = function(path) {
  if (path === 'dagre') return dagre;
  return originalRequire.apply(this, arguments);
};
cytoscape.use(require('./code2petri/viewer/vendor/cytoscape-dagre.js'));
Module.prototype.require = originalRequire;
const { ViewerGraphSearch } = require('./code2petri/viewer/engine/graph_search.js');
const layoutCalls = [];
const realLayout = cy.layout.bind(cy);
cy.layout = function(options) {
  layoutCalls.push(options);
  return realLayout(options);
};
function componentLocalUnfold(owner) {
  const result = foldEngine.executeComponentLocalUnfold(owner);
  if (!result || !result.success) return false;
  cy.layout({ name: 'dagre', rankDir: 'TB', nodeDimensionsIncludeLabels: true,
    spacingFactor: 1.15, rankSep: 40, nodeSep: 35, padding: 30, fit: false, animate: false }).run();
  return result;
}
const search = new ViewerGraphSearch({ cy, engine: foldEngine, unfoldComponent: componentLocalUnfold });
const outerRecord = cy.getElementById('t_C_outer_a').data('consumedSubnet');
const innerDefinition = outerRecord.nodes.find(item => item.data.id === 't_C_inner_a');
const shallowDefinition = outerRecord.nodes.find(item => item.data.id === 'p_target_shallow');
const innerRecord = innerDefinition.data.consumedSubnet;
const deepDefinition = innerRecord.nodes.find(item => item.data.id === 't_target_deep');
// Model saved coordinates colliding with a live neighbor and each other.
innerDefinition.position = { x: 100, y: 100 };
shallowDefinition.position = { x: 100, y: 100 };
deepDefinition.position = { x: 100, y: 100 };
cy.getElementById('p_live').position({ x: 100, y: 100 });
cy.getElementById('p_end').position({ x: 650, y: 100 });
const match = search.findMatches('needle+[x]').find(item => item.nodeId === 't_target_deep');
search.reveal(match.occurrenceId);
if (layoutCalls.length !== match.ownerPath.length) throw new Error('Reveal should run one full layout for each owner on the target path');
if (layoutCalls.some(options => Object.prototype.hasOwnProperty.call(options, 'eles'))) {
  throw new Error('Reveal must invoke a whole-graph layout, matching right-click Unfold');
}
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(self.SEARCH_NET, test_logic))
        self.assertEqual(proc.returncode, 0, f"Node Reveal layout acceptance failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_stale_occurrence_does_not_switch_to_another_matching_owner(self):
        test_logic = self.SEARCH_SETUP_JS + r"""
const { ViewerGraphSearch } = require('./code2petri/viewer/engine/graph_search.js');
const search = new ViewerGraphSearch({ cy, engine: foldEngine });
const stale = search.findMatches('needle+[x]').find(item => item.nodeId === 't_target_deep');
if (!stale) throw new Error('fixture must contain the exact nested result');
const outerOwner = cy.getElementById('t_C_outer_a');
outerOwner.removeData('consumedSubnet');
outerOwner.removeData('consumedSubgraph');
if (search.resolveOccurrence(stale.occurrenceId)) throw new Error('a stale occurrence must not resolve through a missing owner path');
const otherOwnerMatch = search.findMatches('needle+[x]').find(item => item.nodeId === 'p_target_other');
if (!otherOwnerMatch) throw new Error('the same-named result under another owner remains available');
const locate = search.locate(stale.occurrenceId);
if (locate.success || !/no longer available/.test(locate.reason)) throw new Error('Locate should report the stale exact occurrence');
let revealMessage = '';
try { search.reveal(stale.occurrenceId); } catch (error) { revealMessage = error.message; }
if (!/stale/.test(revealMessage)) throw new Error('Reveal should report a stale exact occurrence without substituting another owner');
if (cy.getElementById('t_C_outer_b').length === 0) throw new Error('stale lookup must not unfold the other matching owner');
console.log('PASS');
"""
        proc = _run_node_script(_setup_live_fold_test_harness(self.SEARCH_NET, test_logic))
        self.assertEqual(proc.returncode, 0, f"Node stale-result acceptance failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_generated_viewer_wires_search_controls_keyboard_and_session_lifecycle(self):
        generated_html = generate_html(PetriNet(), title="Search toolbar")
        expected_contract = [
            'id="viewer-search-input"',
            'id="viewer-search-field"',
            'id="viewer-search-results"',
            'id="viewer-search-status"',
            'aria-label="Search current graph and folded components"',
            "event.key === 'ArrowDown'",
            "event.key === 'ArrowUp'",
            "event.key === 'Escape'",
            "performViewerAction('Reveal search result'",
            'clearViewerSearch',
            'refreshViewerSearch'
        ]
        for contract in expected_contract:
            self.assertIn(contract, generated_html, f"generated viewer is missing search contract {contract!r}")
        search_css = re.search(r"#viewer-search-dropdown\s*\{([^}]+)\}", generated_html)
        self.assertIsNotNone(search_css, "generated viewer should style the search dropdown")
        self.assertRegex(search_css.group(1), r"left\s*:\s*0")
        self.assertRegex(search_css.group(1), r"right\s*:\s*auto")
        self.assertRegex(generated_html, r"#fold-controls\s*\{\s*display\s*:\s*none\s*!important\s*;")
        search_field_start = generated_html.index('<div id="viewer-search-field">')
        search_field_end = generated_html.index('</div>', search_field_start)
        search_field = generated_html[search_field_start:search_field_end]
        self.assertIn('id="viewer-search-clear"', search_field)
        self.assertIn('>×</button>', search_field)
        self.assertNotIn('>Clear</button>', generated_html)
        self.assertIn('viewerSearchClear.hidden = !query', generated_html)
        self.assertRegex(generated_html, r"#viewer-search-clear\s*\{[^}]*position:\s*absolute")
        self.assertIn('unfoldComponent: performComponentLocalUnfold', generated_html)


class TestViewportRestoreModule(unittest.TestCase):
    def test_viewport_engine_attachment(self):
        """Verifies that viewport.js attaches to LiveFoldReductionEngine.viewport when engine is loaded."""
        script = """
const { LiveFoldReductionEngine } = require('./code2petri/viewer/engine/reduction_engine.js');
global.LiveFoldReductionEngine = LiveFoldReductionEngine;
const vp = require('./code2petri/viewer/engine/viewport.js');

if (!LiveFoldReductionEngine.viewport) {
  throw new Error('LiveFoldReductionEngine.viewport was not attached');
}
if (typeof LiveFoldReductionEngine.viewport.capture !== 'function') {
  throw new Error('LiveFoldReductionEngine.viewport.capture is not a function');
}
if (typeof LiveFoldReductionEngine.viewport.computeAnchoredPan !== 'function') {
  throw new Error('LiveFoldReductionEngine.viewport.computeAnchoredPan is not a function');
}
if (typeof LiveFoldReductionEngine.viewport.restore !== 'function') {
  throw new Error('LiveFoldReductionEngine.viewport.restore is not a function');
}
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)

    def test_compute_anchored_pan_math_invariance(self):
        """Verifies that computeAnchoredPan maintains screen coordinate invariance."""
        script = """
const { computeAnchoredPan } = require('./code2petri/viewer/engine/viewport.js');

const zoom = 1.75;
const currentPan = { x: 100, y: -50 };
const preFoldPos = { x: 200, y: 150 };
const postFoldTransitionPos = { x: 240, y: 180 };

const anchoredPan = computeAnchoredPan(currentPan, preFoldPos, postFoldTransitionPos, zoom);

const preScreenX = preFoldPos.x * zoom + currentPan.x;
const preScreenY = preFoldPos.y * zoom + currentPan.y;
const postScreenX = postFoldTransitionPos.x * zoom + anchoredPan.x;
const postScreenY = postFoldTransitionPos.y * zoom + anchoredPan.y;

if (Math.abs(preScreenX - postScreenX) > 1e-6) {
  throw new Error(`Screen X mismatch: ${preScreenX} vs ${postScreenX}`);
}
if (Math.abs(preScreenY - postScreenY) > 1e-6) {
  throw new Error(`Screen Y mismatch: ${preScreenY} vs ${postScreenY}`);
}
console.log('PASS');
"""
        proc = _run_node_script(script)
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        self.assertIn("PASS", proc.stdout)


if __name__ == "__main__":
    unittest.main()
