// row.props holds every managed property, with null for those the note doesn't have:
// `+=` removes the nulls and keeps properties written by algorithms (pagerank, ...).
UNWIND $rows AS row
MERGE (n:Note {path: row.path})
REMOVE n:Evergreen:Literature:Reference:Artifact
SET n:$(row.label)
SET n += row.props, n.synced_at = $synced_at
