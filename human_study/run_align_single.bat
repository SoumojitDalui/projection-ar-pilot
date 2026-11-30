@echo off
cd /d %~dp0..
REM Alignment frame of one material (its measured edges):  run_align_single.bat red
REM Without a name: the plain outline of the config.
if "%1"=="" (D:\projection_ar\venv\Scripts\python.exe human_study\study_run.py --align --layout poster --config human_study\study_config_single.json) else (D:\projection_ar\venv\Scripts\python.exe human_study\study_run.py --align --material %1 --config human_study\study_config_single.json)
