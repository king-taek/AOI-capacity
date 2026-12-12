@echo off
REM AOI Capacity - run (debug) with a console so errors are visible.
REM Use this if the app does not start / the window closes instantly.
REM Same launcher as run_aoi.bat (applies a staged update first), console mode.
set "AOI_DEBUG=1"
call "%~dp0run_aoi.bat" debug
