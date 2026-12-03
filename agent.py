# language: Python 3.10, file: agent.py
import os
import sys
import requests
import subprocess
import urllib.request

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

def send_message(text):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode": "Markdown"}
    requests.post(url, json=payload)

def download_file(url, filename):
    urllib.request.urlretrieve(url, filename)

def run_command(cmd):
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=True)
        return result.stdout
    except subprocess.CalledProcessError as e:
        return f"Erro ao executar comando:\n{e.stderr}"

def main():
    action = os.environ.get("ACTION_TYPE")
    payload = os.environ.get("PAYLOAD")
    
    send_message(f"🤖 Iniciando Agente RE no GitHub Actions...\nAção: `{action}`")
    
    if action == "analyze_ipa":
        # Baixa o IPA que você enviou no Telegram (armazenado temporariamente)
        send_message("📥 Baixando IPA...")
        download_file(payload, "target.ipa")
        
        send_message("📦 Descompactando IPA...")
        run_command("unzip -q target.ipa -d extracted/")
        
        # Procura o binário principal
        bin_path = run_command("find extracted/Payload -type f -perm +111 | head -n 1").strip()
        
        if not bin_path:
            send_message("❌ Binário executável não encontrado.")
            sys.exit(1)
            
        send_message(f"🔍 Binário encontrado: `{bin_path}`")
        
        # Roda strings no binário para achar pistas
        send_message("🔤 Extraindo strings (pode demorar)...")
        strings_out = run_command(f"strings '{bin_path}' | grep -i -E 'aim|player|pool|controller' | head -n 30")
        
        if strings_out:
            send_message(f"✅ Possíveis alvos encontrados:\n```\n{strings_out}\n```")
        else:
            send_message("⚠️ Nenhuma string óbvia encontrada. O binário pode estar protegido ou comprimido.")
            
    elif action == "custom_command":
        # Executa um comando Linux bruto enviado pelo Telegram
        send_message(f"💻 Rodando: `{payload}`")
        output = run_command(payload)
        # Limita o tamanho da resposta no Telegram
        send_message(f"Resultado:\n```\n{output[:4000]}\n```")

if __name__ == "__main__":
    main()
