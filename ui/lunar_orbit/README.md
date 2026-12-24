# Lunar Orbit

Owner-approved visual foundation for Lunar Downloader.

## Functional status

- Original Lunar Cat and animated atmosphere integrated.
- YouTube text search and supported video URLs implemented.
- Asynchronous search controller connected to QML.
- Search results, cancellation state and selection implemented.
- Dedicated Qt notification for search workspace activity.
- Media configuration and downloading pending.
- Legacy downloader preserved.

## Validation

- test_signal_contract.py
- test_url_boundaries.py
- test_search.py
- test_interactive_search.py
- test_interactive_search.py --network
- validate_qml.py
- main.py --self-test
- test_atmosphere.py
- test_cat.py

## Remaining work

Manual functional and visual acceptance.
Continuous spatial search-field transformation.
Keyboard accessibility and DPI validation.
Active network-process cancellation tests.
Thumbnail network security and performance validation.
Media configuration and download operations.

## Licensing

Lunar-owned code uses the repository MIT LICENSE.
Original mascot license: LICENSE-MusicLocal.

Third-party components retain their respective licenses.
Public redistribution requires a dependency license audit.
## Media configuration

R10.6.4.1c implements rounded search controls and
audio/video output configuration.

See MEDIA_CONFIGURATION.md for validation,
the native Qt correction and remaining limitations.

## HANDOFF 2026-12-24 · Local operations

Run main.py using Python with PyQt6 and FFmpeg/FFprobe on PATH. Ctrl+J opens local audio/video conversion. Choose format, quality and directory before selecting each file. History allows manual retries. Pausing only delays dispatch. Interrupted work requires explicit retry. The queue retains local file paths in %LOCALAPPDATA%/LunarDownloader/operations.json. Only one process owns the queue. No cover import. Local operations use MediaEngine directly. See the source operations section below.

Tests run in copies under %TEMP%/LunarDownloader. Run main.py --self-test and test_operation_queue.py <synthetic-video> <new-output-dir>. For test_media_engine.py pass ffmpeg, ffprobe and fixture directory. For test_media_provider.py and test_media_acquisition.py pass fixture directory first, then both executables. Use a fresh copy for each run. Fixtures include 720p H.264 + FLAC synthetic-source.mkv, H.264/AAC video.mp4, audio.wav and audio.m4a with equal duration. Use silent audio and a test pattern.

Distribution blocked pending dependency audit. [MIT](../../LICENSE) covers owned code. [PyQt6](https://www.riverbankcomputing.com/software/pyqt/intro) requires GPLv3 compliance or commercial terms. Verify each [Qt module](https://www.qt.io/licensing/open-source-lgpl-obligations), plugins and replacement rights. Installed [FFmpeg](https://ffmpeg.org/legal.html) enables GPL and version3. Check matching source and notices before redistribution. Verify [yt-dlp](https://github.com/yt-dlp/yt-dlp#licensing) binary and bundled libraries separately from source. Installer pulls unpinned optional packages including yt-dlp-yandex-music. Transitive licenses, installer payload and mascot provenance still need review.


## HANDOFF · Source operations · 2026-12-24

## Source verification · 2026-12-24

Direct download acceptance remains open for both sources. Browser actions removed from the source panels. Local processing and log analysis are separate operations.

YouTube — yt-dlp 2026.12.12 recognized the YouTube extractor. Public player example M7lc1UVf-VE returned public metadata and 37 streams through MediaProbe. No media bytes requested. Search and probing use --skip-download. MediaCapabilities omits signed transfer URLs and filters DRM. No registered YouTube resolver supplies authorized ProviderMedia to ProviderPipeline. Public visibility alone cannot establish that permission. An approved media delivery interface and an eligible test item are pending.
https://www.youtube.com/static?template=terms
https://developers.google.com/youtube/terms/developer-policies

Yandex Music — Find-Downloader returned no executable on this host. Invoke-DownloadPass launches an external process. The script supports retry and recovery. Windows DPAPI protects saved credentials. The independent Python backend includes a signed request and decryption path. Orbit does not invoke that path. Service offline playback is device-bound. No account data read. An authorized export interface for ordinary files is pending.
https://m.yandex.ru/support/music/ru/listening-and-settings/app-settings

No external media transfer or end-to-end provider acceptance. Prior local conversion and log tests only cover those operations.