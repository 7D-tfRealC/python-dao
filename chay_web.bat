@echo off
chcp 65001 >nul
title e_shop Web - http://127.0.0.1:8000
cd /d "%~dp0"

echo ================================================
echo   e_shop Web - Mo trinh duyet tai http://127.0.0.1:8000
echo ================================================
echo.

if not exist "web_app.py" goto :thieu_file
if not exist "migration.sql" goto :thieu_file
if not exist "services\shop_service.py" goto :thieu_file

rem --- Tim Python: uu tien dung ban Python 3.14 tren may nay ---
set "PYTHON_EXE="
if exist "C:\Users\Administrator\AppData\Local\Programs\Python\Python314\python.exe" set "PYTHON_EXE=C:\Users\Administrator\AppData\Local\Programs\Python\Python314\python.exe"
if defined PYTHON_EXE goto :co_python
where py >nul 2>nul
if not errorlevel 1 set "PYTHON_EXE=py"
if defined PYTHON_EXE goto :co_python
where python >nul 2>nul
if not errorlevel 1 set "PYTHON_EXE=python"
if not defined PYTHON_EXE goto :khong_co_python

:co_python
rem --- Nang cap database (chay lai bao nhieu lan cung an toan) ---
if not exist "C:\xampp\mysql\bin\mysql.exe" goto :khong_co_mysql
"C:\xampp\mysql\bin\mysql.exe" -u root e_shop < migration.sql
if errorlevel 1 goto :mysql_loi
echo Database da san sang.
echo.
goto :mo_app

:khong_co_mysql
echo Khong tim thay C:\xampp\mysql\bin\mysql.exe
echo Bo qua buoc nang cap database, van mo ung dung...
echo.
goto :mo_app

:mo_app
echo Dang khoi dong Web, trinh duyet se tu mo...
echo Giu cua so nay mo trong luc dung Web. Bam Ctrl+C de dung.
"%PYTHON_EXE%" web_app.py --seed-demo
if errorlevel 1 goto :app_loi
goto :eof

:thieu_file
echo LOI: Thu muc nay thieu file cua ung dung.
echo Hay dat file chay_web.bat cung thu muc voi web_app.py,
echo migration.sql va thu muc services, roi bam dup lai.
echo.
pause
goto :eof

:khong_co_python
echo LOI: Khong tim thay Python tren may nay.
echo Hay cai Python tu python.org va tick Add python.exe to PATH,
echo roi bam dup lai file nay.
echo.
pause
goto :eof

:mysql_loi
echo.
echo LOI: Khong ket noi duoc database e_shop.
echo Hay mo XAMPP Control Panel, bam Start o dong MySQL,
echo doi vai giay roi bam dup lai file nay.
echo Neu MySQL da Start ma van loi, hay chup man hinh nay gui di.
echo.
pause
goto :eof

:app_loi
echo.
echo Ung dung da dong voi loi o tren.
echo Hay chup man hinh nay gui di de duoc ho tro.
echo.
pause
goto :eof
