UNWIND $rows AS row
MERGE (s:Entity {id: row.subject})
MERGE (o:Entity {id: row.object})
MERGE (a:Assertion {id: row.id})
SET a.predicate = row.predicate, a.sign = row.sign, a.context = row.context
MERGE (src:Source {id: row.source + ':' + row.release})
MERGE (a)-[:SUBJECT]->(s)
MERGE (a)-[:OBJECT]->(o)
MERGE (a)-[:SUPPORTED_BY {record_id: row.record_id}]->(src)
