# language: Python 3.10, file: agent.py
import os
import sys
import requests
import subprocess
import json

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

# Chaves de API
GROQ_KEY = os.environ.get("GROQ_API_KEY")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")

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

# O Cérebro Híbrido (Groq + Gemini Fallback)
def ask_ai(prompt):
    send_message("🧠 Consultando IA (Sistema de Fallback)...")
    
    # Tentativa 1: Groq (Rápido)
    if GROQ_KEY:
        try:
            headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
            data = {
                "model": "openai/gpt-oss-120b", 
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1
            }
            res = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=data, timeout=60)
            if res.status_code == 200:
                return res.json()["choices"][0]["message"]["content"]
            else:
                print(f"Groq falhou ({res.status_code}). Tentando Gemini...")
        except Exception as e:
            print(f"Erro no Groq: {e}")

    # Tentativa 2: Google Gemini (Plano B)
    if GEMINI_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_KEY}"
            headers = {"Content-Type": "application/json"}
            data = {"contents": [{"parts": [{"text": prompt}]}]}
            res = requests.post(url, headers=headers, json=data, timeout=60)
            if res.status_code == 200:
                return res.json()["candidates"][0]["content"]["parts"][0]["text"]
            else:
                return f"❌ Erro no Gemini ({res.status_code}): {res.text}"
        except Exception as e:
            return f"❌ Falha na conexão com Gemini: {e}"

    return "❌ Nenhuma chave de IA (Groq ou Gemini) configurada corretamente."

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
        
        # Pega o binário executável principal do jogo
        bin_path = run_command("find extracted/Payload -type f -perm /111 -path '*.app/*' | head -n 1").strip()
        
        if not bin_path:
            send_message("❌ Binário executável principal não encontrado.")
            sys.exit(1)
            
        send_message(f"🔍 Binário: `{bin_path}`")
        
        send_message("🔤 Extraindo strings...")
        strings_out = run_command(f"strings '{bin_path}' | head -n 1000")
        
        prompt = f"Você é um engenheiro reverso especialista em iOS. Analise as strings abaixo e liste as classes que parecem controlar jogador, mira (aim) ou física. Ignore strings genéricas:\n\n{strings_out}"
        ai_response = ask_ai(prompt)
        send_message(f"🤖 **Análise do IPA:**\n\n{ai_response}")

    elif action == "custom_command":
        output = run_command(payload)
        send_message(f"```\n{output[:3000]}\n```")

if __name__ == "__main__":
    main()
