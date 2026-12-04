# language: Python 3.10, file: agent.py
import os
import sys
import requests
import json
import time
import base64
import zipfile
import subprocess
import shutil
import re

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN") 
REPO_NAME = "Zamp007/ios-re-agent" 

GROQ_KEYS = os.environ.get("GROQ_API_KEYS", "").split(",")
GEMINI_KEYS = os.environ.get("GEMINI_API_KEYS", "").split(",")

HISTORY_FILE = "historico.json"
ARQUIVO_PENDENTE = None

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

def send_document(file_path, caption=""):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendDocument"
    try:
        with open(file_path, 'rb') as f:
            files = {'document': f}
            data = {'chat_id': CHAT_ID, 'caption': caption}
            requests.post(url, files=files, data=data, timeout=120)
    except Exception as e:
        send_message(f"❌ Erro ao enviar arquivo: {e}")

def load_history():
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return [{"role": "system", "content": "Você é um assistente especialista em engenharia reversa e análise de código. Ajude o usuário de forma técnica."}]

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
    
    for idx, key in enumerate(GROQ_KEYS):
        key = key.strip()
        if not key: continue
        try:
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            data = {"model": "openai/gpt-oss-120b", "messages": context, "temperature": 0.7}
            res = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=data, timeout=60)
            if res.status_code == 200: return res.json()["choices"][0]["message"]["content"]
            elif res.status_code == 429: continue
        except Exception as e: print(f"Erro Groq: {e}")

    for idx, key in enumerate(GEMINI_KEYS):
        key = key.strip()
        if not key: continue
        try:
            prompt = "\n".join([f"{m['role']}: {m['content']}" for m in context])
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent?key={key}"
            res = requests.post(url, headers={"Content-Type": "application/json"}, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=60)
            if res.status_code == 200: return res.json()["candidates"][0]["content"]["parts"][0]["text"]
            elif res.status_code == 429: continue
        except Exception as e: print(f"Erro Gemini: {e}")
            
    return "❌ Todas as chaves da API se esgotaram ou deram erro."

def tentar_gerar_dump(extract_dir, file_name):
    cmd_meta = f"find {extract_dir} -name 'global-metadata.dat' | head -n 1"
    meta_path = subprocess.run(cmd_meta, shell=True, capture_output=True, text=True).stdout.strip()
    
    if not meta_path:
        return None, "Não parece ser um jogo Unity IL2CPP (global-metadata.dat não encontrado)."

    cmd_bin = f"find {extract_dir} -type f -perm /111 -path '*.app/*' | head -n 1"
    bin_path = subprocess.run(cmd_bin, shell=True, capture_output=True, text=True).stdout.strip()
    
    if not bin_path:
        cmd_bin = f"find {extract_dir} -type f -printf '%s %p\n' | sort -rn | head -n 1 | awk '{{print $2}}'"
        bin_path = subprocess.run(cmd_bin, shell=True, capture_output=True, text=True).stdout.strip()

    send_message("⚙️ Jogo Unity detectado! Iniciando Il2CppDumper (isso pode levar de 2 a 5 minutos)...")

    if not os.path.exists("Il2CppDumper"): os.makedirs("Il2CppDumper")
    
    cmd_dump = f"dotnet Il2CppDumper/Il2CppDumper.dll '{bin_path}' '{meta_path}' -o dump_output"
    res_dump = subprocess.run(cmd_dump, shell=True, capture_output=True, text=True)
    
    dump_file = "dump_output/dump.cs"
    if os.path.exists(dump_file):
        return dump_file, None
    else:
        return None, f"Erro no Dumper. Log:\n{res_dump.stdout}\n{res_dump.stderr}"

def processar_arquivo(file_id, file_name):
    try:
        url_info = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getFile?file_id={file_id}"
        res = requests.get(url_info).json()
        
        if not res.get("ok") or "result" not in res:
            return None, "❌ O Telegram não permite que bots baixem arquivos maiores que 20 MB.\n\nPor favor, envie o **link direto** do arquivo no chat."
            
        file_path = res["result"]["file_path"]
        url_download = f"https://api.telegram.org/file/bot{TELEGRAM_TOKEN}/{file_path}"
        file_data = requests.get(url_download)

        temp_filename = f"temp_{file_name}"
        
        if file_name.lower().endswith((".zip", ".ipa")):
            send_message("📦 Extraindo arquivos do pacote...")
            with open(temp_filename, "wb") as f:
                f.write(file_data.content)
                
            extract_dir = "temp_extracted"
            if os.path.exists(extract_dir): shutil.rmtree(extract_dir)
                
            try:
                with zipfile.ZipFile(temp_filename, 'r') as zip_ref:
                    zip_ref.extractall(extract_dir)
            except Exception as e:
                return None, f"❌ Erro ao descompactar: {e}"
            
            dump_path, dump_error = tentar_gerar_dump(extract_dir, file_name)
            
            if dump_path:
                send_message("✅ Dump.cs gerado com sucesso! Enviando arquivo...")
                send_document(dump_path, caption=f"Dump gerado para {file_name}")
                
                os.remove(temp_filename)
                shutil.rmtree(extract_dir)
                shutil.rmtree("dump_output")
                
                return None, "Dump enviado." 
            
            send_message(f"⚠️ {dump_error}\n\nTentando análise por Strings...")
            
            cmd_strings_all = f"find {extract_dir} -type f -exec strings {{}} \\; | head -n 3000"
            strings_out = subprocess.run(cmd_strings_all, shell=True, capture_output=True, text=True).stdout
            
            os.remove(temp_filename)
            shutil.rmtree(extract_dir)
            
            return strings_out, None
                
        else:
            try:
                content = file_data.content.decode("utf-8")
                if len(content) > 20000: content = content[:20000] + "\n...[Truncado]..."
                return content, None
            except UnicodeDecodeError:
                return None, "❌ Arquivo binário. Envie como .zip ou .ipa."
                
    except Exception as e:
        return None, f"❌ Erro: {e}"

# --- FUNÇÃO ATUALIZADA: Baixar arquivo a partir de um link com bypass do Google Drive ---
def processar_link(url):
    try:
        send_message("🌐 Link detectado! Iniciando download...")
        
        session = requests.Session()
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        
        # 1. Faz o primeiro pedido (pode vir a página de aviso do Google)
        res = session.get(url, headers=headers, stream=True, timeout=120)
        
        # 2. Verifica se o Google enviou a página de aviso (HTML)
        content_type = res.headers.get("Content-Type", "")
        if "text/html" in content_type:
            send_message("⚠️ Google Drive pediu confirmação. Tentando burlar a página de aviso...")
            
            # Procura o token de confirmação no HTML da página
            html = res.text
            confirm_token = None
            
            # Padrão 1: Link com confirm=t
            match = re.search(r'confirm=([a-zA-Z0-9_\-]+)', html)
            if match: confirm_token = match.group(1)
            
            # Padrão 2: Input hidden com nome uuid
            if not confirm_token:
                match = re.search(r'name="uuid" value="([a-zA-Z0-9_\-]+)"', html)
                if match: confirm_token = match.group(1)
                
            if confirm_token:
                # Refaz o pedido adicionando o token na URL
                url = f"{url}&confirm={confirm_token}"
                res = session.get(url, headers=headers, stream=True, timeout=120)
                
                # Se ainda vier HTML, o Google bloqueou de vez
                if "text/html" in res.headers.get("Content-Type", ""):
                    return None, "❌ O Google Drive bloqueou o download automático. Tente criar um link direto usando outro serviço (como Dropbox ou um Release no GitHub)."
            else:
                return None, "❌ Não foi possível encontrar o botão de confirmação na página do Google Drive."

        # 3. Salva o arquivo
        temp_filename = "temp_link_download.ipa"
        with open(temp_filename, 'wb') as f:
            for chunk in res.iter_content(chunk_size=8192):
                f.write(chunk)
                
        # Confere se o arquivo é válido
        if os.path.getsize(temp_filename) < 10000:
            os.remove(temp_filename)
            return None, "❌ O arquivo baixado é muito pequeno (provavelmente um erro de página)."
            
        send_message("📦 Download concluído! Extraindo...")
        
        extract_dir = "temp_extracted_link"
        if os.path.exists(extract_dir): shutil.rmtree(extract_dir)
        
        try:
            with zipfile.ZipFile(temp_filename, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)
        except Exception as e:
            os.remove(temp_filename)
            return None, f"❌ Erro ao descompactar (o link não é um .ipa válido): {e}"
            
        dump_path, dump_error = tentar_gerar_dump(extract_dir, "arquivo_do_link.ipa")
        
        if dump_path:
            send_message("✅ Dump.cs gerado! Enviando arquivo...")
            send_document(dump_path, caption="Dump gerado a partir do link")
            
            os.remove(temp_filename)
            shutil.rmtree(extract_dir)
            shutil.rmtree("dump_output")
            return None, "Dump enviado."
            
        send_message(f"⚠️ {dump_error}\n\nTentando análise por Strings...")
        cmd_strings_all = f"find {extract_dir} -type f -exec strings {{}} \\; | head -n 3000"
        strings_out = subprocess.run(cmd_strings_all, shell=True, capture_output=True, text=True).stdout
        
        os.remove(temp_filename)
        shutil.rmtree(extract_dir)
        return strings_out, None
        
    except Exception as e:
        return None, f"❌ Erro ao baixar do link: {e}"

def main():
    global ARQUIVO_PENDENTE
    
    limpar_mensagens_antigas()
    send_message("🤖 **Bot Iniciado (Nível 3 - Dumper)**\nEnvie um arquivo `.ipa`, um link direto ou texto para conversar.")
    
    history = load_history()
    offset = None
    start_time = time.time()
    
    while True:
        if time.time() - start_time > 20700:
            send_message("⚠️ Limite de tempo atingido. Encerrando...")
            break
            
        updates = get_updates(offset)
        
        for update in updates.get("result", []):
            offset = update["update_id"] + 1
            message = update.get("message", {})
            user_text = ""
            
            if "text" in message:
                user_text = message["text"]
                
                if "http" in user_text and (".ipa" in user_text or "drive.google" in user_text or "dropbox" in user_text):
                    send_message("🔗 Processando link...")
                    conteudo, erro = processar_link(user_text)
                    
                    if erro == "Dump enviado.": continue
                    if erro: send_message(erro); continue
                    
                    ARQUIVO_PENDENTE = conteudo
                    send_message("✅ Arquivo do link processado!\n\n**O que você deseja fazer com ele?**")
                    continue
                
                if ARQUIVO_PENDENTE:
                    user_text = f"Instrução do usuário: {user_text}\n\nConteúdo do arquivo:\n{ARQUIVO_PENDENTE}"
                    ARQUIVO_PENDENTE = None
            
            elif "document" in message:
                file_id = message["document"]["file_id"]
                file_name = message["document"].get("file_name", "arquivo")
                legenda = message.get("caption", "").strip()
                
                send_message(f"📄 Recebi: `{file_name}`")
                conteudo, erro = processar_arquivo(file_id, file_name)
                
                if erro == "Dump enviado.": continue
                if erro: send_message(erro); continue
                
                if legenda:
                    user_text = f"Instrução do usuário: {legenda}\n\nConteúdo do arquivo '{file_name}':\n{conteudo}"
                else:
                    ARQUIVO_PENDENTE = conteudo
                    send_message(f"✅ Arquivo `{file_name}` processado e guardado!\n\n**O que você deseja fazer com ele?**")
                    continue
            
            else:
                continue
            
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
