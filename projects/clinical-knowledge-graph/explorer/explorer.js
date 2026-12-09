/* Static, read-only explorer; never render imported text as HTML. */
const $ = id => document.getElementById(id);
let cy;
function load(doc) {
  if (!Array.isArray(doc.elements)) throw Error("Expected elements array");
  if (cy) cy.destroy();
  $("notice").textContent = doc.notice || "Imported graph; verify provenance before interpretation.";
  cy = cytoscape({container:$("graph"),elements:doc.elements,style:[
    {selector:"node",style:{"label":"data(label)","background-color":"#2563eb","font-size":11,"text-wrap":"wrap","text-max-width":100}},
    {selector:'node[kind = "evidence"]',style:{"background-color":"#7c3aed"}},
    {selector:'node[kind = "therapy"]',style:{"background-color":"#0d9488"}},
    {selector:"edge",style:{"curve-style":"bezier","target-arrow-shape":"triangle","line-color":"#94a3b8","target-arrow-color":"#94a3b8","label":"data(predicate)","font-size":9}},
    {selector:"edge[sign = -1]",style:{"line-color":"#dc2626","target-arrow-color":"#dc2626"}},
    {selector:"edge[sign = 1]",style:{"line-color":"#15803d","target-arrow-color":"#15803d"}},
    {selector:":selected",style:{"border-width":3,"border-color":"#111827","width":5}},
    {selector:".hidden",style:{"display":"none"}}
  ],layout:{name:"cose",animate:false}});
  for (const [id,key] of [["source","provenance"],["relation","predicate"],["evidence","evidence_type"]]) {
    const select=$(id);select.replaceChildren(new Option("All",""));
    [...new Set(cy.edges().map(e=>e.data(key)).filter(Boolean))].sort().forEach(v=>select.add(new Option(v,v)));
  }
  cy.on("tap","node,edge",event=>{$("details").textContent=JSON.stringify(event.target.data(),null,2);});
  cy.on("dbltap","node",event=>{event.target.closedNeighborhood().removeClass("hidden");cy.fit(cy.elements(":visible"),35);});
  filter();
}
function filter(){
  if(!cy)return;
  const q=$("search").value.trim().toLowerCase();
  const matching=cy.nodes().filter(n=>JSON.stringify(n.data()).toLowerCase().includes(q));
  const neighborhood=q?matching.closedNeighborhood():cy.elements();
  cy.elements().addClass("hidden");
  const edges=neighborhood.edges().filter(e=>(!$("source").value||e.data("provenance")===$("source").value)&&(!$("relation").value||e.data("predicate")===$("relation").value)&&(!$("evidence").value||e.data("evidence_type")===$("evidence").value));
  edges.removeClass("hidden");edges.connectedNodes().removeClass("hidden");
  if(q)matching.removeClass("hidden");else if(!$("source").value&&!$("relation").value&&!$("evidence").value)cy.nodes().removeClass("hidden");
}
for(const id of ["search","source","relation","evidence"])$(id).addEventListener("input",filter);
$("reset").onclick=()=>{for(const id of ["search","source","relation","evidence"])$(id).value="";filter();cy.fit(cy.elements(":visible"),35);};
$("file").onchange=async e=>{try{load(JSON.parse(await e.target.files[0].text()));$("error").textContent="";}catch(err){$("error").textContent=err.message;}};
fetch("demo.json").then(r=>{if(!r.ok)throw Error("Cannot load demo");return r.json();}).then(load).catch(e=>{$("error").textContent=e.message+"; serve over HTTP or open a JSON file.";});
