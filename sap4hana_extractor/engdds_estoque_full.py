from saplogin import SAPLogin
from datetime import date, timedelta
from Minio import MinioConnector
from heartbeat_utils import escrever_heartbeat
import pandas as pd
import json
import time
import os
import logging

def f(num):
    """Função f() normaliza os números em formato texto"""
    return f"0{num}" if num < 10 else str(num)

# Instaciador de SAP Session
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

def engdds_estoque_full_main():
    logging.info("---- INICIANDO PROCESSO: ENGDDS_ESTOQUE_FULL.PY ----")
    
    minio = MinioConnector()
    with open('files.json','rb') as file:
        meta_arquivos = json.load(file)

    hoje = date.today().weekday()
    # domingo = (hoje == 6)
    # Definir datas dinâmicas para extração de dados
    #if domingo:
    lookback_days = -50
    primeira_data = date.today() + timedelta(days=lookback_days)
    #else:
    #    primeira_data = date.today() + timedelta(days=-11)

    dates_range = pd.date_range(primeira_data, pd.Timestamp.now(), freq='D')
    dt_comp = [date.strftime('%Y-%m-%d') for date in dates_range]

    # werks = ['E60*', 'E89*', 'E90*', 'P60*', 'P90*']
    bukrs = meta_arquivos['engdds_estoque.py']['bukrs']
    erros = []

    # Data Inicial para começo da iteração :: começo do sistema
    # Considerar posting dates antigas
    for day in dt_comp:
        logging.debug(f"day: {day}")
        dt = date(int(day.split("-")[0]),int(day.split("-")[1]),int(day.split("-")[2]))

        # Iterando através das empresas declaradas em BUKRS
        for i in bukrs:

            def extrair_estoque(i=i, dt=dt):
                escrever_heartbeat()
                session = sap.login_to_s4hana()
                session.findById("wnd[0]/tbar[0]/okcd").text = "ZMM_QNTY_PIVB"
                session.findById("wnd[0]").sendVKey (0)

                # 2026-09-02 :: BUG ENCONTRADO --> DO NOT CALC NÃO TICKADO POR PADRAO
                session.findById("wnd[0]/tbar[1]/btn[17]").press()
                session.findById("wnd[1]/usr/txtV-LOW").text = "/ENSURE_CALC"
                session.findById("wnd[1]/usr/txtENAME-LOW").text = ""
                # session.findById("wnd[1]/tbar[0]/btn[6]").press() 
                session.findById("wnd[1]/tbar[0]/btn[8]").press()

                session.findById("wnd[0]/usr/ctxtSO_BUKRS-LOW").text = f"{i}"
                session.findById("wnd[0]/usr/ctxtSO_BUDAT-LOW").text = f"{f(dt.day)}.{f(dt.month)}.{dt.year}"
                session.findById("wnd[0]/usr/ctxtSO_BUDAT-HIGH").text = f"{f(dt.day)}.{f(dt.month)}.{dt.year}"
                session.findById("wnd[0]/usr/chkP_SB").selected = True
                session.findById("wnd[0]/usr/btn%_SO_MATNR_%_APP_%-VALU_PUSH").press()

                try:
                    session.findById("wnd[0]/usr/btn%_SO_MATNR_%_APP_%-VALU_PUSH").press()
                except:
                    logging.info("Bypass de controle de tela para seleção de material")

                session.findById("wnd[1]/usr/tabsTAB_STRIP/tabpINTL").select()
                session.findById("wnd[1]/usr/tabsTAB_STRIP/tabpINTL/ssubSCREEN_HEADER:SAPLALDB:3020/tblSAPLALDBINTERVAL/ctxtRSCSEL_255-ILOW_I[1,0]").text = "1000000000"
                session.findById("wnd[1]/usr/tabsTAB_STRIP/tabpINTL/ssubSCREEN_HEADER:SAPLALDB:3020/tblSAPLALDBINTERVAL/ctxtRSCSEL_255-IHIGH_I[2,0]").text = "1999999999"
                session.findById("wnd[1]/usr/tabsTAB_STRIP/tabpINTL/ssubSCREEN_HEADER:SAPLALDB:3020/tblSAPLALDBINTERVAL/ctxtRSCSEL_255-ILOW_I[1,1]").text = "2000000000"
                session.findById("wnd[1]/usr/tabsTAB_STRIP/tabpINTL/ssubSCREEN_HEADER:SAPLALDB:3020/tblSAPLALDBINTERVAL/ctxtRSCSEL_255-IHIGH_I[2,1]").text = "2999999999"
                session.findById("wnd[1]/usr/tabsTAB_STRIP/tabpINTL/ssubSCREEN_HEADER:SAPLALDB:3020/tblSAPLALDBINTERVAL/ctxtRSCSEL_255-ILOW_I[1,2]").text = "4000000000"
                session.findById("wnd[1]/usr/tabsTAB_STRIP/tabpINTL/ssubSCREEN_HEADER:SAPLALDB:3020/tblSAPLALDBINTERVAL/ctxtRSCSEL_255-IHIGH_I[2,2]").text = "4999999999"
                session.findById("wnd[1]/usr/tabsTAB_STRIP/tabpINTL/ssubSCREEN_HEADER:SAPLALDB:3020/tblSAPLALDBINTERVAL/ctxtRSCSEL_255-ILOW_I[1,3]").text = "7000000000"
                session.findById("wnd[1]/usr/tabsTAB_STRIP/tabpINTL/ssubSCREEN_HEADER:SAPLALDB:3020/tblSAPLALDBINTERVAL/ctxtRSCSEL_255-IHIGH_I[2,3]").text = "7999999999"
                session.findById("wnd[1]/tbar[0]/btn[8]").press()
                #session.findById("wnd[0]/usr/ctxtP_DISVAR").text = "DATAINSIGHTS"
                session.findById("wnd[0]/usr/ctxtP_DISVAR").text = "/DATAINSIGHT"
                session.findById("wnd[0]/usr/ctxtP_DISVAR").setFocus()
                session.findById("wnd[0]/usr/ctxtP_DISVAR").caretPosition = 4
                session.findById("wnd[0]/tbar[1]/btn[8]").press()

                try:
                    session.findById("wnd[1]/usr/btnBUTTON_1").press()
                except Exception as erro:
                    logging.debug(f"Pop-up opcional nao tratado: {erro}")

                session.findById("wnd[0]/shellcont/shell").pressToolbarButton ("SHOWBUT")
                session.findById("wnd[0]/shellcont/shell").pressToolbarButton ("TECHNAM")
                sap.kill_excel()
                with sap.export_watchdog(180):
                    session.findById("wnd[0]/shellcont/shell").pressToolbarContextButton ("&MB_EXPORT")
                    session.findById("wnd[0]/shellcont/shell").selectContextMenuItem ("&XXL")

                    try:
                        session.findById("wnd[1]/tbar[0]/btn[0]").press()
                    except Exception as erro:
                        logging.debug(f"Pop-up opcional nao tratado: {erro}")

                    # 2025-11-18: Remover a dependência do upload para o sharepoint e mapear arquivos através de um json
                    # DEPRECADO --------------------------------------------------------------------------------------------------------------------------------------------------------                    
                    # session.findById("wnd[1]/usr/ctxtDY_PATH").text = r"C:\Users\murilo.ribeiro\OneDrive - EUROCHEM FERTILIZANTES TOCANTINS\03 - Data Insight\Hadoop\SAP4HANA\Estoque"
                    session.findById("wnd[1]/usr/ctxtDY_PATH").text = meta_arquivos['engdds_estoque.py']['path'][0]
                    # session.findById("wnd[1]/usr/ctxtDY_FILENAME").text = f"{dt.year}-{f(dt.month)}-{f(dt.day)} ZMM_QNTY_PIVB_{werk[:3]}_ALL.XLSX"
                    nome_arquivo = f"{dt.year}-{f(dt.month)}-{f(dt.day)} {meta_arquivos['engdds_estoque.py']['files'][0]}{i}{meta_arquivos['engdds_estoque.py']['sufixo_files']}"
                    session.findById("wnd[1]/usr/ctxtDY_FILENAME").text = nome_arquivo
                    # ------------------------------------------------------------------------------------------------------------------------------------------------------------------
                    session.findById("wnd[1]/usr/ctxtDY_FILENAME").caretPosition = 10
                    session.findById("wnd[1]/tbar[0]/btn[11]").press()


                # Encerrar sessão do SAP
                sap.limpar_processos()
                time.sleep(5)
                arquivo = minio.buffer_creator(meta_arquivos['engdds_estoque.py']['path'][0], nome_arquivo)
                minio.upload_or_queue(arquivo, 'tmp', nome_arquivo)
                sap.cleanup()

            executar_com_retry(erros=erros, etapa=f"ZMM_QNTY_PIVB {day} {i}", funcao=extrair_estoque, tentativas=3, intervalo=60)

        logging.info(f'{dt.year}-{f(dt.month)}-{f(dt.day)} :: DADOS GRAVADOS!')

    # Falhas não interrompem a carga: a DAG é disparada mesmo assim (task13), com o registro do que faltou
    if erros:
        logging.error(
            f"ESTOQUE_FULL :: {len(erros)} extração(ões) falharam após todas as tentativas:\n"
            + "\n".join(erros)
        )

    #region --> SEÇÃO DEPRECADA --------------------------------------------------------------------------------------------------------------------------------------
    # now = time.localtime()
    # end_day = f(now.tm_mday)
    # end_month = f(now.tm_mon)
    # end_year = f(now.tm_year)

    # try:
    #     session = sap.login_to_s4hana()
    #     try:
    #         session.FindById("wnd[0]").SendVKey (0)
    #     except:
    #         pass
    #     session.findById("wnd[0]").maximize()
    #     session.findById("wnd[0]/tbar[0]/okcd").text = "ZMB5T"
    #     session.findById("wnd[0]").sendVKey(0)
    #     session.findById("wnd[0]/usr/ctxtP_ALVDEF").text = "/Z2"
    #     session.findById("wnd[0]/usr/ctxtP_ALVDEF").setFocus()
    #     session.findById("wnd[0]/usr/ctxtP_ALVDEF").caretPosition = 3
    #     session.findById("wnd[0]").sendVKey (0)
    #     session.findById("wnd[0]").sendVKey (0)
    #     session.findById("wnd[0]").sendVKey (8)
    #     session.findById("wnd[0]/tbar[1]/btn[43]").press()
    #     session.findById("wnd[0]/mbar/menu[3]/menu[2]/menu[1]").select()
    #     session.findById("wnd[1]/usr/subSUB_CONFIGURATION:SAPLSALV_CUL_LAYOUT_CHOOSE:0500/cntlD500_CONTAINER/shellcont/shell").clickCurrentCell()
    #     sap.kill_excel()
    #     with sap.export_watchdog(180):
    #         session.findById("wnd[0]/mbar/menu[0]/menu[1]/menu[1]").select()
    #         try:
    #             session.findById("wnd[1]/tbar[0]/btn[0]").press()
    #         except:
    #             pass

    #         # 2025-11-18: Remover a dependência do upload para o sharepoint e mapear arquivos através de um json
    #         # DEPRECADO --------------------------------------------------------------------------------------------------------------------------------------------------------
    #         # session.findById("wnd[1]/usr/ctxtDY_PATH").text = r"C:\Users\murilo.ribeiro\OneDrive - EUROCHEM FERTILIZANTES TOCANTINS\03 - Data Insight\Hadoop\SAP4HANA\Estoque"
    #         session.findById("wnd[1]/usr/ctxtDY_PATH").text = meta_arquivos['engdds_estoque.py']['path'][0]
    #         nome_arquivo = f"{end_year}-{end_month}-{end_day} {meta_arquivos['engdds_estoque.py']['files'][1]}"
    #         session.findById("wnd[1]/usr/ctxtDY_FILENAME").text = nome_arquivo
    #         # ------------------------------------------------------------------------------------------------------------------------------------------------------------------
    #         session.findById("wnd[1]/usr/ctxtDY_FILENAME").caretPosition = 21
    #         session.findById("wnd[1]/tbar[0]/btn[11]").press()

    #     # Encerrar sessão do SAP
    #     sap.limpar_processos()
    #     arquivo = minio.buffer_creator(meta_arquivos['engdds_estoque.py']['path'][0], nome_arquivo)
    #     minio.upload_or_queue(arquivo, 'tmp', nome_arquivo)
    #     sap.cleanup()

    # except Exception as e:
    #     logging.error(f'Erro ao exportar dados do relatório ZMB5T :: {str(e)}')
    #     # Encerrar sessão do SAP
    #     sap.limpar_processos()
    #     sap.cleanup()

    # Extrair MCHB
    # try:
    #     session = sap.login_to_s4hana()
    #     try:
    #         session.FindById("wnd[0]").SendVKey (0)
    #     except:
    #         pass

    #     now = time.localtime()
    #     session.findById("wnd[0]/tbar[0]/okcd").text = "SE16N"
    #     session.findById("wnd[0]").sendVKey (0)
    #     session.findById("wnd[0]/usr/ctxtGD-TAB").text = "MCHB"
    #     session.findById("wnd[0]").sendVKey (0)
    #     session.findById("wnd[0]/usr/txtGD-MAX_LINES").text = ""
    #     session.findById("wnd[0]/usr/txtGD-MAX_LINES").setFocus
    #     session.findById("wnd[0]/usr/txtGD-MAX_LINES").caretPosition = 0
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC").verticalScrollbar.position = 1
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC").verticalScrollbar.position = 2
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC").verticalScrollbar.position = 3
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC").verticalScrollbar.position = 4
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC").verticalScrollbar.position = 5
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC").verticalScrollbar.position = 6
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC").verticalScrollbar.position = 7
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC").verticalScrollbar.position = 8
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC").verticalScrollbar.position = 9
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC/btnPUSH[4,1]").setFocus()
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC/btnPUSH[4,1]").press()
    #     session.findById("wnd[1]").sendVKey (12)
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC/btnPUSH[4,1]").setFocus()
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC/btnPUSH[4,1]").press()
    #     session.findById("wnd[1]/usr/tblSAPLSE16NMULTI_TC/ctxtGS_MULTI_SELECT-LOW[1,0]").text = f"{now.tm_year}"
    #     session.findById("wnd[1]/usr/tblSAPLSE16NMULTI_TC/ctxtGS_MULTI_SELECT-LOW[1,0]").caretPosition = 4
    #     session.findById("wnd[1]/tbar[0]/btn[8]").press()
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC/btnPUSH[4,2]").setFocus()
    #     session.findById("wnd[0]/usr/tblSAPLSE16NSELFIELDS_TC/btnPUSH[4,2]").press()
    #     session.findById("wnd[1]/usr/tblSAPLSE16NMULTI_TC/ctxtGS_MULTI_SELECT-LOW[1,0]").text = f"{now.tm_mon}"
    #     session.findById("wnd[1]/usr/tblSAPLSE16NMULTI_TC/ctxtGS_MULTI_SELECT-LOW[1,1]").text = f"{now.tm_mon - 1}"
    #     session.findById("wnd[1]/usr/tblSAPLSE16NMULTI_TC/ctxtGS_MULTI_SELECT-LOW[1,2]").text = f"{now.tm_mon - 2}"
    #     session.findById("wnd[1]/usr/tblSAPLSE16NMULTI_TC/ctxtGS_MULTI_SELECT-LOW[1,3]").text = f"{now.tm_mon - 3}"
    #     session.findById("wnd[1]/usr/tblSAPLSE16NMULTI_TC/ctxtGS_MULTI_SELECT-LOW[1,4]").text = f"{now.tm_mon - 4}"
    #     session.findById("wnd[1]/usr/tblSAPLSE16NMULTI_TC/ctxtGS_MULTI_SELECT-LOW[1,4]").setFocus()
    #     session.findById("wnd[1]/usr/tblSAPLSE16NMULTI_TC/ctxtGS_MULTI_SELECT-LOW[1,4]").caretPosition = 1
    #     session.findById("wnd[1]/tbar[0]/btn[8]").press()
    #     session.findById("wnd[0]/tbar[1]/btn[8]").press()
    #     sap.kill_excel()
    #     with sap.export_watchdog(180):
    #         session.findById("wnd[0]/usr/cntlRESULT_LIST/shellcont/shell").pressToolbarContextButton ("&MB_EXPORT")
    #         session.findById("wnd[0]/usr/cntlRESULT_LIST/shellcont/shell").selectContextMenuItem ("&XXL")
    #         try:
    #             session.findById("wnd[1]/tbar[0]/btn[0]").press()
    #         except:
    #             pass
    #         # 2025-11-18: Remover a dependência do upload para o sharepoint e mapear arquivos através de um json
    #         # DEPRECADO --------------------------------------------------------------------------------------------------------------------------------------------------------
    #         # session.findById("wnd[1]/usr/ctxtDY_PATH").text = r"C:\Users\murilo.ribeiro\OneDrive - EUROCHEM FERTILIZANTES TOCANTINS\03 - Data Insight\Hadoop\SAP4HANA\Tabelas"
    #         session.findById("wnd[1]/usr/ctxtDY_PATH").text = meta_arquivos['engdds_estoque.py']['path'][1]
    #         # session.findById("wnd[1]/usr/ctxtDY_FILENAME").text = "MCHB.XLSX"
    #         nome_arquivo = meta_arquivos['engdds_estoque.py']['files'][2]
    #         session.findById("wnd[1]/usr/ctxtDY_FILENAME").text = nome_arquivo
    #         # -----------------------------------------------------------------------------------------------------------------------------------------------------------------
    #         session.findById("wnd[1]/usr/ctxtDY_FILENAME").caretPosition = 9
    #         session.findById("wnd[1]/tbar[0]/btn[11]").press()

    #     # Encerrar sessão do SAP
    #     sap.limpar_processos()
    #     arquivo = minio.buffer_creator(meta_arquivos['engdds_estoque.py']['path'][1], nome_arquivo)
    #     minio.upload_or_queue(arquivo, 'tmp', nome_arquivo)
    #     sap.cleanup()

    # except Exception as e:
    #     logging.error(f'Erro ao exportar dados do relatório SE16N :: MCHB :: {str(e)}')
    #     # Encerrar sessão do SAP
    #     sap.limpar_processos()
    #     sap.cleanup()
    #endregion -->  SEÇÃO DEPRECADA --------------------------------------------------------------------------------------------------------------------------------------

    time.sleep(10)
    minio.flush_pending_uploads()

if __name__ == "__main__":
    engdds_estoque_full_main()
