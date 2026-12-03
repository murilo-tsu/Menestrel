from saplogin import SAPLogin
from Minio import MinioConnector
import logging
import json
import time
import os
sap = SAPLogin()


def registrar_erro(erros, etapa, erro):
    """
    Registra erro definitivo de uma etapa.

    Essa função só deve ser chamada depois que todas as tentativas da etapa
    falharem.
    """
    mensagem = f"{etapa} :: {str(erro)}"

    logging.error(f"Erro definitivo na etapa {etapa}: {str(erro)}", exc_info=erro)
    erros.append(mensagem)

    try:
        sap.limpar_processos()
        sap.cleanup()
    except Exception as erro_cleanup:
        logging.debug(f"Falha ao limpar processos após erro definitivo em {etapa}: {erro_cleanup}")


def executar_com_retry(erros, etapa, funcao, tentativas=3, intervalo=60):
    """
    Executa uma etapa com tentativas.

    Regra:
        - Se a etapa funcionar em qualquer tentativa, segue o fluxo normalmente.
        - Se falhar, encerra o SAP, aguarda e tenta novamente.
        - Se todas as tentativas falharem, registra o erro na lista 'erros'.
        - O script não para imediatamente, permitindo executar os próximos blocos.
    """
    ultimo_erro = None

    for tentativa in range(1, tentativas + 1):
        try:
            logging.info(f"{etapa} :: tentativa {tentativa}/{tentativas}")

            funcao()

            logging.info(f"{etapa} :: concluído com sucesso")
            return True

        except Exception as erro:
            ultimo_erro = erro

            logging.error(
                f"Erro na etapa {etapa} durante tentativa "
                f"{tentativa}/{tentativas}: {str(erro)}",
                exc_info=erro
            )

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


def engdds_vbkd_main():
    """VBKD cabeçalho (POSNR 000000) dos contratos de venda 40*: PRSDT = data de fixação de preço
    (DtFixPreço do P&L logístico) e BSTKD = SF Contract. Carga completa a cada rodada."""
    logging.info("---- INICIANDO PROCESSO: ENGDDS_VBKD.PY ----")

    erros = []
    minio = MinioConnector()
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'files.json'), 'r') as file:
        meta = json.load(file)['engdds_vbkd.py']

    def extrair_vbkd():
        local = os.path.join(meta['path'], meta['files'][0])
        if os.path.exists(local):  # sem sobra da rodada anterior subindo como se fosse nova
            os.remove(local)

        session = sap.login_to_s4hana()

        try:
            session.FindById("wnd[0]").SendVKey (0)
        except Exception as erro:
            logging.debug(f"Pop-up opcional nao tratado: {erro}")

        session.findById("wnd[0]/tbar[0]/okcd").text = "SE16N"
        session.findById("wnd[0]").sendVKey(0)
        session.findById("wnd[0]/usr/ctxtGD-TAB").text = "VBKD"
        session.findById("wnd[0]").sendVKey(0)
        session.findById("wnd[0]/usr/txtGD-MAX_LINES").text = ""
        session.findById("wnd[0]").sendVKey(0)
        # linha 1 = VBELN, linha 2 = POSNR (mesma ordem de campos do VBAK: linha 2 = ERDAT)
        session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC/ctxtGS_SELFIELDS-LOW[2,1]").text = "40000000"
        session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC/ctxtGS_SELFIELDS-HIGH[3,1]").text = "49999999"
        session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC/ctxtGS_SELFIELDS-LOW[2,2]").text = "000000"
        session.findById("wnd[0]/tbar[1]/btn[8]").press()
        sap.kill_excel()
        with sap.export_watchdog(180):
            session.findById("wnd[0]/usr/cntlRESULT_LIST/shellcont/shell").pressToolbarContextButton("&MB_EXPORT")
            session.findById("wnd[0]/usr/cntlRESULT_LIST/shellcont/shell").selectContextMenuItem("&XXL")

            try:
                session.findById("wnd[1]/tbar[0]/btn[0]").press()
            except Exception as erro:
                logging.debug(f"Pop-up opcional nao tratado: {erro}")

            session.findById("wnd[1]/usr/ctxtDY_PATH").setFocus()
            session.findById("wnd[1]/usr/ctxtDY_PATH").caretPosition = 0
            session.findById("wnd[1]").sendVKey (4)
            session.findById("wnd[2]/usr/ctxtDY_PATH").text = meta['path']
            session.findById("wnd[2]/usr/ctxtDY_FILENAME").text = meta['files'][0]
            session.findById("wnd[2]/usr/ctxtDY_FILENAME").caretPosition = 9
            session.findById("wnd[2]/tbar[0]/btn[11]").press()
            session.findById("wnd[1]/tbar[0]/btn[11]").press()

        sap.limpar_processos()

        arquivo = minio.buffer_creator(meta['path'], meta['files'][0])
        minio.upload_or_queue(arquivo, 'tmp', meta['files'][0])
        sap.cleanup()

    executar_com_retry(erros=erros, etapa="VBKD", funcao=extrair_vbkd, tentativas=3, intervalo=60)

    time.sleep(10)
    minio.flush_pending_uploads()

    if erros:
        raise RuntimeError(
            "Ocorreram erros em uma ou mais extrações de VBKD:\n"
            + "\n".join(erros)
        )

    logging.info("---- ENGDDS_VBKD.PY finalizado com sucesso ----")

if __name__ == "__main__":
    engdds_vbkd_main()
