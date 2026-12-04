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

GROQ_KEYS = os.environ.get("GROQ_API_KEYS", "").split(",")
GEMINI_KEYS = os.environ.get("GEMINI_API_KEYS", "").split(",")

HISTORY_FILE = "historico.json"

def limpar_mensagens_antigas():
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    try:
        res = requests.get(url, timeout=10).json()
        if res.get("result"):
            ultimo_id = res["result"][-1]["update_id"]
            requests.get(f"{url}?offset={ultimo_id + 1}", timeout=10)
    except Exception as e:
        print(f"Erro ao limpar buffer: {e}")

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
        return [{"role": "system", "content": "Você é um assistente especialista em engenharia reversa e programação. Seja direto e técnico."}]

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

def ask_ai(history):
    context = history[-15:] 
    
    # 1. Groq
    for idx, key in enumerate(GROQ_KEYS):
        key = key.strip()
        if not key: continue
        try:
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            data = {"model": "openai/gpt-oss-120b", "messages": context, "temperature": 0.7}
            res = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=data, timeout=60)
            if res.status_code == 200: return res.json()["choices"][0]["message"]["content"]
            elif res.status_code == 429: print(f"Groq Chave {idx+1} esgotada (429)."); continue
        except Exception as e: print(f"Erro Groq: {e}")

    # 2. Gemini 4 Hydrogen
    for idx, key in enumerate(GEMINI_KEYS):
        key = key.strip()
        if not key: continue
        try:
            prompt = "\n".join([f"{m['role']}: {m['content']}" for m in context])
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent?key={key}"
            res = requests.post(url, headers={"Content-Type": "application/json"}, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=60)
            if res.status_code == 200: return res.json()["candidates"][0]["content"]["parts"][0]["text"]
            elif res.status_code == 429: print(f"Gemini Chave {idx+1} esgotada (429)."); continue
        except Exception as e: print(f"Erro Gemini: {e}")
            
    return "❌ Todas as chaves da API se esgotaram ou deram erro."

# --- NOVA FUNÇÃO: Baixar e processar arquivos do Telegram ---
def processar_arquivo(file_id, file_name):
    try:
        # 1. Pega o caminho do arquivo no servidor do Telegram
        url_info = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getFile?file_id={file_id}"
        res = requests.get(url_info).json()
        file_path = res["result"]["file_path"]
        
        # 2. Baixa o arquivo
        url_download = f"https://api.telegram.org/file/bot{TELEGRAM_TOKEN}/{file_path}"
        file_data = requests.get(url_download)
        
        # 3. Tenta ler como texto (para arquivos .py, .txt, .json, .md)
        try:
            content = file_data.content.decode("utf-8")
            # Limita a 20.000 caracteres para não estourar o limite da IA
            if len(content) > 20000:
                content = content[:20000] + "\n\n...[Arquivo truncado por ser muito grande]..."
            return f"Conteúdo do arquivo '{file_name}':\n\n```\n{content}\n```"
        except UnicodeDecodeError:
            return f"Recebi o arquivo '{file_name}', mas ele é binário (não é texto). Não consigo ler diretamente."
            
    except Exception as e:
        return f"❌ Erro ao processar arquivo: {e}"

def main():
    limpar_mensagens_antigas()
    send_message("🤖 **Bot Iniciado! (Nível 2)**\nAgora você pode enviar arquivos de texto/código para eu analisar. Digite /sair para encerrar.")
    
    history = load_history()
    offset = None
    start_time = time.time()
    
    while True:
        if time.time() - start_time > 20700:
            send_message("⚠️ Limite de tempo do GitHub atingido. Encerrando...")
            break
            
        updates = get_updates(offset)
        
        for update in updates.get("result", []):
            offset = update["update_id"] + 1
            message = update.get("message", {})
            
            # --- VERIFICA SE É TEXTO OU ARQUIVO ---
            user_text = ""
            if "text" in message:
                user_text = message["text"]
            elif "document" in message:
                send_message("📄 Arquivo recebido! Baixando e preparando para a IA...")
                file_id = message["document"]["file_id"]
                file_name = message["document"].get("file_name", "arquivo_sem_nome")
                
                # Lê o arquivo e transforma em texto para mandar para a IA
                file_content = processar_arquivo(file_id, file_name)
                user_text = f"Analise este arquivo:\n{file_content}"
            else:
                continue # Ignora fotos, áudios, etc (por enquanto)
            
            if user_text == "/sair":
                send_message("💾 Salvando histórico e encerrando. Até logo!")
                save_history(history)
                sys.exit(0)
                
            send_message("🧠 Analisando...")
            
            history.append({"role": "user", "content": user_text})
            ai_response = ask_ai(history)
            history.append({"role": "assistant", "content": ai_response})
            
            send_message(ai_response)
            save_history(history)

if __name__ == "__main__":
    main()
