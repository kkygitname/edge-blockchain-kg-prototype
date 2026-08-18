# Example semantic queries

These queries can be sent to `POST /kg/sparql` as `{"query": "..."}`.

## Canonical entities and ontology types

```sparql
PREFIX tko: <https://example.org/trusted-kg/ontology#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
SELECT ?id ?type
WHERE {
  ?entity tko:canonicalId ?id ;
          rdf:type ?type .
}
ORDER BY ?id ?type
```

## Relations with observation-level provenance

```sparql
PREFIX tko: <https://example.org/trusted-kg/ontology#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
SELECT ?subject ?predicate ?object ?eventId
WHERE {
  ?assertion a tko:RelationAssertion ;
             rdf:subject ?subject ;
             rdf:predicate ?predicate ;
             rdf:object ?object ;
             tko:supportedBy ?event .
  ?event tko:eventId ?eventId .
}
ORDER BY ?eventId
```

## Which sources support Team Alpha?

```sparql
PREFIX tko: <https://example.org/trusted-kg/ontology#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX res: <https://example.org/trusted-kg/resource/>
SELECT DISTINCT ?eventId ?source
WHERE {
  ?assertion a tko:RelationAssertion ;
             rdf:subject res:entity-team-alpha ;
             tko:supportedBy ?event .
  ?event tko:eventId ?eventId ;
         tko:producedBy ?source .
}
```
