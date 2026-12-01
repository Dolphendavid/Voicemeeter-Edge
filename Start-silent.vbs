Set sh = CreateObject("WScript.Shell")
sh.Run "schtasks.exe /Run /TN ""VoiceMeeter Edge""", 0, False
