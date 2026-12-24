@echo off
setlocal
cd /d "%~dp0..\src"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo .NET Framework C# compiler not found.
  exit /b 1
)
"%CSC%" /nologo /target:winexe /optimize+ /utf8output /codepage:65001 /win32icon:atlas.ico /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Management.dll "/out:Listening Atlas.exe" Launcher.cs WindowIcon.cs SingleInstance.cs
if errorlevel 1 exit /b 1
echo Listening Atlas.exe built successfully.

