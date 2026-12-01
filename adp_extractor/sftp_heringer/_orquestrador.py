# Listagem de Bibliotecas
# -------------------------------------------------------------------------------------------------------------------
import time
import schedule
from datetime import datetime
from colorama import init, Fore, Style
from cbo import main as cbo_main
from turnover import main as turnover_main
from centro_custo import main as centro_custo_main
from base_employee_list import main as base_employee_list_main
from _upload_arquivos import upload

# Cabeçalho do programa
# -------------------------------------------------------------------------------------------------------------------
init()
HEADER = f"""
{Fore.LIGHTBLUE_EX}                                                       
 (   (          (         )     (   (       )            (     
 )\ ))\ )  *   ))\ )   ( /(     )\ ))\ ) ( /( (          )\ )  
(()/(()/(` )  /(()/(   )\())(  (()/(()/( )\()))\ )   (  (()/(  
 /(_))(_))( )(_))(_)) ((_)\ )\  /(_))(_)|(_)\(()/(   )\  /(_)) 
(_))(_))_(_(_()|_))    _((_|(_)(_))(_))  _((_)/(_))_((_)(_))   
/ __| |_ |_   _| _ \  | || | __| _ \_ _|| \| (_)) __| __| _ \  
\__ \ __|  | | |  _/  | __ | _||   /| | | .` | | (_ | _||   /  
|___/_|    |_| |_|    |_||_|___|_|_\___||_|\_|  \___|___|_|_\  
                                                               
-------------------------------------------------------
2026-05-13: Versão 2.1.0                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         
{Style.RESET_ALL}                                                 
"""

logo_impressa = False
ultima_data_logo = None

def mostrar_logo():
    global logo_impressa, ultima_data_logo
    now = datetime.now()
    cutoff = now.replace(hour=3, minute=0, second=0, microsecond=0)

    # Controlando o timestamp em que a logo deverá ser impressa e evitando que seja impressa mais de 1 vez por dia
    if ultima_data_logo != now.date():
        ultima_data_logo = now.date()
        logo_impressa = False

    if now >= cutoff and not logo_impressa:
        logo_impressa = True
        return print(HEADER)
    # else:
    #     return False
    
# MAIN SCRIPT :: Ordem de Execução de Arquivos
# -------------------------------------------------------------------------------------------------------------------
def batch_arquivos():
    
    print('ETAPA 01 - BASE TURNOVER')
    try:
        turnover_main()
    except Exception as erro:
        print('Erros na atualização dos arquivos da [ BASE TURNOVER ]')
        print(f'ERRO = {erro}')
    
    print('ETAPA 02 - BASE EMPLOYEE')
    try:
        base_employee_list_main()
    except Exception as erro:
        print('Erros na atualização dos arquivos da [ BASE EMPLOYEE LIST ]')
        print(f'ERRO = {erro}')

    print('ETAPA 03 - BASE CENTRO CUSTO')
    try:
        centro_custo_main()
    except Exception as erro:
        print('Erros na atualização dos arquivos da [ BASE CENTRO CUSTO ]')
        print(f'ERRO = {erro}')
    
    print('ETAPA 04 - BASE CBO')
    try:
        cbo_main()
    except Exception as erro:
        print('Erros na atualização dos arquivos da [ BASE CBO ]')
        print(f'ERRO = {erro}')
    
    print('ATUALIZAÇÃO DO SHAREPOINT')
    try:
        upload()
    except Exception as erro:
        print('Erros na atualização do Sharepoint')
        print(f'ERRO = {erro}')
    

schedule.every().day.at("05:10").do(batch_arquivos)
schedule.every().day.at("09:10").do(batch_arquivos)
schedule.every().day.at("11:10").do(batch_arquivos)
schedule.every().day.at("15:10").do(batch_arquivos)

while True:
    mostrar_logo()
    schedule.run_pending()
    time.sleep(10)