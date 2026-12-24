// Immediate neighbourhood of one entity, oriented by assertion direction.
// Each row is one assertion with its source record; nothing is aggregated away.
MATCH (e:Entity {id: $entity_id})<-[role:SUBJECT|OBJECT]-(a:Assertion)
MATCH (a)-[:SUBJECT]->(s:Entity)
MATCH (a)-[:OBJECT]->(o:Entity)
MATCH (a)-[support:SUPPORTED_BY]->(src:Source)
RETURN CASE type(role) WHEN 'OBJECT' THEN 'upstream' ELSE 'downstream' END AS direction,
       CASE type(role) WHEN 'OBJECT' THEN s.id ELSE o.id END AS neighbour,
       a.predicate AS predicate, a.sign AS sign, src.id AS source,
       support.record_id AS record_id, a.id AS assertion
ORDER BY direction, neighbour, source, record_id
