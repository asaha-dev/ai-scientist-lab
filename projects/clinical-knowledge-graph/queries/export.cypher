// Reconstruct canonical assertion rows for the listed Source ids (name:release).
// Restricting by source keeps exports to releases whose licences permit it.
// lab_biomedical.graph.export_rows splits node properties back into core
// fields and attributes.
MATCH (a:Assertion)-[support:SUPPORTED_BY]->(src:Source)
WHERE src.id IN $sources
MATCH (a)-[:SUBJECT]->(s:Entity)
MATCH (a)-[:OBJECT]->(o:Entity)
RETURN properties(a) AS assertion, s.id AS subject, o.id AS object,
       src.name AS source, src.release AS release, support.record_id AS record_id
ORDER BY a.id
