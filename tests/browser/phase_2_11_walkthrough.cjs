// Render the named viewer and exact walkthrough inputs in an offline Chrome profile.
const {spawn} = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const dir = path.resolve(process.argv[2]);
const viewer = path.resolve(process.argv[3]);
const root = process.cwd();
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'code2petri-acceptance-'));
const chrome = spawn(process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ['--headless','--disable-gpu','--disable-background-networking','--no-first-run',
    '--no-default-browser-check','--remote-debugging-pipe','--user-data-dir='+profile,'about:blank'],
  {stdio:['ignore','ignore','pipe','pipe','pipe']});
let id = 0, buffer = '', pending = new Map();
chrome.stdio[4].on('data', chunk => {
  buffer += chunk.toString(); let i;
  while ((i = buffer.indexOf('\0')) >= 0) {
    const msg = JSON.parse(buffer.slice(0, i)); buffer = buffer.slice(i + 1);
    const request = pending.get(msg.id);
    if (request) { pending.delete(msg.id); msg.error ? request.reject(Error(JSON.stringify(msg.error))) : request.resolve(msg.result); }
    if (msg.method === 'Page.javascriptDialogOpening') {
      if (/^(Unsupported Analysis Export version\.|Could not save Fold State Snapshot: test save failure)/.test(msg.params.message)) {
        console.log(JSON.stringify({expectedAlert:msg.params.message}));
      } else {
        console.error('Unexpected dialog:', msg.params.message);
        process.exitCode = 1;
      }
      send('Page.handleJavaScriptDialog', {accept:true}, msg.sessionId).catch(console.error);
    }
    if (msg.method === 'Debugger.paused') {
      // Capture the running graph from its lexical scope without changing the shipped HTML.
      (async () => {
        await send('Debugger.evaluateOnCallFrame', {
          callFrameId: msg.params.callFrames[0].callFrameId,
          expression: 'window.__testCy = cy'
        }, msg.sessionId);
        await send('Debugger.resume', {}, msg.sessionId);
      })().catch(error => { console.error(error); process.exitCode = 1; });
    }
  }
});
function send(method, params={}, sessionId) {
  return new Promise((resolve,reject) => {
    const request = ++id; pending.set(request, {resolve,reject});
    chrome.stdio[3].write(JSON.stringify({id:request,method,params,sessionId})+'\0');
  });
}
(async()=> {
  const deadline=setTimeout(()=>{ console.error('Browser check timed out'); chrome.kill(); process.exit(1); },60000);
  try {
    console.log(JSON.stringify({browser:await send('Browser.getVersion'), viewer}));
    const {targetId}=await send('Target.createTarget',{url:'about:blank'});
    const {sessionId}=await send('Target.attachToTarget',{targetId,flatten:true});
    const call=(method,params)=>send(method,params,sessionId);
    const ev=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
    await call('Page.enable'); await call('DOM.enable'); await call('Network.enable');
    await call('Debugger.enable');
    const source = fs.readFileSync(viewer, 'utf8');
    const breakpoint = source.lastIndexOf('      rememberSavedSession();');
    if (breakpoint < 0) throw Error('Viewer startup breakpoint not found');
    const lineNumber = source.slice(0, breakpoint).split('\n').length - 1;
    await call('Debugger.setBreakpointByUrl', {url:pathToFileURL(viewer).href, lineNumber});
    await call('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await call('Page.navigate',{url:pathToFileURL(viewer).href});
    for(let i=0;i<100;i++){if(await ev('document.readyState === "complete" && !!window.__testCy'))break;await new Promise(r=>setTimeout(r,100));}
    if (!await ev('!!window.__testCy')) throw Error('Could not inspect the named viewer graph');
    const {root:documentRoot}=await call('DOM.getDocument',{depth:0});
    const {nodeId}=await call('DOM.querySelector',{nodeId:documentRoot.nodeId,selector:'#input-open-session'});
    const cases=[
      [path.join(dir,'pong.c2p'),'game.py','Global Scope','Composite Petri Net'],
      [path.join(dir,'dots-inlined.c2p'),'rules.py','GameState.apply_move','Composite Petri Net'],
      [path.join(dir,'dots-browser.c2p'),'rules.py','GameState.apply_move','Petri Net'],
      [path.join(root,'.scratch/code2petri/exports/browser-checks/round08-repacked-20261214/dots-browser.html'),'rules.py','GameState.apply_move','Petri Net'],
      [path.join(root,'.scratch/code2petri/exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-session.json'),'browser_cases.py','demo',null],
      [path.join(dir,'cli-complete.pnml'),'cli-complete.pnml','Unavailable',null],
      [path.join(dir,'cli-incomplete.pnml'),'cli-incomplete.pnml','Unavailable',null],
      [path.join(dir,'external-paged.pnml'),'external-paged.pnml','Unavailable',null],
      [path.join(root,'.scratch/code2petri/exports/browser-checks/round08-repacked-20261214/pong.html'),'game.py','Global Scope','Composite Petri Net'],
      [path.join(root,'.scratch/code2petri/exports/browser-checks/round08-repacked-20261214/dots-inlined.html'),'rules.py','GameState.apply_move','Composite Petri Net']
    ];
    let build;
    for(const [fixture,filename,fn,title] of cases){
      await call('DOM.setFileInputFiles',{nodeId,files:[fixture]});
      await new Promise(resolve=>setTimeout(resolve,700));
      const state=await ev(`({filename:document.querySelector('#info-filename').textContent,functionName:document.querySelector('#info-function-name').textContent,project:document.querySelector('#info-project-title').textContent,title:document.querySelector('.header-title').textContent,build:document.body.innerText.match(/Viewer Build: ([a-f0-9]+)/)[1], imported:document.querySelector('#info-imported-analysis').textContent,canvas:document.querySelectorAll('canvas').length,dialog:document.querySelector('#replace-session-dialog').open})`);
      if(!build)build=state.build;
      if(state.build!==build || state.filename!==filename || state.functionName!==fn || (title && state.title!==title) || !state.canvas || state.dialog) throw Error('Unexpected viewer state: '+JSON.stringify({fixture,state}));
      if ((filename==='game.py' && state.project!=='Pong') ||
          (filename==='rules.py' && state.project!=='Dots & Boxes')) {
        throw Error('Unexpected project identity: '+JSON.stringify({fixture,state}));
      }
      console.log(JSON.stringify({fixture,state}));
    }
    await call('DOM.setFileInputFiles', {nodeId, files:[cases[7][0]]});
    await new Promise(resolve => setTimeout(resolve, 700));
    const exported = await ev(`(async()=>{let content;const original=URL.createObjectURL;URL.createObjectURL=b=>(content=b,original.call(URL,b));try{document.querySelector('#btn-export-pnml').click();return await content.text();}finally{URL.createObjectURL=original;}})()`);
    const viewerExport = path.join(dir,'viewer-export.pnml'); fs.writeFileSync(viewerExport,exported);
    await call('DOM.setFileInputFiles',{nodeId,files:[viewerExport]});
    await new Promise(resolve=>setTimeout(resolve,700));
    const reopened = await ev(`({filename:document.querySelector('#info-filename').textContent,build:document.body.innerText.match(/Viewer Build: ([a-f0-9]+)/)[1], imported:document.querySelector('#info-imported-analysis').textContent})`);
    if(reopened.filename!=='viewer-export.pnml'||reopened.build!==build) throw Error('Viewer PNML did not reopen: '+JSON.stringify(reopened));
    console.log(JSON.stringify({fixture:viewerExport,state:reopened}));
    fs.writeFileSync(path.join(dir,process.env.EVIDENCE_IMAGE || 'automated-chrome.png'),Buffer.from((await call('Page.captureScreenshot',{format:'png'})).data,'base64'));
    async function openFile(file) {
      await call('DOM.setFileInputFiles', {nodeId, files:[file]});
      await new Promise(resolve => setTimeout(resolve, 700));
      if (await ev('document.querySelector("#replace-session-dialog").open')) {
        await ev('(document.querySelector("#replace-session-dialog button[value=discard]").click(), true)');
        await new Promise(resolve => setTimeout(resolve, 700));
      }
    }
    await openFile(path.join(dir, 'dots-inlined.c2p'));
    const backendRoutes = await ev(`__testCy.edges().map(e=>[e.source().id(),e.target().id()])
      .filter(e=>e[0].startsWith('inline_GameState._edge_for_move__'))`);
    if (!backendRoutes.some(e=>e[1]==='p3') || !backendRoutes.some(e=>e[1]==='p4')) {
      throw Error('Backend call lost separate normal and exceptional routes');
    }
    await ev("(__testCy.getElementById('compound_GameState__edge_for_move').emit('tap'), true)");
    console.log(JSON.stringify({scenario:'backend-inlined call inspection', fixture:'dots-inlined.c2p', routes:backendRoutes}));
    await openFile(path.join(dir, 'dots-browser.c2p'));
    await ev("(__testCy.getElementById('t4').emit('tap'), true)");
    const routes = await ev(`__testCy.edges().map(e=>[e.source().id(),e.target().id()])
      .filter(e=>e[0].startsWith('t4')||e[1].startsWith('t4'))`);
    if (!await ev('__testCy.getElementById("t4__t1").length') ||
        !routes.some(e=>e[1]==='p3') || !routes.some(e=>e[1]==='p4')) {
      throw Error('Browser expansion lost the call or separate outcomes');
    }
    await ev("(__testCy.getElementById('t4').emit('tap'), document.querySelector('#hud-btn-fold-entire-function').click(), true)");
    if (!await ev('__testCy.getElementById("t4").data("is_call_refolded") && __testCy.getElementById("t4__exception").length')) {
      throw Error('Call refolding lost the exceptional route');
    }
    await ev("(__testCy.getElementById('t4').emit('tap'), true)");
    if (!await ev('__testCy.getElementById("t4__t1").length')) throw Error('Local call unfold failed');
    console.log(JSON.stringify({scenario:'browser expansion, refold and local unfold', fixture:'dots-browser.c2p', routes}));

    async function chooseFile(file) {
      await call('DOM.setFileInputFiles', {nodeId, files:[file]});
      await new Promise(resolve => setTimeout(resolve, 700));
    }
    async function chooseAction(action) {
      await ev(`(document.querySelector('#replace-session-dialog button[value="${action}"]').click(), true)`);
      await new Promise(resolve => setTimeout(resolve, 700));
    }
    const stateExpression = `JSON.stringify({elements:__testCy.elements().jsons().map(e=>({
      group:e.group,data:e.data,position:e.position})),pan:__testCy.pan(),zoom:__testCy.zoom(),
      filename:document.querySelector('#info-filename').textContent,
      undo:document.querySelector('#btn-undo').disabled,redo:document.querySelector('#btn-redo').disabled})`;
    await new Promise(resolve => setTimeout(resolve, 1200));
    const before = await ev(stateExpression);
    const invalid = path.join(profile, 'invalid.c2p');
    fs.writeFileSync(invalid, JSON.stringify({format:'code2petri-analysis', version:99}));
    await chooseFile(invalid);
    const afterInvalid = await ev(stateExpression);
    if (await ev('document.querySelector("#replace-session-dialog").open') || afterInvalid!==before) {
      fs.writeFileSync(path.join(profile, 'before.json'), before);
      fs.writeFileSync(path.join(profile, 'after.json'), afterInvalid);
      throw Error('Invalid input changed the active session: ' + profile);
    }
    const replacement = path.join(dir, 'external-paged.pnml');
    await chooseFile(replacement);
    if (!await ev('document.querySelector("#replace-session-dialog").open')) throw Error('Missing replacement prompt');
    await chooseAction('cancel');
    if (await ev(stateExpression)!==before) throw Error('Cancel changed the active session');
    await chooseFile(replacement);
    await ev('(window.__createUrl = URL.createObjectURL, URL.createObjectURL=()=>{throw Error("test save failure")}, true)');
    await chooseAction('save');
    await ev('(URL.createObjectURL=window.__createUrl, true)');
    if (await ev(stateExpression)!==before) throw Error('Failed save changed the active session');
    await chooseFile(replacement);
    await chooseAction('discard');
    if (await ev('document.querySelector("#info-filename").textContent') !== 'external-paged.pnml') {
      throw Error('Discard did not open the replacement');
    }
    await openFile(path.join(dir, 'dots-browser.c2p'));
    await ev("(__testCy.getElementById('t4').emit('tap'), true)");
    await chooseFile(replacement);
    await ev('(window.__click=HTMLAnchorElement.prototype.click, HTMLAnchorElement.prototype.click=function(){window.__savedName=this.download}, true)');
    await chooseAction('save');
    const savedName = await ev('(HTMLAnchorElement.prototype.click=window.__click, window.__savedName)');
    if (savedName !== 'rules_session_save.json' ||
        await ev('document.querySelector("#info-filename").textContent') !== 'external-paged.pnml' ||
        !await ev('document.querySelector("#btn-undo").disabled && document.querySelector("#btn-redo").disabled')) {
      throw Error('Save and replacement did not preserve the filename or reset history');
    }
    console.log(JSON.stringify({scenario:'invalid input, cancel, failed save, discard and save replacement', savedName}));
    await openFile(path.join(dir, 'cli-complete.pnml'));
    const topologyExpression = `JSON.stringify({
      places:__testCy.nodes('.place').map(n=>[n.id(),n.data('initial_tokens')||0]).sort(),
      transitions:__testCy.nodes('.transition').map(n=>[n.id(),n.data('tau')]).sort(),
      arcs:__testCy.edges().map(e=>[e.id(),e.source().id(),e.target().id(),e.data('weight')||1]).sort()
    })`;
    const originalTopology = await ev(topologyExpression);
    await ev("(__testCy.getElementById('p1').emit('tap'), document.querySelector('#hud-btn-fold-place').click(), true)");
    const component = await ev("__testCy.nodes().filter(n=>!!n.data('consumedSubnet')).map(n=>n.id())[0]");
    if (!component) throw Error('Imported CLI PNML did not fold');
    const pnmlSession = await ev(`(async()=>{let content;const create=URL.createObjectURL;
      URL.createObjectURL=b=>(content=b,create.call(URL,b));
      try{document.querySelector('#btn-save-session').click();return await content.text()}
      finally{URL.createObjectURL=create}})()`);
    const pnmlSessionFile = path.join(profile, 'pnml-session.json');
    fs.writeFileSync(pnmlSessionFile, pnmlSession);
    await openFile(path.join(dir, 'external-paged.pnml'));
    await openFile(pnmlSessionFile);
    await ev(`(__testCy.getElementById(${JSON.stringify(component)}).emit('cxttap'), true)`);
    if (await ev(topologyExpression)!==originalTopology ||
        !await ev('document.querySelector("#info-imported-analysis").textContent.includes("completed_structured")')) {
      throw Error('PNML local unfold changed topology or imported provenance');
    }
    const exportedTopology = await ev(`(async()=>{let content;const create=URL.createObjectURL;
      URL.createObjectURL=b=>(content=b,create.call(URL,b));
      try{document.querySelector('#btn-export-pnml').click();
        const xml=new DOMParser().parseFromString(await content.text(),'application/xml');
        return JSON.stringify(Array.from(xml.getElementsByTagNameNS('*','arc')).map(a=>[
          a.getAttribute('id'),a.getAttribute('source'),a.getAttribute('target'),
          Number(a.getElementsByTagNameNS('*','text')[0]?.textContent||1)]).sort());
      }finally{URL.createObjectURL=create}})()`);
    if (exportedTopology !== JSON.stringify(JSON.parse(originalTopology).arcs)) throw Error('PNML re-export changed arcs');
    console.log(JSON.stringify({scenario:'CLI PNML fold, save, reopen, unfold, re-export and provenance', topology:JSON.parse(originalTopology)}));
    await openFile(cases[4][0]);
    await ev("(__testCy.getElementById('p1').emit('tap'), document.querySelector('#hud-btn-fold-place').click(), true)");
    const fold = await ev("__testCy.nodes().filter(n=>!!n.data('consumedSubnet')).map(n=>n.id())[0]");
    if (!fold || !await ev('__testCy.getElementById("t8").data("function_restoration").elements.length')) {
      throw Error('Nested session did not retain both restoration records');
    }
    const saved = await ev(`(async()=>{let content, filename;const create=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;
      URL.createObjectURL=b=>(content=b,create.call(URL,b));HTMLAnchorElement.prototype.click=function(){filename=this.download};
      try{document.querySelector('#btn-save-session').click();return {json:await content.text(),filename}}
      finally{URL.createObjectURL=create;HTMLAnchorElement.prototype.click=click}})()`);
    if (saved.filename !== 'browser_cases_session_save.json') throw Error('Unexpected session filename');
    const savedFile = path.join(profile, 'nested-folded.json');
    fs.writeFileSync(savedFile, saved.json);
    await openFile(path.join(dir, 'external-paged.pnml'));
    await openFile(savedFile);
    await ev(`(__testCy.getElementById(${JSON.stringify(fold)}).emit('cxttap'), __testCy.getElementById('t8').emit('cxttap'), true)`);
    if (!await ev('__testCy.getElementById("p1").length && !__testCy.getElementById("t8").data("function_restoration")')) {
      throw Error('Nested local restoration failed after reopening');
    }
    console.log(JSON.stringify({scenario:'nested snapshot fold, save, reopen and local unfold', fixture:cases[4][0], filename:saved.filename}));
  } finally {clearTimeout(deadline);chrome.kill();}
})().catch(error=>{console.error(error);chrome.kill();process.exitCode=1;});
