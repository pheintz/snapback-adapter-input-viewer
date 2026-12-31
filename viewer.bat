@echo off
where pythonw >nul 2>nul || (echo This needs Python 3 from python.org, with "Add to PATH" ticked. & pause & exit /b 1)
start "" pythonw "%~dp0viewer.py"
