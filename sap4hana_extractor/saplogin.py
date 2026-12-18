import win32com.client
import winreg
import subprocess
import os
import requests
import threading
import contextlib
import logging
from datetime import datetime, date
from requests.auth import HTTPBasicAuth
import time
import json
import re

# Airflow (API REST) :: usado para disparar DAGs e checar a daily_chain do dia
AIRFLOW_URL = "http://10.91.5.34:8080/api/v1"
AIRFLOW_USER = "menestrel_api"
AIRFLOW_PASSWORD = "Zx8GzdrzxLwAg3D3dKDU90hOUCod3FOk"

FILES_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'files.json')


def garantir_pastas_saida(caminho_json=FILES_JSON):
    """
    Cria todas as pastas de saída declaradas no files.json que ainda não existem,
    para que os exports do SAP não falhem por diretório ausente.
    """
    def coletar(valor):
        if isinstance(valor, str):
            if re.match(r'^[A-Za-z]:[\\/]', valor):
                yield valor
        elif isinstance(valor, list):
            for item in valor:
                yield from coletar(item)
        elif isinstance(valor, dict):
            for item in valor.values():
                yield from coletar(item)

    try:
        with open(caminho_json, 'rb') as f:
            pastas = set(coletar(json.load(f)))
    except Exception as erro:
        logging.warning(f"files.json :: não foi possível ler {caminho_json}: {erro}")
        return

    for pasta in pastas:
        if not os.path.isdir(pasta):
            try:
                os.makedirs(pasta, exist_ok=True)
                logging.info(f"files.json :: pasta criada {pasta}")
            except Exception as erro:
                logging.warning(f"files.json :: falha ao criar {pasta}: {erro}")


ERROS_CONEXAO_SAP = ("reset by peer", "wsaeconnreset", "connection to partner", "conexão com o parceiro")


def popup_conexao_sap():
    """Texto do pop-up de queda de rede do SAP GUI aberto na tela, ou None."""
    import win32gui
    achados = []

    def coletar(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd) == "#32770":
            textos = [win32gui.GetWindowText(hwnd)]
            try:
                win32gui.EnumChildWindows(hwnd, lambda h, t: t.append(win32gui.GetWindowText(h)) or True, textos)
            except Exception:
                pass
            texto = " ".join(t for t in textos if t)
            if any(e in texto.lower() for e in ERROS_CONEXAO_SAP):
                achados.append(texto)
        return True

    win32gui.EnumWindows(coletar, None)
    return achados[0] if achados else None


def _vigiar_popup_conexao(intervalo=15):
    """
    Queda de VPN/rede abre um pop-up modal no SAP GUI ("connection reset by peer")
    que trava a chamada COM da extração até alguém clicar. Ao detectá-lo, mata o
    saplogon.exe: a chamada travada retorna erro e o retry da etapa assume.
    Vale para todas as extrações (todo engdds_* instancia SAPLogin).
    """
    while True:
        try:
            texto = popup_conexao_sap()
            if texto:
                logging.warning(f"SAP :: pop-up de queda de conexão detectado, matando saplogon.exe :: {texto[:200]}")
                subprocess.run('taskkill /f /im saplogon.exe', shell=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        except Exception as erro:
            logging.debug(f"vigia de pop-up SAP :: {erro}")
        time.sleep(intervalo)


class SAPLogin:
    def __init__(self):

        garantir_pastas_saida()

        # Uma única thread por processo, mesmo com os engdds_* recarregados a cada task.
        if not any(t.name == "vigia_popup_sap" for t in threading.enumerate()):
            threading.Thread(target=_vigiar_popup_conexao, name="vigia_popup_sap", daemon=True).start()

        # SAP via SSO: credenciais vêm do login Windows, não há usuário/senha a ler.
        self.connection = None
        self.application = None
        self.session = None
        self.sap_gui = None
    
    SAPLOGON_PATHS = [
        r"C:\Program Files\SAP\FrontEnd\SAPGUI\saplogon.exe",
        r"C:\Program Files (x86)\SAP\FrontEnd\SAPgui\saplogon.exe",
    ]

    def _pasta_sapgui(self):
        """Pasta do SAP GUI gravada pelo instalador; cai na lista fixa se o registro não tiver."""
        with contextlib.suppress(OSError):
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\SAP\SAP Shared") as k:
                pasta = winreg.QueryValueEx(k, "SAPsysdir")[0]
                if os.path.isfile(os.path.join(pasta, "saplogon.exe")):
                    return pasta
        return next((os.path.dirname(p) for p in self.SAPLOGON_PATHS if os.path.isfile(p)), None)

    def _initialize_sap_gui(self):
        self.pasta_sapgui = self._pasta_sapgui()
        if self.pasta_sapgui is None:
            raise Exception(f"saplogon.exe não encontrado (registro SAP Shared\\SAPsysdir nem {self.SAPLOGON_PATHS})")
        subprocess.Popen(os.path.join(self.pasta_sapgui, "saplogon.exe"))
        time.sleep(10)
        
        self.sap_gui = win32com.client.GetObject('SAPGUI')
        if not isinstance(self.sap_gui, win32com.client.CDispatch):
            raise Exception("SAP GUI não encontrado")
            
        self.application = self.sap_gui.GetScriptingEngine
    
    def _na_tela_de_logon(self):
        """True enquanto a sessão ainda estiver na tela de logon (SAPMSYST)."""
        try:
            self.session.findById("wnd[0]/usr/txtRSYST-BNAME")
            return True
        except Exception:
            return False

    def _aguardar_sso(self, timeout=60):
        """
        Aguarda a autenticação SSO concluir: sessão livre e fora da tela de logon,
        ou com o pop-up de múltiplos logins aberto. Se o tempo esgotar, levanta
        exceção — mesmo efeito de um login com senha que falhou.
        """
        for _ in range(timeout):
            try:
                if not self.session.Busy:
                    with contextlib.suppress(Exception):
                        self.session.findById("wnd[1]")
                        return
                    if not self._na_tela_de_logon():
                        self.session.findById("wnd[0]/tbar[0]/okcd")
                        return
            except Exception as erro:
                logging.debug(f"SSO :: sessão ainda indisponível: {erro}")
            time.sleep(1)

        raise Exception(f"SSO não autenticou em {timeout}s (sessão presa na tela de logon)")

    SAP_SYSTEM, SAP_CLIENT = "PRD", "600"

    def _abrir_conexao(self, connection_name, lang, timeout=60):
        """
        sapshcut abre a conexão SSO já no idioma pedido (-language): dispensa ZPT/ZEN.
        Ele se anexa ao saplogon aberto; a conexão nova é a que não existia antes.
        """
        antes = {self.application.Children(i).Id for i in range(self.application.Children.Count)}
        sapshcut = os.path.join(self.pasta_sapgui, "sapshcut.exe")
        subprocess.Popen(f'"{sapshcut}" -sysname="{connection_name}" -system={self.SAP_SYSTEM} '
                         f'-client={self.SAP_CLIENT} -language={lang} -command=SESSION_MANAGER')
        for _ in range(timeout):
            time.sleep(1)
            with contextlib.suppress(Exception):
                for i in range(self.application.Children.Count):
                    con = self.application.Children(i)
                    if con.Id not in antes and con.Children.Count > 0:
                        return con
        raise Exception(f"sapshcut não abriu a conexão {connection_name} ({lang}) em {timeout}s")

    def _perform_login(self, connection_name, lang):
        # Com SSO não há tela de logon: o idioma vai no -language do sapshcut.
        self.connection = self._abrir_conexao(connection_name, lang)
        self.session = self.connection.Children(0)

        self._aguardar_sso()

        # -- POP-UPS DE LOGON --
        # Logon em PT abre um pop-up de aviso antes; pode vir também o de múltiplos
        # logins. Trata até 3 em sequência, sempre pelo ID (vale em PT ou EN).
        for _ in range(3):
            try:
                popup = self.session.findById("wnd[1]")
            except Exception:
                break  # sem pop-up: fluxo normal

            try:
                self.session.findById("wnd[1]/usr/radMULTI_LOGON_OPT1")
            except Exception:
                # Não é o de múltiplos logins (ex.: aviso do logon em PT): confirma com Enter.
                logging.info(f"SAP :: pop-up no login confirmado: {popup.Text}")
                with contextlib.suppress(Exception):
                    popup.sendVKey(0)
                self._aguardar_sso()
                continue

            logging.info("Múltiplos logins detectados — mantendo sessão atual e encerrando as antigas.")
            try:
                self.session.findById("wnd[1]/usr/radMULTI_LOGON_OPT1").select()
            except Exception as erro:
                # Caso wnd[1]/usr/radMULTI_LOGON_OPT1 não esteja selecionável,
                # forçar a seleção do botão de logon pelo índice.
                logging.debug(f"radMULTI_LOGON_OPT1 não selecionável, tentando fallback por índice: {erro}")
                try:
                    radio_area = self.session.findById("wnd[1]/usr")
                    for i in range(radio_area.Children.Count):
                        child = radio_area.Children(i)
                        if child.Type == "RadioButton" and i == 1:
                            child.select()
                            break
                except Exception as erro_fallback:
                    logging.warning(f"Fallback de seleção do botão de logon falhou: {erro_fallback}")
            self.session.findById("wnd[1]/tbar[0]/btn[0]").press()
            self._aguardar_sso()

        if self._na_tela_de_logon():
            raise Exception("SSO :: sessão continua na tela de logon após o login")

        if self.session.Info.Language != lang:
            logging.warning(f"SAP :: pedido {lang}, sessão abriu em {self.session.Info.Language}")

        return self.session

    def login_to_s4hana(self, lang = 'EN'):
        """Login SAP4HANA"""
        try:
            with self.login_watchdog(120):
                self._initialize_sap_gui()
                logging.info('SAP :: sessão iniciada')
                return self._perform_login("SAP S/4 HANA PROD (SSO)", lang)
        except Exception as e:
            self.cleanup()
            raise Exception(f"Falha ao realizar o login no SAP4HANA: {str(e)}") from e
    
    # ---------------------------------------------------------------------------------------
    # DEPRECADO :: O SISTEMA SAP ECC FOI CONGELADO E USA-SE APENAS O SAP4HANA
    # def login_to_ecc(self, username="mribeiro.fto", password="*********"):
    #     """Login ECC"""
    #     try:
    #         self._initialize_sap_gui()
    #         return self._perform_login(".SAP ECC Heringer PROD", username, password)
    #     except Exception as e:
    #         self.cleanup()
    #         raise Exception(f"ECC login failed: {str(e)}")
    # ---------------------------------------------------------------------------------------
    
    def cleanup(self):
        """
        Reseta os parâmentros de conexão com o SAP4HANA: sessão, conexão, aplicação, etc.
        """
        self.session = None
        self.connection = None
        self.application = None
        self.sap_gui = None


    def limpar_processos(self, silent = True):
        """ 
        Encerrar os processos em execução e limpar a sessão do SAP4HANA.
        Dessa forma, o processo é liberado para uma nova execução.
        """
        # processos = ['saplogon.exe', 'notepad.exe', 'cmd.exe', 'excel.exe', 'sublime_text.exe']
        processos = ['saplogon.exe', 'notepad.exe', 'excel.exe', 'sublime_text.exe']
        for processo in processos:

            subprocess.run(f'taskkill /f /im {processo}',
                            shell = True, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout = 2)
        
        logging.info('SAP :: processos encerrados')


    def kill_excel(self):
        """
        Encerra qualquer processo excel.exe órfão antes de iniciar um novo export &XXL,
        evitando que uma instância travada de uma iteração anterior intercepte o OLE call.
        """
        subprocess.run('taskkill /f /im excel.exe',
                        shell=True, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, timeout=2)


    def kill_saplogon(self):
        """
        Encerra o saplogon.exe. Usado pelo login_watchdog quando o handshake de
        login (OpenConnection/findById) trava, para forçar a chamada COM
        bloqueada a retornar com erro em vez de travar o processo para sempre.
        """
        logging.warning("login_watchdog :: timeout atingido, matando saplogon.exe (login travado)")
        subprocess.run('taskkill /f /im saplogon.exe',
                        shell=True, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, timeout=2)


    @contextlib.contextmanager
    def login_watchdog(self, timeout=120):
        """
        Mata o saplogon.exe caso o login no SAP4HANA (_initialize_sap_gui +
        _perform_login) trave por mais de `timeout` segundos. Mesma lógica do
        export_watchdog: o taskkill roda em outra thread e não toca em objetos
        COM, então é seguro mesmo com a chamada SAP bloqueada na thread
        principal — ele só derruba o processo saplogon por fora, o que faz a
        chamada COM travada retornar com erro (permitindo o retry) em vez de
        travar para sempre.
        """
        timer = threading.Timer(timeout, self.kill_saplogon)
        timer.start()
        try:
            yield
        finally:
            timer.cancel()


    @contextlib.contextmanager
    def export_watchdog(self, timeout=180):
        """
        Inicia um watchdog que mata o excel.exe órfão caso o trecho de export &XXL
        trave por mais de `timeout` segundos. O taskkill roda em outra thread e não
        toca em objetos COM, então é seguro mesmo com a chamada SAP bloqueada na
        thread principal — ele só derruba o processo Excel por fora, o que faz a
        chamada COM travada retornar com erro em vez de travar para sempre.
        """
        timer = threading.Timer(timeout, self.kill_excel)
        timer.start()
        try:
            yield
        finally:
            timer.cancel()


    def trigger_airflow_dag(self,dag_name):
        """
        Cria um módulo capaz de gatilhar uma [D][A][G] através de seu nome no servidor
        """
        # Dados do Servidor
        airflow_url = f"{AIRFLOW_URL}/dags/{dag_name}/dagRuns" 
        

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        payload = {
            "conf": {},
            "dag_run_id": "MENESTREL__" + datetime.now().strftime("%Y-%m-%dT%H-%M-%S_%f")
        }
        
        try:
            response = requests.post(
                airflow_url,
                json=payload,
                headers=headers,
                auth=HTTPBasicAuth(AIRFLOW_USER, AIRFLOW_PASSWORD),
                timeout=10 
            )
            response.raise_for_status()
            j = response.json()
            logging.info(f"[D][A][G] {j.get('dag_id')} disparada :: {j.get('dag_run_id')} ({j.get('state')})")
        except requests.exceptions.HTTPError as e:
            logging.error(f"HTTP Error: {e.response.text}", exc_info=True)
        except Exception as e:
            logging.error(f"Falha em iniciar a [D][A][G]: {str(e)}", exc_info=True)

    def daily_chain_disparada_hoje(self):
        """
        True se o Airflow já tem uma minio_daily_chain disparada pelo Menestrel
        hoje (por qualquer máquina: dag_run_id 'MENESTREL__<data local>').
        None se o Airflow não respondeu — quem chama decide pelo estado local.
        """
        try:
            r = requests.get(
                f"{AIRFLOW_URL}/dags/minio_daily_chain/dagRuns",
                params={"order_by": "-start_date", "limit": 20},
                auth=HTTPBasicAuth(AIRFLOW_USER, AIRFLOW_PASSWORD),
                timeout=10
            )
            r.raise_for_status()
            prefixo = f"MENESTREL__{date.today().isoformat()}"
            return any(run["dag_run_id"].startswith(prefixo) for run in r.json()["dag_runs"])
        except Exception as erro:
            logging.warning(f"Airflow :: não foi possível checar a daily_chain de hoje: {erro}")
            return None

    def limpar_variaveis():
        """Limpa variáveis para evitar conflitos entre scripts"""
        for var in list(globals().keys()):
            if not var.startswith('_') and var not in ['SAPLogin', 'date', 'timedelta', 'pd', 'time', 'os', 'end', 'dt']:
                del globals()[var]
        import gc
        gc.collect()