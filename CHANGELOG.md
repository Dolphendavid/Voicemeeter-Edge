# Changelog

## Unreleased
- Cached `/api/state` responses for 80 ms per channel/tape/meter selection so multiple clients (browser + iCUE) share one DLL read; any write clears the cache.
- Served `index.html` from memory with an ETag (304 on revalidation); it reloads automatically when the file changes.
- Cached `sound-folders.json` until the file changes.
- Added cache unit tests and a GitHub Actions workflow.

## 0.1.0-beta.2
- Added a one-tap 0.0 dB gain reset to all eight input channel headers.

## 0.1.0-beta.1
- Corrected bass/treble mapping; generic channel names.
- Added DLL discovery and installer HTTP startup verification.
- Reduced polling to visible input strips and relevant pages.
- Hardened recording confirmation and rejected command handling.
- Improved recorder grid and long channel name wrapping.
- Added rotating logs and offline regression tests.
