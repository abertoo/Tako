@echo off
rem Genera el dashboard de tokens. Pasa los argumentos tal cual: dashboard.cmd --abrir
setlocal
for %%P in ("python" "py -3" "python3") do (
  %%~P -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
  if not errorlevel 1 (
    %%~P -I "%~dp0tako_dashboard.py" %*
    goto :fin
  )
)
echo dashboard: hace falta Python 3.10 o posterior en el PATH. 1>&2
exit /b 1
:fin
exit /b %errorlevel%
