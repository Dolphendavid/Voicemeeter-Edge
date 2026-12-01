@echo off
schtasks /End /TN "VoiceMeeter Edge"
schtasks /Delete /TN "VoiceMeeter Edge"
pause
