# language: Python 3.10, file: agent.py
import os
import sys
import requests
import subprocess
import json
import time

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

# Configuração para o Groq (Gratuito)
LLM_API_KEY = os.environ.get("GROQ_API_KEY") 
LLM_URL = "https://api.groq.com/openai/v1/chat/completions"

def send_message(text):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text[:4000], "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Erro ao enviar mensagem: {e}")

def download_file(url, filename):
    headers = {'User-Agent': 'Mozilla/5.0', 'Accept': '*/*'}
    try:
        send_message("⏳ Conectando para baixar o arquivo...")
        with requests.get(url, headers=headers, stream=True, timeout=120, allow_redirects=True) as r:
            r.raise_for_status()
            total_size = int(r.headers.get('content-length', 0))
            if total_size > 0:
                send_message(f"📦 Tamanho: {total_size / (1024*1024):.2f} MB")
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
        return "❌ Chave da IA (GROQ_API_KEY) não encontrada no ambiente do GitHub."
    
    headers = {"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"}
    data = {
        # Modelo do Groq configurado aqui
        "model": "llama-3.3-70b-versatile", 
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1
    }
    try:
        send_message("🧠 Pensando...")
        response = requests.post(LLM_URL, headers=headers, json=data, timeout=60)
        
        # Se a API der erro (chave inválida, etc), avisa no telegram
        if response.status_code != 200:
            return f"❌ Erro na API ({response.status_code}):\n{response.text}"
            
        return response.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"❌ Falha na conexão com a IA: {e}"

def main():
    action = os.environ.get("ACTION_TYPE")
    payload = os.environ.get("PAYLOAD")
    
    send_message(f"🤖 Agente Iniciado.\nAção: `{action}`")
    
    if action == "ask_ai":
        resposta = ask_ai(payload)
        send_message(f"🤖 **Resposta da IA:**\n\n{resposta}")

    elif action == "analyze_ipa":
        send_message("📥 Iniciando processo do IPA...")
        if not download_file(payload, "target.ipa"):
            sys.exit(1)
        
        send_message("📦 Extraindo (unzip)...")
        run_command("unzip -q target.ipa -d extracted/")
        
        # Procura o executável principal dentro da pasta .app (ignora frameworks)
        bin_path = run_command("find extracted/Payload -type f -perm /111 -path '*.app/*' | head -n 1").strip()
        
        if not bin_path:
            send_message("❌ Binário executável principal não encontrado.")
            sys.exit(1)
            
        send_message(f"🔍 Binário: `{bin_path}`")
        
        send_message("🔤 Extraindo strings (pode demorar)...")
        # Pega 1500 strings para a IA ter mais contexto
        strings_out = run_command(f"strings '{bin_path}' | head -n 1500")
        
        prompt = f"Analise estas strings de um app iOS. Encontre classes relacionadas a mira (aim), jogador (player) ou controle. Liste o que encontrar:\n\n{strings_out}"
        ai_response = ask_ai(prompt)
        send_message(f"🤖 **Análise do IPA:**\n\n{ai_response}")

    elif action == "custom_command":
        output = run_command(payload)
        send_message(f"```\n{output[:3000]}\n```")

if __name__ == "__main__":
    main()
