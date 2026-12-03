# language: Python 3.10, file: agent.py
import os
import sys
import requests
import subprocess
import urllib.request
import json

# Configurações do Telegram
TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

# Configurações da IA (DeepSeek/OpenAI)
LLM_API_KEY = os.environ.get("LLM_API_KEY") 
LLM_URL = "https://api.deepseek.com/v1/chat/completions" # Ou OpenAI

def send_message(text):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text[:4000], "parse_mode": "Markdown"}
    requests.post(url, json=payload)

def run_command(cmd):
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=True)
        return result.stdout
    except subprocess.CalledProcessError as e:
        return f"Erro:\n{e.stderr}"

def ask_ai(prompt):
    if not LLM_API_KEY:
        return "Chave da IA não configurada."
    headers = {"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"}
    data = {
        "model": "deepseek-coder",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1
    }
    try:
        response = requests.post(LLM_URL, headers=headers, json=data)
        return response.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"Erro na IA: {e}"

def main():
    action = os.environ.get("ACTION_TYPE")
    payload = os.environ.get("PAYLOAD")
    
    send_message(f"🤖 Agente Iniciado.\nAção: `{action}`")
    
    if action == "analyze_ipa":
        send_message("📥 Baixando IPA...")
        urllib.request.urlretrieve(payload, "target.ipa")
        
        send_message("📦 Extraindo...")
        run_command("unzip -q target.ipa -d extracted/")
        
        # Pega as strings do binário principal
        bin_path = run_command("find extracted/Payload -type f -perm +111 | head -n 1").strip()
        strings_out = run_command(f"strings '{bin_path}' | head -n 500")
        
        send_message("🧠 Enviando dados para a IA analisar...")
        prompt = f"""
        Analise estas strings extraídas de um binário iOS (Unity/IL2CPP).
        Procure por classes relacionadas a mira, física ou controle do jogador (ex: AimController, Player, LineRenderer).
        Me devolva o nome das classes e o que você acha que elas fazem.
        
        Strings: {strings_out}
        """
        ai_response = ask_ai(prompt)
        send_message(f"🤖 **Análise da IA:**\n\n{ai_response}")

    elif action == "custom_command":
        send_message(f"💻 Rodando: `{payload}`")
        output = run_command(payload)
        send_message(f"```\n{output[:3000]}\n```")

if __name__ == "__main__":
    main()
