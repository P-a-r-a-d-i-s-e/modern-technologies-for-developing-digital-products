# Agent Framework Comparison

| Criterion | LangGraph (Selected) | CrewAI | Microsoft AutoGen | Plain LangChain Chains |
|---|---|---|---|---|
| Explicit state schema | Typed `StateGraph` (`IncidentState`) | Role/task memory abstractions | Conversational message history | Dict/Runnable passing |
| Conditional routing | Native `add_conditional_edges` | Sequential/hierarchical process | GroupChat speaker selection | Manual Python branching |
| Bounded retry enforcement | Deterministic `retry_count` edge | Harder to bound strictly | Max rounds only | Manual wrapper loop |
| Persistence / Checkpoints | Native `SqliteSaver` | Optional storage | Custom state save | Memory buffers |
| Overhead on 8 GB host | Low (~50 MB RSS delta) | Moderate | Moderate-high | Low |
| Unit testability | High (nodes are pure functions) | Medium | Medium | High |

## Conclusion
LangGraph provides exact deterministic control over transitions (`PASS` -> `postmortem`, `REVISE` & `retry_count == 0` -> `investigator`, exhausted/insufficient -> `inconclusive_postmortem`) without relying on free-form LLM speaker selection.
