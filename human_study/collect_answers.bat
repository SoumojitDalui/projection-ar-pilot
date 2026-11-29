@echo off
REM Gathers every participant's questions and answers into one table: human_study\sheet\answers.csv
REM (plus participants.csv and summary.csv). Run after a session. Add --all to include the single-poster checks.
cd /d %~dp0..
D:\projection_ar\venv\Scripts\python.exe human_study\study_collect.py %*
