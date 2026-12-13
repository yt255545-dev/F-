import json, os, re, shutil, subprocess, time, requests
from config import MODELS

SYSTEM = open("prompt.txt", encoding="utf-8").read()
TEMP = {"writer": 0.8}
_dead, _ready, _server = set(), {}, []

def _gemini(prompt, as_json):
    model = os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"
    body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"parts": [{"text": prompt}]}]}
    if as_json:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=300)
    r.raise_for_status()
    return "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])

def _openrouter(prompt, as_json):
    r = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"]},
        json={"model": os.getenv("OPENROUTER_MODEL") or "openrouter/free",
              "messages": [{"role": "system", "content": SYSTEM},
                           {"role": "user", "content": prompt}]}, timeout=300)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

def _serve():
    if _server:
        return
    if not shutil.which("ollama"):
        subprocess.run("curl -fsSL https://ollama.com/install.sh | sh", shell=True, check=True)
    env = dict(os.environ, OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_KEEP_ALIVE="10m")
    subprocess.Popen(["ollama", "serve"], env=env,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            requests.get("http://127.0.0.1:11434", timeout=2)
            break
        except Exception:
            time.sleep(2)
    _server.append(1)

def _model(role):
    """First model in the role's list that can be downloaded."""
    if role not in _ready:
        custom = os.getenv("LOCAL_" + role.upper())
        for m in ([custom] if custom else []) + MODELS[role]:
            if subprocess.run(["ollama", "pull", m]).returncode == 0:
                _ready[role] = m
                break
        else:
            raise RuntimeError("no local model could be downloaded for " + role)
    return _ready[role]

def _local(role, prompt, as_json):
    _serve()
    body = {"model": _model(role), "stream": False,
            "options": {"num_ctx": 8192, "temperature": TEMP.get(role, 0.2),
                        "repeat_penalty": 1.1 if role == "writer" else 1.0},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": prompt}]}
    if as_json:
        body["format"] = "json"
    r = requests.post("http://127.0.0.1:11434/api/chat", json=body, timeout=3600)
    r.raise_for_status()
    return r.json()["message"]["content"]

def ask(role, prompt, as_json=False):
    """API first when keys exist and work, otherwise the local model made for this role."""
    if os.getenv("LLM_MODE") != "local":
        for name, key, fn in (("gemini", "GEMINI_API_KEY", _gemini),
                              ("openrouter", "OPENROUTER_API_KEY", _openrouter)):
            if name in _dead or not os.getenv(key):
                continue
            for _ in range(2):
                try:
                    out = (fn(prompt, as_json) or "").strip()
                    if out:
                        return out
                except Exception as e:
                    code = getattr(getattr(e, "response", None), "status_code", None)
                    print(f"{name} failed: {code or type(e).__name__}")
                    if code in (400, 401, 402, 403, 404):
                        break
                    time.sleep(30)
            _dead.add(name)
    print(f"[{role}] local model")
    return _local(role, prompt, as_json).strip()

def ask_json(role, prompt):
    for _ in range(2):
        try:
            return json.loads(re.search(r"\{.*\}", ask(role, prompt, True), re.S).group())
        except Exception:
            pass
    return {}
