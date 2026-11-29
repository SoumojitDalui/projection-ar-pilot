@echo off
cd /d %~dp0..
D:\projection_ar\venv\Scripts\python.exe human_study\study_run.py --session human_study\sessions\%1 %2 %3
