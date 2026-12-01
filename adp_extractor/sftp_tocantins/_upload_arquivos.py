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
from sp_connector import sharepoint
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
LOCAL_DIR = r"C:\scripts\datainsights\python_scripts\sftp_tocantins"

# Listar todos os arquivos que precisam ser atualizados no Sharepoint
# -------------------------------------------------------------------------------------------------------------------
ARQUIVOS_01 = ["Dash_Geral_sem_demitidos.txt", "Dash_Hist_Salario.txt", "Dash_Hist_Lotacao.txt", 
               "Dash_Hist_Funcao.txt", "Dash_Hist_Afastamento.txt", "Dash_Demitidos.txt"]
ARQUIVOS_02 = ["Dash_Motivo_Rescisao.txt","Dash_Turnover.txt"]

def upload():

    # Ativação de instância do GraphAPI para conectar ao Sharepoint
    # -------------------------------------------------------------------------------------------------------------------
    enc = Encrypytor()
    sp_credentials = enc.load_credentials(
        'C:\\scripts\\datainsights\\python_scripts\\_credentials\\sp_credentials.json',
        'C:\\scripts\\datainsights\\python_scripts\\_credentials\\.key'
    )
    sp = sharepoint(sp_credentials['user'], sp_credentials['password'],"https://fertilizantes.sharepoint.com/sites/RH-Dashboards/")
    sp.connect()

    # ETAPA 01: Dash_Geral_sem_demitidos.txt >> com marcador de competência
    # -------------------------------------------------------------------------------------------------------------------
    try:
           
        nome_atual = "Dash_Geral_sem_demitidos.txt"
        sufixo = datetime.today().strftime("%Y%m")
        nome_base, extensao = os.path.splitext(nome_atual)
        nome_base = nome_base.replace('Dash','Dashboard')
        novo_nome = f"{nome_base}_{sufixo}{extensao}"

        # Criar cópia do arquivo com o novo nome na pasta local
        caminho_atual = os.path.join(LOCAL_DIR, nome_atual)
        caminho_novo = os.path.join(LOCAL_DIR, novo_nome)
        shutil.copy(caminho_atual, caminho_novo)
        
        # Upload do arquivo para o Sharepoint
        sp.upload("Documentos Compartilhados/Bases/Bases_Employeelist", f"{novo_nome}")
        ARQUIVOS_01.remove('Dash_Geral_sem_demitidos.txt')
        os.remove(os.path.join(LOCAL_DIR, novo_nome))
        os.remove(os.path.join(LOCAL_DIR, nome_atual))
        
        print(f"✓ SUCCESS: Dash_Geral_sem_demitidos.txt atualizado como {novo_nome}")

    except Exception as erro:
        print(f"✗ ERROR: Dash_Geral_sem_demitidos NÃO ATUALIZADO - {str(erro).strip()}")

    # ETAPA 02: Arquivos restantes da Base Employee
    # -------------------------------------------------------------------------------------------------------------------
    for arquivo in ARQUIVOS_01:
        try:
            print(f"↻ PROCESSANDO: {arquivo}")
            novo_nome = arquivo.replace('Dash','Dashboard').replace('Lotacao','Lotação')
            path_origem = os.path.join(LOCAL_DIR, arquivo)
            path_destino = os.path.join(LOCAL_DIR, novo_nome)

            if os.path.exists(path_origem):
                shutil.copy2(path_origem, path_destino)
                print(f"  ↳ Renomeado: {arquivo} → {novo_nome}")
            else:
                print(f"  ↳ Arquivo {arquivo} não localizado")
                continue

            sp.upload("Documentos Compartilhados/Bases/Bases_Employeelist", f'{novo_nome}')
            # os.remove(os.path.join(LOCAL_DIR, novo_nome))
            # os.remove(os.path.join(LOCAL_DIR, arquivo))
            print(f"  ↳ ✓ Upload concluído: {novo_nome}")

        except Exception as erro:
            print(f"  ↳ ✗ ERRO: {arquivo} - {str(erro).strip()}")

    # ETAPA 03: Dash_Centro_de_Custo_FTO.txt >> com marcador de competência
    # -------------------------------------------------------------------------------------------------------------------
    try:
        nome_atual = "Dash_Centro_de_Custo_FTO.txt"
        sufixo = datetime.today().strftime("%Y%m")
        nome_base, extensao = os.path.splitext(nome_atual)
        nome_base = nome_base.replace('Dash','Dashboard').replace('_FTO','')
        novo_nome = f"{nome_base}_{sufixo}{extensao}"

        caminho_atual = os.path.join(LOCAL_DIR, nome_atual)
        caminho_novo = os.path.join(LOCAL_DIR, novo_nome)
        shutil.copy2(caminho_atual, caminho_novo)
        
        sp.upload("Documentos Compartilhados/Bases/Bases_Centro_de_Custo", f"{novo_nome}")
        # os.remove(os.path.join(LOCAL_DIR, novo_nome))
        # os.remove(os.path.join(LOCAL_DIR, nome_atual))
        
        print(f"✓ SUCCESS: Dash_Centro_de_Custo_FTO.txt atualizado como {novo_nome}")

    except Exception as erro:
        print(f"✗ ERROR: Dash_Centro_de_Custo_FTO NÃO ATUALIZADO - {str(erro).strip()}")

    # ETAPA 04: Arquivos da Base Turnover
    # -------------------------------------------------------------------------------------------------------------------
    for arquivo in ARQUIVOS_02:
        try:
            print(f"↻ PROCESSANDO: {arquivo}")
            novo_nome = arquivo.replace('Dash','Dashboard')
            path_origem = os.path.join(LOCAL_DIR, arquivo)
            path_destino = os.path.join(LOCAL_DIR, novo_nome)

            if os.path.exists(path_origem):
                shutil.copy2(path_origem, path_destino)
                print(f"  ↳ Renomeado: {arquivo} → {novo_nome}")
            else:
                print(f"  ↳ Arquivo {arquivo} não localizado")
                continue

            sp.upload("Documentos Compartilhados/Bases/Bases_Turnover", f'{novo_nome}')
            # os.remove(os.path.join(LOCAL_DIR, novo_nome))
            # os.remove(os.path.join(LOCAL_DIR, arquivo))
            print(f"  ↳ ✓ Upload concluído: {novo_nome}")

        except Exception as erro:
            print(f"  ↳ ✗ ERRO: {arquivo} - {str(erro).strip()}")

    # ETAPA 05: Dash_CBOs.txt >> com marcador de competência
    # -------------------------------------------------------------------------------------------------------------------
    try:
        nome_atual = "Dash_CBOs.txt"
        sufixo = datetime.today().strftime("%Y%m")
        nome_base, extensao = os.path.splitext(nome_atual)
        nome_base = nome_base.replace('Dash','Dashboard')
        novo_nome = f"{nome_base}_{sufixo}{extensao}"

        caminho_atual = os.path.join(LOCAL_DIR, nome_atual)
        caminho_novo = os.path.join(LOCAL_DIR, novo_nome)
        shutil.copy2(caminho_atual, caminho_novo)
        
        sp.upload("Documentos Compartilhados/Bases/Bases_Demograficos_Aprendizes", f"{novo_nome}")
        # os.remove(os.path.join(LOCAL_DIR, novo_nome))
        # os.remove(os.path.join(LOCAL_DIR, nome_atual))
        
        print(f"✓ SUCCESS: Dash_CBOs.txt atualizado como {novo_nome}")

    except Exception as erro:
        print(f"✗ ERROR: Dash_CBOs NÃO ATUALIZADO - {str(erro).strip()}")

def upload_2():
    try:
        # Ativação de instância do GraphAPI para conectar ao Sharepoint
        # -------------------------------------------------------------------------------------------------------------------
        enc = Encrypytor()
        sp_credentials = enc.load_credentials(
            'C:\\scripts\\datainsights\\python_scripts\\_credentials\\sp_credentials.json',
            'C:\\scripts\\datainsights\\python_scripts\\_credentials\\.key'
        )
        sp = sharepoint(sp_credentials['user'], sp_credentials['password'],
                        "https://fertilizantes.sharepoint.com/sites/DiretoriadeRH-FTO/")
        sp.connect()

        # ETAPA 06: Arquivos da Base Turnover
        # -------------------------------------------------------------------------------------------------------------------
        arquivo = 'Colaboradores.xls'
        print(f"↻ PROCESSANDO: {arquivo}")
        sp.upload("Documentos Compartilhados/Remuneração/Colaboradores", f'{arquivo}')
        print(f"  ↳ ✓ Upload concluído: {arquivo}")

    except Exception as erro:
        print(f"  ↳ ✗ ERRO: {arquivo} - {str(erro).strip()}")


if __name__ == "__main__":
    upload()
    upload_2()