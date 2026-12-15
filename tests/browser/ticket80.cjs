// Run against a temporary instrumented viewer and freshly generated .c2p fixtures.
const {spawn} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const dir = process.argv[2];
const chrome = spawn(process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ['--headless','--disable-gpu','--disable-background-networking','--no-first-run',
    '--no-default-browser-check','--remote-debugging-pipe','--user-data-dir='+fs.mkdtempSync(path.join(dir,'profile-')),'about:blank'],
  {stdio:['ignore','ignore','pipe','pipe','pipe']});
let id=0, buffer='', pending=new Map();
chrome.stdio[4].on('data', chunk => {buffer+=chunk.toString();let i;while((i=buffer.indexOf('\0'))>=0){
  const m=JSON.parse(buffer.slice(0,i));buffer=buffer.slice(i+1);const p=pending.get(m.id);
  if(p){pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result);}
  if(m.method==='Page.javascriptDialogOpening') {console.error('Dialog:',m.params.message);send('Page.handleJavaScriptDialog',{accept:true},m.sessionId).catch(console.error);}
}});
function send(method,params={},sessionId){return new Promise((resolve,reject)=>{let n=++id;pending.set(n,{resolve,reject});chrome.stdio[3].write(JSON.stringify({id:n,method,params,sessionId})+'\0');});}
(async()=>{const deadline=setTimeout(()=>{console.error('Browser check timed out');chrome.kill();process.exit(1);},60000);try{
  console.log(JSON.stringify(await send('Browser.getVersion')));
  const {targetId}=await send('Target.createTarget',{url:'about:blank'});
  const {sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
  const call=(method,params)=>send(method,params,sessionId);
  const ev=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
  await call('Page.enable');await call('DOM.enable');await call('Network.enable');
  await call('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await call('Page.navigate',{url:pathToFileURL(path.join(dir,'viewer.html')).href});
  for(let i=0;i<100;i++){if(await ev('document.readyState === "complete" && !!window.__testCy'))break;await new Promise(r=>setTimeout(r,100));}
  const {root}=await call('DOM.getDocument',{depth:0});const {nodeId}=await call('DOM.querySelector',{nodeId:root.nodeId,selector:'#input-open-session'});
  let build;
  async function open(name, expectedFile, expectedTitle, expectedProject, expectedFunction, discard = false) {
    await call('DOM.setFileInputFiles',{nodeId,files:[path.join(dir,name+'.c2p')]});
    await new Promise(r=>setTimeout(r,800));
    if (discard && await ev('document.querySelector("#replace-session-dialog").open')) {
      await ev('document.querySelector("#replace-session-dialog button[value=discard]").click()');
      await new Promise(r=>setTimeout(r,800));
    }
    const state=await ev(`({filename:document.querySelector('#info-filename').textContent,title:document.querySelector('.header-title').textContent,project:document.querySelector('#info-project-title').textContent,func:document.querySelector('#info-function-name').textContent,build:document.body.innerText.match(/Viewer Build: ([a-f0-9]+)/)[1]})`);
    if(!build)build=state.build;
    if(state.build!==build || state.filename!==expectedFile || state.title!==expectedTitle || state.project!==expectedProject || state.func!==expectedFunction)throw Error('Incorrect opened identity: '+JSON.stringify(state));
    console.log(name,JSON.stringify(state));
  }
  await open('pong','game.py','Composite Petri Net','Pong','Global Scope');
  await open('dots-inlined','rules.py','Composite Petri Net','Dots & Boxes','GameState.apply_move');
  if(!(await ev('__testCy.getElementById("compound_GameState__edge_for_move").length')))throw Error('Backend-inlined function is missing');
  const inlinedRoutes=await ev(`__testCy.edges().map(e=>[e.source().id(),e.target().id()]).filter(e=>e[0].startsWith('inline_GameState._edge_for_move__'))`);
  if(!inlinedRoutes.some(e=>e[1]==='p3') || !inlinedRoutes.some(e=>e[1]==='p4'))throw Error('Backend-inlined normal and exceptional routes are not separate');
  await ev(`(()=>{__testCy.getElementById('compound_GameState__edge_for_move').emit('tap');return true})()`);
  await open('dots-browser','rules.py','Petri Net','Dots & Boxes','GameState.apply_move');
  await ev(`(()=>{__testCy.getElementById('t4').emit('tap');return true})()`);
  const routes=await ev(`__testCy.edges().map(e=>[e.source().id(),e.target().id()]).filter(e=>e[0].startsWith('t4')||e[1].startsWith('t4'))`);
  console.log('expanded routes',JSON.stringify(routes));
  if(!(await ev('__testCy.getElementById("t4__t1").length')))throw Error('Browser call expansion is missing');
  if(!routes.some(e=>e[1]==='p3') || !routes.some(e=>e[1]==='p4'))throw Error('Normal and exceptional continuations are not separate');
  await ev(`(()=>{__testCy.getElementById('t4').emit('tap');document.getElementById('hud-btn-fold-entire-function').click();return true})()`);
  const folded=await ev(`__testCy.getElementById('t4').data('is_call_refolded')`);
  if(!folded)throw Error('Call refolding failed');
  if(!(await ev('__testCy.getElementById("t4__exception").length')))throw Error('Refolding lost the exceptional route');
  await ev(`(()=>{__testCy.getElementById('t4').emit('tap');return true})()`);
  if(!(await ev('__testCy.getElementById("t4__t1").length')))throw Error('Unfolding lost the call interior');
  const files=await ev(`(()=>{const names=[];const click=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){names.push(this.download);};try{document.querySelector('#btn-save-session').click();document.querySelector('#btn-export-pnml').click();return names;}finally{HTMLAnchorElement.prototype.click=click;}})()`);
  if(!files.includes('rules_session_save.json') || !files.includes('rules.pnml'))throw Error('Download filenames do not identify the active document: '+JSON.stringify(files));
  await new Promise(r=>setTimeout(r,700));
  const before=await ev(`JSON.stringify({elements:__testCy.elements().jsons(),pan:__testCy.pan(),zoom:__testCy.zoom(),filename:document.querySelector('#info-filename').textContent,undo:document.querySelector('#btn-undo').disabled,redo:document.querySelector('#btn-redo').disabled})`);
  fs.writeFileSync(path.join(dir,'invalid.c2p'),JSON.stringify({format:'code2petri-analysis',version:99}));
  await call('DOM.setFileInputFiles',{nodeId,files:[path.join(dir,'invalid.c2p')]});await new Promise(r=>setTimeout(r,500));
  const after=await ev(`JSON.stringify({elements:__testCy.elements().jsons(),pan:__testCy.pan(),zoom:__testCy.zoom(),filename:document.querySelector('#info-filename').textContent,undo:document.querySelector('#btn-undo').disabled,redo:document.querySelector('#btn-redo').disabled})`);
  if(before!==after){fs.writeFileSync(path.join(dir,'before.json'),before);fs.writeFileSync(path.join(dir,'after.json'),after);throw Error('Invalid open changed graph, identity, viewport or history');}
  await open('playback','sample.py','SM Score = 2.0','Unavailable','run',true);
  const stepBefore=await ev('document.querySelector("#val-step").textContent');
  await ev(`(document.querySelector('#btn-fold').click(),true)`);
  const stepAfter=await ev('document.querySelector("#val-step").textContent');
  if(stepBefore===stepAfter || !stepAfter.startsWith('1 /'))throw Error('Fold Step playback did not advance');
  console.log('PASS call expansion, fold, unfold and exceptional route');
} finally {clearTimeout(deadline);chrome.kill();}})().catch(error=>{console.error(error);chrome.kill();process.exitCode=1;});
