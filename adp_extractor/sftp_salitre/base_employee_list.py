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
LOCAL_DIR = r"C:\scripts\datainsights\python_scripts\sftp_salitre"

# MAIN SCRIPT :: extração de dados SFTP
# -------------------------------------------------------------------------------------------------------------------
ARQUIVOS = ["Dash_Geral_sem_demitidos_Salitre.txt", "Dash_Hist_Salario_Salitre.txt", "Dash_Hist_Lotação_Salitre.txt", 
            "Dashboard_hist_Funcao_Salitre.txt", "Dashboard_Hist_Afastamento_Salitre.txt", "Dashboard_Demitidos_Salitre.txt"]

def get_latest_file(sftp, pattern):
    """
    Busca o arquivo mais recente no diretório remoto que corresponda ao padrão
    e que tenha tamanho > 1KB.
    """
    files = []
    for attr in sftp.listdir_attr(REMOTE_DIR):
        if S_ISREG(attr.st_mode) and fnmatch.fnmatch(attr.filename, pattern):
            if attr.st_size > 1024:  # mínimo 1KB
                files.append(attr)

    if not files:
        print(f"  ↳ ! Nenhum arquivo encontrado para {pattern}")
        return None

    # Pegar o mais recente pela data de modificação
    latest = max(files, key=lambda f: f.st_mtime)
    return latest.filename

def main():
    print(">> INICIANDO DOWNLOAD SFTP")
    
    key = paramiko.RSAKey.from_private_key_file(PRIVATE_KEY_PATH)
    # Conectar via SSH/SFTP
    transport = paramiko.Transport((HOST, PORT))
    transport.connect(username=USERNAME, pkey=key)
    sftp = paramiko.SFTPClient.from_transport(transport)

    try:
        for pattern in ARQUIVOS:
            print(f"↻ BUSCANDO: {pattern}")
            filename = get_latest_file(sftp, pattern)
            if filename:
                remote_path = os.path.join(REMOTE_DIR, filename)
                local_path = os.path.join(LOCAL_DIR, filename)
                print(f"  ↳ > Baixando: {filename}")
                sftp.get(remote_path, local_path)
                print(f"  ↳ ✓ Concluído: {local_path}")
            else:
                print(f"  ↳ ! Arquivo não encontrado: {pattern}")
                raise ImportError("Arquivo ausente no diretório do ADP")
                
        print("✓ DOWNLOAD SFTP CONCLUÍDO COM SUCESSO")
        
    except Exception as erro:
        print(f"✗ ERRO NO DOWNLOAD SFTP: {str(erro).strip()}")
    finally:
        sftp.close()
        transport.close()
        print(">> CONEXÃO SFTP ENCERRADA")

if __name__ == "__main__":
    main()