"""One entry point for every LLM provider. Errors are shown to the user, never hidden."""
import json
import os
import httpx

PROVIDERS = {"gemini": "gemini-3.8-flash", "groq": "openai/gpt-oss-120b",
             "openai": "gpt-4o-mini", "ollama": "llama3.2"}


def resolve(settings):
    s = settings or {}
    p = (s.get("llm_provider") or "").lower().strip()
    if p not in PROVIDERS:  # old "builtin" value or nothing saved
        p = os.getenv("LLM_PROVIDER", "").lower().strip()
    if p not in PROVIDERS:
        p = next((n for n in ("gemini", "groq", "openai")
                  if s.get(f"{n}_api_key") or os.getenv(f"{n.upper()}_API_KEY")), "gemini")
    model = (s.get(f"{p}_model") or os.getenv(f"{p.upper()}_MODEL") or PROVIDERS[p]).strip()
    key = (s.get(f"{p}_api_key") or os.getenv(f"{p.upper()}_API_KEY", "")).strip()
    return p, model, key


def ask_json(prompt, settings):
    """Return (parsed_json, "provider:model"). Raises RuntimeError with the real reason."""
    p, model, key = resolve(settings)
    if p != "ollama" and not key:
        raise RuntimeError(f"No {p} API key saved. Open Settings, paste your key and press Save.")
    try:
        with httpx.Client(timeout=120.0) as client:
            if p == "gemini":
                r = client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": key},
                    json={"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json"}})
            elif p == "ollama":
                base = (settings.get("ollama_url") or "http://localhost:11434").rstrip("/")
                r = client.post(f"{base}/api/generate",
                                json={"model": model, "prompt": prompt, "format": "json", "stream": False})
            else:
                base = "https://api.groq.com/openai/v1" if p == "groq" else "https://api.openai.com/v1"
                r = client.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}"},
                                json={"model": model, "response_format": {"type": "json_object"},
                                      "messages": [{"role": "user", "content": prompt}]})
        if r.status_code != 200:
            raise RuntimeError(f"{p} error {r.status_code}: {r.text[:300]}")
        d = r.json()
        if p == "gemini":
            text = "".join(x.get("text", "") for x in d["candidates"][0]["content"]["parts"])
        elif p == "ollama":
            text = d["response"]
        else:
            text = d["choices"][0]["message"]["content"]
        return json.loads(text[text.find("{"): text.rfind("}") + 1]), f"{p}:{model}"
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Could not reach {p}: {exc}") from exc
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"{p} returned an unreadable answer. Try again or change the model.") from exc
