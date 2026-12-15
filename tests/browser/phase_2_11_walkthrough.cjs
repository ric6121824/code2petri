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
      console.error('Unexpected dialog:', msg.params.message);
      send('Page.handleJavaScriptDialog', {accept:true}, msg.sessionId).catch(console.error);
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
    await call('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await call('Page.navigate',{url:pathToFileURL(viewer).href});
    for(let i=0;i<100;i++){if(await ev('document.readyState === "complete" && !!document.querySelector("#input-open-session")'))break;await new Promise(r=>setTimeout(r,100));}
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
      [path.join(dir,'external-paged.pnml'),'external-paged.pnml','Unavailable',null]
    ];
    let build;
    for(const [fixture,filename,fn,title] of cases){
      await call('DOM.setFileInputFiles',{nodeId,files:[fixture]});
      await new Promise(resolve=>setTimeout(resolve,700));
      const state=await ev(`({filename:document.querySelector('#info-filename').textContent,functionName:document.querySelector('#info-function-name').textContent,title:document.querySelector('.header-title').textContent,build:document.body.innerText.match(/Viewer Build: ([a-f0-9]+)/)[1], imported:document.querySelector('#info-imported-analysis').textContent,canvas:document.querySelectorAll('canvas').length,dialog:document.querySelector('#replace-session-dialog').open})`);
      if(!build)build=state.build;
      if(state.build!==build || state.filename!==filename || state.functionName!==fn || (title && state.title!==title) || !state.canvas || state.dialog) throw Error('Unexpected viewer state: '+JSON.stringify({fixture,state}));
      console.log(JSON.stringify({fixture,state}));
    }
    const exported = await ev(`(async()=>{let content;const original=URL.createObjectURL;URL.createObjectURL=b=>(content=b,original.call(URL,b));try{document.querySelector('#btn-export-pnml').click();return await content.text();}finally{URL.createObjectURL=original;}})()`);
    const viewerExport = path.join(dir,'viewer-export.pnml'); fs.writeFileSync(viewerExport,exported);
    await call('DOM.setFileInputFiles',{nodeId,files:[viewerExport]});
    await new Promise(resolve=>setTimeout(resolve,700));
    const reopened = await ev(`({filename:document.querySelector('#info-filename').textContent,build:document.body.innerText.match(/Viewer Build: ([a-f0-9]+)/)[1], imported:document.querySelector('#info-imported-analysis').textContent})`);
    if(reopened.filename!=='viewer-export.pnml'||reopened.build!==build) throw Error('Viewer PNML did not reopen: '+JSON.stringify(reopened));
    console.log(JSON.stringify({fixture:viewerExport,state:reopened}));
    fs.writeFileSync(path.join(dir,'automated-offline.png'),Buffer.from((await call('Page.captureScreenshot',{format:'png'})).data,'base64'));
  } finally {clearTimeout(deadline);chrome.kill();}
})().catch(error=>{console.error(error);chrome.kill();process.exitCode=1;});
