"""Integração Gemini via HTTP; a chave fica apenas no servidor."""
import os
import json
import urllib.request
import urllib.error
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))
BASE = "https://generativelanguage.googleapis.com/v1beta"

class AIError(Exception):
    pass

def has_key():
    return bool(os.getenv("GEMINI_API_KEY", "").strip())

def request(path, payload=None):
    key = os.getenv("GEMINI_API_KEY", "").strip()
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
    req = urllib.request.Request(BASE + path, headers=headers,
        data=json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code in (401,403): msg = "Chave inválida ou sem permissão. Confira o arquivo .env e o Google AI Studio."
        elif exc.code == 429: msg = "Limite de uso da API atingido. Confira a cota e o faturamento no Google AI Studio."
        elif exc.code == 404: msg = "Modelo indisponível para esta chave. Ajuste GEMINI_MODEL no .env."
        else: msg = f"O serviço Gemini retornou um erro HTTP {exc.code}. Tente novamente."
        raise AIError(msg) from None
    except TimeoutError:
        raise AIError("Tempo limite do Gemini atingido.") from None
    except (OSError, ValueError):
        raise AIError("Não foi possível acessar o Gemini. Confira a conexão e tente novamente.") from None

def model_name():
    custom = os.getenv("GEMINI_MODEL", "").strip()
    if custom and custom.lower() != "auto":
        return custom.removeprefix("models/")
    # Descobre os modelos de texto que a própria API oferece à chave.
    data = request("/models?pageSize=100")
    models = [m["name"].removeprefix("models/") for m in data.get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
        and m.get("name","").startswith("models/gemini-")
        and not any(x in m["name"] for x in ("image", "audio", "tts", "live", "robotics", "embedding", "preview"))]
    preferences = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen", "gemini-2.5-flash", "gemini-flash-latest"]
    for name in preferences:
        if name in models: return name
    flash = sorted([m for m in models if "flash" in m], reverse=True)
    if flash: return flash[0]
    if models: return sorted(models, reverse=True)[0]
    raise AIError("Nenhum modelo Gemini de texto disponível. Defina GEMINI_MODEL no .env.")

def ask_json(instruction, content):
    if not has_key(): raise AIError("Configure a chave Gemini primeiro.")
    model = model_name()
    # Não coloca a chave na URL e não a devolve ao navegador.
    from urllib.parse import quote
    result = request("/models/" + quote(model, safe="-._") + ":generateContent", {
        "systemInstruction": {"parts": [{"text": instruction}]},
        "contents": [{"role":"user","parts":[{"text":json.dumps(content,ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType":"application/json"}
    })
    try:
        parts = result["candidates"][0]["content"]["parts"]
        data = json.loads("".join(p.get("text","") for p in parts if not p.get("thought")))
        if not isinstance(data,dict): raise ValueError()
        return data, result.get("modelVersion", model)
    except (KeyError, IndexError, TypeError, ValueError):
        raise AIError("O Gemini não retornou uma resposta utilizável. Tente novamente.") from None
