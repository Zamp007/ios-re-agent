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

# --- FUNÇÕES DE ENGENHARIA REVERSA ---

def tentar_gerar_dump(extract_dir, file_name):
    cmd_meta = f"find {extract_dir} -name 'global-metadata.dat' | head -n 1"
    meta_path = subprocess.run(cmd_meta, shell=True, capture_output=True, text=True).stdout.strip()
    
    if not meta_path:
        return None, "Não parece ser um jogo Unity IL2CPP."

    cmd_bin = f"find {extract_dir} -type f -perm /111 -path '*.app/*' | head -n 1"
    bin_path = subprocess.run(cmd_bin, shell=True, capture_output=True, text=True).stdout.strip()
    
    if not bin_path:
        cmd_bin = f"find {extract_dir} -type f -printf '%s %p\n' | sort -rn | head -n 1 | awk '{{print $2}}'"
        bin_path = subprocess.run(cmd_bin, shell=True, capture_output=True, text=True).stdout.strip()

    out_dir = os.path.abspath("dump_output")
    if not os.path.exists(out_dir): os.makedirs(out_dir)

    send_message("⚙️ Jogo Unity detectado! Iniciando Il2CppDumper...")
    cmd_dump = f"yes '' | dotnet Il2CppDumper/Il2CppDumper.dll '{bin_path}' '{meta_path}' '{out_dir}'"
    subprocess.run(cmd_dump, shell=True, capture_output=True, text=True)
    
    dump_file = os.path.join(out_dir, "dump.cs")
    if os.path.exists(dump_file):
        return dump_file, None
    else:
        return None, "O Dumper não conseguiu gerar o arquivo dump.cs."

def tentar_gerar_appdump(extract_dir, file_name):
    # Procura o binário executável principal (ignora frameworks)
    cmd_bin = f"find {extract_dir} -type f -perm /111 -path '*.app/*' | head -n 1"
    bin_path = subprocess.run(cmd_bin, shell=True, capture_output=True, text=True).stdout.strip()
    
    if not bin_path:
        cmd_bin = f"find {extract_dir} -type f -printf '%s %p\n' | sort -rn | head -n 1 | awk '{{print $2}}'"
        bin_path = subprocess.run(cmd_bin, shell=True, capture_output=True, text=True).stdout.strip()

    if not bin_path:
        return None, "Não foi possível encontrar o binário principal do aplicativo."

    send_message("⚙️ App Nativo detectado! Iniciando DSDump (geração de headers)...")
    
    # Cria pasta de saída para o DSDump (ele gera vários arquivos .h)
    out_dir = os.path.abspath("app_dump_output")
    if os.path.exists(out_dir): shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    
    # Executa o script Python do DSDump
    # O -i é o input (binário), -o é o output (pasta)
    cmd_dump = f"python3 dsdump/dsdump.py -i '{bin_path}' -o '{out_dir}'"
    res_dump = subprocess.run(cmd_dump, shell=True, capture_output=True, text=True)
    
    # Verifica se algum arquivo .h foi gerado
    files = os.listdir(out_dir)
    if files:
        # Se gerou vários arquivos, cria um zip para enviar tudo de uma vez
        zip_path = os.path.abspath("app_dump_headers.zip")
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for file in files:
                file_path = os.path.join(out_dir, file)
                zipf.write(file_path, file)
        
        # Limpa a pasta temporária
        shutil.rmtree(out_dir)
        return zip_path, None
    else:
        return None, f"Falha no DSDump. O binário pode estar protegido/criptografado.\nLog: {res_dump.stderr}"

def extrair_strings(extract_dir):
    send_message("🔤 Extraindo strings de todos os arquivos...")
    cmd_strings = f"find {extract_dir} -type f -exec strings {{}} \\; | head -n 3000"
    strings_out = subprocess.run(cmd_strings, shell=True, capture_output=True, text=True).stdout
    
    strings_file = "strings_output.txt"
    with open(strings_file, "w", encoding="utf-8") as f:
        f.write(strings_out)
    return strings_file, None

def processar_arquivo(file_id, file_name, comando=""):
    try:
        url_info = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getFile?file_id={file_id}"
        res = requests.get(url_info).json()
        
        if not res.get("ok") or "result" not in res:
            return None, "❌ O Telegram não permite baixar arquivos > 20 MB. Envie um link direto."
            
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
            
            if comando == "/appdump":
                app_path, app_error = tentar_gerar_appdump(extract_dir, file_name)
                if app_path:
                    send_document(app_path, caption=f"Headers (DSDump) gerados para {file_name}")
                    os.remove(app_path)
                    os.remove(temp_filename)
                    shutil.rmtree(extract_dir)
                    return None, "Arquivo enviado."
                else:
                    send_message(f"⚠️ {app_error}\nTentando strings...")
            
            elif comando == "/gamedump":
                dump_path, dump_error = tentar_gerar_dump(extract_dir, file_name)
                if dump_path:
                    send_document(dump_path, caption=f"Dump.cs (Jogo) gerado para {file_name}")
                    os.remove(dump_path)
                    os.rmdir("dump_output")
                    os.remove(temp_filename)
                    shutil.rmtree(extract_dir)
                    return None, "Arquivo enviado."
                else:
                    send_message(f"⚠️ {dump_error}\nTentando strings...")
            
            elif comando == "/ipastring":
                strings_file, _ = extrair_strings(extract_dir)
                send_document(strings_file, caption=f"Strings geradas para {file_name}")
                os.remove(strings_file)
                os.remove(temp_filename)
                shutil.rmtree(extract_dir)
                return None, "Arquivo enviado."
                
            else:
                # Padrão: Tenta Game Dump, depois App Dump, depois Strings
                dump_path, _ = tentar_gerar_dump(extract_dir, file_name)
                if dump_path:
                    send_document(dump_path, caption=f"Dump.cs (Jogo) gerado para {file_name}")
                    os.remove(dump_path)
                    os.rmdir("dump_output")
                    os.remove(temp_filename)
                    shutil.rmtree(extract_dir)
                    return None, "Arquivo enviado."
                
                app_path, _ = tentar_gerar_appdump(extract_dir, file_name)
                if app_path:
                    send_document(app_path, caption=f"Headers (App) gerados para {file_name}")
                    os.remove(app_path)
                    os.remove(temp_filename)
                    shutil.rmtree(extract_dir)
                    return None, "Arquivo enviado."
                
                strings_file, _ = extrair_strings(extract_dir)
                send_document(strings_file, caption=f"Strings geradas para {file_name}")
                os.remove(strings_file)
                os.remove(temp_filename)
                shutil.rmtree(extract_dir)
                return None, "Arquivo enviado."

        else:
            try:
                content = file_data.content.decode("utf-8")
                if len(content) > 20000: content = content[:20000] + "\n...[Truncado]..."
                return content, None
            except UnicodeDecodeError:
                return None, "❌ Arquivo binário. Envie como .zip ou .ipa."
                
    except Exception as e:
        return None, f"❌ Erro: {e}"

def processar_link(url, comando=""):
    try:
        send_message("🌐 Link detectado! Iniciando download...")
        session = requests.Session()
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        res = session.get(url, headers=headers, stream=True, timeout=120)
        
        content_type = res.headers.get("Content-Type", "")
        if "text/html" in content_type:
            html = res.text
            confirm_token = None
            match = re.search(r'confirm=([a-zA-Z0-9_\-]+)', html)
            if match: confirm_token = match.group(1)
            if not confirm_token:
                match = re.search(r'name="uuid" value="([a-zA-Z0-9_\-]+)"', html)
                if match: confirm_token = match.group(1)
                
            if confirm_token:
                url = f"{url}&confirm={confirm_token}"
                res = session.get(url, headers=headers, stream=True, timeout=120)
                if "text/html" in res.headers.get("Content-Type", ""):
                    return None, "❌ O Google Drive bloqueou o download."
            else:
                return None, "❌ Não foi possível burlar o Google Drive."

        temp_filename = "temp_link_download.ipa"
        with open(temp_filename, 'wb') as f:
            for chunk in res.iter_content(chunk_size=8192):
                f.write(chunk)
                
        if os.path.getsize(temp_filename) < 10000:
            os.remove(temp_filename)
            return None, "❌ O arquivo baixado é muito pequeno."
            
        send_message("📦 Download concluído! Extraindo...")
        extract_dir = "temp_extracted_link"
        if os.path.exists(extract_dir): shutil.rmtree(extract_dir)
        
        try:
            with zipfile.ZipFile(temp_filename, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)
        except Exception as e:
            os.remove(temp_filename)
            return None, f"❌ Erro ao descompactar: {e}"
            
        if comando == "/appdump":
            app_path, app_error = tentar_gerar_appdump(extract_dir, "arquivo_do_link.ipa")
            if app_path:
                send_document(app_path, caption="Headers (App) gerados a partir do link")
                os.remove(app_path)
                os.remove(temp_filename)
                shutil.rmtree(extract_dir)
                return None, "Arquivo enviado."
            else:
                send_message(f"⚠️ {app_error}\nTentando strings...")
        
        elif comando == "/gamedump" or (not comando and ".ipa" in url.lower()):
            dump_path, dump_error = tentar_gerar_dump(extract_dir, "arquivo_do_link.ipa")
            if dump_path:
                send_document(dump_path, caption="Dump.cs (Jogo) gerado a partir do link")
                os.remove(dump_path)
                os.rmdir("dump_output")
                os.remove(temp_filename)
                shutil.rmtree(extract_dir)
                return None, "Arquivo enviado."
            else:
                send_message(f"⚠️ {dump_error}\nTentando strings...")
        
        strings_file, _ = extrair_strings(extract_dir)
        send_document(strings_file, caption="Strings geradas a partir do link")
        os.remove(strings_file)
        os.remove(temp_filename)
        shutil.rmtree(extract_dir)
        return None, "Arquivo enviado."
        
    except Exception as e:
        return None, f"❌ Erro ao baixar do link: {e}"

def configurar_comandos_telegram():
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/setMyCommands"
    comandos = [
        {"command": "gamedump", "description": "Gera o dump.cs de um jogo Unity (envie o link ou .ipa)"},
        {"command": "appdump", "description": "Gera os headers (DSDump) de um app nativo"},
        {"command": "ipastring", "description": "Busca rápida por strings (envie o link ou .ipa)"},
        {"command": "sair", "description": "Salva o histórico e desliga o bot"}
    ]
    requests.post(url, json={"commands": comandos})

def main():
    global ARQUIVO_PENDENTE
    
    limpar_mensagens_antigas()
    configurar_comandos_telegram()
    send_message("🤖 **Bot Iniciado (Nível 3 - Comandos)**\nDigite `/` para ver os comandos disponíveis!")
    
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
            comando_detectado = ""
            
            if "text" in message:
                user_text = message["text"]
                
                if user_text.startswith("/"):
                    comando_detectado = user_text.split(" ")[0]
                    
                if "http" in user_text and (".ipa" in user_text or "drive.google" in user_text or "dropbox" in user_text):
                    send_message(f"🔗 Processando link com comando `{comando_detectado if comando_detectado else 'padrão'}`...")
                    conteudo, erro = processar_link(user_text, comando_detectado)
                    
                    if erro == "Arquivo enviado.": continue
                    if erro: send_message(erro); continue
                    
                    ARQUIVO_PENDENTE = conteudo
                    send_message("✅ Arquivo processado!")
                    continue
                
                if ARQUIVO_PENDENTE:
                    user_text = f"Instrução do usuário: {user_text}\n\nConteúdo do arquivo:\n{ARQUIVO_PENDENTE}"
                    ARQUIVO_PENDENTE = None
            
            elif "document" in message:
                file_id = message["document"]["file_id"]
                file_name = message["document"].get("file_name", "arquivo")
                legenda = message.get("caption", "").strip()
                
                if legenda.startswith("/"):
                    comando_detectado = legenda.split(" ")[0]
                
                send_message(f"📄 Recebi: `{file_name}`")
                conteudo, erro = processar_arquivo(file_id, file_name, comando_detectado)
                
                if erro == "Arquivo enviado.": continue
                if erro: send_message(erro); continue
                
                if legenda and not legenda.startswith("/"):
                    user_text = f"Instrução do usuário: {legenda}\n\nConteúdo do arquivo '{file_name}':\n{conteudo}"
                else:
                    ARQUIVO_PENDENTE = conteudo
                    send_message(f"✅ Arquivo `{file_name}` processado!\n\n**O que deseja fazer?**")
                    continue
            
            else:
                continue
            
            if user_text.startswith("/sair"):
                send_message("💾 Salvando histórico e encerrando. Até logo!")
                save_history(history)
                sys.exit(0)
                
            if user_text.startswith("/"):
                send_message(f"Comando `{user_text}` reconhecido, mas precisamos de um link ou arquivo para executar.")
                continue
                
            send_message("🧠 Analisando...")
            history.append({"role": "user", "content": user_text})
            ai_response = ask_ai(history)
            history.append({"role": "assistant", "content": ai_response})
            send_message(ai_response)
            save_history(history)

if __name__ == "__main__":
    main()
