// Descriptive attributes only; ids are never rewritten and nodes never merged.
UNWIND $rows AS row
MERGE (e:Entity {id: row.id})
SET e.kind = row.kind, e.label = row.label, e.name = row.name,
    e.synonyms = row.synonyms, e.xrefs = row.xrefs,
    e.attribute_source = row.source + ':' + row.release
