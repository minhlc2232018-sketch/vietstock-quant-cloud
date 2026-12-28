@echo off
cd /d "%~dp0\.."
echo Khoi dong Vietstock Quant Terminal tai http://127.0.0.1:8050 ...
python -m trading_system.cli serve --host 127.0.0.1 --port 8050
pause
