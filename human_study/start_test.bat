@echo off
REM ============================================================================
REM  TEST START FILE: a trial run, not a participant.
REM  Builds and starts the session sessions\TEST-001 under the code TEST-001.
REM  It takes no participant number and collect_answers.bat leaves it out.
REM  Every test run keeps its own time-stamped answer file in that folder.
REM  Without a projector as second display the heat map opens in a window.
REM  Arguments go to the builder, for example:  start_test.bat --materials white blue
REM  For a real participant: start_study.bat
REM ============================================================================
cd /d %~dp0..
set PY=D:\projection_ar\venv\Scripts\python.exe
if not exist "%PY%" set PY=python
echo.
echo  Projection-AR pilot: TEST RUN, code TEST-001, not a participant
echo  Building the session, about one minute. Then the study opens by itself.
echo.
"%PY%" human_study\study_build.py --single --code TEST-001 --participant 1 %* > human_study\test_stdout.txt 2>&1
if errorlevel 1 goto :failed
"%PY%" human_study\study_run.py --session human_study\sessions\TEST-001 >> human_study\test_stdout.txt 2>&1
if not errorlevel 1 exit /b 0
echo  No projector display, or the run stopped: trying again with the heat map in a window.
"%PY%" human_study\study_run.py --session human_study\sessions\TEST-001 --windowed >> human_study\test_stdout.txt 2>&1
if not errorlevel 1 exit /b 0

:failed
type human_study\test_stdout.txt
echo.
echo  The test run did not work. The lines above say why.
pause
exit /b 1
