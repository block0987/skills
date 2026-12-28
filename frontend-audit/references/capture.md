# Local measurement

Use an existing capture first. For a trusted local development page, load scripts/capture.js as an ordinary script on that page before reproducing the problem. For standalone UTF-8 HTML the following command creates a new sibling with the same relative resources.

~~~sh
python3 "$S/audit.py" preview site/index.html --out site/preview.html
~~~

Open the copy in the normal development environment. Its original scripts and network loads still run. Respect CSP. If inline scripts are blocked, include the local JS through the project's normal dev entry point. Keep instrumentation out of deployments. The probe has no network requests. IDs and selectors may be sensitive.

Reproduce a cold load or state change, wait for the relevant content, then press Alt+Shift+L once. Alternatively use the page console.

~~~js
await LayoutAudit.download({selector: "#checkout, #checkout *", limit: 1200})
~~~

`await LayoutAudit.snapshot()` returns the object without a download. Default selection includes up to 2500 elements plus ancestors. Start a new page load for each run. Save both narrow and wide states, matching viewport height and scroll across revisions. Use stable unique IDs. Positional selectors can refer to a different element after reordering.

## Snapshot format

An existing recorder can provide a single object or a views array under the key views, one object per width. Example with measured coordinates in CSS pixels and times in milliseconds.

~~~json
{"width":390,"height":844,"nodes":[
  {"id":"r","selector":"#row","x":8,"y":10,"w":240,"h":32,"display":"flex","gap":["8px","normal"]},
  {"id":"p","parent":"r","selector":"#price","x":8,"y":10,"w":80,"h":32,"baseline":35},
  {"id":"u","parent":"r","selector":"#unit","x":98,"y":22,"w":24,"h":16,"baseline":36}
],"shiftStatus":"observed","shifts":[{"startTime":420,"value":0.016,"hadRecentInput":false}]}
~~~

The ID is local to one view. List parents first. Omit unmeasured properties. Leave out shifts when no observation was made. A saved view from measure-layout also works.

- [Layout instability](https://web.dev/articles/cls) uses the largest sum of shifts without recent input in one session. A gap of 1000 ms or a span of 5000 ms starts another session. This is a page sample through capture time. Unsupported observation is unknown. Lost entries make the result partial. The [affected nodes](https://developer.mozilla.org/en-US/docs/Web/API/LayoutShift) may have been displaced by something else. Separate snapshots only measure geometric drift.
- The probe briefly appends and removes a zero-size inline marker for simple single-line horizontal text. It skips transforms and rejects box changes. Scripted mutation handlers can interfere. Null means unavailable. Check [alignment intent](https://www.w3.org/TR/css-align-3/) before correcting offsets.
- Gaps are border-box distances between overlapping bands of siblings. Flex/grid gaps or a majority among three or more intervals provide references. Margins, varied grid tracks and intentional overlap can explain discrepancies. Padding, wrap and distribution matter.
- Solid sRGB contrast assumes a white canvas below transparent layers. Gradients and effects need visual checks. Crowded 24px targets are candidates. Inline exceptions, occlusion, pseudo-elements and frame contents need separate review.
