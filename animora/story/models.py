"""Language models behind one small interface. Everything here runs on this computer, except Claude Code, which is used only when the user picks it."""
from __future__ import annotations
import ipaddress, json, re, shutil, subprocess, tempfile, urllib.error, urllib.parse, urllib.request
from ..config import settings

TIMEOUT = 900                                    # a 4B model on a laptop processor needs minutes for a long scene


class WriterError(RuntimeError):
    """Shown to the user as it is."""


def local(url: str) -> bool:
    host = urllib.parse.urlparse(url).hostname or ""
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _post(url: str, body: dict) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read(4_000_000))


def _get(url: str) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=1.5) as r:
            return json.loads(r.read(400_000))
    except (OSError, ValueError):
        return None


def clean(text: str) -> str:
    text = re.sub(r"<think>.*?(</think>|$)", "", text, flags=re.S).strip()
    return re.sub(r"^```\w*\s*\n|\n```\s*$", "", text).strip()


class Ollama:
    id = "ollama"

    def ready(self) -> tuple[bool, str]:
        if not local(settings.ollama_url):
            return False, "ANIMORA_OLLAMA_URL must point to this computer (127.0.0.1)."
        tags = _get(f"{settings.ollama_url}/api/tags")
        names = [m.get("name", "") for m in (tags or {}).get("models", [])]
        want = settings.ollama_model
        if want in names or f"{want}:latest" in names:
            return True, f"Free, private, runs on this computer ({want})."
        return False, f"Ollama is running, but this model is missing. In a terminal, run: ollama pull {want}" if tags is not None else f"Install Ollama, then run: ollama pull {want}"

    def ask(self, system: str, user: str, schema: dict | None = None, limit: int = 2500, heat: float = .8) -> str:
        if not local(settings.ollama_url):
            raise WriterError("ANIMORA_OLLAMA_URL must point to this computer (127.0.0.1).")
        body = {"model": settings.ollama_model, "stream": False, "think": False, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "options": {"temperature": heat, "repeat_penalty": 1.08, "num_predict": limit, "num_ctx": 8192}, "keep_alive": "60s"}
        if schema:
            body["format"] = schema
        try:
            return clean(_post(f"{settings.ollama_url}/api/chat", body)["message"]["content"])
        except urllib.error.HTTPError as e:
            raise WriterError(f"Ollama does not have the model {settings.ollama_model}. In a terminal, run: ollama pull {settings.ollama_model}") from e
        except (OSError, KeyError, ValueError) as e:
            raise WriterError("The local story model is not running. Start Ollama, or use the built-in outline writer.") from e


class LocalServer:
    """Any program with the common /v1/chat/completions address: LM Studio, llama.cpp's llama-server, llama-cpp-python, Jan, MLX."""
    id = "local"

    def ready(self) -> tuple[bool, str]:
        if not local(settings.llm_url):
            return False, "ANIMORA_LLM_URL must point to this computer (127.0.0.1)."
        m = _get(f"{settings.llm_url}/v1/models")
        names = [x.get("id", "") for x in (m or {}).get("data", [])]
        return (True, f"Free, private, runs on this computer ({names[0]}).") if names else (False, "Start LM Studio's local server or llama-server, then come back.")

    def ask(self, system: str, user: str, schema: dict | None = None, limit: int = 2500, heat: float = .8) -> str:
        if not local(settings.llm_url):
            raise WriterError("ANIMORA_LLM_URL must point to this computer (127.0.0.1).")
        names = [x.get("id", "") for x in (_get(f"{settings.llm_url}/v1/models") or {}).get("data", [])]
        if not names:
            raise WriterError("The local model server is not running. Start it, or use the built-in outline writer.")
        body = {"model": settings.llm_model or names[0], "max_tokens": limit, "temperature": heat, "frequency_penalty": .3, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user + "\n/no_think"}]}
        ways = [{}] if not schema else [{"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}}, {"response_format": {"type": "json_object", "schema": schema}}, {}]
        for n, extra in enumerate(ways):               # servers spell "answer in this shape" differently
            try:
                return clean(_post(f"{settings.llm_url}/v1/chat/completions", {**body, **extra})["choices"][0]["message"]["content"] or "")
            except urllib.error.HTTPError as e:
                if e.code in (400, 422, 500) and n < len(ways) - 1:
                    continue
                raise WriterError(f"The local model server refused the request (code {e.code}).") from e
            except (OSError, KeyError, IndexError, ValueError) as e:
                raise WriterError("The local model server stopped answering.") from e
        raise WriterError("The local model server gave no answer.")


class ClaudeCode:
    id = "claude"

    def ready(self) -> tuple[bool, str]:
        return shutil.which("claude") is not None, "Sends your idea to Anthropic and counts toward your Claude plan's usage. Off unless you choose it."

    def ask(self, system: str, user: str, schema: dict | None = None, limit: int = 2500, heat: float = .8) -> str:
        exe = shutil.which("claude")
        if not exe:
            raise WriterError("Claude Code was not found on this computer.")
        if schema:
            system += "\nAnswer with one JSON object of this shape and nothing else:\n" + json.dumps(schema)
        try:                                          # an empty folder and no tools: it can only answer with text
            with tempfile.TemporaryDirectory() as d:
                p = subprocess.run([exe, "-p", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--system-prompt", system, "--output-format", "text"], input=user, cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8")
        except subprocess.TimeoutExpired as e:
            raise WriterError("Claude Code took longer than five minutes.") from e
        if p.returncode or not p.stdout.strip():
            raise WriterError("Claude Code could not answer. Open it once in a terminal and check that you are signed in.")
        return clean(p.stdout)


MODELS = {m.id: m for m in (Ollama(), LocalServer(), ClaudeCode())}


def ask_json(engine: str, system: str, user: str, schema: dict, limit: int = 2500, heat: float = .8) -> dict:
    text = MODELS[engine].ask(system, user, schema, limit, heat)
    m = re.search(r"\{.*\}", text, re.S)
    try:
        out = json.loads(m[0]) if m else None
    except ValueError:
        out = None
    if not isinstance(out, dict):
        raise WriterError("The model's answer was cut off or was not in the asked form. Try again, or ask for a shorter film.")
    return out
