$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$reports = Join-Path $root 'ci-artifacts'
New-Item -ItemType Directory -Force -Path $reports | Out-Null
Start-Transcript -Path (Join-Path $reports 'verify.log') -Force | Out-Null

$portable = Join-Path $env:RUNNER_TEMP ('marketiris-mt5-' + [guid]::NewGuid().ToString('N'))
$installer = Join-Path $env:RUNNER_TEMP 'mt5setup.exe'
$install = Join-Path $env:ProgramFiles 'MetaTrader 5'
$terminal = $null

function Wait-ProcessBounded([System.Diagnostics.Process]$process, [int]$seconds, [string]$name) {
    if (-not $process.WaitForExit($seconds * 1000)) {
        Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
        throw "$name timed out after $seconds seconds"
    }
}

function Compile-Mql5([string]$source, [string]$editor, [string]$includeRoot) {
    $log = [IO.Path]::ChangeExtension($source, '.log')
    $binary = [IO.Path]::ChangeExtension($source, '.ex5')
    Remove-Item -LiteralPath $log, $binary -Force -ErrorAction SilentlyContinue
    $args = @('/portable', ('/compile:"{0}"' -f $source), ('/include:"{0}"' -f $includeRoot), '/log')
    $process = Start-Process -FilePath $editor -ArgumentList $args -PassThru
    try {
        Wait-ProcessBounded $process 180 "MetaEditor compilation"
    } finally {
        if (Test-Path -LiteralPath $log) {
            Copy-Item -LiteralPath $log -Destination $reports
        }
    }
    if (-not (Test-Path -LiteralPath $log)) { throw "Missing compilation log: $source" }
    $output = Get-Content -LiteralPath $log -Raw
    Write-Host $output
    if ($output -notmatch '(?im)^\s*.*Result:\s*0 errors,\s*0 warnings\b') {
        throw "Compilation did not report zero errors and zero warnings: $source"
    }
    if (-not (Test-Path -LiteralPath $binary) -or (Get-Item -LiteralPath $binary).Length -le 0) {
        throw "Missing or empty compiled binary: $source"
    }
    Write-Host "COMPILE PASS: $source"
}

try {
    Write-Host 'Downloading official MetaQuotes installer.'
    $url = 'https://download.terminal.free/cdn/web/metaquotes.ltd/mt5/mt5setup.exe'
    Invoke-WebRequest -Uri $url -OutFile $installer -TimeoutSec 120
    $signature = Get-AuthenticodeSignature -FilePath $installer
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'MetaQuotes') {
        throw "Untrusted installer signature: $($signature.Status)"
    }
    $setup = Start-Process -FilePath $installer -ArgumentList '/auto' -PassThru
    Wait-ProcessBounded $setup 600 'MetaTrader installation'
    # Some installer versions start the terminal when installation finishes.
    Get-Process terminal64, metaeditor64 -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    if (-not (Test-Path (Join-Path $install 'metaeditor64.exe')) -or
        -not (Test-Path (Join-Path $install 'terminal64.exe'))) {
        throw "MetaTrader executables not found in $install"
    }
    New-Item -ItemType Directory -Force -Path $portable | Out-Null
    Copy-Item -Path (Join-Path $install '*') -Destination $portable -Recurse -Force
    $editor = Join-Path $portable 'metaeditor64.exe'
    $terminalExe = Join-Path $portable 'terminal64.exe'
    Write-Host "MetaEditor version: $((Get-Item $editor).VersionInfo.FileVersion)"

    $mql = Join-Path $portable 'MQL5'
    foreach ($subdir in @('Include','Experts','Scripts','Files')) {
        New-Item -ItemType Directory -Force -Path (Join-Path $mql $subdir) | Out-Null
    }
    Copy-Item -Path (Join-Path $root 'mql5/Include/MarketIris') -Destination (Join-Path $mql 'Include') -Recurse -Force
    $ea = Join-Path $mql 'Experts/MarketIris.mq5'
    $test = Join-Path $mql 'Scripts/MarketIrisConfigTests.mq5'
    Copy-Item (Join-Path $root 'mql5/Experts/MarketIris.mq5') $ea
    Copy-Item (Join-Path $root 'mql5/Tests/MarketIrisConfigTests.mq5') $test
    $shadow = Join-Path $mql 'Experts/MarketIrisBodyShadow.mq5'
    Copy-Item (Join-Path $root 'mql5/Experts/MarketIrisBodyShadow.mq5') $shadow
    Compile-Mql5 $shadow $editor $mql
    Compile-Mql5 $ea $editor $mql
    Compile-Mql5 $test $editor $mql

    # Fresh isolated runtime. No account credentials or secrets are supplied.
    $marker = Join-Path $mql 'Files/marketiris-test-result.txt'
    Remove-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue
    $parity = Join-Path $PSScriptRoot 'signal_parity.py'
    $files = Join-Path $mql 'Files'
    & py -3.12 -B $parity prepare $files
    if ($LASTEXITCODE -ne 0) { throw 'Failed to prepare synthetic parity inputs' }
    $ini = Join-Path $portable 'marketiris-ci.ini'
    @'
[Common]
KeepPrivate=0
NewsEnable=0
[Experts]
Enabled=1
AllowLiveTrading=0
AllowDllImport=0
[StartUp]
Symbol=EURUSD
Period=M15
Script=MarketIrisConfigTests
ShutdownTerminal=1
'@ | Set-Content -LiteralPath $ini -Encoding ascii
    $terminal = Start-Process -FilePath $terminalExe -ArgumentList @('/portable', ('/config:"{0}"' -f $ini)) -PassThru
    Wait-ProcessBounded $terminal 240 'MetaTrader native test script'
    if (-not (Test-Path -LiteralPath $marker)) {
        throw 'Native test result missing: startup may require a configured chart or account. Runtime test is not passed.'
    }
    Copy-Item -LiteralPath $marker -Destination $reports
    $result = (Get-Content -LiteralPath $marker -Raw).Trim()
    Write-Host $result
    if ($result -ne 'SUMMARY total=124 failed=0') { throw "Native test failed or incomplete: $result" }
    & py -3.12 -B $parity check $files --report (Join-Path $reports 'signal-parity.json')
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic M15 decision comparison failed' }
    Write-Host 'VERIFY PASS: three compilations and 124 native assertions.'
} finally {
    if ($null -ne $terminal -and -not $terminal.HasExited) {
        Stop-Process -Id $terminal.Id -Force -ErrorAction SilentlyContinue
    }
    # Keep only application diagnostic lines, not account/session journals.
    if (Test-Path -LiteralPath $portable) {
        $logs = Get-ChildItem -Path (Join-Path $portable 'MQL5/Logs') -Filter '*.log' -ErrorAction SilentlyContinue
        foreach ($logFile in $logs) {
            Get-Content -LiteralPath $logFile.FullName | Where-Object { $_ -match '\[MarketIris(?:Test)?\]' } |
                Add-Content -LiteralPath (Join-Path $reports 'native-test-journal.log')
        }
    }
    Stop-Transcript | Out-Null
}
