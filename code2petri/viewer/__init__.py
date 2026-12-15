import html
import hashlib
import json
import os
from typing import Any, Dict, Optional, Union

from code2petri.fold import FoldResult, ReductionOutcome
from code2petri.model import PetriNet


_CACHED_VENDOR_SCRIPTS: Optional[str] = None
_CACHED_TEMPLATE: Optional[str] = None


def _get_viewer_dir() -> str:
    return os.path.dirname(os.path.abspath(__file__))


def _load_vendor_scripts() -> str:
    global _CACHED_VENDOR_SCRIPTS
    if _CACHED_VENDOR_SCRIPTS is not None:
        return _CACHED_VENDOR_SCRIPTS

    viewer_dir = _get_viewer_dir()
    vendor_dir = os.path.join(viewer_dir, "vendor")

    # Order matters: dagre must precede cytoscape-dagre
    script_files = ["dagre.min.js", "cytoscape.min.js", "cytoscape-dagre.js"]
    scripts = []
    for sf in script_files:
        path = os.path.join(vendor_dir, sf)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Missing required vendor library: {path}")
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        scripts.append(f"<script>\n/* {sf} */\n{content}\n</script>")

    _CACHED_VENDOR_SCRIPTS = "\n".join(scripts)
    return _CACHED_VENDOR_SCRIPTS


def _load_engine_scripts() -> str:
    viewer_dir = _get_viewer_dir()
    engine_dir = os.path.join(viewer_dir, "engine")
    pnml_path = os.path.join(engine_dir, "pnml_exporter.js")
    engine_path = os.path.join(engine_dir, "reduction_engine.js")
    viewport_path = os.path.join(engine_dir, "viewport.js")
    transient_classes_path = os.path.join(engine_dir, "viewer_transient_classes.js")
    session_snapshot_path = os.path.join(engine_dir, "session_snapshot.js")
    action_history_path = os.path.join(engine_dir, "action_history.js")
    graph_search_path = os.path.join(engine_dir, "graph_search.js")
    exception_display_path = os.path.join(engine_dir, "exception_display.js")
    historical_html_path = os.path.join(engine_dir, "historical_html.js")
    pnml_importer_path = os.path.join(engine_dir, "pnml_importer.js")
    with open(pnml_path, "r", encoding="utf-8") as f:
        pnml_content = f.read()
    with open(engine_path, "r", encoding="utf-8") as f:
        engine_content = f.read()
    with open(viewport_path, "r", encoding="utf-8") as f:
        viewport_content = f.read()
    with open(transient_classes_path, "r", encoding="utf-8") as f:
        transient_classes_content = f.read()
    with open(session_snapshot_path, "r", encoding="utf-8") as f:
        session_snapshot_content = f.read()
    with open(action_history_path, "r", encoding="utf-8") as f:
        action_history_content = f.read()
    with open(graph_search_path, "r", encoding="utf-8") as f:
        graph_search_content = f.read()
    with open(exception_display_path, "r", encoding="utf-8") as f:
        exception_display_content = f.read()
    with open(historical_html_path, "r", encoding="utf-8") as f:
        historical_html_content = f.read()
    with open(pnml_importer_path, "r", encoding="utf-8") as f:
        pnml_importer_content = f.read()
    return (
        f"{pnml_importer_content}\n\n{historical_html_content}\n\n{pnml_content}\n\n{engine_content}\n\n{viewport_content}"
        f"\n\n{transient_classes_content}\n\n{session_snapshot_content}\n\n{action_history_content}"
        f"\n\n{graph_search_content}\n\n{exception_display_content}"
    )


def _load_template() -> str:
    global _CACHED_TEMPLATE
    if _CACHED_TEMPLATE is not None:
        return _CACHED_TEMPLATE

    template_path = os.path.join(_get_viewer_dir(), "template.html")
    if not os.path.exists(template_path):
        raise FileNotFoundError(f"Missing HTML viewer template: {template_path}")
    with open(template_path, "r", encoding="utf-8") as f:
        raw_template = f.read()
    _CACHED_TEMPLATE = raw_template.replace("/* {{ENGINE_SCRIPTS}} */", _load_engine_scripts())
    return _CACHED_TEMPLATE


def _prepare_analysis(
    net_or_fold: Union[PetriNet, FoldResult],
    title: Optional[str] = None,
    callee_nets: Optional[Dict[str, Any]] = None,
    source_file: Optional[str] = None,
    function_name: Optional[str] = None,
    return_metadata: Optional[Dict[str, Any]] = None,
    project_title: Optional[str] = None,
):
    """Prepare one graph and document context for both viewer delivery modes."""
    callee_dict = callee_nets if callee_nets is not None else {}

    full_source_path = source_file or ""
    file_display = os.path.basename(source_file) if source_file else ""
    root_function_name = (
        "Global Scope" if function_name == "(global)" else function_name or "Unavailable"
    )

    if isinstance(net_or_fold, PetriNet) and bool(net_or_fold.compounds):
        comp_dict = net_or_fold.to_dict()
        compounds = [c.to_dict() for c in net_or_fold.compounds]

        display_title = title if title is not None else "Composite Petri Net"
        mode_label = "Composite Petri Net View"
        mode_desc = "Fully expanded composite Petri net with inlined function subnets."
        payload: Dict[str, Any] = {
            "mode": "composite",
            "title": display_title,
            "initial_net": comp_dict,
            "composite_net": comp_dict,
            "compounds": compounds,
            "fold_steps": [],
            "final_sm": 0.0,
            "fully_reducible": False,
        }
    elif isinstance(net_or_fold, FoldResult):
        fold_dict = net_or_fold.to_dict()
        if net_or_fold.outcome == ReductionOutcome.INCOMPLETE:
            display_title = title if title is not None else "Final SM unavailable — reduction incomplete"
            mode_desc = (
                "Reduction incomplete. "
                f"Accumulated Reduction Weight = {net_or_fold.accumulated_weight:g}."
            )
            if net_or_fold.incomplete_reason:
                mode_desc += f" {net_or_fold.incomplete_reason}."
        else:
            display_title = title if title is not None else f"SM Score = {net_or_fold.final_sm}"
            mode_desc = "Interactive step playback of ProM-aligned structural reductions."
        mode_label = "Fold Reduction View"
        payload = {
            "mode": "fold",
            "title": display_title,
            **fold_dict,
        }
    elif isinstance(net_or_fold, PetriNet):
        net_dict = net_or_fold.to_dict()
        display_title = title if title is not None else "Petri Net"
        mode_label = "Petri Net View"
        mode_desc = "Interactive Petri net graph representation."
        payload = {
            "mode": "no-fold",
            "title": display_title,
            "initial_net": net_dict,
            "fold_steps": [],
            "final_sm": 0.0,
            "fully_reducible": False,
        }
    else:
        raise TypeError(f"Expected PetriNet or FoldResult, got {type(net_or_fold).__name__}")

    if project_title is not None and not isinstance(project_title, str):
        raise TypeError("project_title must be a string or None")
    normalized_project_title = project_title if project_title and project_title.strip() else None

    payload["source_file"] = full_source_path
    payload["filename"] = file_display
    document_metadata = {
        "source_file": full_source_path,
        "filename": file_display,
        "function_name": root_function_name,
    }
    if normalized_project_title is not None:
        document_metadata["project_title"] = normalized_project_title
    root_return_metadata = return_metadata or getattr(
            net_or_fold.initial_net if isinstance(net_or_fold, FoldResult) else net_or_fold,
            "return_metadata", None,
        )
    if root_return_metadata is not None:
        document_metadata["return_metadata"] = root_return_metadata
    payload["document"] = document_metadata

    return payload, callee_dict, display_title, mode_label, mode_desc


def generate_html(
    net_or_fold: Union[PetriNet, FoldResult],
    title: Optional[str] = None,
    callee_nets: Optional[Dict[str, Any]] = None,
    source_file: Optional[str] = None,
    function_name: Optional[str] = None,
    return_metadata: Optional[Dict[str, Any]] = None,
    project_title: Optional[str] = None,
) -> str:
    """Generate a self-contained offline viewer for a net or Fold Result."""
    payload, callee_dict, display_title, mode_label, mode_desc = _prepare_analysis(
        net_or_fold, title, callee_nets, source_file, function_name, return_metadata, project_title
    )
    template = _load_template()
    vendor_scripts = _load_vendor_scripts()
    full_source_path = payload['source_file']
    file_display = payload['filename']
    root_function_name = payload['document']['function_name']

    escaped_title = html.escape(display_title)
    escaped_source_file = html.escape(full_source_path)
    escaped_filename = html.escape(file_display)
    escaped_function_name = html.escape(root_function_name)
    file_box_style = "display: flex;" if file_display else "display: none;"
    # Prevent source annotations and expressions from terminating the embedded data script.
    json_data = json.dumps(payload, indent=2).replace("<", "\\u003c")
    callee_nets_json = json.dumps(callee_dict, indent=2)

    build = hashlib.sha256((template + vendor_scripts).encode("utf-8")).hexdigest()[:16]
    rendered = template.replace("{{VIEWER_BUILD}}", build)
    rendered = rendered.replace("{{TITLE}}", escaped_title)
    rendered = rendered.replace("{{TITLE_JSON}}", json.dumps(display_title))
    rendered = rendered.replace("{{VENDOR_SCRIPTS}}", vendor_scripts)
    rendered = rendered.replace("{{DATA_JSON}}", json_data)
    rendered = rendered.replace("{{CALLEE_NETS_JSON}}", callee_nets_json)
    rendered = rendered.replace("{{callee_nets_json}}", callee_nets_json)
    rendered = rendered.replace("{{SOURCE_FILE}}", escaped_source_file)
    rendered = rendered.replace("{{FILENAME}}", escaped_filename)
    rendered = rendered.replace("{{FUNCTION_NAME}}", escaped_function_name)
    rendered = rendered.replace("{{FILE_BOX_STYLE}}", file_box_style)
    rendered = rendered.replace("{{MODE_LABEL}}", html.escape(mode_label))
    rendered = rendered.replace("{{MODE_DESC}}", html.escape(mode_desc))

    return rendered


def generate_analysis_export(net_or_fold: Union[PetriNet, FoldResult], **kwargs: Any) -> str:
    """Serialize the same analysis data used by the self-contained viewer."""
    payload, callee_dict, _, _, _ = _prepare_analysis(net_or_fold, **kwargs)
    return json.dumps({"format": "code2petri-analysis", "version": 1,
                       "payload": payload, "callee_nets": callee_dict}, indent=2)


def generate_standalone_viewer() -> str:
    """Build a self-contained offline viewer with an initially empty graph."""
    return generate_html(PetriNet(), title="Open an analysis")
