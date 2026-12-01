# Watchdog do menestrel 4 ADP: Agendador de Tarefas do Windows.
# Sobe no boot (sem precisar de login) e a cada 5 min relança se o processo tiver morrido.
# IgnoreNew: se ainda estiver rodando, não abre segunda instância.
# Rodar uma vez, como administrador, na pasta do menestrel_adp.py:  powershell -ExecutionPolicy Bypass -File instalar_tarefa.ps1
$dir = $PSScriptRoot
$acao = New-ScheduledTaskAction -Execute "$dir\.venv\Scripts\python.exe" -Argument "menestrel_adp.py" -WorkingDirectory $dir
$boot = New-ScheduledTaskTrigger -AtStartup
$vigia = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
$cfg = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit 0 -StartWhenAvailable `
       -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "menestrel 4 ADP" -Action $acao -Trigger $boot, $vigia -Settings $cfg `
       -User "SYSTEM" -RunLevel Highest -Force
