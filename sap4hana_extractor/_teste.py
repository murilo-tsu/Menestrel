from saplogin import SAPLogin
from Minio import MinioConnector
import datetime
import json
import time
import os
import logging
sap = SAPLogin()

session = sap.login_to_s4hana()

try:
    session.FindById("wnd[0]").SendVKey (0)
except Exception as erro:
    logging.debug(f"Pop-up opcional nao tratado: {erro}")

session.findById("wnd[0]").maximize()
session.findById("wnd[0]/tbar[0]/okcd").text = "ZTM_COST_CALC_REP"
session.findById("wnd[0]").sendVKey (0)
session.findById("wnd[0]/usr/ctxtS_BUKRS-LOW").text = "E600"
session.findById("wnd[0]/usr/ctxtS_ERDAT-LOW").text = "01.12.2026"
session.findById("wnd[0]/usr/ctxtS_ERDAT-HIGH").text = "03.12.2026"

session.findById("wnd[0]/tbar[1]/btn[8]").press()

session.findById("wnd[0]/usr/cntlCONT/shellcont/shell").pressToolbarContextButton ("&MB_EXPORT")
session.findById("wnd[0]/usr/cntlCONT/shellcont/shell").selectContextMenuItem ("&XXL")
session.findById("wnd[1]/tbar[0]/btn[0]").press()
session.findById("wnd[1]/tbar[0]/btn[11]").press()
session.findById("wnd[0]/tbar[0]/btn[15]").press()
session.findById("wnd[0]/tbar[0]/btn[15]").press()
session.findById("wnd[0]/tbar[0]/btn[15]").press()
session.findById("wnd[1]/usr/btnSPOP-OPTION2").press()
    