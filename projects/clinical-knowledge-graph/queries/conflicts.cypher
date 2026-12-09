// Ordered entity pairs whose signed assertions disagree, across or within sources.
// Disagreement may reflect context (cell type, mechanism) rather than error.
MATCH (a:Assertion)-[:SUBJECT]->(s:Entity)
MATCH (a)-[:OBJECT]->(o:Entity)
WHERE a.sign IS NOT NULL AND a.sign <> 0
WITH s, o, collect(DISTINCT a.sign) AS signs, collect(a.id) AS assertions
WHERE size(signs) > 1
RETURN s.id AS subject, o.id AS object, signs, assertions
ORDER BY subject, object
