/* Ordinary place/transition PNML is read as data, never executed. */
(function(root, factory) {
  if (typeof module !== 'undefined' && module.exports) module.exports = factory();
  else Object.assign(root, factory());
})(typeof window !== 'undefined' ? window : globalThis, function() {
  function readPnml(source, filename) {
    function fail(message) { throw new Error('Unsupported or invalid PNML: ' + message); }
    if (/<!DOCTYPE|<!ENTITY/i.test(source)) fail('DTD and entity declarations are not supported.');
    const xml = new DOMParser().parseFromString(source, 'application/xml');
    if (xml.querySelector('parsererror') || !xml.documentElement || xml.documentElement.localName !== 'pnml') fail('malformed XML or missing pnml root.');
    const namespace = xml.documentElement.namespaceURI;
    if (namespace && namespace !== 'http://www.pnml.org/version-2009/grammar/pnml') fail('unsupported PNML namespace.');
    const children = (node, name) => Array.from(node.children).filter(child => !name || child.localName === name);
    function checkChildren(node, allowed) {
      children(node).forEach(function(child) {
        if (child.namespaceURI !== namespace || !allowed.includes(child.localName)) fail('unsupported ' + child.localName + ' in ' + node.localName + '.');
      });
    }
    function checkTools(node) {
      children(node, 'toolspecific').forEach(function(tool) {
        if (tool.getAttribute('tool') !== 'code2petri' || !['net','transition'].includes(node.localName)) {
          fail('unsupported tool-specific semantics on ' + node.localName + '.');
        }
        const allowed = node.localName === 'net' ? ['property'] : ['property', 'resolved', 'unresolved'];
        checkChildren(tool, allowed);
        children(tool, 'property').forEach(function(prop) {
          checkChildren(prop, ['text']);
          const name = prop.getAttribute('name') || '';
          const supported = node.localName === 'net'
            ? ['reduction_outcome','final_sm_available','accumulated_reduction_weight','final_sm','incomplete_reason']
            : ['tau','omega','opaque','exception_alternative','exception_alternative_of',
               'call_results','function_ref','function_return_evidence','boundary_exit',
               'parent','enclosing_function','exception_routes','component_type',
               'recursive_cycle','is_callback_loop','tooltip'];
          if (!supported.includes(name)) fail('unsupported tool-specific property ' + name + '.');
        });
      });
    }
    function textChild(node, key, fallback) {
      const matches = children(node, key);
      if (matches.length > 1) fail('duplicate ' + key + '.');
      if (!matches.length) return fallback;
      const texts = children(matches[0], 'text');
      if (texts.length !== 1 || children(matches[0]).some(c => !['text', 'graphics'].includes(c.localName))) fail('invalid ' + key + '.');
      return texts[0].textContent;
    }
    function decimal(value) {
      return typeof value === 'string' && /^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value.trim()) && Number.isFinite(Number(value));
    }
    function integer(value, label, min) {
      value = typeof value === 'string' ? value.trim() : value;
      if (!/^\d+$/.test(value || '') || !Number.isSafeInteger(Number(value)) || Number(value) < min) fail(label + ' must be an integer of at least ' + min + '.');
      return Number(value);
    }
    checkChildren(xml.documentElement, ['net']);
    const nets = children(xml.documentElement, 'net');
    if (nets.length !== 1) fail('exactly one net is required.');
    const net = nets[0];
    const type = net.getAttribute('type');
    if (type !== 'http://www.pnml.org/version-2009/grammar/ptnet') fail('only ordinary place/transition nets are supported.');
    checkChildren(net, ['name', 'page', 'toolspecific']);
    checkTools(net);
    const ids = new Map(), places = [], transitions = [], arcs = [], references = [], positions = Object.create(null);
    function register(node, kind) {
      const allowedAttributes = {
        net: ['id', 'type'], page: ['id'], place: ['id'], transition: ['id'],
        referencePlace: ['id', 'ref'], referenceTransition: ['id', 'ref'],
        arc: ['id', 'source', 'target']
      };
      Array.from(node.attributes).forEach(function(attribute) {
        if (attribute.namespaceURI === 'http://www.w3.org/2000/xmlns/') return;
        if (attribute.namespaceURI || !allowedAttributes[kind].includes(attribute.localName)) {
          fail('unsupported attribute ' + attribute.name + ' on ' + kind + '.');
        }
      });
      const id = node.getAttribute('id');
      if (!id || ids.has(id)) fail('missing or duplicate identity: ' + (id || '(empty)') + '.');
      ids.set(id, {kind: kind, node: node});
      return id;
    }
    register(net, 'net');
    function position(node, id) {
      const graphics = children(node, 'graphics');
      if (graphics.length > 1) fail('duplicate graphics.');
      if (!graphics.length) return;
      checkChildren(graphics[0], ['position', 'dimension', 'fill', 'line']);
      const p = children(graphics[0], 'position');
      if (p.length > 1) fail('duplicate position.');
      if (p.length) {
        const rawX = p[0].getAttribute('x'), rawY = p[0].getAttribute('y');
        const coordinate = value => typeof value === 'string' &&
          /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value.trim()) && Number.isFinite(Number(value));
        if (!coordinate(rawX) || !coordinate(rawY)) fail('invalid position.');
        const x = Number(rawX), y = Number(rawY);
        positions[id] = {x:x, y:y};
      }
    }
    function walkPage(page) {
      register(page, 'page');
      checkTools(page);
      checkChildren(page, ['name', 'page', 'place', 'transition', 'arc', 'referencePlace', 'referenceTransition', 'graphics', 'toolspecific']);
      children(page).forEach(function(item) {
        const kind = item.localName;
        if (['place','transition','referencePlace','referenceTransition','arc'].includes(kind)) checkTools(item);
        if (kind === 'page') return walkPage(item);
        if (kind === 'place' || kind === 'transition') {
          const id = register(item, kind);
          checkChildren(item, kind === 'place' ? ['name','initialMarking','graphics','toolspecific'] : ['name','graphics','toolspecific']);
          const node = {id:id, label:textChild(item, 'name', id)};
          if (kind === 'place') node.initial_tokens = integer(textChild(item, 'initialMarking', '0'), 'initial marking', 0);
          else {
            node.metadata = {};
            children(item, 'toolspecific').filter(t => t.getAttribute('tool') === 'code2petri').forEach(function(tool) {
              children(tool, 'property').forEach(function(prop) {
                const name = prop.getAttribute('name');
                if (!['tau','opaque','exception_alternative','exception_alternative_of'].includes(name)) return;
                if (node.metadata[name] !== undefined) fail('duplicate transition property ' + name + '.');
                const texts = children(prop, 'text');
                if ((prop.hasAttribute('value') && texts.length) || texts.length > 1 ||
                    (!prop.hasAttribute('value') && texts.length !== 1)) fail('invalid transition property ' + name + '.');
                const raw = prop.hasAttribute('value') ? prop.getAttribute('value') : texts[0].textContent;
                if (name === 'tau') {
                  if (!decimal(raw) || Number(raw) < 0) fail('invalid Transition Weight.');
                  node.metadata.tau = Number(raw);
                } else if (name === 'exception_alternative_of') {
                  if (!raw) fail('empty exception alternative owner.');
                  node.metadata[name] = raw;
                } else {
                  if (!['true','false'].includes(raw.toLowerCase())) fail('invalid boolean transition property ' + name + '.');
                  node.metadata[name] = raw.toLowerCase() === 'true';
                }
              });
            });
          }
          position(item, id);
          (kind === 'place' ? places : transitions).push(node);
        } else if (kind === 'referencePlace' || kind === 'referenceTransition') {
          const id = register(item, kind);
          checkChildren(item, ['name', 'graphics', 'toolspecific']);
          const ref = item.getAttribute('ref');
          if (!ref) fail('reference ' + id + ' is missing its target.');
          references.push({id:id, ref:ref, kind:kind === 'referencePlace' ? 'place' : 'transition'});
        } else if (kind === 'arc') {
          const id = register(item, kind);
          checkChildren(item, ['name','inscription','graphics','toolspecific','type']);
          const types = children(item, 'type');
          if (types.length && (types.length !== 1 || (types[0].getAttribute('value') || types[0].textContent.trim()) !== 'normal')) fail('only normal arcs are supported.');
          const sourceId = item.getAttribute('source'), targetId = item.getAttribute('target');
          if (!sourceId || !targetId) fail('arc ' + id + ' is missing an endpoint.');
          arcs.push({id:id, source:sourceId, target:targetId, weight:integer(textChild(item, 'inscription', '1'), 'arc weight', 1)});
        }
      });
    }
    const pages = children(net, 'page');
    if (!pages.length) fail('net must contain at least one page.');
    pages.forEach(walkPage);
    const refMap = new Map(references.map(r => [r.id, r]));
    function resolve(id, seen) {
      const ref = refMap.get(id);
      if (!ref) {
        const target = ids.get(id);
        if (!target || !['place','transition'].includes(target.kind)) fail('missing node reference ' + id + '.');
        return target;
      }
      if (seen.has(id)) fail('cyclic reference ' + id + '.');
      seen.add(id);
      const target = resolve(ref.ref, seen);
      if (target.kind !== ref.kind) fail('reference ' + id + ' has the wrong node type.');
      return target;
    }
    references.forEach(r => resolve(r.id, new Set()));
    arcs.forEach(function(arc) {
      const sourceNode = resolve(arc.source, new Set()), targetNode = resolve(arc.target, new Set());
      if (sourceNode.kind === targetNode.kind) fail('arcs must connect a place and a transition.');
      arc.source = sourceNode.node.getAttribute('id'); arc.target = targetNode.node.getAttribute('id');
    });
    let importedAnalysis = null;
    const known = ['reduction_outcome','final_sm_available','accumulated_reduction_weight','final_sm','incomplete_reason'];
    const properties = {};
    children(net, 'toolspecific').filter(t => t.getAttribute('tool') === 'code2petri').forEach(function(tool) {
      children(tool, 'property').forEach(function(prop) {
        const name = prop.getAttribute('name');
        if (!known.includes(name)) return;
        if (Object.prototype.hasOwnProperty.call(properties, name)) fail('duplicate analysis property ' + name + '.');
        const texts = children(prop, 'text');
        if (prop.hasAttribute('value') && texts.length || texts.length > 1 || (!prop.hasAttribute('value') && texts.length !== 1)) fail('invalid analysis property ' + name + '.');
        properties[name] = prop.hasAttribute('value') ? prop.getAttribute('value') : texts[0].textContent;
      });
    });
    if (Object.keys(properties).length) {
      const outcome = properties.reduction_outcome;
      const available = properties.final_sm_available;
      const weight = Number(properties.accumulated_reduction_weight);
      if (!['completed_structured','completed_unstructured','incomplete','unknown'].includes(outcome) ||
          !['true','false'].includes(available) || !properties.accumulated_reduction_weight ||
          !decimal(properties.accumulated_reduction_weight) || weight < 0) fail('invalid Code2Petri analysis metadata.');
      const completed = outcome === 'completed_structured' || outcome === 'completed_unstructured';
      const score = properties.final_sm === undefined ? null : Number(properties.final_sm);
      if ((available === 'true') !== completed || (completed && (properties.final_sm === undefined || !decimal(properties.final_sm) || score < 0 || score !== weight)) ||
          (!completed && properties.final_sm !== undefined) ||
          (outcome === 'incomplete' && !properties.incomplete_reason)) fail('inconsistent Code2Petri analysis metadata.');
      importedAnalysis = {provenance:'PNML: ' + (filename || 'imported file'), outcome:outcome,
        finalSmAvailable:completed, finalSm:score, accumulatedReductionWeight:weight,
        reason:properties.incomplete_reason || null};
    }
    const title = textChild(net, 'name', filename || 'Imported PNML');
    return {format:'code2petri-analysis', version:1, payload:{mode:'no-fold', title:title,
      initial_net:{places:places, transitions:transitions, arcs:arcs}, fold_steps:[],
      document:{filename:filename || '', source_file:'', function_name:'Unavailable'},
      imported_analysis:importedAnalysis}, callee_nets:{}, positions:positions};
  }
  return {readPnml:readPnml};
});
