// Project CIViC evidence nodes to profile -> therapy edges, the simple edges that
// algorithms (embeddings, graph priors) and visualisations need. The evidence
// nodes stay the source of truth; this rule is a parameterised view:
//   $source ('CIViC'), $evidence_types e.g. ['Predictive'], $levels e.g. ['A', 'B'].
// Combination therapies are flagged rather than split into independent claims.
MATCH (hp:Assertion {predicate: 'HAS_PROFILE', source: $source})-[:SUBJECT]->(e:Entity)
WHERE hp.evidence_type IN $evidence_types AND hp.evidence_level IN $levels
MATCH (hp)-[:OBJECT]->(p:Entity)
MATCH (wt:Assertion {predicate: 'WITH_THERAPY'})-[:SUBJECT]->(e)
MATCH (wt)-[:OBJECT]->(t:Entity)
OPTIONAL MATCH (d:Assertion {predicate: 'IN_DISEASE'})-[:SUBJECT]->(e)
OPTIONAL MATCH (d)-[:OBJECT]->(dz:Entity)
RETURN p.id AS profile, t.id AS therapy, hp.significance AS significance,
       hp.evidence_direction AS direction, count(DISTINCT e) AS evidence_items,
       collect(DISTINCT hp.evidence_level) AS levels, collect(DISTINCT dz.id) AS diseases,
       max(CASE hp.therapy_interaction WHEN 'combination' THEN 1 ELSE 0 END) = 1 AS in_combination
ORDER BY profile, therapy, significance, direction
