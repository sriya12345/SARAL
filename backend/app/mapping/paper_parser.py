"""Read a paper PDF and ask the LLM for the method's steps, in pipeline order."""
import json

import fitz  # PyMuPDF

MAX_PAPER_CHARS = 120_000  # roughly a 30-page paper; Gemini 2.0 Flash handles far more
MAX_STEPS = 12


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return "\n".join(page.get_text() for page in doc)


def build_steps_prompt(paper_text: str, lang: str = "en", max_steps: int = MAX_STEPS) -> str:
    language_rule = (
        "Write each step's name and description in Hindi (Devanagari script), "
        "keeping technical terms in English."
        if lang == "hi"
        else "Write in English."
    )
    return f"""You are reading a research paper. List the main steps of the method it proposes,
in the order data flows through them (for example: preprocessing -> model -> loss -> training -> evaluation).

Rules:
- At most {max_steps} steps. Only include steps the paper actually describes.
- "name": at most 6 words. "description": 1-2 sentences.
- "section": the section heading or number where the step is described ("" if unclear).
- "keywords": 3-6 English terms or identifiers likely to appear in the code (e.g. "attention", "lmmse", "train_loop").
- {language_rule}

Return only JSON in this shape:
{{"title": "<paper title>", "steps": [{{"id": "S1", "name": "...", "description": "...", "section": "...", "keywords": ["..."]}}]}}

Paper text:
{paper_text[:MAX_PAPER_CHARS]}"""


def extract_method_steps(paper_text: str, llm, lang: str = "en", max_steps: int = MAX_STEPS):
    """Returns (title, steps). Step ids are re-numbered S1..Sn so they are always unique."""
    if not paper_text.strip():
        raise ValueError("No text could be extracted from the PDF (is it a scanned image?)")

    reply = llm.generate_json(build_steps_prompt(paper_text, lang, max_steps))
    if isinstance(reply, list):  # model returned the bare list
        reply = {"title": "", "steps": reply}

    steps = []
    for raw in (reply.get("steps") or [])[:max_steps]:
        if not isinstance(raw, dict) or not str(raw.get("name", "")).strip():
            continue
        keywords = raw.get("keywords") or []
        if isinstance(keywords, str):
            keywords = [k.strip() for k in keywords.split(",")]
        steps.append(
            {
                "id": f"S{len(steps) + 1}",
                "name": str(raw["name"]).strip(),
                "description": str(raw.get("description", "")).strip(),
                "section": str(raw.get("section", "")).strip(),
                "keywords": [str(k).strip() for k in keywords if str(k).strip()][:6],
            }
        )
    if not steps:
        raise ValueError("Could not identify any method steps in the paper")
    return str(reply.get("title", "")).strip(), steps


def steps_for_prompt(steps) -> str:
    return json.dumps(
        [{k: s[k] for k in ("id", "name", "description", "keywords")} for s in steps],
        ensure_ascii=False,
        indent=1,
    )
