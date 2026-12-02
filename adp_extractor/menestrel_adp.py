r"""
menestrel 4 ADP :: orquestrador único das 3 empresas (heringer, salitre, tocantins).
Baixa os arquivos de RH da ADP (SFTP) para a máquina local e sobe para o bucket
MinIO `adp-tmp`, do jeito que vieram (sem renomear): adp-tmp/<empresa>/<arquivo>.

Projeto isolado (não importa nada do Menestrel). Na VM:
    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt      (Linux: .venv/bin/pip)
    copiar adp_config.example.json -> adp_config.json e preencher
    .venv\Scripts\python menestrel_adp.py --agora      # roda uma vez e sai
    .venv\Scripts\python menestrel_adp.py              # agenda e fica rodando

adp_config.json tem as credenciais: está no .gitignore — o repo é PÚBLICO.
"""
import os
import sys
import json
import time
import fnmatch
import logging
import shutil
import socket
import base64
import urllib.request
import urllib.error
from datetime import datetime
from stat import S_ISREG

import paramiko
import schedule
from minio import Minio

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "adp_config.json")

SFTP_HOST = "connection-mft.latam.adp.com"
SFTP_PORT = 10022
SFTP_USER = "usr_prd_4261"
REMOTE_DIR = "./Inbox/"
HORARIOS = ["05:10", "09:10", "11:10", "15:10"]

# Nomes exatamente como os scripts sftp_*/ baixavam (mesmo Inbox para as 3 empresas).
ARQUIVOS = {
    "heringer": [
        "FH_Dashboard_Geral_sem_demitidos.txt", "FH_Dashboard_Hist_Salario.txt",
        "FH_Dashboard_Hist_Lotacao.txt", "FH_Dashboard_Hist_Funcao.txt",
        "FH_Dashboard_Hist_Afastamento.txt", "FH_Dashboard_Demitidos.txt",
        "FH_Dashboard_Motivo_Rescisao.txt", "FH_Dashboard_Turnover.txt",
        "FH_Dashboard_Centro_de_Custo.txt", "FH_Dashboard_CBOs.txt",
    ],
    "salitre": [
        "Dash_Geral_sem_demitidos_Salitre.txt", "Dash_Hist_Salario_Salitre.txt",
        "Dash_Hist_Lotação_Salitre.txt", "Dashboard_hist_Funcao_Salitre.txt",
        "Dashboard_Hist_Afastamento_Salitre.txt", "Dashboard_Demitidos_Salitre.txt",
        "Dash_Motivo_Rescisao_Salitre.txt", "Dash_Turnover_Salitre.txt",
        "Dashboard_Centro_de_Custo_Salitre.txt", "Dash_CBOs_Salitre.txt",
    ],
    "tocantins": [
        "Dash_Geral_sem_demitidos.txt", "Dash_Hist_Salario.txt", "Dash_Hist_Lotacao.txt",
        "Dash_Hist_Funcao.txt", "Dash_Hist_Afastamento.txt", "Dash_Demitidos.txt",
        "Colaboradores.xls", "Dash_Motivo_Rescisao.txt", "Dash_Turnover.txt",
        "Dash_Centro_de_Custo_FTO.txt", "Dash_CBOs.txt",
    ],
}


class MinioADP:
    """Upload mínimo para o bucket `adp`. Só grava — o usuário menestrel_adp não apaga."""
    BUCKET = "adp-tmp"

    def __init__(self, host, user, secret, secure=False):
        # ponytail: secure=False por decisão provisória (DEV sem TLS); virar True no adp_config.json quando houver HTTPS
        self.client = Minio(host, access_key=user, secret_key=secret, secure=secure)

    def upload(self, local, chave, tentativas=3):
        for i in range(1, tentativas + 1):
            try:
                self.client.fput_object(self.BUCKET, chave, local)
                logging.info(f"{self.BUCKET}/{chave} :: enviado")
                return True
            except Exception as erro:
                logging.error(f"{self.BUCKET}/{chave} :: falha no upload (tentativa {i}/{tentativas}): {erro}")
                if i < tentativas:
                    time.sleep(10)
        return False


def carregar_config():
    if not os.path.isfile(CONFIG_PATH):
        sys.exit(f"Config ausente: {CONFIG_PATH} — copie adp_config.example.json e preencha.")
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    vazios = [k for k in ("minio_host", "minio_user", "minio_secret", "sftp_key", "local_dir") if not cfg.get(k)]
    if vazios:
        sys.exit(f"adp_config.json sem valor para: {', '.join(vazios)}")
    if not os.path.isfile(cfg["sftp_key"]):
        sys.exit(f"sftp_key não encontrada: {cfg['sftp_key']}")
    return cfg


def mais_recente(listagem, padrao):
    """Arquivo mais recente que casa com o padrão e tem > 1KB (regra dos scripts antigos)."""
    candidatos = [a for a in listagem
                  if S_ISREG(a.st_mode) and fnmatch.fnmatch(a.filename, padrao) and a.st_size > 1024]
    return max(candidatos, key=lambda a: a.st_mtime) if candidatos else None


def descrever(a):
    """Tamanho e horário de modificação no Inbox — para rastrear variação de conteúdo da ADP."""
    return f"{a.st_size / 1024:,.0f} KB, gerado {datetime.fromtimestamp(a.st_mtime):%Y-%m-%d %H:%M}"


def rodada(cfg):
    logging.info("═" * 60)
    logging.info("Início :: extração ADP")
    minio = MinioADP(cfg["minio_host"], cfg["minio_user"], cfg["minio_secret"], cfg.get("minio_secure", False))
    faltando, falha_upload = [], []

    transport = paramiko.Transport(socket.create_connection((SFTP_HOST, SFTP_PORT), timeout=30))
    try:
        transport.connect(username=SFTP_USER, pkey=paramiko.RSAKey.from_private_key_file(cfg["sftp_key"]))
        sftp = paramiko.SFTPClient.from_transport(transport)
        sftp.get_channel().settimeout(300)  # download travado vira exceção em vez de pendurar o processo
        listagem = sftp.listdir_attr(REMOTE_DIR)

        for empresa, padroes in ARQUIVOS.items():
            pasta = os.path.join(cfg["local_dir"], empresa)
            os.makedirs(pasta, exist_ok=True)
            for padrao in padroes:
                remoto = mais_recente(listagem, padrao)
                if not remoto:
                    pequenos = [descrever(a) for a in listagem if fnmatch.fnmatch(a.filename, padrao)]
                    motivo = f"existe mas ≤ 1 KB ({'; '.join(pequenos)})" if pequenos else "ausente"
                    logging.warning(f"{empresa}/{padrao} :: não obtido no Inbox da ADP — {motivo}")
                    faltando.append(f"{empresa}/{padrao}")
                    continue
                nome = remoto.filename
                local = os.path.join(pasta, nome)
                try:
                    sftp.get(REMOTE_DIR + nome, local)
                    logging.info(f"{empresa}/{nome} :: baixado ({descrever(remoto)})")
                except Exception:
                    logging.error(f"{empresa}/{nome} :: falha no download", exc_info=True)
                    faltando.append(f"{empresa}/{nome}")
                    continue
                if not minio.upload(local, f"{empresa}/{nome}"):
                    falha_upload.append(f"{empresa}/{nome}")
    finally:
        transport.close()

    if faltando:
        logging.error(f"Arquivos não obtidos ({len(faltando)}): {', '.join(faltando)}")
    if falha_upload:
        logging.error(f"Uploads com falha ({len(falha_upload)}): {', '.join(falha_upload)}")
    ok = not (faltando or falha_upload)
    logging.info(f"Final :: extração ADP — {'OK' if ok else 'COM FALHAS'}")
    # Dispara sempre: arquivo que faltou fica com a versão anterior no adp-tmp, e o datamart
    # grava o timestamp de origem por arquivo — o atraso fica visível, não escondido.
    if not ok:
        logging.warning("[D][A][G] minio_adp :: rodada COM FALHAS — disparando mesmo assim")
    disparar_dag(cfg)
    return ok


def disparar_dag(cfg, dag_id="minio_adp"):
    """Dispara a DAG do datamart ADP no Airflow. Sem airflow_url no config = gatilho desligado.
    Nunca derruba a rodada: os arquivos já estão no adp-tmp."""
    if not cfg.get("airflow_url"):
        logging.info(f"[D][A][G] {dag_id} :: gatilho desligado (sem airflow_url no adp_config.json)")
        return
    url = f"{cfg['airflow_url'].rstrip('/')}/api/v1/dags/{dag_id}/dagRuns"
    corpo = json.dumps({"conf": {}, "dag_run_id": f"MENESTREL_ADP__{datetime.now():%Y-%m-%dT%H-%M-%S_%f}"}).encode()
    auth = base64.b64encode(f"{cfg['airflow_user']}:{cfg['airflow_password']}".encode()).decode()
    req = urllib.request.Request(url, data=corpo, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json", "Authorization": f"Basic {auth}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            j = json.load(r)
        logging.info(f"[D][A][G] {j.get('dag_id')} disparada :: {j.get('dag_run_id')} ({j.get('state')})")
    except urllib.error.HTTPError as e:
        nivel = logging.WARNING if e.code == 404 else logging.ERROR  # 404 = DAG ainda não publicada no Airflow
        logging.log(nivel, f"[D][A][G] {dag_id} :: HTTP {e.code} — {e.read().decode(errors='replace')[:300]}")
    except Exception as e:
        logging.error(f"[D][A][G] {dag_id} :: falha ao disparar — {e}")


def rodada_segura(cfg):
    try:
        return rodada(cfg)
    except Exception:
        logging.error("Erro crítico na extração ADP", exc_info=True)
        return False


# Cores ANSI puras (mesmo visual do menestrel.py sem depender de colorama).
CIANO, BRANCO, VERDE, AMARELO, VERMELHO, RESET = (f"\033[{c}m" for c in (36, 97, 92, 93, 91, 0))

HEADER = f"""{CIANO}
╭┬╮╭─╴╭╮╷╭─╴╭─╮╶┬╴╭─╮╭─╴╷      ╭─╮┌─╮╭─╮
│││├╴ │╰┤├╴ ╰─╮ │ ├┬╯├╴ │    4 ├─┤│ │├─╯
╵ ╵╰─╴╵ ╵╰─╴╰─╯ ╵ ╵╰╴╰─╴╰─╴    ╵ ╵└─╯╵
{RESET}"""


def print_header(cfg):
    w = min(shutil.get_terminal_size().columns, 84)
    print(HEADER)
    print(f"{BRANCO}{'═' * w}")
    print(f"Extrator ADP :: SFTP → MinIO {cfg['minio_host']}/{MinioADP.BUCKET}")
    print(f"Inicializado {datetime.now():%Y-%m-%d %H:%M:%S} @{socket.gethostname()}")
    print(f"{VERDE}Rodadas agendadas: {', '.join(HORARIOS)}")
    print(f"{BRANCO}{'═' * w}{RESET}")


class _ConsoleFormatter(logging.Formatter):
    """Igual ao console do menestrel.py: 'HH:MM:SS » msg', ! aviso, x erro, + sucesso."""
    _COR = {logging.WARNING: (AMARELO, '! '), logging.ERROR: (VERMELHO, 'x '), logging.CRITICAL: (VERMELHO, 'x ')}

    def format(self, record):
        msg = super().format(record)
        cor, marca = self._COR.get(record.levelno, ('', ''))
        if record.levelno == logging.INFO and (msg.endswith('— OK') or 'disparada ::' in msg):
            cor, marca = VERDE, '  + '
        hora, _, resto = msg.partition(' ')
        return f"{hora} » {cor}{marca}{resto}{RESET if cor else ''}"


def configurar_log():
    if os.name == "nt":
        os.system("")  # liga as sequências ANSI no console clássico do Windows
    for s in (sys.stdout, sys.stderr):
        if s:  # saída redirecionada (cp1252) não pode derrubar o processo por causa do logo
            s.reconfigure(errors="replace")
    console = logging.StreamHandler()
    console.setFormatter(_ConsoleFormatter('%(asctime)s %(message)s', datefmt='%H:%M:%S'))
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=[logging.FileHandler(os.path.join(BASE_DIR, 'menestrel_adp.log'), encoding='utf-8'), console],
        force=True,
    )
    logging.getLogger("paramiko").setLevel(logging.WARNING)


if __name__ == "__main__":
    if os.name == "nt":
        os.system("title menestrel 4 ADP")
    configurar_log()
    cfg = carregar_config()
    print_header(cfg)

    if "--agora" in sys.argv:
        sys.exit(0 if rodada_segura(cfg) else 1)

    # VM desliga e perde horários: toda subida já faz uma rodada (upload só sobrescreve, é idempotente).
    # ponytail: sem controle de "última rodada OK"; se o loop cair em ciclo, cada relançamento do watchdog bate no SFTP
    rodada_segura(cfg)

    for h in HORARIOS:
        schedule.every().day.at(h).do(rodada_segura, cfg)
    logging.info(f"Rodadas agendadas: {', '.join(HORARIOS)}")
    while True:
        try:
            schedule.run_pending()
        except Exception:
            logging.critical("Loop principal caiu", exc_info=True)
            raise
        time.sleep(30)
