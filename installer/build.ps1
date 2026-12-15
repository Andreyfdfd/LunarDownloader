param(
    [string]$OutputDirectory = (Join-Path $PSScriptRoot '..\artifacts\output')
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$psTokens = $null
$psErrors = $null
[System.Management.Automation.Language.Parser]::ParseFile(
    (Join-Path (Split-Path -Parent $PSScriptRoot) 'YandexMusicDownloader.ps1'),
    [ref]$psTokens,
    [ref]$psErrors
) | Out-Null
if ($psErrors.Count -gt 0) {
    $details = ($psErrors | ForEach-Object { "Line $($_.Extent.StartLineNumber): $($_.Message)" }) -join "`n"
    throw "Синтаксическая проверка PowerShell-оболочки не пройдена:`n$details"
}
Write-Host 'PowerShell parser: OK'

$repoRoot = Split-Path -Parent $PSScriptRoot
$OutputDirectory = [System.IO.Path]::GetFullPath($OutputDirectory)
$payload = Join-Path $repoRoot 'artifacts\payload'
$runtime = Join-Path $payload 'runtime'
$baseSite = Join-Path $runtime 'Lib\site-packages'
$optionalSite = Join-Path $runtime 'Optional\Lib\site-packages'
$runtimeScripts = Join-Path $runtime 'Scripts'

if (Test-Path -LiteralPath $payload) { Remove-Item -LiteralPath $payload -Recurse -Force }
New-Item -ItemType Directory -Force -Path $runtime, $baseSite, $optionalSite, $runtimeScripts, $OutputDirectory | Out-Null

$pythonVersion = (& python -c "import platform; print(platform.python_version())").Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($pythonVersion)) {
    throw 'Python из actions/setup-python не найден.'
}

$embedName = "python-$pythonVersion-embed-amd64.zip"
$embedUrl = "https://www.python.org/ftp/python/$pythonVersion/$embedName"
$embedZip = Join-Path $env:RUNNER_TEMP $embedName
Write-Host "Скачиваю официальный embeddable CPython $pythonVersion..."
Invoke-WebRequest -Uri $embedUrl -OutFile $embedZip
Expand-Archive -LiteralPath $embedZip -DestinationPath $runtime -Force

$pthFile = Get-ChildItem -LiteralPath $runtime -Filter 'python*._pth' -File | Select-Object -First 1
if ($null -eq $pthFile) { throw 'В embeddable Python не найден файл python*._pth.' }
@(
    'python314.zip'
    '.'
    'Lib\site-packages'
    'Optional\Lib\site-packages'
    'import site'
) | Set-Content -LiteralPath $pthFile.FullName -Encoding ASCII

Write-Host 'Устанавливаю основной загрузчик и зависимости во встроенный runtime...'
python -m pip install --disable-pip-version-check --no-warn-script-location --upgrade --target $baseSite pip
if ($LASTEXITCODE -ne 0) { throw 'Не удалось подготовить pip во встроенном Python.' }

python -m pip install --disable-pip-version-check --no-warn-script-location --upgrade --target $baseSite 'https://github.com/llistochek/yandex-music-downloader/archive/main.zip' 'mutagen>=1.47.0'
if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить основной yandex-music-downloader и его зависимости.' }

Write-Host 'Устанавливаю необязательный резервный backend yt-dlp...'
python -m pip install --disable-pip-version-check --no-warn-script-location --upgrade --target $optionalSite 'yt-dlp[default]' 'yt-dlp-yandex-music'
if ($LASTEXITCODE -ne 0) { throw 'Не удалось подготовить необязательный компонент yt-dlp.' }

# Make sure the embedded Python itself can import the CLI and helper modules.
$embeddedPython = Join-Path $runtime 'python.exe'
& $embeddedPython -c "import ymd.cli, yandex_music, mutagen, pip; print('Embedded Python runtime: OK')"
if ($LASTEXITCODE -ne 0) { throw 'Проверка импортов встроенного Python завершилась ошибкой.' }

& $embeddedPython -m py_compile (Join-Path $repoRoot 'tools\source_inventory.py') (Join-Path $repoRoot 'tools\backends\yandex_music.py') (Join-Path $repoRoot 'tools\backends\yandex_music_cli.py') (Join-Path $repoRoot 'tools\test_source_export.py')
if ($LASTEXITCODE -ne 0) { throw 'Синтаксическая проверка вспомогательных Python-модулей не пройдена.' }
& $embeddedPython (Join-Path $repoRoot 'tools\test_source_export.py')
if ($LASTEXITCODE -ne 0) { throw 'Тесты сериализации экспорта библиотеки не пройдены.' }

# Gate installer creation on the offline core regression suite.
$coreTests = @(
    'test_safe_publish.py',
    'test_backend_staging.py',
    'test_retry_policy.py',
    'test_metadata_retry.py'
)
for ($i = 0; $i -lt $coreTests.Count; $i++) {
    Write-Progress -Activity 'Lunar Core tests' -Status $coreTests[$i] -PercentComplete ([int](100 * $i / $coreTests.Count))
    Write-Host "Running $($coreTests[$i])"
    $testPath = Join-Path $repoRoot ('tools\' + $coreTests[$i])
    # Embedded CPython uses an isolated ._pth configuration; add the test
    # directory explicitly rather than relying on PYTHONPATH or script paths.
    & $embeddedPython -W error::ResourceWarning -c "import sys, runpy, pathlib; p = pathlib.Path(sys.argv[1]); sys.path.insert(0, str(p.parent)); sys.argv = [str(p), '-v']; runpy.run_path(str(p), run_name='__main__')" $testPath
    if ($LASTEXITCODE -ne 0) { throw "Core test failed: $($coreTests[$i])" }
}
Write-Progress -Activity 'Lunar Core tests' -Completed

Push-Location (Join-Path $repoRoot 'tools\launcher')
try {
    $env:GO111MODULE = 'on'
    go build -trimpath -ldflags='-s -w' -o (Join-Path $runtimeScripts 'yandex-music-downloader.exe') .
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось собрать launcher.exe.' }
} finally {
    Pop-Location
    Remove-Item Env:\GO111MODULE -ErrorAction SilentlyContinue
}

# Include only the files required by the Windows installer.
Copy-Item -LiteralPath (Join-Path $repoRoot 'YandexMusicDownloader.ps1') -Destination $payload
Copy-Item -LiteralPath (Join-Path $repoRoot 'Запустить_загрузку.bat') -Destination $payload
Copy-Item -LiteralPath (Join-Path $repoRoot 'README.md') -Destination $payload
Copy-Item -LiteralPath (Join-Path $repoRoot 'ПРОЧТИ_МЕНЯ.txt') -Destination $payload
New-Item -ItemType Directory -Force -Path (Join-Path $payload 'tools') | Out-Null
Copy-Item -LiteralPath (Join-Path $repoRoot 'tools\source_inventory.py') -Destination (Join-Path $payload 'tools')
Copy-Item -LiteralPath (Join-Path $repoRoot 'tools\test_source_export.py') -Destination (Join-Path $payload 'tools')
New-Item -ItemType Directory -Force -Path (Join-Path $payload 'tools\backends') | Out-Null
Copy-Item -Path (Join-Path $repoRoot 'tools\backends\*') -Destination (Join-Path $payload 'tools\backends') -Recurse -Force

# Remove generated Python bytecode from project helpers before packaging.
$helperRoot = Join-Path $payload 'tools'
Get-ChildItem -LiteralPath $helperRoot -Directory -Recurse -Filter '__pycache__' | Sort-Object FullName -Descending | Remove-Item -Recurse -Force
Get-ChildItem -LiteralPath $helperRoot -File -Recurse | Where-Object { $_.Extension -in @('.pyc','.pyo') } | Remove-Item -Force
Write-Host 'Project helper payload cleanup: OK'

# Build the native-looking WPF desktop client for .NET Framework 4.8.
# This framework is included with Windows 10 22H2 / Windows 11 and avoids
# requiring the user to install a separate .NET runtime.
$guiProject = Join-Path $repoRoot 'ui\DownloaderPlus\DownloaderPlus.csproj'
$guiOutput = Join-Path $payload 'app'
New-Item -ItemType Directory -Force -Path $guiOutput | Out-Null
Write-Host 'Собираю графическое приложение Downloader Plus (WPF / .NET Framework 4.8)...'
$moonDir = Split-Path -Parent $guiProject
$moonPng = Join-Path $moonDir 'lunar-moon.png'
$moonIco = Join-Path $moonDir 'lunar-moon.ico'
[IO.File]::WriteAllBytes($moonPng, [Convert]::FromBase64String((Get-Content -LiteralPath (Join-Path $moonDir 'lunar-moon.png.base64') -Raw)))
Add-Type -AssemblyName System.Drawing
$sourceImage = [Drawing.Image]::FromFile($moonPng)
try {
    $frames = @()
    foreach ($size in @(16,32,48,64,128,256)) {
        $bitmap = New-Object Drawing.Bitmap($size,$size)
        $graphics = [Drawing.Graphics]::FromImage($bitmap)
        $stream = New-Object IO.MemoryStream
        try {
            $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $scale = [Math]::Min($size / $sourceImage.Width, $size / $sourceImage.Height)
            $w = [int]($sourceImage.Width * $scale)
            $h = [int]($sourceImage.Height * $scale)
            $graphics.DrawImage($sourceImage, [int](($size-$w)/2), [int](($size-$h)/2), $w, $h)
            $bitmap.Save($stream, [Drawing.Imaging.ImageFormat]::Png)
            $frames += ,$stream.ToArray()
        } finally { $graphics.Dispose(); $bitmap.Dispose(); $stream.Dispose() }
    }
    $writer = New-Object IO.BinaryWriter([IO.File]::Create($moonIco))
    try {
        $writer.Write([uint16]0); $writer.Write([uint16]1); $writer.Write([uint16]$frames.Count)
        $offset = 6 + 16 * $frames.Count
        $sizes = @(16,32,48,64,128,256)
        for ($i=0; $i -lt $frames.Count; $i++) {
            $dimension = [byte]($sizes[$i] % 256)
            $writer.Write($dimension); $writer.Write($dimension)
            $writer.Write([byte]0); $writer.Write([byte]0)
            $writer.Write([uint16]1); $writer.Write([uint16]32)
            $writer.Write([uint32]$frames[$i].Length); $writer.Write([uint32]$offset)
            $offset += $frames[$i].Length
        }
        foreach ($frame in $frames) { $writer.Write([byte[]]$frame) }
    } finally { $writer.Dispose() }
} finally { $sourceImage.Dispose() }
Copy-Item -LiteralPath $moonIco -Destination $guiOutput
dotnet build $guiProject --configuration Release --output $guiOutput --verbosity minimal
if ($LASTEXITCODE -ne 0) { throw 'Не удалось собрать графическое приложение WPF.' }
$guiExe = Join-Path $guiOutput 'LunarDownloader.exe'
if (-not (Test-Path -LiteralPath $guiExe -PathType Leaf)) { throw 'После сборки не найден LunarDownloader.exe.' }



$innosetupUrl = 'https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe'
$innosetupInstaller = Join-Path $env:RUNNER_TEMP 'innosetup-7.1.1-x64.exe'
Invoke-WebRequest -Uri $innosetupUrl -OutFile $innosetupInstaller
$signature = Get-AuthenticodeSignature -FilePath $innosetupInstaller
if ($signature.Status -ne 'Valid') { throw "Подпись установщика Inno Setup не прошла проверку: $($signature.Status)" }

$install = Start-Process -FilePath $innosetupInstaller -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-') -Wait -PassThru
if ($install.ExitCode -ne 0) { throw "Установка Inno Setup завершилась с кодом $($install.ExitCode)." }

$isccCandidates = @(
    (Join-Path $env:ProgramFiles 'Inno Setup 7\ISCC.exe'),
    (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 7\ISCC.exe')
)
$iscc = $isccCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $iscc) { throw 'ISCC.exe Inno Setup 7 не найден после установки.' }

$installerScript = Join-Path $PSScriptRoot 'YandexMusicDownloaderPlus.iss'
& $iscc "/DPayloadDir=$payload" "/DOutputDir=$OutputDirectory" $installerScript
if ($LASTEXITCODE -ne 0) { throw "Компиляция установщика завершилась с кодом $LASTEXITCODE." }

$setupExe = Join-Path $OutputDirectory 'LunarDownloader-Setup-0.3.0.exe'
if (-not (Test-Path -LiteralPath $setupExe -PathType Leaf)) { throw "Итоговый EXE не найден: $setupExe" }

# Install the just-built setup silently on the Windows runner and invoke the
# bundled CLI. This validates extraction, the embedded runtime, and the launcher.
$smokeDir = Join-Path $env:RUNNER_TEMP 'YMDPlus-Installer-Smoke'
if (Test-Path -LiteralPath $smokeDir) { Remove-Item -LiteralPath $smokeDir -Recurse -Force }
$smokeLog = Join-Path $env:RUNNER_TEMP 'YMDPlus-Installer-Smoke.log'
$smokeArgs = @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-',"/LOG=$smokeLog",("/DIR=" + $smokeDir))
$smokeInstall = Start-Process -FilePath $setupExe -ArgumentList $smokeArgs -Wait -PassThru
if ($smokeInstall.ExitCode -ne 0) {
    $setupDetails = if (Test-Path -LiteralPath $smokeLog) { (Get-Content -LiteralPath $smokeLog -Tail 100) -join "`n" } else { 'Журнал Inno Setup не был создан.' }
    throw "Тестовая установка завершилась с кодом $($smokeInstall.ExitCode). Журнал Inno Setup:`n$setupDetails"
}

$installedLauncher = Join-Path $smokeDir 'runtime\Scripts\yandex-music-downloader.exe'
$installedGui = Join-Path $smokeDir 'app\LunarDownloader.exe'
$installedPython = Join-Path $smokeDir 'runtime\python.exe'
$installedScript = Join-Path $smokeDir 'YandexMusicDownloader.ps1'
$installedInventory = Join-Path $smokeDir 'tools\source_inventory.py'
$installedBackend = Join-Path $smokeDir 'tools\backends\yandex_music_cli.py'
$installedBackendModule = Join-Path $smokeDir 'tools\backends\yandex_music.py'
foreach ($requiredFile in @($installedLauncher,$installedPython,$installedScript,$installedInventory,$installedBackend,$installedBackendModule,$installedGui)) {
    if (-not (Test-Path -LiteralPath $requiredFile -PathType Leaf)) {
        throw "После тестовой установки отсутствует обязательный файл: $requiredFile"
    }
}

$guiSmoke = Start-Process -FilePath $installedGui -ArgumentList @('--self-test') -Wait -PassThru
if ($guiSmoke.ExitCode -ne 0) { throw "Графическое приложение не прошло самопроверку после установки (код $($guiSmoke.ExitCode))." }
Write-Host 'WPF GUI self-test: OK'

$cliHelp = (& $installedLauncher --help 2>&1 | Out-String)
$launcherExit = $LASTEXITCODE
if ($launcherExit -ne 0 -or $cliHelp -notmatch '--token' -or $cliHelp -notmatch '--url') {
    throw "Тест встроенного CLI завершился с кодом $launcherExit или не вернул ожидаемые параметры --token/--url.\n$cliHelp"
}


$env:YMDPLUS_BACKEND_DIR = Join-Path $smokeDir 'tools\backends'
$directApiHelp = (& $installedPython -X utf8 -c "import os,sys; sys.path.insert(0, os.environ['YMDPLUS_BACKEND_DIR']); import yandex_music, yandex_music_cli; from Crypto.Cipher import AES; import mutagen; print('Direct API backend: OK')" 2>&1 | Out-String)
$directApiExit = $LASTEXITCODE
Remove-Item Env:\YMDPLUS_BACKEND_DIR -ErrorAction SilentlyContinue
if ($directApiExit -ne 0 -or $directApiHelp -notmatch 'Direct API backend: OK') {
    throw "Второй backend не импортируется (код $directApiExit): $directApiHelp"
}

$optionalHelp = (& $installedPython -c "import yt_dlp; import yt_dlp_plugins.extractor.yandex_music_v2; print('Optional Yandex Music backend: OK')" 2>&1 | Out-String)
$optionalExit = $LASTEXITCODE
if ($optionalExit -ne 0 -or $optionalHelp -notmatch 'Optional Yandex Music backend') {
    throw "Дополнительный backend не установлен или не импортируется (код $optionalExit).`n$optionalHelp"
}

$settingsFile = Join-Path (Join-Path $env:APPDATA 'YandexMusicDownloaderPlus') 'music-path.txt'
if (-not (Test-Path -LiteralPath $settingsFile -PathType Leaf)) {
    throw 'Тестовая установка не сохранила выбранную музыкальную папку в AppData.'
}
$musicPath = (Get-Content -LiteralPath $settingsFile -Raw).Trim()
if (-not (Test-Path -LiteralPath $musicPath -PathType Container)) {
    throw "Установщик не создал отмеченную по умолчанию папку музыки: $musicPath"
}
Write-Host 'Smoke test: установщик, встроенный Python, CLI launcher и настройка Music — OK.' -ForegroundColor Green
Remove-Item -LiteralPath $smokeDir -Recurse -Force
Remove-Item -LiteralPath $settingsFile -Force -ErrorAction SilentlyContinue

$hash = (Get-FileHash -LiteralPath $setupExe -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $([IO.Path]::GetFileName($setupExe))" | Set-Content -LiteralPath (Join-Path $OutputDirectory 'SHA256SUMS.txt') -Encoding ASCII
# Record the exact shipped payload and signature status for release review.
$manifest = @(
    Get-ChildItem -LiteralPath $payload -Recurse -File | Sort-Object FullName | ForEach-Object {
        [ordered]@{
            path = $_.FullName.Substring($payload.Length + 1).Replace('\','/')
            bytes = $_.Length
            sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    }
)
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $OutputDirectory 'PAYLOAD-MANIFEST.json') -Encoding UTF8
$setupSignature = Get-AuthenticodeSignature -FilePath $setupExe
[ordered]@{
    installer = [IO.Path]::GetFileName($setupExe)
    sha256 = $hash
    authenticode = [string]$setupSignature.Status
    python = $pythonVersion
    antivirusScan = 'Not performed by this build'
} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $OutputDirectory 'BUILD-SECURITY.json') -Encoding UTF8
foreach ($site in @($baseSite, $optionalSite)) {
    $label = if ($site -eq $baseSite) { 'base' } else { 'optional' }
    $inventory = & python -m pip list --path $site --format=json --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) { throw "Dependency inventory failed: $label" }
    $inventory | Set-Content -LiteralPath (Join-Path $OutputDirectory "DEPENDENCIES-$label.json") -Encoding UTF8
}
Write-Host "Готово: $setupExe" -ForegroundColor Green
Write-Host "SHA-256: $hash" -ForegroundColor Green
