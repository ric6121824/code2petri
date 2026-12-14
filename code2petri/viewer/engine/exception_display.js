/** Viewer-only presentation of validated escaping exception alternatives. */
(function(root, factory) {
  if (typeof module !== 'undefined' && module.exports) module.exports = factory();
  else Object.assign(root, factory());
})(typeof window !== 'undefined' ? window : globalThis, function() {
  function classifyEscapingExceptionBranches(cy, expandedNodes, includeExpandedOwners = false) {
    const nodes = cy.nodes().filter(node => !node.hasClass('compound'));
    const edges = cy.edges();
    const ids = new Map();
    nodes.forEach(node => ids.set(node.id(), node));
    const outgoing = new Map(), incoming = new Map();
    nodes.forEach(node => { outgoing.set(node.id(), []); incoming.set(node.id(), []); });
    let reason = '';
    edges.forEach(edge => {
      const source = edge.source().id(), target = edge.target().id();
      if (!ids.has(source) || !ids.has(target)) { reason = 'Compound boundary routing needs provenance.'; return; }
      outgoing.get(source).push(edge);
      incoming.get(target).push(edge);
    });
    let tokens = 0;
    const queue = [];
    nodes.forEach(node => {
      if (!node.hasClass('place')) return;
      const count = Number(node.data('tokens') || 0);
      if (!Number.isInteger(count) || count < 0 || count > 1) reason = 'A single current token is required to classify routes.';
      tokens += count;
      if (count === 1) queue.push(node.id());
    });
    if (tokens !== 1) reason = 'A single current token is required to classify routes.';
    if (reason) return { selected: cy.collection(), reason };
    const unsupported = new Map();
    nodes.forEach(node => {
      if (node.hasClass('transition') && (incoming.get(node.id()).length !== 1 || outgoing.get(node.id()).length !== 1)) {
        unsupported.set(node.id(), 'A reachable transition has a multi-place interface.');
      }
    });
    edges.forEach(edge => {
      if ((edge.data('weight') === undefined ? 1 : Number(edge.data('weight'))) === 1) return;
      const transition = edge.source().hasClass('transition') ? edge.source() : edge.target();
      unsupported.set(transition.id(), 'A reachable route has a non-unit weight.');
    });
    function insideScope(node, scopeId) {
      let parent = node.data('parent');
      const seen = new Set();
      while (parent && !seen.has(parent)) {
        if (parent === scopeId) return true;
        seen.add(parent);
        const container = cy.getElementById(parent);
        parent = container.length ? container.data('parent') : null;
      }
      return false;
    }
    edges.forEach(edge => {
      const transition = edge.source().hasClass('transition') ? edge.source() : edge.target();
      const place = edge.source().hasClass('place') ? edge.source() : edge.target();
      const scopeId = transition.data('parent');
      if (!scopeId || insideScope(place, scopeId)) return;
      const container = cy.getElementById(scopeId);
      const record = container.length ? container.data('call_refolding') : null;
      const expansion = expandedNodes instanceof Map ? expandedNodes.get(scopeId) : null;
      const input = edge.target().id() === transition.id();
      const metadata = transition.data('metadata') || {};
      const boundary = metadata.boundary_exit;
      const role = boundary && boundary.scope === scopeId ? boundary.role : null;
      let allowed = [];
      if (record && record.version === 1) {
        const arcs = input ? (record.call_input_arcs || []) : role === 'normal' ?
          (record.call_output_arcs || []) : role === 'exceptional' ? (record.exception_output_arcs || []) : [];
        allowed = arcs.map(arc => input ? arc.source : arc.target);
        if (includeExpandedOwners && !input && role === null &&
            (record.call_output_arcs || []).some(arc => arc.target === place.id()) &&
            !(record.exception_output_arcs || []).some(arc => arc.target === place.id())) {
          // Legacy inline graphs predate boundary_exit metadata on normal returns.
          allowed = [place.id()];
        }
      } else if (expansion && Array.isArray(expansion.restoreElements)) {
        if (input || role === 'normal') {
          allowed = expansion.restoreElements.filter(item => item.group === 'edges' && item.data &&
            (input ? item.data.target === scopeId : item.data.source === scopeId))
            .map(item => input ? item.data.source : item.data.target);
        }
        if (!input && role === 'exceptional' && expansion.exceptionalInterfaceKnown === true && Array.isArray(expansion.exceptionalPostsetPlaceIds)) {
          allowed = expansion.exceptionalPostsetPlaceIds;
        }
      }
      if (!allowed.includes(place.id())) {
        unsupported.set(transition.id(), 'A fused occurrence route lacks validated boundary provenance.');
      }
    });
    const inlineOwners = new Map();
    if (includeExpandedOwners) {
      cy.nodes('.compound').forEach(container => {
        const record = container.data('call_refolding');
        if (record?.version === 1 && record.call_transition?.id) {
          const ownerId = record.call_transition.id;
          inlineOwners.set(ownerId, inlineOwners.has(ownerId) ? null : container);
        }
      });
    }
    function expandedInterface(ownerId, alternative, input, output) {
      if (!includeExpandedOwners || input.length !== 1 || output.length !== 1) return null;
      const container = inlineOwners.has(ownerId) ? inlineOwners.get(ownerId) : cy.getElementById(ownerId);
      if (!container?.length || !container.hasClass('compound') ||
          (container.data('parent') || null) !== (alternative.data('parent') || null)) return null;
      const record = container.data('call_refolding');
      const expansion = expandedNodes instanceof Map ? expandedNodes.get(ownerId) : null;
      let normalInputs, normalOutputs;
      const entry = input[0].source().id(), destination = output[0].target().id();
      if (record?.call_transition?.id === ownerId) {
        const id = alternative.id();
        const original = record.exception_transitions?.find(item => item.id === id);
        const inputs = (record.exception_input_arcs || []).filter(arc => arc.target === id);
        const outputs = (record.exception_output_arcs || []).filter(arc => arc.source === id);
        if (original?.metadata?.exception_alternative_of !== ownerId ||
            inputs.length !== 1 || inputs[0].source !== entry || Number(inputs[0].weight ?? 1) !== 1 ||
            outputs.length !== 1 || outputs[0].target !== destination || Number(outputs[0].weight ?? 1) !== 1) return null;
        normalInputs = record.call_input_arcs || [];
        normalOutputs = record.call_output_arcs || [];
      } else {
        if (!expansion?.exceptionalInterfaceKnown || expansion.exceptionalPostsetPlaceIds?.length ||
            !Array.isArray(expansion.restoreElements)) return null;
        const saved = expansion.restoreElements.filter(item => item.group === 'edges').map(item => item.data);
        normalInputs = saved.filter(arc => arc.target === ownerId);
        normalOutputs = saved.filter(arc => arc.source === ownerId);
      }
      if (normalInputs.length !== 1 || normalInputs[0].source !== entry || Number(normalInputs[0].weight ?? 1) !== 1 ||
          normalOutputs.length !== 1 || Number(normalOutputs[0].weight ?? 1) !== 1) return null;
      const continuation = normalOutputs[0].target;
      const descendants = container.descendants();
      const interior = new Set(descendants.map(child => child.id()));
      const entries = [], exits = [];
      descendants.connectedEdges().forEach(edge => {
        const source = edge.source().id(), target = edge.target().id();
        if (!interior.has(source) && interior.has(target)) entries.push([source, target]);
        if (interior.has(source) && !interior.has(target)) exits.push([source, target]);
      });
      if (!entries.length || entries.some(([outside, inside]) => outside !== entry || unsupported.has(inside)) ||
          !exits.length || exits.some(([inside, outside]) => outside !== continuation || unsupported.has(inside))) return null;
      const pending = entries.map(([, inside]) => inside);
      const seen = new Set();
      while (pending.length) {
        const id = pending.pop();
        if (id === continuation) return {entry, continuation};
        if (!interior.has(id) || seen.has(id) || unsupported.has(id)) continue;
        seen.add(id);
        (outgoing.get(id) || []).forEach(edge => pending.push(edge.target().id()));
      }
      return null;
    }
    const owners = new Map();
    nodes.forEach(node => {
      const metadata = node.data('metadata') || {};
      if (!(node.data('exception_alternative') === true || metadata.exception_alternative === true)) return;
      const ownerId = node.data('exception_alternative_of') || metadata.exception_alternative_of;
      const owner = ids.get(ownerId);
      const input = incoming.get(node.id()), output = outgoing.get(node.id());
      const ownerInput = owner ? incoming.get(ownerId) : [];
      const ownerOutput = owner ? outgoing.get(ownerId) : [];
      if (node.hasClass('transition') &&
          (!node.data('exception_alternative_of') || !metadata.exception_alternative_of ||
           node.data('exception_alternative_of') === metadata.exception_alternative_of)) {
        if (owner?.hasClass('transition') && input.length === 1 && ownerInput.length === 1 &&
            input[0].source().id() === ownerInput[0].source().id()) {
          owners.set(node.id(), {ownerId, entry: ownerInput[0].source().id(), continuation: ownerOutput[0]?.target().id()});
          return;
        }
        if (!owner) {
          const expanded = expandedInterface(ownerId, node, input, output);
          if (expanded) {
            owners.set(node.id(), expanded);
            return;
          }
        }
      }
      unsupported.set(node.id(), 'An exception alternative has ambiguous owner provenance or input.');
    });
    const reachable = new Set();
    while (queue.length) {
      const id = queue.pop();
      if (reachable.has(id)) continue;
      reachable.add(id);
      if (unsupported.has(id)) { reason = unsupported.get(id); continue; }
      (outgoing.get(id) || []).forEach(edge => queue.push(edge.target().id()));
    }
    const selected = new Set();
    function reaches(start, target) {
      const pending = [start], seen = new Set();
      let uncertain = false;
      while (pending.length) {
        const current = pending.pop();
        if (current === target) return true;
        if (seen.has(current)) continue;
        seen.add(current);
        if (unsupported.has(current)) { uncertain = true; continue; }
        (outgoing.get(current) || []).forEach(edge => pending.push(edge.target().id()));
      }
      return uncertain ? null : false;
    }
    function role(node) {
      const metadata = node.data('metadata') || {};
      if (metadata.boundary_role) {
        const declared = metadata.boundary_role;
        const valid = node.hasClass('place') &&
          (declared === 'source' ? incoming.get(node.id()).length === 0 :
            (declared === 'normal_exit' || declared === 'exceptional_exit') && outgoing.get(node.id()).length === 0);
        if (valid) return declared;
        reason = 'A boundary role does not match its routing; that region remains fully visible.';
        return undefined;
      }
      // Legacy root graphs generated by the walkers use these stable IDs and
      // immutable raw labels. Restrict fallback to unique boundary topology.
      if (!node.hasClass('place') || node.data('parent')) return undefined;
      const raw = node.data('raw_label');
      if (node.id() === 'p0' && raw === 'start' && incoming.get(node.id()).length === 0) return 'source';
      if (node.id() === 'p_end' && raw === 'end' && outgoing.get(node.id()).length === 0) return 'normal_exit';
      if (node.id() === 'p_exception_end' && raw === 'exception_end' && outgoing.get(node.id()).length === 0) return 'exceptional_exit';
      return undefined;
    }
    nodes.forEach(node => {
      if (reachable.has(node.id()) && node.hasClass('place') && role(node) === 'exceptional_exit') selected.add(node.id());
    });
    // Least fixed point: a node is inevitable exceptional flow only when
    // every successor is already known to lead there. Cycles stay visible.
    let changed = true;
    while (changed) {
      changed = false;
      nodes.forEach(node => {
        if (!reachable.has(node.id()) || unsupported.has(node.id()) || selected.has(node.id()) || role(node) === 'source' || role(node) === 'normal_exit') return;
        if ((node.data('is_opaque') || node.hasClass('opaque')) && !node.data('exception_alternative')) return;
        const out = outgoing.get(node.id());
        if (out.length && out.every(edge => selected.has(edge.target().id()))) {
          selected.add(node.id()); changed = true;
        }
      });
    }
    // A validated call alternative that leaves the owner's loop and cannot
    // reach it again is an escaping branch even if its handler reaches end.
    nodes.forEach(node => {
      const owner = owners.get(node.id());
      if (!owner || !reachable.has(node.id()) || unsupported.has(node.id()) || unsupported.has(owner.ownerId)) return;
      const normalReturns = reaches(owner.continuation, owner.entry);
      const exceptionReturns = reaches(outgoing.get(node.id())[0].target().id(), owner.entry);
      if (normalReturns === true && exceptionReturns === false) selected.add(node.id());
    });
    // Continue into a handler only while every incoming route already comes
    // from the escaping region. Shared endpoints and opaque subnets stay full.
    changed = true;
    while (changed) {
      changed = false;
      nodes.forEach(node => {
        if (!reachable.has(node.id()) || unsupported.has(node.id()) || selected.has(node.id()) || role(node) === 'source' || role(node) === 'normal_exit') return;
        if (node.data('is_opaque') || node.hasClass('opaque')) return;
        const ins = incoming.get(node.id());
        if (ins.length && ins.every(edge => selected.has(edge.source().id()))) {
          selected.add(node.id()); changed = true;
        }
      });
    }
    let result = cy.collection();
    selected.forEach(id => { result = result.union(ids.get(id)); });
    edges.forEach(edge => { if (!unsupported.has(edge.source().id()) && !unsupported.has(edge.target().id()) &&
          (selected.has(edge.target().id()) || selected.has(edge.source().id()))) result = result.union(edge); });
    return { selected: result, reason };
  }

  function createExceptionDisplay(cy, button, options) {
    const expandedNodes = options && options.expandedNodes;
    let opacity = 1;
    let styled = cy.collection();
    let scheduled = false;
    let disposed = false;

    function refresh() {
      if (disposed) return;
      styled.removeStyle('opacity');
      styled = cy.collection();
      const classification = classifyEscapingExceptionBranches(cy, expandedNodes, true);
      if (opacity === 0.7) {
        styled = classification.selected;
        styled.style('opacity', 0.7);
      }
      if (button) {
        button.textContent = opacity === 1 ? 'Dim Exceptions' : 'Show Exceptions';
        button.title = classification.reason || (opacity === 1 ? 'Dim escaping exception branches' : 'Show exception branches');
        button.setAttribute('aria-pressed', String(opacity === 0.7));
      }
    }
    function setOpacity(value) {
      if (value !== 1 && value !== 0.7) throw new TypeError('Exception opacity must be 1 or 0.7');
      opacity = value;
      refresh();
    }
    function schedule() {
      if (scheduled || disposed) return;
      scheduled = true;
      Promise.resolve().then(() => { scheduled = false; refresh(); });
    }
    const onClick = event => { if (event && event.stopPropagation) event.stopPropagation(); setOpacity(opacity === 1 ? 0.7 : 1); };
    if (button) button.addEventListener('click', onClick);
    cy.on('add remove data', schedule);
    refresh();
    return {
      setOpacity,
      getOpacity: () => opacity,
      refresh,
      destroy: () => { disposed = true; cy.off('add remove data', schedule); styled.removeStyle('opacity'); }
    };
  }
  return { classifyEscapingExceptionBranches, createExceptionDisplay };
});
