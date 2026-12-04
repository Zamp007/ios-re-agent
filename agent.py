# language: Python 3.10, file: agent.py
import os
import sys
import requests
import json
import time
import base64

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN") 
REPO_NAME = "Zamp007/ios-re-agent" 

# Lendo as chaves separadas por vírgula e transformando em listas
GROQ_KEYS = os.environ.get("GROQ_API_KEYS", "").split(",")
GEMINI_KEYS = os.environ.get("GEMINI_API_KEYS", "").split(",")

HISTORY_FILE = "historico.json"

def get_updates(offset=None):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    try:
        r = requests.get(url, params={"timeout": 30, "offset": offset}, timeout=40)
        return r.json()
    except:
        return {"result": []}

def send_message(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": CHAT_ID, "text": text[:4000], "parse_mode": "Markdown"}, timeout=10)
    except Exception as e:
        print(f"Erro msg: {e}")

def load_history():
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return [{"role": "system", "content": "Você é um assistente especialista em engenharia reversa e programação."}]

def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=4)
    
    if not GITHUB_TOKEN: return
    url = f"https://api.github.com/repos/{REPO_NAME}/contents/{HISTORY_FILE}"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}
    r = requests.get(url, headers=headers)
    sha = r.json().get("sha") if r.status_code == 200 else None
    content_encoded = base64.b64encode(json.dumps(history, ensure_ascii=False).encode("utf-8")).decode("utf-8")
    data = {"message": "🤖 Atualizando histórico", "content": content_encoded, "branch": "main"}
    if sha: data["sha"] = sha
    requests.put(url, headers=headers, json=data)

# --- O Cérebro com POOL DE CHAVES ---
def ask_ai(history):
    context = history[-15:] # Pega as últimas 15 mensagens
    
    # 1. Tenta o Groq com todas as chaves disponíveis
    for idx, key in enumerate(GROQ_KEYS):
        key = key.strip() # Remove espaços acidentais
        if not key: continue
        try:
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            data = {"model": "openai/gpt-oss-120b", "messages": context, "temperature": 0.7}
            res = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=data, timeout=60)
            
            if res.status_code == 200:
                return res.json()["choices"][0]["message"]["content"]
            elif res.status_code == 429: # Rate Limit (esgotou)
                print(f"Groq Chave {idx+1} esgotada (429). Pulando para a próxima...")
                continue # Vai para a próxima chave do loop
        except Exception as e:
            print(f"Erro Groq Chave {idx+1}: {e}")

    # 2. Se o Groq todo falhar, tenta o Gemini
    for idx, key in enumerate(GEMINI_KEYS):
        key = key.strip()
        if not key: continue
        try:
            prompt = "\n".join([f"{m['role']}: {m['content']}" for m in context])
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={key}"
            res = requests.post(url, headers={"Content-Type": "application/json"}, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=60)
            
            if res.status_code == 200:
                return res.json()["candidates"][0]["content"]["parts"][0]["text"]
            elif res.status_code == 429:
                print(f"Gemini Chave {idx+1} esgotada (429). Pulando para a próxima...")
                continue
        except Exception as e:
            print(f"Erro Gemini Chave {idx+1}: {e}")
            
    return "❌ Todas as chaves da API se esgotaram ou deram erro. Tente novamente mais tarde."

# --- Loop Principal ---
def main():
    send_message("🤖 **Bot Iniciado!**\nSistema de Pool ativado. Digite /sair para encerrar.")
    history = load_history()
    offset = None
    start_time = time.time()
    
    while True:
        if time.time() - start_time > 20700:
            send_message("⚠️ Limite de tempo. Encerrando e salvando...")
            break
            
        updates = get_updates(offset)
        for update in updates.get("result", []):
            offset = update["update_id"] + 1
            if "message" not in update or "text" not in update["message"]: continue
                
            user_text = update["message"]["text"]
            if user_text == "/sair":
                send_message("💾 Salvando e encerrando. Até logo!")
                save_history(history)
                sys.exit(0)
                
            send_message("🧠 Pensando...")
            history.append({"role": "user", "content": user_text})
            ai_response = ask_ai(history)
            history.append({"role": "assistant", "content": ai_response})
            send_message(ai_response)
            save_history(history)

if __name__ == "__main__":
    main()
