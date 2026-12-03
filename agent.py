# language: Python 3.10, file: agent.py
import os
import sys
import requests
import subprocess
import json
import time

# Configurações do Telegram
TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
LLM_API_KEY = os.environ.get("LLM_API_KEY") 
LLM_URL = "https://api.deepseek.com/v1/chat/completions"

def send_message(text):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text[:4000], "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Erro ao enviar mensagem: {e}")

def download_file(url, filename):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'Accept': '*/*'
    }
    try:
        send_message("⏳ Conectando ao servidor para baixar o arquivo...")
        with requests.get(url, headers=headers, stream=True, timeout=120, allow_redirects=True) as r:
            r.raise_for_status()
            total_size = int(r.headers.get('content-length', 0))
            if total_size > 0:
                send_message(f"📦 Tamanho do arquivo: {total_size / (1024*1024):.2f} MB")
            
            with open(filename, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
        return True
    except Exception as e:
        send_message(f"❌ Erro no download: {str(e)}")
        return False

def run_command(cmd):
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=True)
        return result.stdout
    except subprocess.CalledProcessError as e:
        return f"Erro:\n{e.stderr}"

def ask_ai(prompt):
    if not LLM_API_KEY:
        return "Chave da IA (LLM_API_KEY) não configurada nos Secrets."
    headers = {"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"}
    data = {
        "model": "deepseek-chat",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1
    }
    try:
        response = requests.post(LLM_URL, headers=headers, json=data, timeout=60)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"Erro na IA: {e}"

def main():
    action = os.environ.get("ACTION_TYPE")
    payload = os.environ.get("PAYLOAD")
    
    send_message(f"🤖 Agente Iniciado.\nAção: `{action}`")
    
    if action == "analyze_ipa":
        send_message("📥 Iniciando processo do IPA...")
        if not download_file(payload, "target.ipa"):
            sys.exit(1)
        
        send_message("📦 Extraindo arquivos (unzip)...")
        run_command("unzip -q target.ipa -d extracted/")
        
        bin_path = run_command("find extracted/Payload -type f -perm /111 | head -n 1").strip()
        
        if not bin_path:
            send_message("❌ Binário executável não encontrado.")
            sys.exit(1)
            
        send_message(f"🔍 Binário encontrado: `{bin_path}`")
        
        send_message("🔤 Extraindo strings (pode demorar)...")
        strings_out = run_command(f"strings '{bin_path}' | head -n 500")
        
        send_message("🧠 Enviando dados para a IA analisar...")
        prompt = f"Analise estas strings de um binário iOS e encontre classes de mira/controle:\n\n{strings_out}"
        ai_response = ask_ai(prompt)
        send_message(f"🤖 **Análise da IA:**\n\n{ai_response}")

    elif action == "custom_command":
        send_message(f"💻 Rodando: `{payload}`")
        output = run_command(payload)
        send_message(f"```\n{output[:3000]}\n```")

if __name__ == "__main__":
    main()
