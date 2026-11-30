@echo off
REM Test study, not a participant: session sessions\TEST-001, not added to participants.csv,
REM so collect_answers.bat leaves it out. Arguments go to the builder, for example
REM     start_test.bat --materials white blue red green
REM Answers of every test run stay in the session folder (one time-stamped file per run).
cd /d %~dp0..
D:\projection_ar\venv\Scripts\python.exe human_study\study_build.py --single --code TEST-001 --participant 1 %* > human_study\test_stdout.txt 2>&1
if errorlevel 1 (type human_study\test_stdout.txt & pause & exit /b 1)
D:\projection_ar\venv\Scripts\python.exe human_study\study_run.py --session human_study\sessions\TEST-001 >> human_study\test_stdout.txt 2>&1
