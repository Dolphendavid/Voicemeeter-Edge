# VoiceMeeter Edge — v0.1.0-beta.2

A local touch mixer for VoiceMeeter Potato and the Corsair XENEON EDGE. Requires Windows, 64-bit Python 3.12 (Python 3.9 or newer), VoiceMeeter Potato and iCUE. No pip dependencies. Not an official Corsair or VB-Audio product.

## Install
1. Install VoiceMeeter Potato and start it. Install Python with `winget install -e --id Python.Python.3.12` if necessary; reopen your terminal afterwards.
2. Extract all files into a permanent folder. Stop any previous widget server (Ctrl+C in its console or End its scheduled task). For updates use your existing folder, back up files, and replace them.
3. Run Install.bat. It registers a task named VoiceMeeter Edge for the current logged-in user, with a 30-second logon delay, then starts it. The installer uses a process-only PowerShell execution-policy override, not a system-wide change. Inspect Install.ps1 before running. No elevation is requested; permissions can vary by PC.
4. Open http://127.0.0.1:8765/ manually in a browser. Verify CONNECTED. In iCUE add an iFrame widget and paste:

```html
<iframe src="http://127.0.0.1:8765/" style="width:100%;height:100%;border:0"></iframe>
```

Resize in iCUE to one-third, two-thirds, full screen or any intermediate size. The layout adapts to viewport width and visible channels; narrow views scroll when necessary.

## Settings
Toggle any of the five hardware inputs or three virtual inputs, rename channels, choose routing buttons A1–A5/B1–B3, and show/hide processing, meters, mute, solo, mono and gain reset. Hiding controls does not change audio settings. Customize appearance opens the movable live theme editor on the mixer page. Preferences are stored in the browser/iCUE local storage, not synchronized between browsers. Existing themes use the previous storage key. Default visibility matches the original four-channel widget; names are generic. Rename to match your own routing. Existing custom names are preserved.

Tape is a separate page. Browse loads sound files from your Music folder by default. To allow other folders create sound-folders.json next to server.py containing a JSON array of absolute paths, e.g. `["D:/Sounds"]`. Supports WAV, MP3, AIFF and BWF, subject to VoiceMeeter support. Filename is the last file requested through this widget. REC needs two taps. Playback pause is intentionally omitted because the recorder pause command concerns recording. No recording is started automatically.

## Manual Task Scheduler fallback
Press Win+R, enter taskschd.msc, select Create Task. Name: VoiceMeeter Edge. Run only when user is logged on; do not enable highest privileges. Trigger: At log on, current user, 30-second delay. Action: Start a program. Find the executable using `where pythonw` (use the actual Python installation, not WindowsApps). Program: that full pythonw.exe path. Arguments: `server.py`. Start in: the absolute folder containing server.py (no quotation marks). Settings: disable execution time limit, restart on failure every minute up to three times, do not start a new instance. Save, right-click Run. VoiceMeeter must run in the same interactive session. No CMD window is needed.

## Management and troubleshooting
- Stop.bat ends the scheduled task. Start-silent.vbs runs the installed task invisibly. Start.bat is a manual visible diagnostic launch; stop the scheduled task first.
- If the page does not load, run `netstat -ano | findstr :8765` and check for LISTENING. Inspect widget.log and Task Scheduler Last Run Result. Run Start.bat to see errors. Ensure the task's working directory matches the actual folder. Do not start two servers.
- Update HTML by replacing index.html and refreshing. For server changes stop task, replace files, then run task. Re-run Install.bat if you move folders.
- Uninstall.bat stops and removes the scheduled task after confirmation; delete the folder manually if desired. It does not uninstall Python or VoiceMeeter.
- Localhost only; do not expose this service to the internet. Audio settings are controlled via the VoiceMeeter DLL; no audio capture or processing by the bridge.

## Preview limitations
Potato only; other editions are not supported. Input strips only, not the complete output bus mixer, application submixes or every advanced Potato parameter. Unsupported parameters may be disabled. Windows installer, iCUE and live API behavior require testing on the target PC before public release.

## DLL discovery and performance
The bridge discovers the installed DLL through Windows uninstall registry entries and standard installation directories. For unusual installations, set the user environment variable `VM_EDGE_DLL` to the full DLL path, then restart the task. Hidden inputs are excluded from polling; the Tape and Settings pages use slower polling, and hidden meters are not sampled. Logs rotate automatically.

## Offline tests
Run `python -m unittest -v test_beta` from the widget folder. This uses a simulated DLL interface, not actual audio. See TESTING.md for release gates.

### Quick gain reset
Tap the gain readout (↺) in any input channel header to set that channel to exactly 0.0 dB. Disable `reset` in Settings to keep it as a readout only.
