from saplogin import SAPLogin
from Minio import MinioConnector
import logging
import json
import time
import os
sap = SAPLogin()

# Estratégia de liberação (painel de aprovações pendentes do ag01): tabelas de configuração
# completas via SE16N, nome fixo. O histórico (CDHDR/CDPOS) foi descartado pelo Murilo (09/12):
# volume alto para um SLA cosmético; o ag01 deriva as liberações do FRGZU diário do EKKO/EBAN.
CONFIG = ["T16FS", "T16FD", "T16FW", "T16FC", "T16FV"]


def registrar_erro(erros, etapa, erro):
    logging.error(f"Erro definitivo na etapa {etapa}: {str(erro)}", exc_info=erro)
    erros.append(f"{etapa} :: {str(erro)}")
    try:
        sap.limpar_processos()
        sap.cleanup()
    except Exception as erro_cleanup:
        logging.debug(f"Falha ao limpar processos após erro definitivo em {etapa}: {erro_cleanup}")


def executar_com_retry(erros, etapa, funcao, tentativas=3, intervalo=60, **kwargs):
    ultimo_erro = None
    for tentativa in range(1, tentativas + 1):
        try:
            logging.info(f"{etapa} :: tentativa {tentativa}/{tentativas}")
            funcao(**kwargs)
            logging.info(f"{etapa} :: concluído com sucesso")
            return True
        except Exception as erro:
            ultimo_erro = erro
            logging.error(f"Erro na etapa {etapa} durante tentativa {tentativa}/{tentativas}: {str(erro)}", exc_info=erro)
            try:
                sap.limpar_processos()
                sap.cleanup()
            except Exception as erro_cleanup:
                logging.debug(f"Falha ao limpar processos após tentativa de {etapa}: {erro_cleanup}")
            if tentativa < tentativas:
                logging.info(f"{etapa} será tentado novamente em {intervalo} segundos...")
                time.sleep(intervalo)
    registrar_erro(erros, etapa, ultimo_erro)
    return False


def se16n_export(tabela, path, nome):
    """SE16N em `tabela`, sem filtro -> path/nome.
    Devolve False se a tabela vier vazia (aviso, sem arquivo); erro do SAP levanta."""
    local = os.path.join(path, nome)
    if os.path.exists(local):  # sem sobra da rodada anterior subindo como se fosse nova
        os.remove(local)

    session = sap.login_to_s4hana()
    try:
        session.FindById("wnd[0]").SendVKey(0)
    except Exception as erro:
        logging.debug(f"Pop-up opcional nao tratado: {erro}")

    session.findById("wnd[0]/tbar[0]/okcd").text = "/nSE16N"
    session.findById("wnd[0]").sendVKey(0)
    session.findById("wnd[0]/usr/ctxtGD-TAB").text = tabela
    session.findById("wnd[0]").sendVKey(0)
    session.findById("wnd[0]/usr/txtGD-MAX_LINES").text = ""
    session.findById("wnd[0]").sendVKey(0)
    session.findById("wnd[0]/tbar[1]/btn[8]").press()

    try:
        grid = session.findById("wnd[0]/usr/cntlRESULT_LIST/shellcont/shell")
    except Exception:
        sbar = session.findById("wnd[0]/sbar")
        if sbar.messageType in ("E", "A"):  # ex.: sem autorização para a tabela
            raise RuntimeError(f"SE16N {tabela}: {sbar.text}")
        logging.warning(f"SE16N {tabela} :: sem resultado ({sbar.text!r}) - nada exportado")
        sap.cleanup()
        return False

    sap.kill_excel()
    with sap.export_watchdog(180):
        grid.pressToolbarContextButton("&MB_EXPORT")
        grid.selectContextMenuItem("&XXL")
        try:
            session.findById("wnd[1]/tbar[0]/btn[0]").press()
        except Exception as erro:
            logging.debug(f"Pop-up opcional nao tratado: {erro}")
        session.findById("wnd[1]/usr/ctxtDY_PATH").setFocus()
        session.findById("wnd[1]/usr/ctxtDY_PATH").caretPosition = 0
        session.findById("wnd[1]").sendVKey(4)
        session.findById("wnd[2]/usr/ctxtDY_PATH").text = path
        session.findById("wnd[2]/usr/ctxtDY_FILENAME").text = nome
        session.findById("wnd[2]/tbar[0]/btn[11]").press()
        session.findById("wnd[1]/tbar[0]/btn[11]").press()

    sap.limpar_processos()
    sap.cleanup()
    return True


def engdds_release_strategy_main():
    """T16FS/T16FD/T16FW/T16FC/T16FV completas -> tmp/<TABELA>.XLSX (sobrescreve)."""
    logging.info("---- INICIANDO PROCESSO: ENGDDS_RELEASE_STRATEGY.PY ----")
    erros = []
    minio = MinioConnector()
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'files.json'), 'r') as file:
        path = json.load(file)['engdds_release_strategy.py']['path']

    def extrair(tabela):
        nome = f"{tabela}.XLSX"
        if se16n_export(tabela, path, nome):
            minio.upload_or_queue(minio.buffer_creator(path, nome), 'tmp', nome)
            logging.info(f"tmp/{nome} enviado")

    for tabela in CONFIG:
        executar_com_retry(erros, f"SE16N {tabela}", extrair, tabela=tabela)

    time.sleep(10)
    minio.flush_pending_uploads()

    if erros:
        raise RuntimeError("Ocorreram erros na extração de estratégia de liberação:\n" + "\n".join(erros))
    logging.info("---- ENGDDS_RELEASE_STRATEGY.PY finalizado com sucesso ----")


if __name__ == "__main__":
    engdds_release_strategy_main()
