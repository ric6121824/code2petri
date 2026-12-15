/* Extract the known generated payloads as JSON; no part of the HTML is executed. */
(function(root, factory) {
  if (typeof module !== 'undefined' && module.exports) module.exports = factory();
  else Object.assign(root, factory());
})(typeof window !== 'undefined' ? window : globalThis, function() {
  function jsonObjectAt(text, start) {
    let depth = 0, quoted = false, escaped = false;
    for (let i = start; i < text.length; i++) {
      const ch = text[i];
      if (quoted) {
        if (escaped) escaped = false;
        else if (ch === '\\') escaped = true;
        else if (ch === '"') quoted = false;
      } else if (ch === '"') quoted = true;
      else if (ch === '{') depth++;
      else if (ch === '}' && --depth === 0) return JSON.parse(text.slice(start, i + 1));
    }
    throw new Error('Unterminated JSON object in historical HTML.');
  }
  function readHistoricalHtml(text) {
    if (typeof text !== 'string') throw new Error('Historical HTML must be text.');
    const scripts = /<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi;
    const payloads = [], callees = [];
    let match;
    while ((match = scripts.exec(text)) !== null) {
      if (/\bid\s*=\s*["']code2petri-data["']/i.test(match[1])) {
        try { payloads.push(JSON.parse(match[2])); }
        catch (_) { throw new Error('Historical HTML contains malformed graph data.'); }
      }
      const assignments = /\bwindow\s*\.\s*CALLEE_NETS_JSON\s*=\s*(?=\{)/g;
      let assignment;
      while ((assignment = assignments.exec(match[2])) !== null) {
        try { callees.push(jsonObjectAt(match[2], assignments.lastIndex)); }
        catch (_) { throw new Error('Historical HTML contains malformed callee data.'); }
      }
    }
    if (payloads.length !== 1 || callees.length !== 1) {
      throw new Error('Unsupported historical HTML: expected one Code2Petri graph payload and one callee map.');
    }
    if (!payloads[0] || typeof payloads[0] !== 'object' || Array.isArray(payloads[0]) ||
        !callees[0] || typeof callees[0] !== 'object' || Array.isArray(callees[0])) {
      throw new Error('Invalid historical HTML: graph payload and callee map must be JSON objects.');
    }
    return {format: 'code2petri-analysis', version: 1, payload: payloads[0], callee_nets: callees[0]};
  }
  return {readHistoricalHtml: readHistoricalHtml};
});
