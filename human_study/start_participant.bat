@echo off
REM New participant (one material at a time): makes an anonymous study code, builds the session, starts it.
REM The code is shown on the starting page and names the session folder and the answer file.
cd /d %~dp0..
D:\projection_ar\venv\Scripts\python.exe human_study\study_build.py --single --code auto %* > human_study\start_stdout.txt 2>&1
if errorlevel 1 (type human_study\start_stdout.txt & pause & exit /b 1)
set /p SES=<human_study\sessions\last_session.txt
D:\projection_ar\venv\Scripts\python.exe human_study\study_run.py --session "%SES%" >> human_study\start_stdout.txt 2>&1
