@echo off
REM ============================================================================
REM  01 - pytest SMOKE test of InstaFlow (13 of 69 test cases = 19 %)
REM  Report:  tests\01_testware\07_reports\01_report-pytest\report.html (opens at the end)
REM  Start by double-click or from cmd. Add "nopause" to skip the pause and the report (CI).
REM  Do not use mouse/keyboard while the exe test cases run (about 1 minute).
REM ============================================================================
setlocal
set "ROOT=%~dp0..\..\.."
REM Python: the project's virtual environment first (.venv or venv), else Python 3.11, else python
set "PY=python"
py -3.11 -c "" >nul 2>&1 && set "PY=py -3.11"
if exist "%ROOT%\venv\Scripts\python.exe" set "PY="%ROOT%\venv\Scripts\python.exe""
if exist "%ROOT%\.venv\Scripts\python.exe" set "PY="%ROOT%\.venv\Scripts\python.exe""
echo Python: %PY%
%PY% "%~dp0run_tests.py" smoke
set RESULT=%ERRORLEVEL%
if exist "%~dp0..\07_reports\01_report-pytest\report.html" if not "%~1"=="nopause" start "" "%~dp0..\07_reports\01_report-pytest\report.html"
if not "%~1"=="nopause" pause
exit /b %RESULT%
