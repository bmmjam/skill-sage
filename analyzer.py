#!/usr/bin/env python3
"""skill-sage analyzer: detect patterns in Claude Code prompt history.

Reads ~/.claude/prompt-log.jsonl, finds repeated prompts, session openers,
sequential workflows, cross-project habits, and long manual chains.
Outputs structured JSON to stdout for the /suggest-skills command to interpret.

Zero external dependencies — Python 3.10+ stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_LOG = Path.home() / ".claude" / "prompt-log.jsonl"
DEFAULT_INSTALLED = Path.home() / ".claude" / "skill-sage" / "installed.jsonl"
MAX_PROMPTS = 500

STOPWORDS = frozenset(
    # Russian
    "и в на что как это не с по а у я мне его её ее уже из от до для есть все "
    "мы она он но бы то ли ну так вот этот эту эти этих тоже ещё еще где "
    "чтобы если потом тут там который которые которую которого может можно "
    "надо нужно было будет очень просто сейчас давай".split()
    +
    # English
    "the a an is are to in for of and or it my me i you this that with do "
    "does did not have has had be been was were will would can could should "
    "may might about from by at on up so if".split()
)

CONFIRMATION_RE = re.compile(
    r"^\s*("
    r"y|n|yes|no|да|нет|ок|ok|давай|ладно|хорошо|го|"
    r"(\d+\.\s*[yn]\s*\n?\s*)+"
    r")\s*$",
    re.IGNORECASE | re.MULTILINE,
)

TASK_NOTIFICATION_RE = re.compile(r"^\s*<task-notification>")
SLASH_ONLY_RE = re.compile(r"^\s*/\w+\s*$")

VERB_MAP = {
    "проанализируй": "analyze",
    "проанализировать": "analyze",
    "анализ": "analyze",
    "сделай": "create",
    "создай": "create",
    "запусти": "run",
    "распарси": "parse",
    "распарсить": "parse",
    "расшифруй": "transcribe",
    "транскрибируй": "transcribe",
    "покажи": "show",
    "найди": "find",
    "помоги": "help",
    "подскажи": "suggest",
    "напиши": "write",
    "обнови": "update",
    "исправь": "fix",
    "добавь": "add",
    "удали": "remove",
    "проверь": "check",
    "организуй": "organize",
}

# Keywords that signal a diagnostic/fix pattern (runbook category).
RUNBOOK_KEYWORDS = frozenset(
    # Russian — single-word roots (tokenize() strips stopwords like "не", "в")
    "исправь починить почини дебаг дебажить ошибка ошибку ошибки баг багу "
    "сломан сломано сломалось проблема падает упало упал тест тесты краш краши "
    "регрессия ругается выдает запускается грузится висит тупит лагает "
    "отваливается вылетает зависает".split()
    +
    # English
    "fix fixing debug bug error errors broken crash crashes failing fails "
    "panic issue issues regression investigate troubleshoot stuck hangs "
    "hanging freezes freezing timeout timeouts".split()
)

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Prompt:
    timestamp: str
    cwd: str
    project: str
    git_head: str | None
    session_id: str
    text: str
    position: int  # 0-indexed within session


@dataclass
class Session:
    session_id: str
    project: str
    prompts: list[Prompt] = field(default_factory=list)


@dataclass
class Pattern:
    id: str
    type: str
    frequency: int
    sessions: int
    projects: list[str]
    representative_prompts: list[str]
    suggested_skill: dict
    category: str = "shortcut"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "category": self.category,
            "frequency": self.frequency,
            "sessions": self.sessions,
            "projects": self.projects,
            "representative_prompts": self.representative_prompts,
            "suggested_skill": self.suggested_skill,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def derive_project(cwd: str) -> str:
    """Walk up from cwd to find a .git directory; return that folder's name."""
    p = Path(cwd)
    while p != p.parent:
        if (p / ".git").exists():
            return p.name
        p = p.parent
    # Fallback: use the last meaningful path component
    parts = Path(cwd).parts
    for part in reversed(parts):
        if part not in ("", "/", "home"):
            return part
    return cwd


def tokenize(text: str) -> list[str]:
    """Lowercase, strip punctuation, split on whitespace, remove stopwords."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    tokens = text.split()
    return [t for t in tokens if t not in STOPWORDS and len(t) > 1]


def keywords(text: str) -> frozenset[str]:
    return frozenset(tokenize(text))


def jaccard(a: frozenset, b: frozenset) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


# Union-Find for clustering
class UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, x: int, y: int) -> None:
        rx, ry = self.find(x), self.find(y)
        if rx == ry:
            return
        if self.rank[rx] < self.rank[ry]:
            rx, ry = ry, rx
        self.parent[ry] = rx
        if self.rank[rx] == self.rank[ry]:
            self.rank[rx] += 1


def semantic_cluster_prompts(
    indexed_texts: list[tuple[int, str]],
    model: str = "claude-haiku-4-5-20251001",
) -> list[list[int]]:
    """Cluster prompts by semantic intent using the Claude API.

    Lazy-imports `anthropic`. Returns the same shape as cluster_by_similarity:
    a list of clusters, each a list of original indices.
    Raises SystemExit with a helpful message on missing SDK or API key.
    """
    try:
        from anthropic import Anthropic
    except ImportError:
        raise SystemExit(
            "Semantic mode requires the anthropic SDK.\n"
            "Install it with:  pip install anthropic\n"
            "Note: this also requires ANTHROPIC_API_KEY (separate from your "
            "Claude Code subscription). Without the API key, run without --semantic."
        )

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit(
            "Semantic mode needs ANTHROPIC_API_KEY in the environment.\n"
            "Your Claude Code subscription does not provide API access — "
            "get a key at https://console.anthropic.com/ and export it:\n"
            "  export ANTHROPIC_API_KEY=sk-ant-..."
        )

    if not indexed_texts:
        return []

    # Build the batch prompt. Truncate each text to keep context small.
    lines = []
    for local_idx, (_, text) in enumerate(indexed_texts):
        snippet = text[:200].replace("\n", " ").strip()
        lines.append(f"[{local_idx}] {snippet}")

    user_msg = (
        "Group these user prompts by underlying intent. Two prompts belong in "
        "the same cluster if a single slash-command could serve both, even if "
        "the wording differs (e.g., 'debug login bug' and 'fix auth error' → "
        "same cluster; 'analyze project' and 'write a blog post' → different).\n\n"
        "Output STRICT JSON with no prose, no code fences:\n"
        '{"clusters": [[0, 3, 7], [1, 4], [2]]}\n\n'
        "Every index 0..N-1 must appear in exactly one cluster. Singletons are "
        "allowed.\n\nPrompts:\n" + "\n".join(lines)
    )

    client = Anthropic()
    resp = client.messages.create(
        model=model,
        max_tokens=2048,
        messages=[{"role": "user", "content": user_msg}],
    )
    raw = "".join(
        block.text for block in resp.content if getattr(block, "type", "") == "text"
    ).strip()
    # Strip potential code fences.
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        parsed = json.loads(raw)
        local_clusters = parsed["clusters"]
    except (json.JSONDecodeError, KeyError) as e:
        raise SystemExit(f"Semantic clustering: failed to parse model output: {e}\nRaw: {raw[:500]}")

    # Translate local indices back to original indices.
    out: list[list[int]] = []
    for cluster in local_clusters:
        orig = [indexed_texts[i][0] for i in cluster if 0 <= i < len(indexed_texts)]
        if orig:
            out.append(orig)
    return out


def cluster_by_similarity(
    items: list[tuple[int, frozenset[str]]],
    threshold: float,
) -> list[list[int]]:
    """Cluster items by Jaccard similarity using union-find.

    items: list of (original_index, keyword_set)
    Returns: list of clusters (each cluster = list of original indices).
    """
    n = len(items)
    if n == 0:
        return []
    uf = UnionFind(n)
    for i in range(n):
        for j in range(i + 1, n):
            ki, kj = items[i][1], items[j][1]
            # Adaptive threshold for short prompts
            thresh = threshold
            if len(ki) < 5 or len(kj) < 5:
                thresh = max(0.35, threshold - 0.1)
            if jaccard(ki, kj) >= thresh:
                uf.union(i, j)

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        groups[uf.find(i)].append(items[i][0])
    return list(groups.values())


def generate_skill_name(prompts_in_cluster: list[Prompt]) -> str:
    """Generate an English skill name from the keyword intersection."""
    all_kw = [tokenize(p.text) for p in prompts_in_cluster]
    if not all_kw:
        return "pattern"

    # Find common keywords (appear in >50% of prompts)
    from collections import Counter
    kw_counts: Counter[str] = Counter()
    for kws in all_kw:
        kw_counts.update(set(kws))

    threshold = max(2, len(all_kw) * 0.5)
    common = [kw for kw, c in kw_counts.most_common(10) if c >= threshold]

    if not common:
        common = [kw for kw, _ in kw_counts.most_common(3)]

    # Try to find a verb
    verb_en = None
    noun = None
    for kw in common:
        if kw in VERB_MAP and not verb_en:
            verb_en = VERB_MAP[kw]
        elif not noun:
            noun = kw

    if verb_en and noun:
        # Transliterate noun if Cyrillic
        noun_en = transliterate(noun)
        return f"{verb_en}-{noun_en}"
    elif verb_en:
        return verb_en
    elif noun:
        return transliterate(noun)
    return "pattern"


def compute_savings(cluster_prompts: list[Prompt], skill_name: str) -> dict:
    """Estimate how much typing (chars/minutes) turning this into a skill would save.

    Model: each invocation currently costs `len(prompt)` chars typed.
    After the skill exists, each invocation costs roughly
    `len('/' + skill_name + ' ') + avg_arg_len` chars.
    Typing+thinking throughput ~3 chars/sec (conservative, includes re-reading).
    """
    if not cluster_prompts:
        return {"invocations": 0, "total_chars_typed": 0, "chars_saved": 0, "minutes_saved": 0.0}

    invocations = len(cluster_prompts)
    total_chars = sum(len(p.text) for p in cluster_prompts)
    # Approximate per-invocation cost after the skill exists.
    after_per = len(skill_name) + 1 + 30  # "/name " + ~30 chars of argument tail
    after_total = invocations * after_per
    saved_chars = max(0, total_chars - after_total)
    minutes_saved = round(saved_chars / (3 * 60), 1)
    return {
        "invocations": invocations,
        "total_chars_typed": total_chars,
        "chars_saved": saved_chars,
        "minutes_saved": minutes_saved,
    }


def make_before_after(cluster_prompts: list[Prompt], skill_name: str) -> dict:
    """Pick the most representative long prompt as 'before' and the skill call as 'after'."""
    if not cluster_prompts:
        return {"before": "", "after": f"/{skill_name}"}
    longest = max(cluster_prompts, key=lambda p: len(p.text))
    return {
        "before": longest.text[:300].strip(),
        "after": f"/{skill_name}",
    }


def detect_role(cwd: str) -> str:
    """Heuristic: classify the project by signal files at the top level."""
    try:
        p = Path(cwd)
        if not p.exists() or not p.is_dir():
            return "generic"
        entries = list(p.iterdir())
    except (OSError, PermissionError):
        return "generic"

    names = {e.name for e in entries}
    subdirs = {e.name for e in entries if e.is_dir()}
    files = [e for e in entries if e.is_file()]

    # frontend-react / frontend-vue
    if "package.json" in names:
        try:
            pkg = json.loads((p / "package.json").read_text(encoding="utf-8"))
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            if any(d in deps for d in ("react", "next", "@remix-run/react", "vue", "nuxt", "svelte")):
                return "frontend"
        except Exception:
            pass

    # devops
    if "Dockerfile" in names or "docker-compose.yml" in names or ".github" in subdirs:
        if any(f.suffix in (".yml", ".yaml") for f in files) or "terraform" in subdirs or "k8s" in subdirs:
            return "devops"
        return "devops"

    # python-data
    if "pyproject.toml" in names or "requirements.txt" in names or "setup.py" in names:
        has_notebook = "notebooks" in subdirs or any(f.suffix == ".ipynb" for f in files)
        return "python-data" if has_notebook else "python"

    # writer
    md_count = sum(1 for f in files if f.suffix == ".md")
    code_count = sum(1 for f in files if f.suffix in (".py", ".js", ".ts", ".tsx", ".go", ".rs", ".java"))
    if md_count >= 5 and code_count < 3:
        return "writer"

    return "generic"


def classify_pattern(pattern_type: str, cluster_prompts: list[Prompt]) -> str:
    """Map detector type + content to a skill category.

    Categories:
    - shortcut: single-step repeated action (template / context loader)
    - pipeline: multi-step workflow
    - runbook: diagnostic / fix procedure
    """
    if pattern_type in ("sequential", "long_chain"):
        return "pipeline"

    combined = " ".join(p.text.lower() for p in cluster_prompts)
    tokens = set(tokenize(combined))
    if tokens & RUNBOOK_KEYWORDS:
        return "runbook"

    return "shortcut"


def transliterate(text: str) -> str:
    """Basic Cyrillic to Latin transliteration."""
    table = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
        "ё": "yo", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
        "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
        "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
        "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "",
        "э": "e", "ю": "yu", "я": "ya",
    }
    result = []
    for ch in text.lower():
        result.append(table.get(ch, ch))
    # Clean up: only keep a-z0-9-
    clean = re.sub(r"[^a-z0-9]+", "-", "".join(result)).strip("-")
    return clean or "pattern"


# ---------------------------------------------------------------------------
# Loading & Filtering
# ---------------------------------------------------------------------------

def load_prompts(path: Path, max_prompts: int = MAX_PROMPTS) -> list[Prompt]:
    """Load and filter prompts from JSONL."""
    raw_entries = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                raw_entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    # Take most recent if over limit
    if len(raw_entries) > max_prompts:
        raw_entries = raw_entries[-max_prompts:]

    # Group by session to assign positions
    session_entries: dict[str, list[dict]] = defaultdict(list)
    for entry in raw_entries:
        sid = entry.get("session_id", "unknown")
        session_entries[sid].append(entry)

    prompts = []
    for sid, entries in session_entries.items():
        for pos, entry in enumerate(entries):
            text = entry.get("prompt", "")

            # Filter
            if TASK_NOTIFICATION_RE.search(text):
                continue
            if len(text.strip()) < 10:
                continue
            if CONFIRMATION_RE.match(text):
                continue
            if SLASH_ONLY_RE.match(text):
                continue

            cwd = entry.get("cwd", ".")
            prompts.append(Prompt(
                timestamp=entry.get("timestamp", ""),
                cwd=cwd,
                project=derive_project(cwd),
                git_head=entry.get("git_head"),
                session_id=sid,
                text=text,
                position=pos,
            ))

    return prompts


def build_sessions(prompts: list[Prompt]) -> list[Session]:
    groups: dict[str, list[Prompt]] = defaultdict(list)
    for p in prompts:
        groups[p.session_id].append(p)

    sessions = []
    for sid, ps in groups.items():
        ps.sort(key=lambda x: x.timestamp)
        proj = ps[0].project
        sessions.append(Session(session_id=sid, project=proj, prompts=ps))
    return sessions


# ---------------------------------------------------------------------------
# Detectors
# ---------------------------------------------------------------------------

def detect_repeated_prompts(
    prompts: list[Prompt],
    sessions: list[Session],
    min_sessions: int = 2,
    semantic: bool = False,
) -> list[Pattern]:
    """Detector 1: repeated prompts across sessions.

    By default uses token-overlap Jaccard clustering. When `semantic=True`, calls
    the Claude API to group by intent instead (catches rewordings Jaccard misses).
    """
    if semantic:
        indexed = [(i, p.text) for i, p in enumerate(prompts) if len(p.text) >= 10]
        clusters = semantic_cluster_prompts(indexed)
    else:
        items = [(i, keywords(p.text)) for i, p in enumerate(prompts)]
        items = [(i, kw) for i, kw in items if len(kw) >= 2]
        clusters = cluster_by_similarity(items, threshold=0.5)

    patterns = []
    pid = 0
    for cluster_indices in clusters:
        cluster_prompts = [prompts[i] for i in cluster_indices]
        sess_ids = set(p.session_id for p in cluster_prompts)
        if len(sess_ids) < min_sessions:
            continue

        projects = sorted(set(p.project for p in cluster_prompts))
        representative = max(cluster_prompts, key=lambda p: len(p.text))
        reps = list(dict.fromkeys(
            p.text[:200] for p in sorted(cluster_prompts, key=lambda x: -len(x.text))
        ))[:3]

        skill_name = generate_skill_name(cluster_prompts)
        pid += 1
        patterns.append(Pattern(
            id=f"R{pid}",
            type="repeated_prompt",
            category=classify_pattern("repeated_prompt", cluster_prompts),
            frequency=len(cluster_prompts),
            sessions=len(sess_ids),
            projects=projects,
            representative_prompts=reps,
            suggested_skill={
                "name": skill_name,
                "description": representative.text[:200].strip(),
                "argument_hint": None,
                "rationale": (
                    f"This prompt appears {len(cluster_prompts)} times "
                    f"across {len(sess_ids)} sessions in {', '.join(projects)}"
                ),
                "savings": compute_savings(cluster_prompts, skill_name),
                "before_after": make_before_after(cluster_prompts, skill_name),
            },
        ))

    return sorted(patterns, key=lambda p: -p.frequency)


def detect_session_openers(
    prompts: list[Prompt], sessions: list[Session], min_sessions: int = 2
) -> list[Pattern]:
    """Detector 2: repeated session openers (position=0).

    Instead of pairwise Jaccard (which fails when openers share a common
    prefix like 'проанализируй проект' but diverge into different tasks),
    this detector finds frequent keyword n-grams across openers.
    """
    openers = []
    for s in sessions:
        if s.prompts:
            openers.append(s.prompts[0])

    if len(openers) < min_sessions:
        return []

    # Extract first 6 tokens from each opener (before task-specific tail)
    opener_tokens = []
    for o in openers:
        toks = tokenize(o.text)[:6]
        opener_tokens.append(toks)

    # Find frequent unigrams and bigrams across openers
    from collections import Counter
    unigram_counts: Counter[str] = Counter()
    bigram_counts: Counter[tuple[str, str]] = Counter()

    for toks in opener_tokens:
        unigram_counts.update(set(toks))
        for i in range(len(toks) - 1):
            bigram_counts[(toks[i], toks[i + 1])] += 1

    # Find keywords that appear in >= 30% of openers (min 2)
    min_freq = max(min_sessions, int(len(openers) * 0.3))

    # Group openers by shared frequent keywords
    frequent_kws = {kw for kw, c in unigram_counts.items() if c >= min_freq}
    if not frequent_kws:
        return []

    # Cluster openers that share at least one frequent keyword
    groups: dict[str, list[int]] = defaultdict(list)
    for i, toks in enumerate(opener_tokens):
        shared = frequent_kws & set(toks)
        if shared:
            # Use sorted shared keywords as group key
            key = " ".join(sorted(shared))
            groups[key].append(i)

    # Merge groups that overlap significantly
    # Simple approach: take the largest group per unique keyword combo
    patterns = []
    pid = 0
    seen_opener_indices: set[int] = set()

    for key in sorted(groups, key=lambda k: -len(groups[k])):
        indices = [i for i in groups[key] if i not in seen_opener_indices]
        if len(indices) < min_sessions:
            continue

        cluster_openers = [openers[i] for i in indices]
        projects = sorted(set(o.project for o in cluster_openers))
        reps = list(dict.fromkeys(
            o.text[:200] for o in sorted(cluster_openers, key=lambda x: -len(x.text))
        ))[:3]

        # Determine skill name from the shared keywords
        shared_kws = key.split()
        skill_name = None
        for kw in shared_kws:
            if kw in VERB_MAP:
                verb = VERB_MAP[kw]
                # Find a noun companion
                nouns = [k for k in shared_kws if k not in VERB_MAP and k != kw]
                if nouns:
                    skill_name = f"{verb}-{transliterate(nouns[0])}"
                else:
                    skill_name = verb
                break
        if not skill_name:
            skill_name = "context"

        pid += 1
        seen_opener_indices.update(indices)
        patterns.append(Pattern(
            id=f"O{pid}",
            type="session_opener",
            category=classify_pattern("session_opener", cluster_openers),
            frequency=len(indices),
            sessions=len(indices),
            projects=projects,
            representative_prompts=reps,
            suggested_skill={
                "name": skill_name,
                "description": (
                    f"Session opener pattern: {key}. "
                    f"Quick project context loader for session start."
                ),
                "argument_hint": "<optional focus area or task>",
                "rationale": (
                    f"This opener appears in {len(indices)} of "
                    f"{len(sessions)} sessions across {', '.join(projects)}"
                ),
                "savings": compute_savings(cluster_openers, skill_name),
                "before_after": make_before_after(cluster_openers, skill_name),
            },
        ))

    return sorted(patterns, key=lambda p: -p.frequency)


def detect_sequential_patterns(
    prompts: list[Prompt], sessions: list[Session], min_sessions: int = 2
) -> list[Pattern]:
    """Detector 3: sequential prompt patterns (A then B)."""
    # Build bigram signatures per session
    bigram_map: dict[tuple[frozenset, frozenset], list[tuple[Session, int]]] = defaultdict(list)

    for s in sessions:
        if len(s.prompts) < 2:
            continue
        for i in range(len(s.prompts) - 1):
            kw_a = frozenset(tokenize(s.prompts[i].text)[:5])
            kw_b = frozenset(tokenize(s.prompts[i + 1].text)[:5])
            if len(kw_a) < 2 or len(kw_b) < 2:
                continue
            bigram_map[(kw_a, kw_b)].append((s, i))

    # Also cluster similar bigram signatures
    bigram_keys = list(bigram_map.keys())
    merged: dict[int, list[tuple[Session, int]]] = {}
    used = set()

    for i, (ka1, kb1) in enumerate(bigram_keys):
        if i in used:
            continue
        group = list(bigram_map[(ka1, kb1)])
        for j in range(i + 1, len(bigram_keys)):
            if j in used:
                continue
            ka2, kb2 = bigram_keys[j]
            if jaccard(ka1, ka2) >= 0.4 and jaccard(kb1, kb2) >= 0.4:
                group.extend(bigram_map[(ka2, kb2)])
                used.add(j)
        used.add(i)
        merged[i] = group

    patterns = []
    pid = 0
    for _, occurrences in merged.items():
        sess_ids = set(s.session_id for s, _ in occurrences)
        if len(sess_ids) < min_sessions:
            continue

        # Build representative
        reps = []
        seen = set()
        for s, idx in occurrences:
            key = s.session_id
            if key in seen:
                continue
            seen.add(key)
            step_a = s.prompts[idx].text[:100]
            step_b = s.prompts[idx + 1].text[:100]
            reps.append(f"Step 1: {step_a}\nStep 2: {step_b}")
            if len(reps) >= 2:
                break

        projects = sorted(set(s.project for s, _ in occurrences))
        all_prompts = []
        for s, idx in occurrences:
            all_prompts.extend([s.prompts[idx], s.prompts[idx + 1]])

        skill_name = generate_skill_name(all_prompts)
        pid += 1
        patterns.append(Pattern(
            id=f"S{pid}",
            type="sequential",
            category=classify_pattern("sequential", all_prompts),
            frequency=len(occurrences),
            sessions=len(sess_ids),
            projects=projects,
            representative_prompts=reps,
            suggested_skill={
                "name": f"{skill_name}-pipeline" if "pipeline" not in skill_name else skill_name,
                "description": f"Multi-step workflow combining steps seen in {len(sess_ids)} sessions",
                "argument_hint": None,
                "rationale": (
                    f"This sequence appears {len(occurrences)} times "
                    f"across {len(sess_ids)} sessions"
                ),
                "savings": compute_savings(
                    all_prompts,
                    f"{skill_name}-pipeline" if "pipeline" not in skill_name else skill_name,
                ),
                "before_after": make_before_after(
                    all_prompts,
                    f"{skill_name}-pipeline" if "pipeline" not in skill_name else skill_name,
                ),
            },
        ))

    return sorted(patterns, key=lambda p: -p.sessions)


def detect_cross_project(
    all_patterns: list[Pattern], min_projects: int = 2
) -> list[Pattern]:
    """Detector 4: filter existing patterns that span multiple projects."""
    cross = []
    pid = 0
    for p in all_patterns:
        if len(p.projects) >= min_projects:
            pid += 1
            cross.append(Pattern(
                id=f"X{pid}",
                type="cross_project",
                category=p.category,
                frequency=p.frequency,
                sessions=p.sessions,
                projects=p.projects,
                representative_prompts=p.representative_prompts,
                suggested_skill={
                    **p.suggested_skill,
                    "rationale": (
                        f"Cross-project pattern spanning {', '.join(p.projects)}. "
                        f"Consider installing as a global skill (~/.claude/commands/). "
                        + p.suggested_skill.get("rationale", "")
                    ),
                },
            ))
    return cross


def detect_long_chains(
    sessions: list[Session], min_prompts: int = 8
) -> list[Pattern]:
    """Detector 5: sessions with many prompts indicating manual workflows."""
    patterns = []
    pid = 0

    for s in sessions:
        if len(s.prompts) < min_prompts:
            continue

        # Check for internal repetitiveness
        kw_sets = [keywords(p.text) for p in s.prompts]
        overlap_count = 0
        comparisons = 0
        for i in range(len(kw_sets)):
            for j in range(i + 1, len(kw_sets)):
                if jaccard(kw_sets[i], kw_sets[j]) >= 0.3:
                    overlap_count += 1
                comparisons += 1

        if comparisons == 0:
            continue

        overlap_ratio = overlap_count / comparisons

        # Check if user explicitly mentioned wanting a skill/pipeline
        full_text = " ".join(p.text for p in s.prompts).lower()
        explicit_skill_ask = any(
            kw in full_text
            for kw in ["скилл", "пайплайн", "skill", "pipeline", "команд",
                        "command", "автоматиз", "automat"]
        )

        if overlap_ratio < 0.15 and not explicit_skill_ask:
            continue

        reps = [p.text[:150] for p in s.prompts[:5]]
        pid += 1
        patterns.append(Pattern(
            id=f"L{pid}",
            type="long_chain",
            category=classify_pattern("long_chain", s.prompts),
            frequency=len(s.prompts),
            sessions=1,
            projects=[s.project],
            representative_prompts=reps,
            suggested_skill={
                "name": f"{transliterate(s.project)}-workflow",
                "description": f"Multi-step workflow with {len(s.prompts)} steps in project {s.project}",
                "argument_hint": None,
                "rationale": (
                    f"Session with {len(s.prompts)} prompts"
                    + (", user explicitly asked for automation" if explicit_skill_ask else "")
                    + f", {overlap_ratio:.0%} internal similarity"
                ),
                "savings": compute_savings(s.prompts, f"{transliterate(s.project)}-workflow"),
                "before_after": make_before_after(s.prompts, f"{transliterate(s.project)}-workflow"),
            },
        ))

    return sorted(patterns, key=lambda p: -p.frequency)


# ---------------------------------------------------------------------------
# Skill usage feedback
# ---------------------------------------------------------------------------

def load_installed_skills(path: Path) -> list[dict]:
    """Read the manifest written by /suggest-skills when it creates a skill."""
    if not path.exists():
        return []
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        return []
    return out


def detect_skill_usage(
    installed: list[dict], prompts: list[Prompt]
) -> list[dict]:
    """For each installed skill, count explicit invocations and manual rewrites.

    - explicit_invocations: prompts whose first token is `/<name>`
    - manual_rewrites: prompts submitted AFTER install_date whose tokens overlap
      significantly with the skill's keywords, but that did NOT invoke the skill
    """
    if not installed:
        return []

    report = []
    for skill in installed:
        name = skill.get("name", "")
        installed_at = skill.get("installed_at", "")
        kws = set(skill.get("keywords", []))
        if not name:
            continue

        explicit = 0
        rewrites = []
        slash_re = re.compile(rf"^\s*/{re.escape(name)}(\s|$)", re.IGNORECASE)

        for p in prompts:
            if slash_re.match(p.text):
                explicit += 1
                continue
            # Only consider prompts after install date.
            if installed_at and p.timestamp and p.timestamp < installed_at:
                continue
            if not kws:
                continue
            prompt_tokens = set(tokenize(p.text))
            if len(kws & prompt_tokens) >= max(2, int(len(kws) * 0.5)):
                rewrites.append(p.text[:160])
                if len(rewrites) >= 5:
                    break

        status = "healthy"
        if explicit == 0 and rewrites:
            status = "unused_but_needed"
        elif explicit == 0 and not rewrites:
            status = "dormant"
        elif rewrites:
            status = "partial"  # user calls sometimes but also rewrites manually

        report.append({
            "name": name,
            "path": skill.get("path", ""),
            "installed_at": installed_at,
            "explicit_invocations": explicit,
            "manual_rewrites_count": len(rewrites),
            "manual_rewrite_examples": rewrites[:3],
            "status": status,
        })

    return report


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def analyze(
    log_path: Path,
    min_sessions: int = 2,
    cwd: str | None = None,
    installed_path: Path | None = None,
    semantic: bool = False,
) -> dict:
    current_cwd = cwd or os.getcwd()
    role = detect_role(current_cwd)
    manifest_path = installed_path or DEFAULT_INSTALLED
    installed_skills = load_installed_skills(manifest_path)

    if not log_path.exists():
        return {
            "meta": {
                "total_prompts": 0,
                "filtered_prompts": 0,
                "sessions": 0,
                "projects": [],
                "date_range": [],
                "detected_role": role,
                "starter_pack_recommended": True,
                "error": f"Log file not found: {log_path}",
            },
            "patterns": [],
        }

    prompts = load_prompts(log_path)
    sessions = build_sessions(prompts)

    if len(prompts) < 5:
        return {
            "meta": {
                "total_prompts": len(prompts),
                "filtered_prompts": len(prompts),
                "sessions": len(sessions),
                "projects": sorted(set(p.project for p in prompts)),
                "date_range": [],
                "detected_role": role,
                "starter_pack_recommended": True,
                "note": "Not enough data yet. Keep using Claude Code and try again after 20+ prompts.",
            },
            "patterns": [],
        }

    # Run detectors
    repeated = detect_repeated_prompts(prompts, sessions, min_sessions, semantic=semantic)
    openers = detect_session_openers(prompts, sessions, min_sessions)
    sequential = detect_sequential_patterns(prompts, sessions, min_sessions)
    long_chains = detect_long_chains(sessions)

    all_base = repeated + openers + sequential
    cross_project = detect_cross_project(all_base)

    # Deduplicate: if a cross-project pattern is already in openers/repeated, keep cross-project version
    cross_skills = {p.suggested_skill["name"] for p in cross_project}

    all_patterns = []
    for p in openers:
        if p.suggested_skill["name"] not in cross_skills:
            all_patterns.append(p)
    for p in repeated:
        if p.suggested_skill["name"] not in cross_skills:
            all_patterns.append(p)
    all_patterns.extend(cross_project)
    all_patterns.extend(sequential)
    all_patterns.extend(long_chains)

    # Deduplicate by checking if representative prompts overlap significantly
    final: list[Pattern] = []
    seen_reps: list[frozenset] = []
    for p in sorted(all_patterns, key=lambda x: (-x.sessions, -x.frequency)):
        kw = keywords(" ".join(p.representative_prompts))
        is_dup = False
        for s in seen_reps:
            if jaccard(kw, s) > 0.6:
                is_dup = True
                break
        if not is_dup:
            final.append(p)
            seen_reps.append(kw)

    # Re-number
    for i, p in enumerate(final):
        p.id = f"P{i + 1}"

    projects = sorted(set(p.project for p in prompts))
    timestamps = [p.timestamp for p in prompts if p.timestamp]
    date_range = []
    if timestamps:
        date_range = [min(timestamps)[:10], max(timestamps)[:10]]

    # Skill-usage feedback loop
    usage_report = detect_skill_usage(installed_skills, prompts)

    # Starter-pack is recommended when data is thin OR when we found <2 real patterns.
    starter_recommended = len(prompts) < 20 or len(final) < 2

    # Aggregate ROI across surfaced patterns.
    total_minutes_saved = round(
        sum(
            p.suggested_skill.get("savings", {}).get("minutes_saved", 0.0)
            for p in final
        ),
        1,
    )

    return {
        "meta": {
            "total_prompts": len(prompts),
            "filtered_prompts": len(prompts),
            "sessions": len(sessions),
            "projects": projects,
            "date_range": date_range,
            "detected_role": role,
            "starter_pack_recommended": starter_recommended,
            "total_minutes_saved_estimate": total_minutes_saved,
            "installed_skills_report": usage_report,
        },
        "patterns": [p.to_dict() for p in final],
    }


def format_text(result: dict) -> str:
    """Human-readable text output."""
    meta = result["meta"]
    lines = [
        "skill-sage analysis",
        "=" * 40,
        f"Prompts analyzed: {meta['filtered_prompts']} (from {meta['total_prompts']} total)",
        f"Sessions: {meta['sessions']}",
        f"Projects: {', '.join(meta['projects'])}",
        f"Date range: {' to '.join(meta.get('date_range', []))}",
        f"Detected role: {meta.get('detected_role', 'generic')}",
    ]
    if meta.get("total_minutes_saved_estimate"):
        lines.append(
            f"Est. time saved if all skills adopted: "
            f"~{meta['total_minutes_saved_estimate']} min"
        )
    if meta.get("starter_pack_recommended"):
        lines.append(
            f"Starter-pack recommended for role '{meta.get('detected_role', 'generic')}' "
            f"(thin data or few patterns — see starters/)"
        )
    lines.append("")

    if meta.get("error"):
        lines.append(f"Error: {meta['error']}")
        return "\n".join(lines)

    if meta.get("note"):
        lines.append(meta["note"])
        return "\n".join(lines)

    usage = meta.get("installed_skills_report", [])
    if usage:
        lines.append("Installed skills:")
        for u in usage:
            status_label = {
                "healthy": "OK",
                "partial": "partial (sometimes called, sometimes rewritten)",
                "unused_but_needed": "UNUSED — user still typing the pattern manually",
                "dormant": "dormant (no invocations, no manual rewrites since install)",
            }.get(u["status"], u["status"])
            lines.append(
                f"  /{u['name']}: {u['explicit_invocations']} calls, "
                f"{u['manual_rewrites_count']} manual rewrites — {status_label}"
            )
            for ex in u.get("manual_rewrite_examples", [])[:1]:
                short = ex[:120].replace("\n", " ")
                lines.append(f"    manual: > {short}")
        lines.append("")

    patterns = result["patterns"]
    if not patterns:
        lines.append("No patterns detected yet. Keep using Claude Code!")
        return "\n".join(lines)

    lines.append(f"Patterns found: {len(patterns)}")
    lines.append("")

    for p in patterns:
        skill = p["suggested_skill"]
        lines.append(f"--- {p['id']}: {p['type']} [{p.get('category', 'shortcut')}] ---")
        lines.append(f"  Frequency: {p['frequency']}x across {p['sessions']} sessions")
        lines.append(f"  Projects: {', '.join(p['projects'])}")
        lines.append(f"  Suggested skill: /{skill['name']}")
        lines.append(f"  Description: {skill['description'][:100]}")
        savings = skill.get("savings", {})
        if savings:
            lines.append(
                f"  ROI: ~{savings.get('minutes_saved', 0)} min saved "
                f"({savings.get('chars_saved', 0)} chars not typed over "
                f"{savings.get('invocations', 0)} invocations)"
            )
        ba = skill.get("before_after", {})
        if ba and ba.get("before"):
            before = ba["before"][:140].replace("\n", " ")
            lines.append(f"  Before: > {before}")
            lines.append(f"  After:  {ba.get('after', '')}")
        lines.append(f"  Rationale: {skill['rationale']}")
        lines.append(f"  Example prompts:")
        for rep in p["representative_prompts"][:2]:
            short = rep[:120].replace("\n", " ")
            lines.append(f"    > {short}")
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="skill-sage: analyze Claude Code prompt patterns")
    parser.add_argument(
        "--log", type=Path, default=DEFAULT_LOG,
        help=f"Path to prompt-log.jsonl (default: {DEFAULT_LOG})",
    )
    parser.add_argument(
        "--output", choices=["json", "text"], default="json",
        help="Output format (default: json)",
    )
    parser.add_argument(
        "--min-sessions", type=int, default=2,
        help="Minimum session frequency for patterns (default: 2)",
    )
    parser.add_argument(
        "--cwd", type=str, default=None,
        help="Current working directory to use for role detection (default: os.getcwd())",
    )
    parser.add_argument(
        "--semantic", action="store_true",
        help=(
            "Cluster repeated prompts by semantic intent via Claude API "
            "(requires ANTHROPIC_API_KEY; lazy-imports anthropic SDK). "
            "Catches rewordings that Jaccard misses."
        ),
    )
    args = parser.parse_args()

    result = analyze(
        args.log,
        min_sessions=args.min_sessions,
        cwd=args.cwd,
        semantic=args.semantic,
    )

    if args.output == "json":
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(format_text(result))
        sys.stdout.write("\n")


if __name__ == "__main__":
    main()
