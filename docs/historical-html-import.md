# Historical Code2Petri HTML import

The standalone viewer accepts generated Code2Petri HTML containing exactly one
`<script id="code2petri-data" type="application/json">` graph payload and one
`window.CALLEE_NETS_JSON = {...};` JSON assignment. Both must contain valid JSON
and pass the current viewer's graph and session validation. Other HTML, missing
payloads, and duplicate or malformed payloads are refused. The HTML is read as
text: scripts, styles, and resource references are not loaded or executed.

The supported walkthrough set includes the Pong, browser-expanded Dots & Boxes,
and backend-inlined Dots & Boxes HTML files in
`.scratch/code2petri/exports/browser-checks/round08-repacked-20261214/`.
Opening one as data uses the current Viewer Build. The original HTML files
remain self-contained and can still be opened directly to replay the viewer
that was embedded in them.
