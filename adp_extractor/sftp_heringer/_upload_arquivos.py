# Listagem de Bibliotecas
# -------------------------------------------------------------------------------------------------------------------
import pandas as pd
import sys
import os
import fnmatch
import paramiko
from stat import S_ISREG
from datetime import datetime
main_path = 'C:\scripts\datainsights'
sys.path.append('C:\scripts\datainsights\python_scripts\_modules')
from sp_connector_fh import sharepoint
from crypto import Encrypytor
import shutil
import urllib.parse
import fnmatch
import paramiko
from stat import S_ISREG

# Configurações de conexão
# -------------------------------------------------------------------------------------------------------------------
HOST = "connection-mft.latam.adp.com"
PORT = 10022
USERNAME = "usr_prd_4261"
PRIVATE_KEY_PATH = r"C:\scripts\datainsights\python_scripts\sftp\KEY_SFTP.pem"
REMOTE_DIR = "./Inbox/"
LOCAL_DIR = r"C:\scripts\datainsights\python_scripts\sftp_heringer"

# Listar todos os arquivos que precisam ser atualizados no Sharepoint
# -------------------------------------------------------------------------------------------------------------------
ARQUIVOS_01 = ["FH_Dashboard_Geral_sem_demitidos.txt", "FH_Dashboard_Hist_Salario.txt", "FH_Dashboard_Hist_Lotacao.txt", 
               "FH_Dashboard_Hist_Funcao.txt", "FH_Dashboard_Hist_Afastamento.txt", "FH_Dashboard_Demitidos.txt"]
ARQUIVOS_02 = ["FH_Dashboard_Motivo_Rescisao.txt","FH_Dashboard_Turnover.txt"]

def upload():

    # Ativação de instância do GraphAPI para conectar ao Sharepoint
    # -------------------------------------------------------------------------------------------------------------------
    enc = Encrypytor()
    sp_credentials = enc.load_credentials(
        'C:\\scripts\\datainsights\\python_scripts\\_credentials\\sp_credentials_fh.json',
        'C:\\scripts\\datainsights\\python_scripts\\_credentials\\.key'
    )
    sp = sharepoint(sp_credentials['user'], sp_credentials['password'],"https://heringercombr.sharepoint.com/sites/RH-Heringer")
    sp.connect()

    os.chdir(LOCAL_DIR)
    print(f">> DIRETÓRIO DE TRABALHO PARA UPLOAD: {os.getcwd()}")

    arquivos_01 = ARQUIVOS_01.copy()
    arquivos_02 = ARQUIVOS_02.copy()

    # ETAPA 01: Dash_Geral_sem_demitidos.txt >> com marcador de competência
    # -------------------------------------------------------------------------------------------------------------------
    try:
           
        nome_atual = "FH_Dashboard_Geral_sem_demitidos.txt"
        sufixo = datetime.today().strftime("%Y%m")
        nome_base, extensao = os.path.splitext(nome_atual)
        nome_base = nome_base.replace('FH_Dash_', 'FH_Dashboard_')
        novo_nome = f"{nome_base}_{sufixo}{extensao}"

        # Criar cópia do arquivo com o novo nome na pasta local
        caminho_atual = os.path.join(LOCAL_DIR, nome_atual)
        caminho_novo = os.path.join(LOCAL_DIR, novo_nome)
        shutil.copy(caminho_atual, caminho_novo)
        
        # Upload do arquivo para o Sharepoint
        print(f"  ↳ Conferência local: {os.path.join(LOCAL_DIR, novo_nome)} | Existe? {os.path.exists(os.path.join(LOCAL_DIR, novo_nome))}")

        sp.upload("Documentos Compartilhados/RH - Dashboard/Bases/Bases_Employeelist", f"{novo_nome}")
        print(f"  ↳ ✓ Upload concluído: {novo_nome}")
        # ARQUIVOS_01.remove('FH_Dashboard_Geral_sem_demitidos.txt')
        arquivos_01.remove('FH_Dashboard_Geral_sem_demitidos.txt')
        os.remove(os.path.join(LOCAL_DIR, novo_nome))
        os.remove(os.path.join(LOCAL_DIR, nome_atual))
        
        print(f"✓ SUCCESS: Dash_Geral_sem_demitidos.txt atualizado como {novo_nome}")

    except Exception as erro:
        print(f"✗ ERROR: Dash_Geral_sem_demitidos NÃO ATUALIZADO - {str(erro).strip()}")

    # ETAPA 02: Arquivos restantes da Base Employee
    # -------------------------------------------------------------------------------------------------------------------
    for arquivo in arquivos_01:
        try:
            print(f"↻ PROCESSANDO: {arquivo}")

            novo_nome = arquivo.replace('FH_Dash_', 'FH_Dashboard_').replace('Lotacao','Lotação')
            path_origem = os.path.join(LOCAL_DIR, arquivo)
            path_destino = os.path.join(LOCAL_DIR, novo_nome)

            if not os.path.exists(path_origem):
                print(f"  ↳ Arquivo {arquivo} não localizado")
                continue

            if os.path.abspath(path_origem) != os.path.abspath(path_destino):
                shutil.copy2(path_origem, path_destino)
                print(f"  ↳ Renomeado: {arquivo} → {novo_nome}")
            else:
                print(f"  ↳ Nome mantido: {arquivo}")

            print(f"  ↳ Conferência local: {os.path.join(LOCAL_DIR, novo_nome)} | Existe? {os.path.exists(os.path.join(LOCAL_DIR, novo_nome))}")

            sp.upload("Documentos Compartilhados/RH - Dashboard/Bases/Bases_Employeelist", f'{novo_nome}')
            print(f"  ↳ ✓ Upload concluído: {novo_nome}")

        except Exception as erro:
            print(f"  ↳ ✗ ERRO: {arquivo} - {str(erro).strip()}")

    # ETAPA 03: FH_Dash_Centro_de_Custo.txt >> com marcador de competência
    # -------------------------------------------------------------------------------------------------------------------
    try:
        nome_atual = "FH_Dashboard_Centro_de_Custo.txt"
        sufixo = datetime.today().strftime("%Y%m")
        nome_base, extensao = os.path.splitext(nome_atual)
        nome_base = nome_base.replace('FH_Dash_', 'FH_Dashboard_').replace('_FH','')
        novo_nome = f"{nome_base}_{sufixo}{extensao}"

        caminho_atual = os.path.join(LOCAL_DIR, nome_atual)
        caminho_novo = os.path.join(LOCAL_DIR, novo_nome)
        shutil.copy2(caminho_atual, caminho_novo)

        print(f"  ↳ Conferência local: {os.path.join(LOCAL_DIR, novo_nome)} | Existe? {os.path.exists(os.path.join(LOCAL_DIR, novo_nome))}")
        
        sp.upload("Documentos Compartilhados/RH - Dashboard/Bases/Bases_Centro_de_Custo", f"{novo_nome}")
        # os.remove(os.path.join(LOCAL_DIR, novo_nome))
        # os.remove(os.path.join(LOCAL_DIR, nome_atual))
        
        print(f"✓ SUCCESS: Dash_Centro_de_Custo_FH.txt atualizado como {novo_nome}")

    except Exception as erro:
        print(f"✗ ERROR: Dash_Centro_de_Custo_FH NÃO ATUALIZADO - {str(erro).strip()}")

    # ETAPA 04: Arquivos da Base Turnover
    # -------------------------------------------------------------------------------------------------------------------
    for arquivo in arquivos_02:
        try:
            print(f"↻ PROCESSANDO: {arquivo}")

            novo_nome = arquivo.replace('FH_Dash_', 'FH_Dashboard_')
            path_origem = os.path.join(LOCAL_DIR, arquivo)
            path_destino = os.path.join(LOCAL_DIR, novo_nome)

            if not os.path.exists(path_origem):
                print(f"  ↳ Arquivo {arquivo} não localizado")
                continue

            if os.path.abspath(path_origem) != os.path.abspath(path_destino):
                shutil.copy2(path_origem, path_destino)
                print(f"  ↳ Renomeado: {arquivo} → {novo_nome}")
            else:
                print(f"  ↳ Nome mantido: {arquivo}")

            print(f"  ↳ Conferência local: {os.path.join(LOCAL_DIR, novo_nome)} | Existe? {os.path.exists(os.path.join(LOCAL_DIR, novo_nome))}")

            sp.upload("Documentos Compartilhados/RH - Dashboard/Bases/Bases_Turnover", f'{novo_nome}')
            print(f"  ↳ ✓ Upload concluído: {novo_nome}")

        except Exception as erro:
            print(f"  ↳ ✗ ERRO: {arquivo} - {str(erro).strip()}")

    # ETAPA 05: Dash_CBOs.txt >> com marcador de competência
    # -------------------------------------------------------------------------------------------------------------------
    try:
        nome_atual = "FH_Dashboard_CBOs.txt"
        sufixo = datetime.today().strftime("%Y%m")
        nome_base, extensao = os.path.splitext(nome_atual)
        nome_base = nome_base.replace('FH_Dash_', 'FH_Dashboard_')
        novo_nome = f"{nome_base}_{sufixo}{extensao}"

        caminho_atual = os.path.join(LOCAL_DIR, nome_atual)
        caminho_novo = os.path.join(LOCAL_DIR, novo_nome)
        shutil.copy2(caminho_atual, caminho_novo)

        print(f"  ↳ Conferência local: {os.path.join(LOCAL_DIR, novo_nome)} | Existe? {os.path.exists(os.path.join(LOCAL_DIR, novo_nome))}")
        
        sp.upload("Documentos Compartilhados/RH - Dashboard/Bases/Bases_Demograficos_Aprendizes", f"{novo_nome}")
        # os.remove(os.path.join(LOCAL_DIR, novo_nome))
        # os.remove(os.path.join(LOCAL_DIR, nome_atual))
        
        print(f"✓ SUCCESS: Dash_CBOs.txt atualizado como {novo_nome}")

    except Exception as erro:
        print(f"✗ ERROR: Dash_CBOs NÃO ATUALIZADO - {str(erro).strip()}")

if __name__ == "__main__":
    upload()