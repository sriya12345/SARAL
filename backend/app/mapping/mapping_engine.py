"""Map paper steps to code symbols.

1. Shortlist: score every symbol against every step by shared word tokens
   (names count double), keep the top few per step. This keeps the prompt
   small for large repos.
2. Ask the LLM, once, which shortlisted symbols implement each step.
3. Validate the reply: only known ids, at most MAX_MATCHES per step.
"""
import re

from .code_parser import index_repo
from .flowchart_generator import generate_flowchart, to_mermaid
from .paper_parser import extract_method_steps, extract_text_from_pdf, steps_for_prompt
from .repo_loader import load_repo

PER_STEP = 12  # candidates per step sent to the LLM
CANDIDATE_CAP = 160  # total candidates sent to the LLM
MAX_MATCHES = 4
CONFIDENCE = ("high", "medium", "low")

_STOP = {
    "the", "and", "for", "with", "from", "into", "this", "that", "are", "use", "using", "used",
    "self", "def", "return", "init", "get", "set", "of", "to", "in", "on", "by", "is", "a", "an",
}


_SUFFIXES = ("ation", "ion", "ing", "ers", "er", "or", "ed", "es", "s")


def _stem(word: str) -> str:
    """Very light stemming so detection / detector / detect all match."""
    for suffix in _SUFFIXES:
        if len(word) - len(suffix) >= 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def tokens(text: str):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text or "")  # camelCase -> camel Case
    return {_stem(t) for t in re.split(r"[^a-zA-Z0-9]+", text.lower()) if len(t) > 1 and t not in _STOP}


def shortlist(steps, symbols, per_step=PER_STEP, cap=CANDIDATE_CAP):
    if len(symbols) <= cap:
        return list(symbols)
    sym_tokens = []
    for s in symbols:
        name = tokens(s.qualname)
        sym_tokens.append((s, name, tokens(f"{s.doc} {s.file}") - name))  # don't count a word twice
    chosen = {}
    for step in steps:
        want = tokens(" ".join([step["name"], step["description"], *step["keywords"]]))
        scored = sorted(
            ((2 * len(want & name) + len(want & rest), s) for s, name, rest in sym_tokens),
            key=lambda pair: -pair[0],
        )
        for score, s in scored[:per_step]:
            if score > 0:
                chosen.setdefault(s.id, s)
    picked = list(chosen.values())
    if len(picked) < cap:  # top up with classes/functions not yet chosen, in file order
        picked += [s for s in symbols if s.id not in chosen][: cap - len(picked)]
    return picked[:cap]


def build_mapping_prompt(steps, candidates, lang="en"):
    rows = "\n".join(
        f"{s.id} | {s.kind} | {s.qualname} | {s.file}:{s.line} | {s.signature[:100]} | {s.doc}"
        for s in candidates
    )
    reason_lang = "in Hindi (Devanagari), keeping technical terms in English" if lang == "hi" else "in English"
    return f"""Match the method steps of a research paper to the code that implements them.

Paper steps (JSON):
{steps_for_prompt(steps)}

Code symbols (id | kind | name | file:line | signature | docstring):
{rows}

Rules:
- Use only symbol ids from the list above.
- At most {MAX_MATCHES} matches per step, best first. A step may have no match; never guess.
- "confidence": "high" (clearly implements the step), "medium" (part of it), or "low" (related helper).
- "reason": at most 15 words, {reason_lang}.

Return only JSON:
{{"mappings": [{{"step_id": "S1", "matches": [{{"symbol_id": "C12", "confidence": "high", "reason": "..."}}]}}]}}"""


def clean_mappings(reply, steps, candidates):
    valid_steps = {s["id"] for s in steps}
    valid_syms = {s.id for s in candidates}
    mappings = {sid: [] for sid in valid_steps}
    entries = reply.get("mappings", []) if isinstance(reply, dict) else reply
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("step_id") not in valid_steps:
            continue
        seen = set()
        for m in entry.get("matches") or []:
            sym = m.get("symbol_id") if isinstance(m, dict) else None
            if sym not in valid_syms or sym in seen:
                continue
            seen.add(sym)
            conf = str(m.get("confidence", "low")).lower()
            mappings[entry["step_id"]].append(
                {
                    "symbol_id": sym,
                    "confidence": conf if conf in CONFIDENCE else "low",
                    "reason": str(m.get("reason", "")).strip()[:200],
                }
            )
        mappings[entry["step_id"]] = mappings[entry["step_id"]][:MAX_MATCHES]
    return mappings


def map_paper_to_code(pdf_bytes: bytes, repo: str, llm, lang: str = "en"):
    repo_id, repo_path = load_repo(repo)
    symbols, files_indexed = index_repo(repo_path)
    if not symbols:
        raise ValueError("No functions or classes found in the repository (supported: Python, notebooks, C/C++, Java, MATLAB, JS/TS)")

    title, steps = extract_method_steps(extract_text_from_pdf(pdf_bytes), llm, lang)
    candidates = shortlist(steps, symbols)
    mappings = clean_mappings(llm.generate_json(build_mapping_prompt(steps, candidates, lang)), steps, candidates)

    by_id = {s.id: s for s in candidates}
    used = {m["symbol_id"] for ms in mappings.values() for m in ms}
    used_symbols = {sid: by_id[sid].to_dict() for sid in sorted(used, key=lambda x: int(x[1:]))}

    return {
        "repo_id": repo_id,
        "repo": repo,
        "title": title,
        "steps": steps,
        "symbols": used_symbols,
        "mappings": mappings,
        "stats": {
            "files_indexed": files_indexed,
            "symbols_indexed": len(symbols),
            "candidates_sent": len(candidates),
            "steps_mapped": sum(1 for ms in mappings.values() if ms),
        },
        "flowchart": generate_flowchart(steps, mappings, used_symbols),
        "mermaid": to_mermaid(steps, mappings, used_symbols),
    }
