@echo off
REM ============================================================================
REM  00 - install the packages of the pytest automation (once, or after an update)
REM  Installs tests\01_testware\01_pytest\requirements.txt into the Python used by 01 / 02.
REM ============================================================================
setlocal
set "ROOT=%~dp0..\..\.."
REM Python: the project's virtual environment first (.venv or venv), else Python 3.11, else python
set "PY=python"
py -3.11 -c "" >nul 2>&1 && set "PY=py -3.11"
if exist "%ROOT%\venv\Scripts\python.exe" set "PY="%ROOT%\venv\Scripts\python.exe""
if exist "%ROOT%\.venv\Scripts\python.exe" set "PY="%ROOT%\.venv\Scripts\python.exe""
echo Python: %PY%
%PY% -m pip install -r "%~dp0..\01_pytest\requirements.txt"
set RESULT=%ERRORLEVEL%
if not "%~1"=="nopause" pause
exit /b %RESULT%
