CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT assertion_id IF NOT EXISTS FOR (n:Assertion) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT source_id IF NOT EXISTS FOR (n:Source) REQUIRE n.id IS UNIQUE;
CREATE INDEX assertion_predicate IF NOT EXISTS FOR (n:Assertion) ON (n.predicate);
CREATE INDEX assertion_source IF NOT EXISTS FOR (n:Assertion) ON (n.source, n.release);
