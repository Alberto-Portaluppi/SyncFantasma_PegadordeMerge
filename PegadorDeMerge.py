import os
import sys
import json
import threading
import queue
import tkinter as tk
from tkinter import ttk, messagebox
import customtkinter as ctk
from tkcalendar import DateEntry
from datetime import datetime, timedelta
import requests
import webbrowser
import ctypes
import re

# ================= MODO DE COMPATIBILIDADE (EXE) =================
if getattr(sys, 'frozen', False):
    application_path = os.path.dirname(sys.executable)
else:
    application_path = os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(application_path, "pegador_merge_config.json")

# Configurações padrão com a nova chave "branch"
DEFAULT_CONFIG = {
    "gitlab_token": "",
    "gitlab_url": "https://gitlab.ciss.com.br/api/v4",
    "projeto_id": "5012",
    "branch": "dev",
    "autores": ""
}

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            for key, value in DEFAULT_CONFIG.items():
                cfg.setdefault(key, value)
            return cfg
        except Exception:
            return DEFAULT_CONFIG.copy()
    return DEFAULT_CONFIG.copy()

def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=4)
        return True
    except Exception as e:
        print("Erro ao salvar config:", e)
        return False

# ================= THREAD DE BUSCA (API) =================
def worker_thread(app_instance, data_inicio, data_fim, projeto_ids_str, branch, autores):
    q = app_instance.log_queue
    cfg = app_instance.cfg
    token = cfg.get("gitlab_token")
    url_base = cfg.get("gitlab_url")

    if token == "COLE_SEU_TOKEN_AQUI":
        q.put(("erro", "Por favor, configure seu Token no arquivo JSON ou clique em 'Abrir JSON'."))
        return

    headers = {'PRIVATE-TOKEN': token}
    
    params = {
        'updated_after': data_inicio,
        'updated_before': data_fim,
        'state': 'merged',
        'per_page': 100,
        'scope': 'all'
    }
    
    if branch:
        params['target_branch'] = branch

    projetos = [p.strip() for p in projeto_ids_str.split(',') if p.strip()]
    
    if not projetos:
         q.put(("erro", "Nenhum ID de projeto válido foi informado."))
         return

    all_mrs = []

    try:
        for pid in projetos:
            url = f"{url_base}/projects/{pid}/merge_requests"
            page = 1
            
            while True:
                params['page'] = page
                response = requests.get(url, headers=headers, params=params)
                
                if response.status_code in (403, 404):
                    q.put(("texto", f"[!] Aviso: Projeto ID {pid} não encontrado ou sem permissão.\n\n"))
                    break
                    
                response.raise_for_status()
                
                page_data = response.json()
                if not page_data:
                    break
                    
                for mr in page_data:
                    mr['_projeto_buscado'] = pid 
                    
                all_mrs.extend(page_data)
                page += 1

        dt_inicio = datetime.fromisoformat(data_inicio.replace('Z', '+00:00'))
        dt_fim = datetime.fromisoformat(data_fim.replace('Z', '+00:00'))

        filtered_mrs = []
        for mr in all_mrs:
            if not mr.get('merged_at'):
                continue
                
            mr_merged_at = datetime.fromisoformat(mr['merged_at'])
            if not (dt_inicio <= mr_merged_at <= dt_fim):
                continue
            
            if autores and mr['author']['username'] not in autores:
                continue
                
            filtered_mrs.append(mr)

        filtered_mrs.sort(key=lambda x: x['merged_at'])
        
        nome_branch = branch if branch else "todas as branches"
        q.put(("clear", ""))
        q.put(("texto", f"Encontrados {len(filtered_mrs)} merges na branch '{nome_branch}':\n"))
        q.put(("texto", "-" * 60 + "\n\n"))

        for mr in filtered_mrs:
            data_formatada = datetime.fromisoformat(mr['merged_at']).strftime('%d/%m/%Y %H:%M')
            autor_nome = mr['author']['name']
            titulo = mr['title']
            url_mr = mr['web_url']
            pid_origem = mr.get('_projeto_buscado', 'N/A')

            q.put(("texto", f"[{data_formatada}] [Proj: {pid_origem}] {autor_nome}\n"))
            q.put(("titulo_jira", titulo)) 
            q.put(("texto", "\n"))
            q.put(("link", url_mr))

    except requests.exceptions.RequestException as e:
        q.put(("erro", f"Erro de conexão com GitLab: {e}"))
    except requests.exceptions.JSONDecodeError:
        q.put(("erro", "O servidor não retornou um JSON. Verifique se a URL termina com '/api/v4'."))
    finally:
        q.put(("done", ""))

# ================= APLICATIVO =================
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        self.title("Pegador de Merge")
        # Aumentei a resolução base do app
        self.geometry("950x750")
        self.minsize(800, 600)
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        self.cfg = load_config()

        self.projeto_var = ctk.StringVar(value=self.cfg.get("projeto_id"))
        self.branch_var = ctk.StringVar(value=self.cfg.get("branch", "dev"))
        self.autores_var = ctk.StringVar(value=self.cfg.get("autores"))

        self.create_widgets()
        
    def create_widgets(self):
        self.grid_columnconfigure(0, weight=1)
        # Linha 3 (resultados) é a que vai expandir quando a tela for maximizada
        self.grid_rowconfigure(3, weight=1)

        # --- Cabeçalho ---
        title_frame = ctk.CTkFrame(self, corner_radius=0)
        title_frame.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        ctk.CTkLabel(title_frame, text="Pegador de Merge", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=15)

        # --- Frame de Filtros ---
        frame_filtros = ctk.CTkFrame(self)
        frame_filtros.grid(row=1, column=0, padx=20, pady=5, sticky="ew")
        frame_filtros.grid_columnconfigure((1, 3), weight=1)

        ctk.CTkLabel(frame_filtros, text="IDs Projetos (vírgula):").grid(row=0, column=0, padx=10, pady=(15, 5), sticky="w")
        self.entry_projeto = ctk.CTkEntry(frame_filtros, textvariable=self.projeto_var, width=150)
        self.entry_projeto.grid(row=0, column=1, padx=10, pady=(15, 5), sticky="ew")

        ctk.CTkLabel(frame_filtros, text="Branch alvo:").grid(row=0, column=2, padx=10, pady=(15, 5), sticky="e")
        self.entry_branch = ctk.CTkEntry(frame_filtros, textvariable=self.branch_var, width=150)
        self.entry_branch.grid(row=0, column=3, padx=10, pady=(15, 5), sticky="w")

        ctk.CTkLabel(frame_filtros, text="Autores (vírgula):").grid(row=1, column=0, padx=10, pady=5, sticky="w")
        self.entry_autores = ctk.CTkEntry(frame_filtros, textvariable=self.autores_var)
        self.entry_autores.grid(row=1, column=1, columnspan=3, padx=10, pady=5, sticky="ew")

        hoje = datetime.now().date()
        semana_passada = hoje - timedelta(days=7)

        ctk.CTkLabel(frame_filtros, text="Data Início:").grid(row=2, column=0, padx=10, pady=(5, 15), sticky="w")
        self.cal_inicio = DateEntry(frame_filtros, width=12, background='darkblue', foreground='white', borderwidth=2, date_pattern='dd/mm/yyyy')
        self.cal_inicio.set_date(semana_passada)
        self.cal_inicio.grid(row=2, column=1, padx=10, pady=(5, 15), sticky="w")

        ctk.CTkLabel(frame_filtros, text="Data Fim:").grid(row=2, column=2, padx=10, pady=(5, 15), sticky="e")
        self.cal_fim = DateEntry(frame_filtros, width=12, background='darkblue', foreground='white', borderwidth=2, date_pattern='dd/mm/yyyy')
        self.cal_fim.set_date(hoje)
        self.cal_fim.grid(row=2, column=3, padx=10, pady=(5, 15), sticky="w")

        # --- Botões de Ação ---
        frame_botoes = ctk.CTkFrame(self, fg_color="transparent")
        frame_botoes.grid(row=2, column=0, padx=20, pady=5, sticky="ew")
        
        self.btn_buscar = ctk.CTkButton(frame_botoes, text="Buscar Merges", command=self.on_buscar)
        self.btn_buscar.pack(side="left", padx=(0, 10))

        btn_salvar = ctk.CTkButton(frame_botoes, text="Salvar Filtros Padrão", fg_color="gray50", hover_color="gray40", command=self.salvar_filtros)
        btn_salvar.pack(side="left", padx=(0, 10))

        btn_config = ctk.CTkButton(frame_botoes, text="Abrir JSON (Token/URL)", fg_color="transparent", border_width=1, text_color=("gray10", "gray90"), command=self.abrir_json)
        btn_config.pack(side="right")

        # --- Área de Resultados ---
        frame_resultados = ctk.CTkFrame(self)
        frame_resultados.grid(row=3, column=0, padx=20, pady=(5, 5), sticky="nsew")

        bg_color = "#2b2b2b" if ctk.get_appearance_mode() == "Dark" else "#f0f0f0"
        fg_color = "#ffffff" if ctk.get_appearance_mode() == "Dark" else "#000000"

        scrollbar = ttk.Scrollbar(frame_resultados)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.text_area = tk.Text(frame_resultados, yscrollcommand=scrollbar.set, wrap=tk.WORD, font=("Consolas", 10), bg=bg_color, fg=fg_color, relief="flat")
        self.text_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        scrollbar.config(command=self.text_area.yview)
        
        self.text_area.insert("1.0", "Aguardando busca...")
        self.text_area.config(state=tk.DISABLED)

        # --- Rodapé ---
        frame_rodape = ctk.CTkFrame(self, fg_color="transparent")
        frame_rodape.grid(row=4, column=0, padx=20, pady=(0, 20), sticky="e")
        
        self.btn_copiar = ctk.CTkButton(frame_rodape, text="Copiar Logs", command=self.copiar_logs, fg_color="#2b8a3e", hover_color="#237032", width=150)
        self.btn_copiar.pack()

    def abrir_json(self):
        save_config(self.cfg) 
        os.startfile(CONFIG_FILE)

    def salvar_filtros(self):
        self.cfg["projeto_id"] = self.projeto_var.get().strip()
        self.cfg["branch"] = self.branch_var.get().strip()
        self.cfg["autores"] = self.autores_var.get().strip()
        if save_config(self.cfg):
            messagebox.showinfo("Sucesso", "Filtros salvos como padrão!")

    def copiar_logs(self):
        texto_logs = self.text_area.get("1.0", tk.END).strip()
        
        if not texto_logs or "Aguardando busca..." in texto_logs:
            messagebox.showwarning("Aviso", "Não há resultados para copiar.")
            return
            
        self.clipboard_clear()
        self.clipboard_append(texto_logs)
        self.update() 
        
        # Feedback visual
        texto_original = self.btn_copiar.cget("text")
        self.btn_copiar.configure(text="✅ Copiado!", fg_color="#1f5e2d")
        self.after(2000, lambda: self.btn_copiar.configure(text=texto_original, fg_color="#2b8a3e"))

    def abrir_link(self, evento, url):
        webbrowser.open_new(url)

    def on_buscar(self):
        projeto_id = self.projeto_var.get().strip()
        branch = self.branch_var.get().strip()
        autores = [a.strip() for a in self.autores_var.get().split(',') if a.strip()]
        data_inicio = self.cal_inicio.get_date().strftime('%Y-%m-%dT00:00:00Z')
        data_fim = self.cal_fim.get_date().strftime('%Y-%m-%dT23:59:59Z')

        if not projeto_id:
            messagebox.showwarning("Aviso", "O(s) ID(s) do projeto são obrigatórios!")
            return

        self.text_area.config(state=tk.NORMAL)
        self.text_area.delete("1.0", tk.END)
        self.text_area.insert(tk.END, "Consultando GitLab... Aguarde.\n")
        self.text_area.config(state=tk.DISABLED)
        self.btn_buscar.configure(state="disabled")

        self.log_queue = queue.Queue()
        threading.Thread(target=worker_thread, args=(self, data_inicio, data_fim, projeto_id, branch, autores), daemon=True).start()
        self.after(100, self.process_queue)

    def process_queue(self):
        try:
            while not self.log_queue.empty():
                tipo, conteudo = self.log_queue.get_nowait()
                
                self.text_area.config(state=tk.NORMAL)
                
                if tipo == "clear":
                    self.text_area.delete("1.0", tk.END)
                
                elif tipo == "texto":
                    self.text_area.insert(tk.END, conteudo)

                # =================== LÓGICA DO JIRA AQUI ===================
                elif tipo == "titulo_jira":
                    partes = re.split(r'(#?CISS-\d+)', conteudo)
                    for pedaco in partes:
                        if re.match(r'^#?CISS-\d+', pedaco):
                            codigo_jira = pedaco.replace('#', '')
                            url_jira = f"https://cisspoder.atlassian.net/browse/{codigo_jira}"
                            
                            tag_nome = f"jira_{codigo_jira}"
                            self.text_area.insert(tk.END, pedaco, tag_nome)
                            
                            link_color = "#ffb84d" if ctk.get_appearance_mode() == "Dark" else "#d97700"
                            self.text_area.tag_config(tag_nome, foreground=link_color, underline=True)
                            self.text_area.tag_bind(tag_nome, "<Button-1>", lambda e, u=url_jira: self.abrir_link(e, u))
                            self.text_area.tag_bind(tag_nome, "<Enter>", lambda e: self.text_area.config(cursor="hand2"))
                            self.text_area.tag_bind(tag_nome, "<Leave>", lambda e: self.text_area.config(cursor=""))
                        else:
                            self.text_area.insert(tk.END, pedaco)
                # ==========================================================
                
                elif tipo == "link":
                    tag_nome = f"link_{conteudo}"
                    self.text_area.insert(tk.END, f"{conteudo}\n\n", tag_nome)
                    
                    link_color = "#5ce6e6" if ctk.get_appearance_mode() == "Dark" else "blue"
                    self.text_area.tag_config(tag_nome, foreground=link_color, underline=True)
                    self.text_area.tag_bind(tag_nome, "<Button-1>", lambda e, u=conteudo: self.abrir_link(e, u))
                    self.text_area.tag_bind(tag_nome, "<Enter>", lambda e: self.text_area.config(cursor="hand2"))
                    self.text_area.tag_bind(tag_nome, "<Leave>", lambda e: self.text_area.config(cursor=""))
                
                elif tipo == "erro":
                    self.text_area.delete("1.0", tk.END)
                    self.text_area.insert(tk.END, f"ERRO:\n{conteudo}\n")
                
                elif tipo == "done":
                    self.btn_buscar.configure(state="normal")
                    self.text_area.config(state=tk.DISABLED)
                    return 

                self.text_area.config(state=tk.DISABLED)
                self.text_area.see(tk.END)
                
        except queue.Empty:
            pass
        
        self.after(100, self.process_queue)

if __name__ == '__main__':
    # Força o Windows a reconhecer o app como individual na barra de tarefas
    if sys.platform == "win32":
        myappid = 'pegadordemerge.1.0' 
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    
    app = App()
    
    # Busca o ícone na mesma pasta onde o executável ou o script estiver rodando
    # ATENÇÃO: Troque "seu_icone.ico" pelo nome real do seu arquivo de ícone!
    icon_path = os.path.join(application_path, "pegadordemerge.ico")
    
    if os.path.exists(icon_path):
        app.iconbitmap(icon_path)
    
    app.mainloop()