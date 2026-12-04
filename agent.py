# language: Python 3.10, file: agent.py
import os
import sys
import requests
import json
import time
import base64
import subprocess

# Configurações do Telegram e GitHub
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN") # Token para salvar o histórico
REPO_NAME = "Zamp007/ios-re-agent" # Coloque seu usuário/repositório aqui
GROQ_KEY = os.environ.get("GROQ_API_KEY")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")

HISTORY_FILE = "historico.json"

# --- Funções do Telegram ---
def get_updates(offset=None):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    params = {"timeout": 30, "offset": offset}
    try:
        r = requests.get(url, params=params, timeout=40)
        return r.json()
    except:
        return {"result": []}

def send_message(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text[:4000], "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Erro ao enviar mensagem: {e}")

# --- Funções do GitHub (Backup) ---
def load_history():
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return []

def save_history(history):
    # 1. Salva no arquivo local
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=4)
    
    # 2. Faz o commit de volta para o GitHub via API
    if not GITHUB_TOKEN: return
    url = f"https://api.github.com/repos/{REPO_NAME}/contents/{HISTORY_FILE}"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}
    
    # Pega o SHA atual do arquivo (obrigatório para atualizar)
    r = requests.get(url, headers=headers)
    sha = r.json().get("sha") if r.status_code == 200 else None
    
    content_encoded = base64.b64encode(json.dumps(history, ensure_ascii=False).encode("utf-8")).decode("utf-8")
    data = {"message": "🤖 Atualizando histórico de conversa", "content": content_encoded, "branch": "main"}
    if sha: data["sha"] = sha
    
    requests.put(url, headers=headers, json=data)

# --- Inteligência Artificial (Groq + Gemini) ---
def ask_ai(history):
    # Mantém apenas as últimas 10 mensagens para não estourar o limite de tokens
    context = history[-10:] 
    
    if GROQ_KEY:
        try:
            headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
            data = {"model": "openai/gpt-oss-120b", "messages": context, "temperature": 0.7}
            res = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=data, timeout=60)
            if res.status_code == 200:
                return res.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"Erro Groq: {e}")

    if GEMINI_KEY:
        try:
            # Gemini usa um formato diferente, então convertemos o histórico
            prompt = "\n".join([f"{m['role']}: {m['content']}" for m in context])
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
            res = requests.post(url, headers={"Content-Type": "application/json"}, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=60)
            if res.status_code == 200:
                return res.json()["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            print(f"Erro Gemini: {e}")
            
    return "❌ Falha em todos os provedores de IA."

# --- Loop Principal ---
def main():
    send_message("🤖 **Bot Iniciado!**\nEstou ouvindo. Digite /sair para encerrar e salvar.")
    
    history = load_history()
    # Adiciona uma instrução de sistema para a IA saber o papel dela
    if not history:
        history.append({"role": "system", "content": "Você é um assistente especialista em engenharia reversa, hacking ético e programação."})

    offset = None
    start_time = time.time()
    
    while True:
        # Limite de segurança: 5h45m (Para não dar timeout no GitHub de 6h)
        if time.time() - start_time > 20700:
            send_message("⚠️ Limite de tempo do GitHub atingido. Encerrando e salvando...")
            break
            
        updates = get_updates(offset)
        
        for update in updates.get("result", []):
            offset = update["update_id"] + 1
            
            if "message" not in update or "text" not in update["message"]:
                continue
                
            user_text = update["message"]["text"]
            
            if user_text == "/sair":
                send_message("💾 Salvando histórico e encerrando o bot. Até logo!")
                save_history(history)
                sys.exit(0)
                
            send_message("🧠 Pensando...")
            
            # Adiciona a mensagem do usuário
            history.append({"role": "user", "content": user_text})
            
            # Pede a resposta para a IA
            ai_response = ask_ai(history)
            
            # Adiciona a resposta da IA ao histórico
            history.append({"role": "assistant", "content": ai_response})
            
            send_message(ai_response)
            
            # Salva o histórico a cada mensagem (garantia contra quedas)
            save_history(history)

if __name__ == "__main__":
    main()
