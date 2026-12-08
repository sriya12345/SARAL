"""Thin wrapper around Gemini that returns parsed JSON.

Kept behind a small interface (anything with `generate_json(prompt)`) so the
mapping pipeline can be tested offline with a fake client.
"""
import json
import os
import re

# "-latest" aliases so a model retirement doesn't break the feature
# (gemini-2.0-flash, which the rest of SARAL uses, has been retired).
# Lite: a full run takes ~20 s on the DDPM paper. Set SARAL_GEMINI_MODEL=gemini-flash-latest
# for finer-grained steps (slower, and a lower free-tier daily quota).
MODEL_NAME = os.getenv("SARAL_GEMINI_MODEL", "gemini-flash-lite-latest")
REQUEST_TIMEOUT_S = 120


class GeminiClient:
    def __init__(self, api_key: str, model_name: str = MODEL_NAME):
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        self._model = genai.GenerativeModel(model_name)

    def _generate(self, prompt: str, config: dict):
        from google.api_core import exceptions as gexc

        try:
            return self._model.generate_content(
                prompt, generation_config=config, request_options={"timeout": REQUEST_TIMEOUT_S}
            )
        except gexc.ResourceExhausted as e:
            raise RuntimeError("Gemini quota exceeded for this API key; try again later or use another key") from e
        except gexc.GoogleAPIError as e:
            raise RuntimeError(f"Gemini request failed: {e}") from e

    def generate_json(self, prompt: str, attempts: int = 2):
        config = {"temperature": 0.2, "response_mime_type": "application/json"}
        for attempt in range(attempts):
            try:
                response = self._generate(prompt, config)
            except TypeError:
                # Older google-generativeai versions don't know response_mime_type
                config = {"temperature": 0.2}
                response = self._generate(prompt, config)
            try:
                return parse_json(response.text)
            except ValueError:  # includes json.JSONDecodeError: the model occasionally emits broken JSON
                if attempt == attempts - 1:
                    raise RuntimeError("The AI model returned an unreadable answer twice; please try again")


def parse_json(text: str):
    """Parse JSON from an LLM reply, tolerating ```json fences and extra prose."""
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    if not starts:
        raise ValueError("LLM reply contained no JSON")
    start = min(starts)
    end = max(text.rfind("}"), text.rfind("]"))
    return json.loads(text[start : end + 1])
