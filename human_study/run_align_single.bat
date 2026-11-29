@echo off
cd /d %~dp0..
D:\projection_ar\venv\Scripts\python.exe human_study\study_run.py --align --layout poster --config human_study\study_config_single.json
