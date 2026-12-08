"""API for paper-to-code mapping.

POST /api/mapping/map      paper PDF + GitHub repo URL -> steps, mapping, flowchart
GET  /api/mapping/snippet  source lines of one mapped symbol
"""
import os
from typing import Optional

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.auth.google_auth import get_current_user_optional
from app.mapping.code_parser import read_source_lines
from app.mapping.llm import GeminiClient
from app.mapping.mapping_engine import map_paper_to_code
from app.mapping.repo_loader import get_repo_path, resolve_inside
from app.routes.api_keys import api_keys_storage

load_dotenv()
router = APIRouter()

MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_SNIPPET_LINES = 200


def _gemini_key() -> str:
    """A key entered in the SARAL UI wins; otherwise GEMINI_API_KEY(_1, _2...) from .env.
    Read directly rather than via get_api_keys(), whose key check calls the
    retired gemini-2.0-flash model and so rejects every key."""
    key = api_keys_storage.get("gemini_key") or os.getenv("GEMINI_API_KEY_1") or os.getenv("GEMINI_API_KEY")
    if not key:
        raise HTTPException(status_code=401, detail="No Gemini API key: add GEMINI_API_KEY to backend/.env")
    return key


@router.post("/map")
async def map_paper(
    paper: UploadFile = File(...),
    repo_url: str = Form(...),
    lang: str = Form("en"),
    current_user: Optional[dict] = Depends(get_current_user_optional),
):
    if not (paper.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Upload the paper as a PDF")
    pdf_bytes = await paper.read()
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=400, detail="PDF is larger than 25 MB")
    if lang not in ("en", "hi"):
        raise HTTPException(status_code=400, detail="lang must be 'en' or 'hi'")

    llm = GeminiClient(_gemini_key())
    try:
        return await run_in_threadpool(map_paper_to_code, pdf_bytes, repo_url, llm, lang)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/snippet")
async def get_snippet(repo_id: str, file: str, start: int, end: int):
    try:
        path = resolve_inside(get_repo_path(repo_id), file)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    lines = read_source_lines(path)
    start = max(1, start)
    end = min(len(lines), end, start + MAX_SNIPPET_LINES - 1)
    return {"file": file, "start": start, "end": end, "code": "\n".join(lines[start - 1 : end])}
