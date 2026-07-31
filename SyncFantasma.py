import os
import json
import subprocess
import threading
import queue
import customtkinter as ctk
from tkinter import messagebox
import sys
import ctypes

if getattr(sys, 'frozen', False):
    application_path = os.path.dirname(sys.executable)
else:
    application_path = os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(application_path, "sync_fantasma_config.json")

DEFAULT_CONFIG = {
    "user_origin": "",
    "repo_base_cisspoder": r"C:\ControleVersaoGIT\CISSPODER",
    "repo_base_cissapi": r"C:\ControleVersaoGit\CissAPI",
    "url_upstream_cisspoder": "https://gitlab.ciss.com.br/cisspoder/cisspoder.git",
    "url_upstream_cissapi": "https://gitlab.ciss.com.br/cisspoder/cissapi.git",
    "fetch_tags": False,
    "last_project": "CISSPoder"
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
            json.dump(cfg, f, indent=2)
        return True
    except Exception as e:
        print("Error saving config:", e)
        return False

def worker_thread(app_instance):
    log_queue = app_instance.log_queue
    def q_log(text): log_queue.put(str(text))
    
    current_config = app_instance.cfg

    def run_command(command, cwd):
        try:
            if not os.path.exists(cwd):
                q_log(f"ERRO: Diretório de trabalho não encontrado: {cwd}")
                return -1

            creationflags = 0
            if sys.platform == "win32":
                creationflags = subprocess.CREATE_NO_WINDOW

            process = subprocess.Popen(
                command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, 
                creationflags=creationflags, encoding='utf-8', errors='replace'
            )

            for line in iter(process.stdout.readline, ''):
                q_log(line.strip())
            
            process.stdout.close()
            return_code = process.wait()
            return return_code

        except Exception as e:
            q_log(f"ERRO ao executar comando: {e}")
            return -1

    def ensure_path_and_repo_exists(path_to_check, branch_to_clone=None, url_to_clone=None):
        if os.path.exists(path_to_check):
            return True, False 

        q_log(f"AVISO: O diretório '{path_to_check}' não foi encontrado. Clonando automaticamente...")
        try:
            parent_dir = os.path.dirname(path_to_check)
            repo_dir_name = os.path.basename(path_to_check)
            if not os.path.exists(parent_dir):
                os.makedirs(parent_dir)

            if branch_to_clone and url_to_clone:
                q_log(f"Clonando repositório da branch '{branch_to_clone}'...")
                clone_cmd = ['git', 'clone', '-b', branch_to_clone, '--single-branch', url_to_clone, repo_dir_name, '--progress']
                if run_command(clone_cmd, cwd=parent_dir) != 0:
                    q_log(f"ERRO: Falha ao clonar a branch '{branch_to_clone}'.")
                    return False, False
            else:
                 os.makedirs(path_to_check)

            q_log("Diretório e repositório criados com sucesso.")
            return True, True 
        except Exception as e:
            q_log(f"ERRO FATAL ao tentar criar o diretório ou clonar: {e}")
            return False, False

    try:
        repo_base_geral = app_instance.repo_base_var.get().strip()
        user_origin = app_instance.user_var.get().strip()
        operation_mode = app_instance.operation_mode.get()
        project = app_instance.project_var.get()

        zip_paths = [r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"]
        dir_zip = next((path for path in zip_paths if os.path.exists(path)), None)
        if not dir_zip and operation_mode != "repasse":
            q_log("ERRO: 7-Zip não foi encontrado."); return

        if operation_mode == "auditoria":
            versao_antiga = app_instance.versao_antiga_var.get().strip()
            versao_nova = app_instance.versao_nova_var.get().strip()

            if project == "CISSApi":
                url_upstream = current_config['url_upstream_cissapi']
                pbl_network_path = r"\\srvarquivos.ciss.com.br\Fabrica\Utilitarios do Poder\CISSAPI\Fonte"
                audit_folder_1 = "cissapi_auditar"
                audit_folder_2 = "cissapi_auditar2"
            else: # Padrão para CISSPoder
                url_upstream = current_config['url_upstream_cisspoder']
                pbl_network_path = r"\\srvarquivos.ciss.com.br\Fabrica\CISSPoder\Fontes"
                audit_folder_1 = "cisspoder_auditar"
                audit_folder_2 = "cisspoder_auditar2"

            def process_audit_version(version, dest_folder_name):
                if not version: return True
                q_log(f"\n--- Processando versão '{version}' para a pasta '{dest_folder_name}' ---")
                audit_dir_path = os.path.join(repo_base_geral, dest_folder_name)
                path_exists, _ = ensure_path_and_repo_exists(audit_dir_path, branch_to_clone=version, url_to_clone=url_upstream)
                if not path_exists: return False
                
                source_path = os.path.join(pbl_network_path, version)
                dest_path = os.path.join(audit_dir_path, "Fontes")
                try:
                    if not os.path.exists(source_path):
                        q_log(f"ERRO: Caminho de rede não encontrado: {source_path}"); return False
                    if not os.path.exists(dest_path): os.makedirs(dest_path)
                    run_command([dir_zip, 'e', '-y', os.path.join(source_path, '*'), f'-o{dest_path}'], cwd=repo_base_geral)
                    q_log(f"Processamento da versão '{version}' concluído.")
                    return True
                except Exception as e:
                    q_log(f"ERRO ao processar a versão '{version}': {e}")
                    return False
            
            if process_audit_version(versao_antiga, audit_folder_1):
                process_audit_version(versao_nova, audit_folder_2)
            return

        elif operation_mode == "repasse":
            aplicar_pbls = app_instance.aplicar_pbls_repasse_var.get()
            limpar_branches = app_instance.limpar_branches_repasse_var.get()

            if project == "CISSApi":
                url_upstream = current_config['url_upstream_cissapi']
                url_origin = f"https://gitlab.ciss.com.br/{user_origin}/cissapi.git"
                repasse_dir = "cissapi_repasses"
            else: # Padrão para CISSPoder
                url_upstream = current_config['url_upstream_cisspoder']
                url_origin = f"https://gitlab.ciss.com.br/{user_origin}/cisspoder.git"
                repasse_dir = "cisspoder_repasses"

            repasse_path = os.path.join(repo_base_geral, repasse_dir)
            path_exists, repo_created_now = ensure_path_and_repo_exists(repasse_path, branch_to_clone='dev', url_to_clone=url_upstream)

            if not path_exists:
                q_log("ERRO: Falha ao inicializar o diretório de repasses.")
                return

            if repo_created_now:
                q_log("\n--- Repositório recém-criado. Configurando remotes 'origin' e 'upstream'... ---")
                run_command(['git', 'remote', 'set-url', 'origin', url_origin], cwd=repasse_path)
                run_command(['git', 'remote', 'add', 'upstream', url_upstream], cwd=repasse_path)
                q_log("Configuração de remotos concluída.")

            branches_para_checkout = app_instance.branches_repasse_var.get().strip().split()
            
            if limpar_branches:
                q_log("\n--- Preparando ambiente e limpando branches antigas ---")
                
                # 1. Garante que estamos na dev
                if run_command(['git', 'checkout', 'dev'], cwd=repasse_path) != 0:
                    q_log("AVISO: A branch 'dev' não foi encontrada. Criando a partir do upstream...")
                    run_command(['git', 'fetch', 'upstream', 'dev', '--progress'], cwd=repasse_path)
                    run_command(['git', 'checkout', '-B', 'dev', 'upstream/dev'], cwd=repasse_path)

                # 2. Lista e deleta as outras branches
                try:
                    creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                    res = subprocess.run(
                        ['git', 'branch', '--format=%(refname:short)'], 
                        cwd=repasse_path, capture_output=True, text=True, creationflags=creationflags
                    )
                    
                    if res.returncode == 0:
                        local_branches = [b.strip() for b in res.stdout.splitlines() if b.strip()]
                        for b in local_branches:
                            if b != 'dev':
                                q_log(f"Limpando branch residual: {b}")
                                run_command(['git', 'branch', '-D', b], cwd=repasse_path)
                except Exception as e:
                    q_log(f"AVISO: Falha ao tentar varrer as branches locais: {e}")

            if not branches_para_checkout:
                q_log("AVISO: Nenhuma branch informada para o repasse. Apenas o 'fetch' será executado.")
            
            q_log(f"\n--- Atualizando branches e tags em: {repasse_path} ---")
            if run_command(['git', 'fetch', 'upstream', '--tags', '--progress'], cwd=repasse_path) != 0:
                 q_log("ERRO: Falha ao executar 'fetch' do upstream. Verifique a configuração de remotes.")
            
            if run_command(['git', 'fetch', 'origin', '--tags', '--progress'], cwd=repasse_path) != 0:
                 q_log("AVISO: Falha ao executar 'fetch' do origin.")

            for branch in branches_para_checkout:
                q_log(f"\n--- Processando branch: {branch} ---")
                q_log(f"Executando 'git checkout {branch}'...")
                if run_command(['git', 'checkout', branch], cwd=repasse_path) != 0:
                    q_log(f"ERRO: Falha ao fazer checkout da branch '{branch}'. Pulando para a próxima.")
                    continue

                q_log(f"Executando 'git pull upstream {branch}'...")
                if run_command(['git', 'pull', 'upstream', branch, '--progress'], cwd=repasse_path) != 0:
                    q_log(f"AVISO: Falha ao executar 'pull' da branch '{branch}'.")
                
                q_log(f"Configurando 'origin' como o destino do push para a branch '{branch}'...")
                run_command(['git', 'config', f'branch.{branch}.pushRemote', 'origin'], cwd=repasse_path)
            
            if aplicar_pbls and branches_para_checkout:
                last_branch = branches_para_checkout[-1]
                q_log(f"\n--- Aplicando PBLs para a última branch: {last_branch} ---")

                pbl_source_network = None
                fontes_dir = os.path.join(repasse_path, "Fontes")

                if project == "CISSPoder":
                    pbl_source_network = f"\\\\srvarquivos.ciss.com.br\\Fabrica\\CISSPoder\\Fontes\\{last_branch}"
                elif project == "CISSApi":
                    pbl_source_network = f"\\\\srvarquivos.ciss.com.br\\Fabrica\\Utilitarios do Poder\\CISSAPI\\Fonte\\{last_branch}"
                
                if pbl_source_network:
                    if not dir_zip:
                        q_log("ERRO: 7-Zip não foi encontrado para aplicar PBLs.");
                    elif os.path.exists(pbl_source_network):
                        q_log("Descompactando PBLs...")
                        if not os.path.exists(fontes_dir): 
                            os.makedirs(fontes_dir)
                        run_command([dir_zip, 'e', '-y', os.path.join(pbl_source_network, '*'), f'-o{fontes_dir}'], cwd=repasse_path)
                    else:
                        q_log(f"AVISO: Caminho de rede não encontrado: {pbl_source_network}")


            q_log("\nProcesso de preparação para repasse concluído!")
            if branches_para_checkout:
                q_log(f"O repositório está na branch: '{branches_para_checkout[-1]}'.")
            q_log("Agora você pode executar o 'git cherry-pick' manualmente.")
            return

        elif operation_mode == "padrao":
            branch = app_instance.branch_var.get().strip()
            fetch_tags = app_instance.fetch_tags_var.get()
            
            repo_base = repo_base_geral
            if project == "CISSApi":
                url_upstream = current_config['url_upstream_cissapi']
                url_origin = f"https://gitlab.ciss.com.br/{user_origin}/cissapi.git"
            else: 
                url_upstream = current_config['url_upstream_cisspoder']
                url_origin = f"https://gitlab.ciss.com.br/{user_origin}/cisspoder.git"

            pasta_repositorio = os.path.join(repo_base, branch)
            
            path_exists, repo_created_now = ensure_path_and_repo_exists(pasta_repositorio, branch_to_clone=branch, url_to_clone=url_upstream)
            
            if not path_exists:
                q_log(f"ERRO FATAL: Falha ao criar ou encontrar o repositório em '{pasta_repositorio}'.")
                return

            if repo_created_now:
                if project == "CISSPoder":
                    workspace_path = os.path.join(pasta_repositorio, f"CISSPoder_bld_{branch}.pbw")
                    pbw_content = ["Save Format v3.0(19990112)", "@begin Unchecked", "@end;", "@begin Targets", '0 "Fontes\\\\poder.pbt";', "@end;", 'DefaultTarget "Fontes\\\\poder.pbt";', 'DefaultRemoteTarget "Fontes\\\\poder.pbt";']
                    with open(workspace_path, "w", encoding="utf-8") as f: f.write("\n".join(pbw_content))
                    q_log("Arquivo de Workspace (.pbw) criado.")

                q_log("Atualizando remotes para o padrão origin/upstream...")
                run_command(['git', 'remote', 'set-url', 'origin', url_origin], cwd=pasta_repositorio)
                run_command(['git', 'remote', 'add', 'upstream', url_upstream], cwd=pasta_repositorio)
                q_log("Configuração de remotos concluída.")

            q_log("Atualizando fontes...")
            run_command(['git', 'reset', '--hard', f'upstream/{branch}'], cwd=pasta_repositorio)
            run_command(['git', 'pull', 'upstream', branch, '--progress'], cwd=pasta_repositorio)
            run_command(['git', 'push', 'origin', branch, '--progress'], cwd=pasta_repositorio)
            if fetch_tags: run_command(['git', 'fetch', '--all', '--tags', '--progress'], cwd=pasta_repositorio)
            
            pbl_source_network = None
            fontes_dir = os.path.join(pasta_repositorio, "Fontes")

            if project == "CISSPoder":
                pbl_source_network = f"\\\\srvarquivos.ciss.com.br\\Fabrica\\CISSPoder\\Fontes\\{branch}"
            elif project == "CISSApi":
                pbl_source_network = f"\\\\srvarquivos.ciss.com.br\\Fabrica\\Utilitarios do Poder\\CISSAPI\\Fonte\\{branch}"
            
            if pbl_source_network:
                q_log("Descompactando PBLs...")
                if os.path.exists(pbl_source_network):
                    if not os.path.exists(fontes_dir): 
                        os.makedirs(fontes_dir)
                    run_command([dir_zip, 'e', '-y', os.path.join(pbl_source_network, '*'), f'-o{fontes_dir}'], cwd=pasta_repositorio)
                else:
                    q_log(f"AVISO: Caminho de rede não encontrado: {pbl_source_network}")

            q_log("\nProcesso concluído!")

    except Exception as e:
        q_log(f"\nERRO FATAL NA EXECUÇÃO: {e}")
    finally:
        log_queue.put("##DONE##")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        self.title("SyncFantasma")
        self.geometry("850x700")
        self.minsize(800, 600)
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        self.cfg = load_config()

        self.operation_mode = ctk.StringVar(value="padrao")
        self.project_var = ctk.StringVar(value=self.cfg.get("last_project", "CISSPoder"))
        self.branch_var = ctk.StringVar(value="dev")
        self.fetch_tags_var = ctk.BooleanVar(value=self.cfg.get("fetch_tags"))
        self.versao_antiga_var = ctk.StringVar()
        self.versao_nova_var = ctk.StringVar()
        self.user_var = ctk.StringVar(value=self.cfg.get("user_origin"))
        self.repo_base_var = ctk.StringVar(value=self.cfg.get(f"repo_base_{self.project_var.get().lower()}", ""))
        self.branches_repasse_var = ctk.StringVar()
        self.aplicar_pbls_repasse_var = ctk.BooleanVar(value=False)
        self.limpar_branches_repasse_var = ctk.BooleanVar(value=True)


        self.create_widgets()
        self.bind('<Return>', lambda event: self.on_run())
        
        self.update_operation_mode()

    def create_widgets(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1) 

        title_frame = ctk.CTkFrame(self, corner_radius=0)
        title_frame.grid(row=0, column=0, sticky="nsew")
        title_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(title_frame, text="SyncFantasma", font=ctk.CTkFont(size=20, weight="bold")).grid(row=0, column=0, padx=20, pady=(10, 15))

        mode_frame = ctk.CTkFrame(self)
        mode_frame.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="ew")
        mode_frame.grid_columnconfigure((0, 1, 2), weight=1)
        
        ctk.CTkLabel(mode_frame, text="Modo de Operação:").grid(row=0, column=0, columnspan=3, padx=10, pady=(5,0), sticky="w")
        
        radio_padrao = ctk.CTkRadioButton(mode_frame, text="Sincronização Padrão", variable=self.operation_mode, value="padrao", command=self.update_operation_mode)
        radio_padrao.grid(row=1, column=0, padx=10, pady=10, sticky="w")
        radio_repasse = ctk.CTkRadioButton(mode_frame, text="Modo Repasse", variable=self.operation_mode, value="repasse", command=self.update_operation_mode)
        radio_repasse.grid(row=1, column=1, padx=10, pady=10, sticky="w")
        radio_auditoria = ctk.CTkRadioButton(mode_frame, text="Modo Auditoria", variable=self.operation_mode, value="auditoria", command=self.update_operation_mode)
        radio_auditoria.grid(row=1, column=2, padx=10, pady=10, sticky="w")

        self.create_padrao_frame()
        self.create_repasse_frame()
        self.create_auditoria_frame()
        
        settings_frame = ctk.CTkFrame(self)
        settings_frame.grid(row=3, column=0, padx=20, pady=10, sticky="ew")
        settings_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(settings_frame, text="Usuário GitLab:").grid(row=0, column=0, padx=10, pady=(10,5), sticky="w")
        self.user_entry = ctk.CTkEntry(settings_frame, textvariable=self.user_var)
        self.user_entry.grid(row=0, column=1, columnspan=2, padx=10, pady=(10,5), sticky="ew")
        ctk.CTkLabel(settings_frame, text="Pasta Base:").grid(row=1, column=0, padx=10, pady=(5,10), sticky="w")
        self.repo_base_entry = ctk.CTkEntry(settings_frame, textvariable=self.repo_base_var)
        self.repo_base_entry.grid(row=1, column=1, padx=10, pady=(5,10), sticky="ew")
        open_folder_button = ctk.CTkButton(settings_frame, text="Abrir", width=70, command=self.open_repo_base)
        open_folder_button.grid(row=1, column=2, padx=(0,10), pady=(5,10))

        log_actions_frame = ctk.CTkFrame(self, fg_color="transparent")
        log_actions_frame.grid(row=4, column=0, padx=20, pady=(0, 20), sticky="nsew")
        log_actions_frame.grid_columnconfigure(0, weight=1)
        log_actions_frame.grid_rowconfigure(1, weight=1)

        actions_frame = ctk.CTkFrame(log_actions_frame, fg_color="transparent")
        actions_frame.grid(row=0, column=0, pady=(0, 10), sticky="ew")
        self.run_button = ctk.CTkButton(actions_frame, text="Executar", command=self.on_run)
        self.run_button.pack(side="left", padx=(0, 10))
        save_button = ctk.CTkButton(actions_frame, text="Salvar Configurações", command=self.on_save_cfg, fg_color="gray50", hover_color="gray40")
        save_button.pack(side="left")

        self.log_textbox = ctk.CTkTextbox(log_actions_frame, wrap="word")
        self.log_textbox.grid(row=1, column=0, sticky="nsew")

    def _create_project_selector(self, parent_frame):
        project_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
        ctk.CTkLabel(project_frame, text="Projeto:").pack(side="left", padx=(5,10))
        ctk.CTkRadioButton(project_frame, text="CISSPoder", variable=self.project_var, value="CISSPoder", command=self.update_project_selection).pack(side="left", padx=5)
        ctk.CTkRadioButton(project_frame, text="CISSApi", variable=self.project_var, value="CISSApi", command=self.update_project_selection).pack(side="left", padx=5)
        return project_frame

    def create_padrao_frame(self):
        self.frame_padrao = ctk.CTkFrame(self)
        self.frame_padrao.grid_columnconfigure(1, weight=1)
        
        project_selector = self._create_project_selector(self.frame_padrao)
        project_selector.grid(row=0, column=0, columnspan=2, padx=5, pady=5, sticky="ew")

        ctk.CTkLabel(self.frame_padrao, text="Branch:").grid(row=1, column=0, padx=10, pady=10, sticky="w")
        self.branch_entry = ctk.CTkEntry(self.frame_padrao, textvariable=self.branch_var)
        self.branch_entry.grid(row=1, column=1, padx=10, pady=10, sticky="ew")
        self.fetch_tags_check = ctk.CTkCheckBox(self.frame_padrao, text="Incluir 'git fetch --all --tags'", variable=self.fetch_tags_var)
        self.fetch_tags_check.grid(row=2, column=0, columnspan=2, padx=10, pady=(0,10), sticky="w")
    
    def create_repasse_frame(self):
        self.frame_repasse = ctk.CTkFrame(self)
        self.frame_repasse.grid_columnconfigure(0, weight=1)

        project_selector = self._create_project_selector(self.frame_repasse)
        project_selector.grid(row=0, column=0, padx=5, pady=5, sticky="ew")

        info_label = ctk.CTkLabel(self.frame_repasse, text="Liste as branches para checkout, separadas por espaço.")
        info_label.grid(row=1, column=0, padx=10, pady=(10, 0), sticky="w")
        branches_entry = ctk.CTkEntry(self.frame_repasse, textvariable=self.branches_repasse_var)
        branches_entry.grid(row=2, column=0, padx=10, pady=(5, 10), sticky="ew")
        
        self.aplicar_pbls_check = ctk.CTkCheckBox(self.frame_repasse, text="Aplicar .pbl's", variable=self.aplicar_pbls_repasse_var)
        self.aplicar_pbls_check.grid(row=3, column=0, padx=10, pady=(0,10), sticky="w")

        self.limpar_branches_check = ctk.CTkCheckBox(self.frame_repasse, text="Limpar outras branches locais (manter apenas 'dev')", variable=self.limpar_branches_repasse_var)
        self.limpar_branches_check.grid(row=4, column=0, padx=10, pady=(0,10), sticky="w")

    def create_auditoria_frame(self):
        self.frame_auditoria = ctk.CTkFrame(self)
        self.frame_auditoria.grid_columnconfigure(1, weight=1)

        project_selector = self._create_project_selector(self.frame_auditoria)
        project_selector.grid(row=0, column=0, columnspan=2, padx=5, pady=5, sticky="ew")

        ctk.CTkLabel(self.frame_auditoria, text="Versão Antiga:").grid(row=1, column=0, padx=10, pady=(10,5), sticky="w")
        self.versao_antiga_entry = ctk.CTkEntry(self.frame_auditoria, textvariable=self.versao_antiga_var)
        self.versao_antiga_entry.grid(row=1, column=1, padx=10, pady=(10,5), sticky="ew")
        ctk.CTkLabel(self.frame_auditoria, text="Versão Nova:").grid(row=2, column=0, padx=10, pady=(5,10), sticky="w")
        self.versao_nova_entry = ctk.CTkEntry(self.frame_auditoria, textvariable=self.versao_nova_var)
        self.versao_nova_entry.grid(row=2, column=1, padx=10, pady=(5,10), sticky="ew")

    def update_project_selection(self):
        project = self.project_var.get().lower()
        self.repo_base_var.set(self.cfg.get(f"repo_base_{project}", ""))
    
    def update_operation_mode(self):
        mode = self.operation_mode.get()
        
        self.frame_padrao.grid_forget()
        self.frame_repasse.grid_forget()
        self.frame_auditoria.grid_forget()
        
        self.update_project_selection()
        self.repo_base_entry.configure(state="normal")

        if mode == "padrao":
            self.frame_padrao.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
            self.run_button.configure(text="Executar Sincronização")
            self.user_entry.configure(state="normal")
        elif mode == "repasse":
            self.frame_repasse.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
            self.run_button.configure(text="Preparar Repasse")
            self.user_entry.configure(state="normal")
        elif mode == "auditoria":
            self.frame_auditoria.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
            self.run_button.configure(text="Iniciar Auditoria")
            self.user_entry.configure(state="disabled")

    def on_run(self):
        mode = self.operation_mode.get()
        if mode == "padrao" and not self.branch_var.get().strip():
            messagebox.showwarning("Aviso", "Informe a branch para sincronização.")
            return
        if mode == "auditoria" and not self.versao_antiga_var.get().strip() and not self.versao_nova_var.get().strip():
            messagebox.showwarning("Aviso", "Informe ao menos uma versão para a auditoria.")
            return
        
        self.log_textbox.delete('1.0', "end")
        self.toggle_widgets_state('disabled')
        self.log_queue = queue.Queue()
        threading.Thread(target=worker_thread, args=(self,), daemon=True).start()
        self.after(100, self.process_log_queue)

    def log_write(self, text):
        self.log_textbox.insert("end", text + "\n")
        self.log_textbox.see("end")

    def process_log_queue(self):
        try:
            while not self.log_queue.empty():
                message = self.log_queue.get_nowait()
                if message == "##DONE##":
                    self.toggle_widgets_state('normal')
                    return
                self.log_write(message)
        except queue.Empty:
            pass
        
        self.after(100, self.process_log_queue)

    def toggle_widgets_state(self, state):
        containers_to_toggle = [
            self.frame_padrao.master.grid_slaves(row=1, column=0)[0], 
            self.frame_padrao, self.frame_repasse, self.frame_auditoria,
            self.frame_padrao.master.grid_slaves(row=3, column=0)[0],
            self.log_textbox.master.grid_slaves(row=0, column=0)[0]
        ]

        for container in containers_to_toggle:
            for widget in container.winfo_children():
                if isinstance(widget, ctk.CTkFrame):
                    for sub_widget in widget.winfo_children():
                         if hasattr(sub_widget, 'configure'):
                            try: sub_widget.configure(state=state)
                            except Exception: pass
                if hasattr(widget, 'configure'):
                    try: widget.configure(state=state)
                    except Exception: pass
        
        if state == 'normal':
            self.update_operation_mode()

    def open_repo_base(self):
        path = self.repo_base_var.get().strip()
        if os.path.exists(path):
            try: 
                os.startfile(path)
            except Exception as e: 
                messagebox.showerror("Erro", f"Não foi possível abrir a pasta: {e}")
        else:
            messagebox.showwarning("Aviso", "A pasta base não existe.")

    def on_save_cfg(self):
        current_project_key = f"repo_base_{self.project_var.get().lower()}"
        self.cfg[current_project_key] = self.repo_base_var.get().strip()

        self.cfg['user_origin'] = self.user_var.get().strip()
        self.cfg['fetch_tags'] = self.fetch_tags_var.get()
        self.cfg['last_project'] = self.project_var.get()
        
        if save_config(self.cfg):
            messagebox.showinfo("Salvo", f"Configurações salvas em:\n{CONFIG_FILE}")
        else:
            messagebox.showerror("Erro", "Falha ao salvar configurações.")

if __name__ == '__main__':
    if sys.platform == "win32":
        myappid = 'mycompany.syncfantasma.modern.1.0' 
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    
    app = App()
    
    icon_path = os.path.join(application_path, "SyncFantasma.ico")
    if os.path.exists(icon_path):
        app.iconbitmap(icon_path)

    app.mainloop()