"""LLM service for transcript refinement and personality features.

Runtime decision: uses a local model via transformers (Qwen3 0.6B instruct or similar
small model) by default. Falls back to no-op if unavailable. Optionally supports an
API key for external providers.
"""
import os

_pipeline = None
_provider = None


def _get_provider():
    global _pipeline, _provider
    if _provider is not None:
        return _provider

    api_key = os.environ.get("CADENCE_LLM_API_KEY", "")
    api_url = os.environ.get("CADENCE_LLM_API_URL", "")

    if api_key and api_url:
        _provider = "api"
        return _provider

    try:
        from transformers import pipeline as hf_pipeline
        _pipeline = hf_pipeline(
            "text-generation",
            model="Qwen/Qwen2.5-0.5B-Instruct",
            device_map="auto",
            max_new_tokens=1024,
        )
        _provider = "local"
        print("LLM service: loaded Qwen2.5-0.5B-Instruct (local)")
        return _provider
    except Exception as e:
        print(f"LLM service: no local model available ({e}). LLM features disabled.")
        _provider = "none"
        return _provider


def _call_llm(system_prompt: str, user_prompt: str) -> str:
    provider = _get_provider()

    if provider == "local" and _pipeline:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        result = _pipeline(messages, max_new_tokens=1024)
        generated = result[0]["generated_text"]
        if isinstance(generated, list):
            for msg in reversed(generated):
                if msg.get("role") == "assistant":
                    return msg["content"].strip()
        return str(generated).strip()

    elif provider == "api":
        import json
        from urllib.request import Request, urlopen
        api_key = os.environ["CADENCE_LLM_API_KEY"]
        api_url = os.environ["CADENCE_LLM_API_URL"]
        body = json.dumps({
            "model": os.environ.get("CADENCE_LLM_MODEL", "gpt-4o-mini"),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": 1024,
        }).encode()
        req = Request(api_url, data=body, headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        })
        resp = urlopen(req, timeout=30)
        data = json.loads(resp.read())
        return data["choices"][0]["message"]["content"].strip()

    return user_prompt


def is_available() -> bool:
    return _get_provider() != "none"


def refine_transcript(raw_text: str) -> str:
    """Clean filler words, fix punctuation, without rephrasing meaning."""
    system = (
        "You are a transcript editor. Clean up the following spoken transcript: "
        "remove filler words (um, uh, like, you know), fix punctuation and capitalization, "
        "remove false starts and self-corrections. Do NOT rephrase, add, or remove any ideas. "
        "Preserve every meaningful word and the speaker's intent exactly. "
        "Return only the cleaned text, nothing else."
    )
    return _call_llm(system, raw_text)


def rewrite_as_persona(text: str, personality: str) -> str:
    """Rewrite text in the voice of a persona, preserving every idea."""
    system = (
        f"You are playing a character with this personality: {personality}\n\n"
        "Rewrite the following text in this character's voice and style. "
        "Preserve every single idea and fact — do not add or remove meaning. "
        "Only change the tone, word choice, and delivery to match the personality. "
        "Return only the rewritten text, nothing else."
    )
    return _call_llm(system, text)


def compose_as_persona(personality: str, context: str = "") -> str:
    """Generate a fresh line in-character."""
    system = (
        f"You are playing a character with this personality: {personality}\n\n"
        "Generate a single short line (1-2 sentences) that this character would naturally say. "
        "It should feel in-character and conversational. "
        "Return only the line, nothing else."
    )
    prompt = context if context else "Say something in character."
    return _call_llm(system, prompt)
