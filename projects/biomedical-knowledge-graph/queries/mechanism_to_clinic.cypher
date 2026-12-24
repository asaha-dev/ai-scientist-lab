// Mechanism to clinic through drug identity. Drugs that a molecular source
// records as down-regulating $target, joined by SAME_AS to the CIViC therapy
// with predictive evidence on a molecular profile of $gene:
//   $target e.g. 'UniProt:P00533', $gene e.g. 'HGNC:3236', $levels e.g. ['A', 'B'].
// Each row keeps both provenances: the SIGNOR records behind the mechanism and
// the CIViC evidence behind the clinical claim. Profiles that exclude a variant
// of $gene (NOT ...) do not count as profiles of $gene.
MATCH (m:Assertion)-[:OBJECT]->(:Entity {id: $target})
WHERE m.sign = -1
MATCH (m)-[:SUBJECT]->(drug:Entity)
MATCH (link:Assertion {predicate: 'SAME_AS'})-[:OBJECT]->(drug)
MATCH (link)-[:SUBJECT]->(therapy:Entity)
MATCH (wt:Assertion {predicate: 'WITH_THERAPY'})-[:OBJECT]->(therapy)
MATCH (wt)-[:SUBJECT]->(e:Entity)
MATCH (hp:Assertion {predicate: 'HAS_PROFILE'})-[:SUBJECT]->(e)
WHERE hp.evidence_type = 'Predictive' AND hp.evidence_level IN $levels
  AND hp.evidence_direction = 'Supports'
MATCH (hp)-[:OBJECT]->(profile:Entity)
WHERE EXISTS {
  MATCH (hv:Assertion {predicate: 'HAS_VARIANT', role: 'component'})-[:SUBJECT]->(profile)
  MATCH (hv)-[:OBJECT]->(:Entity)<-[:SUBJECT]-(:Assertion {predicate: 'VARIANT_OF'})
        -[:OBJECT]->(:Entity {id: $gene})
}
RETURN drug.id AS drug, drug.label AS drug_label, profile.label AS profile,
       hp.significance AS significance, count(DISTINCT e) AS evidence_items,
       collect(DISTINCT hp.evidence_level) AS levels,
       collect(DISTINCT m.source + ':' + m.record_id) AS mechanism_records,
       link.routes AS link_routes
ORDER BY drug_label, significance, evidence_items DESC, profile
