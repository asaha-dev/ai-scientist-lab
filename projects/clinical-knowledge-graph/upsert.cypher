// Assertion ids are content hashes, so replaying identical rows is a no-op.
UNWIND $rows AS row
MERGE (s:Entity {id: row.subject})
MERGE (o:Entity {id: row.object})
MERGE (src:Source {id: row.source + ':' + row.release})
SET src.name = row.source, src.release = row.release
MERGE (a:Assertion {id: row.id})
SET a.predicate = row.predicate, a.sign = row.sign, a.context = row.context,
    a.source = row.source, a.release = row.release, a.record_id = row.record_id
SET a += row.attributes
MERGE (a)-[:SUBJECT]->(s)
MERGE (a)-[:OBJECT]->(o)
MERGE (a)-[:SUPPORTED_BY {record_id: row.record_id}]->(src)
