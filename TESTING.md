# Release gates

Offline: run `python -m unittest -v test_beta`. Covers filtered reads and meters, allowed recorder commands and rejected pause, range validation, sound file restrictions and HTTP token validation. Also covers response caching: shared `/api/state` responses per query, invalidation after writes, `index.html` ETag/304 and reload on file change, and `sound-folders.json` reload on change.

CI: `.github/workflows/tests.yml` runs the offline suite on Windows x64 with Python 3.9, 3.12 and 3.14 for every push to `main` and every pull request.

Windows/iCUE checklist (not yet verified):
- [ ] Existing installation upgrade and clean installation without admin privileges
- [ ] Automatic startup after login, stop, uninstall and reinstall
- [ ] All eight inputs, gain, mute, solo, mono, processing and all routing buttons
- [ ] Verify bass, mid and treble against actual VoiceMeeter UI
- [ ] Tape play, stop, replay, rewind, fast forward, loop, gain, routes and two-tap record; verify no accidental recording
- [ ] Browse and load supported audio files
- [ ] Resize to 853, 1707 and 2560 pixels wide; enable all inputs and scroll where needed
- [ ] Theme and layout persistence; touch drag and sliders
- [ ] VoiceMeeter restart/reconnect; Python and iCUE resource usage

Known limitation: full output bus mixer and advanced parameters are not implemented. Live DLL behavior is not established by mocks. Browser automation was blocked by the test environment's navigation policy.
