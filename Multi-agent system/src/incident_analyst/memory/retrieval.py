from pathlib import Path

from incident_analyst.memory.sqlite_store import EpisodicMemoryStore

KNOWLEDGE_FILES = [
    "SOUL.md",
    "OPERATING_PRINCIPLES.md",
    "EVIDENCE_POLICY.md",
    "INCIDENT_TAXONOMY.md",
    "POSTMORTEM_STANDARD.md",
    "SERVICE_CATALOG.md",
]


def load_knowledge_bundle(project_root: Path, filenames: list[str] | None = None) -> str:
    knowledge_dir = project_root / "knowledge"
    targets = filenames or KNOWLEDGE_FILES
    chunks: list[str] = []
    for name in targets:
        path = (knowledge_dir / name).resolve()
        if not path.is_relative_to(knowledge_dir.resolve()) or not path.exists():
            continue
        chunks.append(f"## {name}\n{path.read_text(encoding='utf-8').strip()}")
    return "\n\n".join(chunks)


def load_prompt(project_root: Path, role: str) -> str:
    prompt_path = (project_root / "prompts" / f"{role}.md").resolve()
    if not prompt_path.is_relative_to((project_root / "prompts").resolve()):
        raise ValueError(f"Invalid prompt path for role {role}")
    if not prompt_path.exists():
        raise FileNotFoundError(f"Missing system prompt: {prompt_path}")
    return prompt_path.read_text(encoding="utf-8").strip()


def load_skill(project_root: Path, skill_name: str) -> str:
    skill_path = (project_root / "skills" / skill_name / "SKILL.md").resolve()
    if not skill_path.is_relative_to((project_root / "skills").resolve()):
        raise ValueError(f"Invalid skill path: {skill_name}")
    if not skill_path.exists():
        raise FileNotFoundError(f"Missing skill file: {skill_path}")
    return skill_path.read_text(encoding="utf-8").strip()


def retrieve_episodic_context(store: EpisodicMemoryStore, query: str, limit: int = 3) -> str:
    matches = store.search_incidents(query=query, limit=limit)
    if not matches:
        return "No prior confirmed episodic incidents matched."
    lines = ["Historical context only (not proof of current incident):"]
    for item in matches:
        lines.append(
            f"- {item['incident_id']} ({item['service']}, {item['incident_type']}, {item['severity']}): "
            f"Root cause: {item['root_cause']}"
        )
    return "\n".join(lines)
