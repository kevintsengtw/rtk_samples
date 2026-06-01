@echo off
rem RTK shim for `dotnet` — delegates to shims\dotnet.py which rewrites
rem the invocation as `rtk test dotnet ...` (for the `test` subcommand)
rem or `rtk dotnet ...` (for everything else), then exits with the
rem underlying process's exit code so Copilot / build scripts see real
rem success/failure status.
python "%~dp0dotnet.py" %*
exit /b %ERRORLEVEL%
