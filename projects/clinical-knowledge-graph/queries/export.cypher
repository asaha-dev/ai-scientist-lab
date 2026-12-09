// Reconstruct canonical assertion rows for the listed Source ids (name:release).
// Restricting by source keeps exports to releases whose licences permit it.
MATCH (a:Assertion)-[support:SUPPORTED_BY]->(src:Source)
WHERE src.id IN $sources
MATCH (a)-[:SUBJECT]->(s:Entity)
MATCH (a)-[:OBJECT]->(o:Entity)
RETURN a.id AS id, s.id AS subject, a.predicate AS predicate, o.id AS object,
       src.name AS source, src.release AS release, support.record_id AS record_id,
       a.context AS context, a.sign AS sign
ORDER BY id
