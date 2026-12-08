# Memory Architecture and Alternatives Comparison

## 1. Implemented Three-Layer Memory
1. **Working Memory:** LangGraph `SqliteSaver` (`var/checkpoints.db`) persisting `IncidentState` across workflow steps.
2. **Episodic Memory:** SQLite + FTS5 (`var/memory.db`) storing confirmed post-incident summaries, error signatures, and evidence IDs. Writes require explicit user confirmation (`--save-memory` / `confirmed_by_user=True`).
3. **Knowledge Memory:** Versioned Markdown policies and domain taxonomy (`knowledge/*.md`) injected into agent context.

## 2. Comparison with Alternatives

| Alternative | Mechanism | Why Not Selected for v1 | Trade-off vs SQLite FTS5 + Markdown |
|---|---|---|---|
| Classic Vector RAG | Dense embeddings + vector index | Adds embedding model RAM load on 8 GB host; weak exact error-code/EV-ID lookup | SQLite FTS5 misses semantic synonyms; vector RAG adds memory/chunking drift |
| Graphiti (`getzep/graphiti`) | Temporal knowledge graph | Requires graph DB infrastructure (Neo4j/FalkorDB) outside local lightweight constraints | Superior entity-timeline resolution; excessive operational overhead |
| Cognee (`topoteretes/cognee`) | Vector + graph cognitive layer | Multi-store dependencies and heavier LLM extraction calls | Rich relational retrieval; too heavy for 0.6B-2B CPU models |
| Mem0 (`mem0ai/mem0`) | Multi-level user/session memory | Optimized for chat personalization, not strict evidence-bound SRE audit trails | Easy drop-in API; less transparent than inspectable SQLite/Markdown |
| PageIndex (`VectifyAI/PageIndex`) | Tree-based reasoning RAG | Requires repeated LLM navigation calls, increasing latency on i3-6100U CPU | Great for huge PDFs; unnecessary for small incident bundles |
| Letta / LangMem / memU / Zep / SuperMemory / Rowboat / LlamaIndex / RAGFlow | Agentic OS, memory middleware, or RAG engines | Overkill or external service assumptions for bounded offline CLI runs | Valuable for enterprise multi-user 24/7 deployments |

## 3. Known Limitations of Selected Memory
- FTS5 performs lexical/prefix matching rather than semantic synonym matching.
- No automatic entity resolution across renamed services.
- Freshness relies on explicit user confirmation when archiving resolved incidents and git-tracked edits to `knowledge/SERVICE_CATALOG.md`.
