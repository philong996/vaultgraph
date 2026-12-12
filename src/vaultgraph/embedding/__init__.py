"""The embedding model, shared by both paths: `vaultgraph embed` uses it to write
vectors, and the servers use it to embed a search query.

Nothing here imports torch at import time: the model loads on first use, in
`embedding.backends.local`.
"""
