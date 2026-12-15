const {spawn}=require('node:child_process');
const fs=require('node:fs');
const {pathToFileURL}=require('node:url');
const dir=process.argv[2];
if (!dir) throw Error('Fixture directory is required');
const chrome=spawn(process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless','--disable-gpu','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-pipe','--user-data-dir='+fs.mkdtempSync(dir+'/profile-'),'about:blank'],{stdio:['ignore','ignore','pipe','pipe','pipe']});
chrome.stderr.on('data',x=>fs.appendFileSync(dir+'/chrome.stderr',x));
let id=0,buffer='',pending=new Map();
chrome.stdio[4].on('data',chunk=>{buffer+=chunk.toString();let i;while((i=buffer.indexOf('\0'))>=0){let m=JSON.parse(buffer.slice(0,i));buffer=buffer.slice(i+1);let p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result);}if(m.method==='Page.javascriptDialogOpening'){console.error('DIALOG:',m.params.message);send('Page.handleJavaScriptDialog',{accept:true},m.sessionId).catch(console.error);}}});
function send(method,params={},sessionId){return new Promise((resolve,reject)=>{let n=++id;pending.set(n,{resolve,reject});chrome.stdio[3].write(JSON.stringify({id:n,method,params,sessionId})+'\0');});}
(async()=>{let timer=setTimeout(()=>{console.error('Chrome timed out');chrome.kill();process.exit(1)},60000);try{
console.log('browser',JSON.stringify(await send('Browser.getVersion')));
let {targetId}=await send('Target.createTarget',{url:'about:blank'});let {sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});let call=(m,p)=>send(m,p,sessionId);
let ev=async expression=>{let x=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(x.exceptionDetails)throw Error(JSON.stringify(x.exceptionDetails));return x.result.value};
await call('Page.enable');await call('DOM.enable');await call('Network.enable');await call('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});await call('Page.navigate',{url:pathToFileURL(dir+'/viewer.html').href});
for(let i=0;i<100;i++){if(await ev('document.readyState === "complete" && !!document.querySelector("#input-open-session")'))break;await new Promise(r=>setTimeout(r,100));}
let {root}=await call('DOM.getDocument',{depth:0});let {nodeId}=await call('DOM.querySelector',{nodeId:root.nodeId,selector:'#input-open-session'});
async function open(name){await call('DOM.setFileInputFiles',{nodeId,files:[dir+'/'+name+(name==='historical'?'.html':(name.startsWith('bad-') || ['external','cli-complete','cli-plain','bad-weight','bad-reference','bad-type','multiple-nets','bad-arc','viewer','fold','exception','exception-viewer','incomplete','bad-tool-semantics','duplicate','cycle','missing-endpoint','bad-score','bad-position','bad-score-mismatch'].includes(name))?'.pnml':['reopened','folded','incomplete-session','nested','nested-folded'].includes(name)?'.json':'.c2p')]});await new Promise(r=>setTimeout(r,500));}
async function read(){return ev('({file:document.querySelector("#info-filename").textContent,dialog:document.querySelector("#replace-session-dialog").open,build:document.body.innerText.match(/Viewer Build: [a-f0-9]+/)[0],pan:__testCy.pan()})');}
async function sessionState() {
  return ev(`JSON.stringify({elements:__testCy.elements().jsons().map(e=>({group:e.group,data:e.data,position:e.position})),
    pan:__testCy.pan(),zoom:__testCy.zoom(),file:document.querySelector('#info-filename').textContent,
    undo:document.querySelector('#btn-undo').disabled,redo:document.querySelector('#btn-redo').disabled})`);
}
if (!process.env.CODE2PETRI_NESTED_ONLY) {
await open('example');console.log('initial',await read());
await ev(`(()=>{__testCy.getElementById('p1').emit('tap');document.getElementById('hud-btn-fold-place').click();return true})()`);
if (await ev('document.querySelector("#btn-undo").disabled')) throw Error('Fold did not create undo history');
await ev('(__testCy.pan({x:123,y:45}), true)');
const beforeCancel=await sessionState();
await open('pong');let a=await read();console.log('dirty',a);if(!a.dialog||a.file!=='example.py')throw Error('Missing unsaved dialog');
await ev('document.querySelector("#replace-session-dialog button[value=cancel]").click()');await new Promise(r=>setTimeout(r,100));a=await read();if(a.dialog||a.file!=='example.py'||a.pan.x!==123||await sessionState()!==beforeCancel)throw Error('Cancel did not preserve session and history');
await open('pong');await ev('document.querySelector("#replace-session-dialog button[value=discard]").click()');await new Promise(r=>setTimeout(r,800));a=await read();console.log('discard',a);if(a.dialog||a.file!=='game.py'||!(await ev('document.querySelector("#btn-undo").disabled && document.querySelector("#btn-redo").disabled')))throw Error('Discard did not open with empty history');
await open('dots-inlined');await new Promise(r=>setTimeout(r,400));a=await read();console.log('clean open',a);if(a.dialog||a.file!=='rules.py')throw Error('Clean switch failed');
await ev('(__testCy.pan({x:222,y:44}), true)');const beforeInvalid=await sessionState();await open('invalid');a=await read();console.log('invalid',a);if(a.dialog||a.file!=='rules.py'||a.pan.x!==222||await sessionState()!==beforeInvalid)throw Error('Invalid input changed session');
await ev('(window.savedCreateURL=URL.createObjectURL, URL.createObjectURL=()=>{throw Error("simulated save failure")}, true)');await open('pong');await ev('document.querySelector("#replace-session-dialog button[value=save]").click()');await new Promise(r=>setTimeout(r,300));a=await read();console.log('save failure',a);if(a.dialog||a.file!=='rules.py'||a.pan.x!==222||await sessionState()!==beforeInvalid)throw Error('Failed save changed session');
await ev('(URL.createObjectURL=window.savedCreateURL, true)');await open('pong');await ev('document.querySelector("#replace-session-dialog button[value=save]").click()');await new Promise(r=>setTimeout(r,700));a=await read();console.log('save',a);if(a.dialog||a.file!=='game.py')throw Error('Save did not open graph');
await open('historical');await new Promise(r=>setTimeout(r,500));a=await read();console.log('historical',a);if(a.dialog||a.file!=='rules.py'||await ev('Boolean(window.__attackRan)'))throw Error('Historical open or script isolation failed');
await open('external');await new Promise(r=>setTimeout(r,500));a=await read();console.log('external',a);if(a.dialog||a.file!=='external.pnml')throw Error('PNML did not open');
let graph=await ev('({p:__testCy.getElementById("p").data(),position:__testCy.getElementById("p").position(),edge:__testCy.getElementById("a").data()})');console.log('PNML graph',graph);if(graph.p.tokens!==3||graph.position.x!==21||graph.edge.weight!==2||graph.edge.target!=='t')throw Error('PNML lost data');
let viewerExport=await ev(`(async()=>{let content;let original=URL.createObjectURL;URL.createObjectURL=b=>(content=b,original.call(URL,b));try{document.querySelector('#btn-export-pnml').click();return await content.text()}finally{URL.createObjectURL=original}})()`);fs.writeFileSync(dir+'/viewer.pnml',viewerExport);
await open('viewer');a=await read();if(a.file!=='viewer.pnml')throw Error('Viewer PNML did not reopen');graph=await ev('({p:__testCy.getElementById("p").data(),edge:__testCy.getElementById("a").data()})');if(graph.p.tokens!==3||graph.edge.weight!==2||graph.edge.target!=='t'||await ev('__testCy.getElementById("t").data("tau")')!==3)throw Error('Viewer PNML lost graph or Transition Weight');
await open('cli-complete');await new Promise(r=>setTimeout(r,500));a=await read();console.log('CLI complete',a);let panel=await ev('document.querySelector("#info-imported-analysis").textContent');console.log('provenance',panel);if(!panel.includes('completed_structured')||!panel.includes('final SM 2'))throw Error('Imported score missing');
let saved=await ev(`(async()=>{let content;let original=URL.createObjectURL;URL.createObjectURL=b=>(content=b,original.call(URL,b));try{document.querySelector('#btn-save-session').click();return await content.text()}finally{URL.createObjectURL=original}})()`);let doc=JSON.parse(saved).document;if(!doc.importedAnalysis||doc.finalSmAvailable!==false||doc.reductionOutcome!=='unknown')throw Error('Imported score not separated on save');
fs.writeFileSync(dir+'/reopened.json',saved);await open('cli-plain');await open('reopened');await new Promise(r=>setTimeout(r,500));panel=await ev('document.querySelector("#info-imported-analysis").textContent');if(!panel.includes('completed_structured')||!panel.includes('final SM 2'))throw Error('Reopened provenance missing');
for(const name of ['bad-weight','bad-reference','bad-type','multiple-nets','bad-arc','duplicate','cycle','missing-endpoint','bad-score','bad-tool-semantics','bad-position','bad-score-mismatch','bad-xml','bad-no-page','bad-marking','bad-bipartite','bad-arc-attribute','bad-namespace']){await open(name);a=await read();if(a.file!=='cli-complete.pnml'||a.dialog)throw Error('Invalid PNML replaced session: '+name);}
await open('cli-plain');await new Promise(r=>setTimeout(r,500));if(!(await ev('document.querySelector("#info-imported-analysis").hidden')))throw Error('Plain PNML inherited imported score');
await open('incomplete');panel=await ev('document.querySelector("#info-imported-analysis").textContent');if(!panel.includes('incomplete')||!panel.includes('whole-net fallback'))throw Error('Incomplete imported outcome or reason missing');
await ev(`(()=>{const n=__testCy.nodes()[0],p=n.position();n.position({x:p.x+15,y:p.y+5});return true})()`);
let incompleteSave=await ev(`(async()=>{let content;let original=URL.createObjectURL;URL.createObjectURL=b=>(content=b,original.call(URL,b));try{document.querySelector('#btn-save-session').click();return await content.text()}finally{URL.createObjectURL=original}})()`);fs.writeFileSync(dir+'/incomplete-session.json',incompleteSave);
await open('cli-plain');await open('incomplete-session');panel=await ev('document.querySelector("#info-imported-analysis").textContent');let incompleteDoc=JSON.parse(incompleteSave).document;if(!panel.includes('whole-net fallback')||incompleteDoc.importedAnalysis.outcome!=='incomplete'||incompleteDoc.finalSmAvailable!==false)throw Error('Edited incomplete provenance was not preserved');

await open('exception');let alternative=await ev('__testCy.getElementById("t1__exception").data("metadata")');if(!alternative||alternative.exception_alternative!==true||alternative.exception_alternative_of!=='t1')throw Error('CLI exception alternative metadata was lost');
let exceptionPnml=await ev(`(async()=>{let content;let original=URL.createObjectURL;URL.createObjectURL=b=>(content=b,original.call(URL,b));try{document.querySelector('#btn-export-pnml').click();return await content.text()}finally{URL.createObjectURL=original}})()`);fs.writeFileSync(dir+'/exception-viewer.pnml',exceptionPnml);await open('exception-viewer');alternative=await ev('__testCy.getElementById("t1__exception").data("metadata")');if(!alternative||alternative.exception_alternative_of!=='t1')throw Error('Viewer PNML lost exception alternative');
await open('fold');await ev(`(()=>{__testCy.getElementById('p1').emit('tap');document.getElementById('hud-btn-fold-place').click();return true})()`);
if(await ev('__testCy.getElementById("p1").length'))throw Error('PNML sequence did not fold');
let folded=await ev(`(async()=>{let content;let original=URL.createObjectURL;URL.createObjectURL=b=>(content=b,original.call(URL,b));try{document.querySelector('#btn-save-session').click();return await content.text()}finally{URL.createObjectURL=original}})()`);fs.writeFileSync(dir+'/folded.json',folded);
await open('cli-plain');await open('folded');await ev(`(()=>{let n=__testCy.nodes().filter(n=>!!n.data('consumedSubnet'))[0];if(!n)throw Error('Missing folded component');n.emit('cxttap');return true})()`);
let topology=await ev(`__testCy.edges().map(e=>[e.data('source'),e.data('target'),e.data('weight')||1]).sort()`);console.log('unfolded topology',topology);
if(JSON.stringify(topology)!==JSON.stringify([['p0','t0',1],['p1','t1',1],['t0','p1',1],['t1','p2',1]]))throw Error('PNML fold/reopen/unfold changed topology');
let exported=await ev(`(async()=>{let content;let original=URL.createObjectURL;URL.createObjectURL=b=>(content=b,original.call(URL,b));try{document.querySelector('#btn-export-pnml').click();return await content.text()}finally{URL.createObjectURL=original}})()`);
let exportedArcs=await ev(`(()=>{const xml=new DOMParser().parseFromString(${JSON.stringify(exported)},'application/xml');return Array.from(xml.getElementsByTagNameNS('*','arc')).map(a=>[a.getAttribute('source'),a.getAttribute('target'),1]).sort()})()`);
if(JSON.stringify(exportedArcs)!==JSON.stringify(topology))throw Error('PNML re-export changed topology');

}
{
// A playback graph can carry a completed analysis without itself being the terminal graph.
async function exportStatus() {
  return ev(`(async()=>{let blob;const create=URL.createObjectURL;
    URL.createObjectURL=b=>(blob=b,create.call(URL,b));
    try {document.querySelector('#btn-export-pnml').click();
      const xml=new DOMParser().parseFromString(await blob.text(),'application/xml');
      return Object.fromEntries(Array.from(xml.getElementsByTagNameNS('*','property'))
        .filter(p=>p.hasAttribute('value')).map(p=>[p.getAttribute('name'),p.getAttribute('value')]));
    } finally {URL.createObjectURL=create}
  })()`);
}
await open('completed-analysis');
if ((await read()).dialog) {
  await ev('document.querySelector("#replace-session-dialog button[value=discard]").click()');
  await new Promise(r=>setTimeout(r,500));
}
let status=await exportStatus();
if(status.reduction_outcome!=='unknown'||status.final_sm!==undefined) throw Error('Initial graph claimed a final SM: '+JSON.stringify(status));
for(let i=0;i<20;i++) {
  const step=await ev('document.querySelector("#val-step").textContent.split("/").map(Number)');
  if(step[0]===step[1]) break;
  await ev('(document.querySelector("#btn-fold").click(),true)');
}
status=await exportStatus();
if(status.reduction_outcome!=='completed_structured'||status.final_sm!=='2') throw Error('Terminal graph lost verified score: '+JSON.stringify(status));
await ev('(document.querySelector("#btn-unfold").click(),true)');
status=await exportStatus();
if(status.reduction_outcome!=='unknown'||status.final_sm!==undefined) throw Error('Unfolded graph claimed a final SM: '+JSON.stringify(status));
console.log('PASS completion evidence follows the active graph');
// Resume a real older nested snapshot, add a fold, and restore each independently.
await open('nested');
if ((await read()).dialog) { await ev('document.querySelector("#replace-session-dialog button[value=discard]").click()'); await new Promise(r=>setTimeout(r,500)); }
if (!(await ev('__testCy.getElementById("t8").data("function_restoration").elements.length'))) throw Error('Nested restoration missing');
await ev(`(()=>{__testCy.getElementById('p1').emit('tap');document.getElementById('hud-btn-fold-place').click();return true})()`);
const newFold = await ev(`__testCy.nodes().filter(n=>!!n.data('consumedSubnet')).map(n=>n.id())[0]`);
if (!newFold) throw Error('Nested snapshot did not accept a new fold');
async function snapshot() {
  return ev(`(async()=>{let content, filename;const original=URL.createObjectURL, click=HTMLAnchorElement.prototype.click;
    URL.createObjectURL=b=>(content=b,original.call(URL,b));HTMLAnchorElement.prototype.click=function(){filename=this.download};
    try{document.querySelector('#btn-save-session').click();return {json:await content.text(),filename}}
    finally{URL.createObjectURL=original;HTMLAnchorElement.prototype.click=click}})()`);
}
const saved = await snapshot();
if(saved.filename !== 'browser_cases_session_save.json') throw Error('Wrong nested session filename: '+saved.filename);
const originalSnapshot=JSON.parse(saved.json);
fs.writeFileSync(dir+'/nested-folded.json',saved.json);
await open('cli-plain'); await open('nested-folded');
const restored = JSON.parse((await snapshot()).json);
function graphFields(s) {
  return s.elements.map(e=>({group:e.group,id:e.data.id,source:e.data.source,target:e.data.target,
    label:e.data.raw_label, name:e.data.custom_name,tokens:e.data.tokens,weight:e.data.weight,tau:e.data.tau,position:e.position}))
    .sort((a,b)=>a.id.localeCompare(b.id));
}
if(JSON.stringify(graphFields(originalSnapshot))!==JSON.stringify(graphFields(restored)) ||
   JSON.stringify(originalSnapshot.viewport)!==JSON.stringify(restored.viewport) ||
   JSON.stringify(originalSnapshot.engine.cfg)!==JSON.stringify(restored.engine.cfg) ||
   originalSnapshot.document.exceptionOpacity!==restored.document.exceptionOpacity) throw Error('Nested snapshot round trip changed graph or view');
await ev(`(()=>{__testCy.getElementById(${JSON.stringify(newFold)}).emit('cxttap');return true})()`);
if (!(await ev('__testCy.getElementById("p1").length'))) throw Error('New fold did not restore p1');
await ev(`(()=>{__testCy.getElementById('t8').emit('cxttap');return true})()`);
if (await ev('!!__testCy.getElementById("t8").data("function_restoration")')) throw Error('Old nested call did not locally unfold');
console.log('PASS nested snapshot, new fold, save, reopen and local restoration');
}
fs.writeFileSync(dir+'/viewer.png',Buffer.from((await call('Page.captureScreenshot',{format:'png'})).data,'base64'));
}finally{clearTimeout(timer);chrome.kill();}})().catch(e=>{console.error(e);chrome.kill();process.exitCode=1;});
