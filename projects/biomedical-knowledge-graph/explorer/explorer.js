/* Static, read-only explorer. Imported text is only ever set as textContent; links
   are built from validated identifiers, never from imported markup or URLs. */
const $ = id => document.getElementById(id);
const HUMAN = "NCBITaxon:9606";
const KIND_COLOURS = {protein: "#2563eb", gene: "#0f766e", chemical: "#b45309",
  smallmolecule: "#b45309", complex: "#7c3aed", proteinfamily: "#9333ea",
  phenotype: "#be185d", stimulus: "#64748b", evidence: "#7c3aed", therapy: "#0d9488",
  variant: "#c026d3", molecular_profile: "#6d28d9", disease: "#9f1239"};
const FILTERS = ["search", "layer", "source", "relation", "sign", "species"];
/* A missing control (an older page) simply means "no filter". */
const val = id => ($(id) ? $(id).value : "");
let cy;

function nodeColour(node) { return KIND_COLOURS[node.data("kind")] || "#475569"; }

function load(doc) {
  if (!Array.isArray(doc.elements)) throw Error("Expected an elements array");
  if (cy) cy.destroy();
  $("notice").textContent = doc.notice || "Imported graph; verify provenance before interpretation.";
  renderSources(doc.sources);
  const hasFocus = doc.elements.some(e => e.data && e.data.focus);
  const rings = hasFocus ? distances(doc.elements) : {};
  cy = cytoscape({container: $("graph"), elements: doc.elements, style: [
    {selector: "node", style: {"label": "data(label)", "background-color": nodeColour,
      "font-size": 10, "text-valign": "bottom", "text-margin-y": 3, "width": 14, "height": 14}},
    {selector: 'node[kind = "gene"]', style: {"shape": "round-rectangle"}},
    {selector: "node[?focus]", style: {"width": 34, "height": 34, "font-size": 14,
      "font-weight": "bold", "border-width": 3, "border-color": "#111827"}},
    {selector: "edge", style: {"curve-style": "bezier", "target-arrow-shape": "triangle",
      "width": 1.5, "line-color": "#94a3b8", "target-arrow-color": "#94a3b8", "opacity": 0.8}},
    {selector: "edge[sign = 1]", style: {"line-color": "#15803d", "target-arrow-color": "#15803d"}},
    {selector: "edge[sign = -1]", style: {"line-color": "#dc2626", "target-arrow-color": "#dc2626",
      "target-arrow-shape": "tee"}},
    {selector: 'edge[layer = "clinical"]', style: {"line-style": "dotted", "width": 1,
      "line-color": "#a78bfa", "target-arrow-color": "#a78bfa"}},
    {selector: 'edge[?projected]', style: {"line-style": "solid", "width": 2,
      "line-color": "#64748b", "target-arrow-color": "#64748b"}},
    {selector: 'edge[predicate = "Sensitivity/Response"]', style: {"line-color": "#0f766e",
      "target-arrow-color": "#0f766e"}},
    {selector: 'edge[predicate = "Resistance"]', style: {"line-color": "#c2410c",
      "target-arrow-color": "#c2410c", "target-arrow-shape": "tee"}},
    {selector: "edge[?conflict]", style: {"line-style": "dashed", "width": 3, "opacity": 1}},
    {selector: ":selected", style: {"border-width": 3, "border-color": "#f59e0b",
      "line-color": "#f59e0b", "target-arrow-color": "#f59e0b"}},
    {selector: ".hidden", style: {"display": "none"}}
  ], layout: hasFocus
    ? {name: "concentric", concentric: n => 10 - (rings[n.id()] ?? 9), levelWidth: () => 1,
       minNodeSpacing: 6, animate: false}
    : {name: "cose", animate: false}});
  fillOptions("source", "provenance");
  fillOptions("relation", "predicate");
  cy.on("tap", "node,edge", event => showDetails(event.target));
  cy.on("dbltap", "node", event => {
    event.target.closedNeighborhood().removeClass("hidden");
    cy.fit(cy.elements(":visible"), 35);
  });
  filter();
}

/* Hops from the focus nodes, ignoring direction, so rings read outwards from the
   focus: direct partners and variants, then profiles, then therapies. */
function distances(elements) {
  const adjacent = {};
  for (const {data} of elements) {
    if (data.source === undefined) continue;
    (adjacent[data.source] ||= []).push(data.target);
    (adjacent[data.target] ||= []).push(data.source);
  }
  const hops = {};
  let frontier = elements.filter(e => e.data.focus).map(e => e.data.id);
  frontier.forEach(id => { hops[id] = 0; });
  for (let depth = 1; frontier.length; depth++) {
    frontier = frontier.flatMap(id => adjacent[id] || []).filter(id => !(id in hops));
    frontier.forEach(id => { hops[id] = depth; });
  }
  return hops;
}

function fillOptions(id, key) {
  const select = $(id);
  select.replaceChildren(new Option("All", ""));
  [...new Set(cy.edges().map(e => e.data(key)).filter(Boolean))].sort()
    .forEach(value => select.add(new Option(value, value)));
}

function edgeVisible(edge) {
  const d = edge.data();
  const sign = val("sign"), species = val("species"), layer = val("layer");
  const molecular = (d.layer || "molecular") === "molecular";
  if (layer && (d.layer || "molecular") !== layer) return false;
  if (val("source") && d.provenance !== val("source")) return false;
  if (val("relation") && d.predicate !== val("relation")) return false;
  if (sign === "none" ? d.sign === 1 || d.sign === -1 : sign && String(d.sign) !== sign) return false;
  /* Species applies to molecular records; CIViC evidence is human clinical evidence. */
  if (molecular && species === "human" && d.taxon !== HUMAN) return false;
  if (molecular && species === "human-or-unrecorded" && d.taxon && d.taxon !== HUMAN) return false;
  if ($("conflicts").checked && !d.conflict) return false;
  return true;
}

function filter() {
  if (!cy) return;
  const query = $("search").value.trim().toLowerCase();
  const matching = cy.nodes().filter(n =>
    [n.id(), n.data("label")].some(v => String(v || "").toLowerCase().includes(query)));
  const scope = query ? matching.closedNeighborhood() : cy.elements();
  cy.elements().addClass("hidden");
  const edges = scope.edges().filter(edgeVisible);
  edges.removeClass("hidden");
  edges.connectedNodes().removeClass("hidden");
  if (query) matching.removeClass("hidden");
  $("counts").textContent = `${edges.length} of ${cy.edges().length} lines shown`;
}

function link(text, href) {
  const a = document.createElement("a");
  a.textContent = text; a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer";
  return a;
}

/* Only identifiers that match a strict pattern become links. */
function identifierLink(id) {
  let m;
  if ((m = /^UniProt:([A-Z0-9]{6,10})(-[0-9]+)?$/.exec(id))) return link(id, `https://www.uniprot.org/uniprotkb/${m[1]}`);
  if ((m = /^HGNC:([0-9]+)$/.exec(id))) return link(id, `https://www.genenames.org/data/gene-symbol-report/#!/hgnc_id/HGNC:${m[1]}`);
  if ((m = /^CHEBI:([0-9]+)$/.exec(id))) return link(id, `https://www.ebi.ac.uk/chebi/searchId.do?chebiId=CHEBI:${m[1]}`);
  return document.createTextNode(id);
}

/* Linked by identifier (NCIt, with ChEBI, DrugBank or PubChem via NCIt and
   Wikidata); see the drug-crosswalk source in the footer. */
function civicTherapyLabel(id) { return id.replace("CIViC.therapy:", "CIViC therapy "); }

function row(list, term, value) {
  if (value === undefined || value === null || value === "" ||
      (Array.isArray(value) && value.length === 0)) return;
  const dt = document.createElement("dt"); dt.textContent = term;
  const dd = document.createElement("dd");
  if (value instanceof Node) dd.append(value); else dd.textContent = Array.isArray(value) ? value.join(", ") : String(value);
  list.append(dt, dd);
}

function showDetails(element) {
  const d = element.data();
  const list = document.createElement("dl");
  if (element.isNode()) {
    row(list, "Label", d.label);
    row(list, "Identifier", identifierLink(d.id));
    row(list, "Same drug in CIViC", d.same_as ? d.same_as.map(civicTherapyLabel).join(", ") : "");
    row(list, "Kind", d.kind);
    row(list, "Assertions (loaded)", element.connectedEdges().length);
  } else if (d.projected) {
    const subject = cy.getElementById(d.source).data("label"), object = cy.getElementById(d.target).data("label");
    row(list, "Clinical evidence", `${subject} → ${d.predicate} → ${object}`);
    row(list, "Direction", d.direction === "Supports" ? "supports this significance" : "does not support this significance");
    row(list, "Evidence items", d.evidence_ids ? `${d.evidence_ids.length}` : "");
    row(list, "Evidence levels", d.levels);
    row(list, "Diseases", d.diseases);
    row(list, "Combination therapy", d.combination ? "yes: the drug was given with another, not alone" : "");
    row(list, "Opposite significance for this profile and drug", d.conflict ? "yes: see the other dashed edges (diseases may differ)" : "");
    if (Array.isArray(d.evidence_ids)) {
      const span = document.createElement("span");
      d.evidence_ids.filter(id => /^[0-9]+$/.test(id)).forEach((id, i) => {
        if (i) span.append(", ");
        span.append(link(`EID${id}`, `https://civicdb.org/links/evidence_items/${id}`));
      });
      row(list, "CIViC evidence", span);
    }
    appendPublications(list, d.pmids);
    row(list, "Source", d.provenance);
  } else {
    const subject = cy.getElementById(d.source).data("label"), object = cy.getElementById(d.target).data("label");
    row(list, "Assertion", `${subject} → ${d.predicate} → ${object}`);
    row(list, "Sign", d.sign === 1 ? "+1 (activating)" : d.sign === -1 ? "−1 (inhibitory)" : "unsigned");
    row(list, "Opposite signs for this pair", d.conflict ? "yes: see the other dashed edges between these entities" : "");
    row(list, "Mechanism", d.mechanism);
    row(list, "Residue", d.residue);
    row(list, "Direct interaction", d.direct === undefined ? "" : d.direct ? "yes" : "no");
    row(list, "Species", d.taxon || (d.taxon_raw ? `not recorded (source value ${d.taxon_raw})` : "not recorded"));
    row(list, "Cell type (BTO)", d.cell_bto);
    row(list, "Tissue (BTO)", d.tissue_bto);
    row(list, "Variant role in profile", d.role === "excluded" ? "excluded (the profile requires its absence)" : d.role);
    row(list, "Profile logic", d.profile_logic);
    row(list, "Fusion end", d.fusion_end);
    row(list, "Evidence class", d.evidence_class);
    appendPublications(list, d.pmids);
    row(list, "Other references", d.other_references);
    row(list, "Source record", `${d.provenance} · ${d.record_id}`);
  }
  $("details").replaceChildren(list);
}

function appendPublications(list, pmids) {
  if (!Array.isArray(pmids) || !pmids.length) return;
  const span = document.createElement("span");
  pmids.filter(p => /^[0-9]+$/.test(p)).forEach((p, i) => {
    if (i) span.append(", ");
    span.append(link(`PMID ${p}`, `https://pubmed.ncbi.nlm.nih.gov/${p}/`));
  });
  row(list, "Publications", span);
}

function renderSources(sources) {
  const items = (Array.isArray(sources) ? sources : []).map(s => {
    const li = document.createElement("li");
    li.textContent = `${s.source} ${s.release} (${s.licence}). ${s.citation}`;
    return li;
  });
  $("sources").replaceChildren(...(items.length ? items : [Object.assign(document.createElement("li"), {textContent: "No source metadata in this file."})]));
}

/* ?data= accepts only a same-origin relative path, never another site. A page can set
   its default with <meta name="explorer-data" content="file.json">. */
function dataPath() {
  const safe = v => v && /^[A-Za-z0-9_./-]+\.json$/.test(v) && !v.includes("//") ? v : null;
  const meta = document.querySelector('meta[name="explorer-data"]');
  return safe(new URLSearchParams(location.search).get("data")) ||
    safe(meta && meta.getAttribute("content")) || "demo.json";
}

for (const id of FILTERS) if ($(id)) $(id).addEventListener("input", filter);
$("conflicts").addEventListener("change", filter);
$("reset").onclick = () => {
  for (const id of FILTERS) if ($(id)) $(id).value = "";
  $("conflicts").checked = false;
  filter();
  if (cy) cy.fit(cy.elements(":visible"), 35);
};
$("file").onchange = async e => {
  try { load(JSON.parse(await e.target.files[0].text())); $("error").textContent = ""; }
  catch (err) { $("error").textContent = err.message; }
};
fetch(dataPath()).then(r => { if (!r.ok) throw Error(`Cannot load ${dataPath()}`); return r.json(); })
  .then(load).catch(e => { $("error").textContent = e.message + "; serve over HTTP or open a JSON file."; });
