// Retrieve contextual evidence for a molecular profile, not treatment advice.
MATCH (a:Assertion {predicate: 'BIOMARKER'})-[:OBJECT]->(p:Entity {id: $profile_id})
MATCH (a)-[:SUBJECT]->(e:Entity)
MATCH (b:Assertion)-[:SUBJECT]->(e)
MATCH (b)-[:OBJECT]->(target:Entity)
MATCH (b)-[:SUPPORTED_BY]->(source:Source)
RETURN e.id AS evidence, b.predicate AS relationship, target.id AS entity,
       b.context AS context, source.id AS provenance
ORDER BY evidence, relationship
