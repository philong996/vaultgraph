"""Records passed between the parser, the resolver, and the loader, one module
per graph of the three-graph architecture (see docs/graph-design.md):

- `domain`: notes, entity properties, links, and sync state
- `lexical`: note text (sections, later chunks)
- `subject`: extracted entities (not built yet)
"""
