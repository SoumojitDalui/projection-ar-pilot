@echo off
REM ============================================================================
REM  MAIN START FILE: one real participant.
REM  Draws an anonymous study code, takes the next participant number, builds the
REM  session and starts it: heat map on the projector, questions on this monitor.
REM  The code is shown on the starting page and names the session folder and the
REM  answer file. For a trial run that takes no participant number: start_test.bat
REM ============================================================================
cd /d %~dp0..
set PY=D:\projection_ar\venv\Scripts\python.exe
if not exist "%PY%" set PY=python
echo.
echo  Projection-AR pilot: NEW PARTICIPANT
echo  Building the session, about one minute. Then the study opens by itself.
echo.
"%PY%" human_study\study_build.py --single --code auto %* > human_study\start_stdout.txt 2>&1
if errorlevel 1 goto :buildfailed
set /p SES=<human_study\sessions\last_session.txt
"%PY%" human_study\study_run.py --session "%SES%" >> human_study\start_stdout.txt 2>&1
if errorlevel 1 goto :runfailed
exit /b 0

:buildfailed
type human_study\start_stdout.txt
echo.
echo  The session could not be built. Nothing was started and no participant number was used.
pause
exit /b 1

:runfailed
type human_study\start_stdout.txt
echo.
echo  The session was built but did not run to its end. Its folder:
echo  %SES%
echo  To start it again, give its folder name to run_study.bat. Add --resume to skip answered questions.
pause
exit /b 1
