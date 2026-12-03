from saplogin import SAPLogin
from Minio import MinioConnector
import datetime
import json
import time
import os
import logging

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


def executar_com_retry(erros, etapa, funcao, tentativas=3, intervalo=60, **kwargs):
    """
    Executa uma etapa com tentativas.

    Regra:
        - Se a etapa funcionar em qualquer tentativa, segue o fluxo normalmente.
        - Se falhar, encerra o SAP, aguarda e tenta novamente.
        - Se todas as tentativas falharem, registra o erro na lista 'erros'.
        - O script não para imediatamente, permitindo executar os próximos blocos.

    Os argumentos extras em **kwargs são repassados para 'funcao' a cada tentativa.
    """
    ultimo_erro = None

    for tentativa in range(1, tentativas + 1):
        try:
            logging.info(f"{etapa} :: tentativa {tentativa}/{tentativas}")

            funcao(**kwargs)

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


def engdds_ztm_cost_calc_main(incremental=True, inicio=datetime.datetime(2025, 1, 1), fim=None, empresas=None):
    """Carga histórica (incremental=False): lotes de 30 dias de 'inicio' a 'fim' (padrão: agora).
    Refazer um lote: inicio/fim = as datas do nome do arquivo e empresas=['E890']."""
    logging.info(" ---- INICIANDO PROCESSO: ENGDDS_ZTM_COST_CALC.PY ---- ")

    minio = MinioConnector()
    erros = []

    # Caminho absoluto para files.json (independe do CWD)
    files_json_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'files.json')
    with open(files_json_path, 'rb') as file:
        meta_arquivos = json.load(file)

    meta = meta_arquivos['engdds_ztm_cost_calc.py']
    # um arquivo por empresa (files[i] <-> company[i]); antes todas usavam files[0] e se sobrescreviam no tmp
    arquivos = dict(zip(meta['company'], meta['files']))

    def extrair_ztm_cost_calc(dt_range, company):
        faixa = f"{dt_range[2]}{dt_range[1]:02d}{dt_range[0]:02d}_{dt_range[5]}{dt_range[4]:02d}{dt_range[3]:02d}"
        nome_arquivo = arquivos[company]
        local = os.path.join(meta['path'], nome_arquivo)
        # apaga a sobra da rodada anterior: se o export falhar sem exceção, o buffer_creator
        # quebra em vez de subir o arquivo de outra empresa/lote com o nome deste
        if os.path.exists(local):
            os.remove(local)

        logging.info(f" ---- ETAPA: {company} ---- ")
        logging.info(f" ---- START: {dt_range[0]}.{dt_range[1]}.{dt_range[2]} -----> END: {dt_range[3]}.{dt_range[4]}.{dt_range[5]} ---- ")
        session = sap.login_to_s4hana()

        try:
            session.FindById("wnd[0]").SendVKey(0)
        except Exception as erro:
            logging.debug(f"Pop-up opcional nao tratado: {erro}")

        session.findById("wnd[0]").maximize()
        session.findById("wnd[0]/tbar[0]/okcd").text = "ZTM_COST_CALC_REP"
        session.findById("wnd[0]").sendVKey(0)
        session.findById("wnd[0]/usr/ctxtS_BUKRS-LOW").text = company
        session.findById("wnd[0]/usr/ctxtS_ERDAT-LOW").text = f"{dt_range[0]}.{dt_range[1]}.{dt_range[2]}"
        session.findById("wnd[0]/usr/ctxtS_ERDAT-HIGH").text = f"{dt_range[3]}.{dt_range[4]}.{dt_range[5]}"

        session.findById("wnd[0]/tbar[1]/btn[8]").press()

        session.findById("wnd[0]/usr/cntlCONT/shellcont/shell").pressToolbarContextButton("&MB_EXPORT")
        with sap.export_watchdog(180):
            session.findById("wnd[0]/usr/cntlCONT/shellcont/shell").selectContextMenuItem("&XXL")
            session.findById("wnd[1]/tbar[0]/btn[0]").press()
            session.findById("wnd[1]/usr/ctxtDY_PATH").text = meta['path']
            session.findById("wnd[1]/usr/ctxtDY_FILENAME").text = nome_arquivo
            session.findById("wnd[1]/usr/ctxtDY_FILENAME").caretPosition = 18
            session.findById("wnd[1]/tbar[0]/btn[11]").press()

        # kill_excel movido para DEPOIS do export (só limpa sobras)
        sap.kill_excel()

        session.findById("wnd[0]").close()
        sap.limpar_processos()

        arquivo = minio.buffer_creator(meta['path'], nome_arquivo)
        # incremental: nome universal (sobrescreve); carga histórica: nome + faixa de datas, um objeto por lote
        stem, ext = os.path.splitext(nome_arquivo)
        nome_tmp = nome_arquivo if incremental else f"{stem}_{faixa}{ext}"
        minio.upload_or_queue(arquivo, 'tmp', nome_tmp)
        sap.cleanup()
        logging.info(f" ---- FIM DA ETAPA: {company} -> tmp/{nome_tmp} ---- ")

    # Data Dinâmicas
    if incremental:
        now_dt = datetime.datetime.now()
        start_date = datetime.datetime(now_dt.year, now_dt.month, now_dt.day) + datetime.timedelta(days=-32)
        _dates_list = [[start_date.day, start_date.month, start_date.year,
                        now_dt.day, now_dt.month, now_dt.year]]
    else:
        start_date = inicio
        end_date = fim or datetime.datetime.now()
        batch = start_date
        _dates_list = []
        while batch < end_date:
            next_batch = min(batch + datetime.timedelta(days=30), end_date)
            _dates_list.append([batch.day, batch.month, batch.year,
                                next_batch.day, next_batch.month, next_batch.year])
            batch = next_batch

        if not _dates_list:
            logging.warning("Nenhum período gerado: start_date >= end_date.")

    # retry por empresa × lote: uma empresa que falha não derruba as seguintes, e o erro
    # diz exatamente qual empresa/faixa refazer
    for _dates_i in _dates_list:
        for company in (empresas or meta['company']):
            executar_com_retry(
                erros=erros,
                etapa=f"ZTM_COST_CALC_REP {company} {_dates_i[0]:02d}.{_dates_i[1]:02d}.{_dates_i[2]}-{_dates_i[3]:02d}.{_dates_i[4]:02d}.{_dates_i[5]}",
                funcao=extrair_ztm_cost_calc,
                tentativas=3,
                intervalo=60,
                dt_range=_dates_i,
                company=company,
            )
            time.sleep(5)

    time.sleep(5)
    try:
        minio.flush_pending_uploads()
    finally:
        logging.info(" ---- FINALIZANDO PROCESSO: ENGDDS_ZTM_COST_CALC.PY ---- ")

    if erros:
        logging.error(f"Processo finalizado com {len(erros)} erro(s): {erros}")
        return erros

    return erros

if __name__ == "__main__":
    engdds_ztm_cost_calc_main(incremental=True)