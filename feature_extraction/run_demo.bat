@echo off
chcp 65001 >nul
cd /d "%~dp0"
title GEX feature extraction demo

set BASEPY=python
if exist "%USERPROFILE%\anaconda3\python.exe" set BASEPY="%USERPROFILE%\anaconda3\python.exe"
where git >nul 2>&1 || set "PATH=%ProgramFiles%\Git\cmd;%LOCALAPPDATA%\Programs\Git\cmd;%PATH%"

echo === 1/4 Python ve git kontrolu ===
%BASEPY% --version || (echo Python bulunamadi & pause & exit /b 1)
git --version || (echo Git bulunamadi & pause & exit /b 1)

echo.
echo === 2/4 GEX icin ayri sanal ortam (.venv) ve paketler ===
if not exist .venv\Scripts\python.exe %BASEPY% -m venv .venv
set PY=.venv\Scripts\python.exe
%PY% -m pip install -q --upgrade pip
%PY% -m pip install -q -r requirements.txt

echo.
echo === 3/4 Piggymetrics ve spring-petclinic clone'laniyor (extraction commit'lerine) ===
if not exist repos mkdir repos
if not exist repos\piggymetrics git clone -q https://github.com/sqshq/piggymetrics.git repos\piggymetrics
git -C repos\piggymetrics checkout -q fd5ee3c555ea9cd6067eacf3f2a3e8b85fe4fe77
if not exist repos\spring-petclinic git clone -q https://github.com/spring-projects/spring-petclinic.git repos\spring-petclinic
git -C repos\spring-petclinic checkout -q 8b1ac6736e3347f34d79620170983fc4c99746cb

echo.
echo === 4/4 Ozellikler hesaplaniyor ve dataset ile karsilastiriliyor ===
echo.
%PY% validate_features.py repos\piggymetrics Piggymetrics data\dataset_dev_anonymized.csv
echo.
%PY% validate_features.py repos\spring-petclinic spring-petclinic data\dataset_dev_anonymized.csv

echo.
echo Bitti. Pencereyi kapatmak icin bir tusa basin.
pause >nul
