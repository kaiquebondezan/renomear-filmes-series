@echo off
rem Organiza tudo de uma vez. Ajuste os caminhos para os mesmos que estão em RAIZES no renomear.py.
chcp 65001 >nul
title Organizar filmes e series
py "%~dp0renomear.py" D:\Plex\Filmes
py "%~dp0renomear.py" D:\Plex\Series
echo.
pause
