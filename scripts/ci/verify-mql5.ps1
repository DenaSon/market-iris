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
    $compilerVersion = (Get-Item $editor).VersionInfo.FileVersion
    Write-Host "MetaEditor version: $compilerVersion"

    $mql = Join-Path $portable 'MQL5'
    foreach ($subdir in @('Include','Experts','Scripts','Files')) {
        New-Item -ItemType Directory -Force -Path (Join-Path $mql $subdir) | Out-Null
    }
    Copy-Item -Path (Join-Path $root 'mql5/Include/MarketIris') -Destination (Join-Path $mql 'Include') -Recurse -Force
    $ea = Join-Path $mql 'Experts/MarketIris.mq5'
    $test = Join-Path $mql 'Scripts/MarketIrisConfigTests.mq5'
    Copy-Item (Join-Path $root 'mql5/Experts/MarketIris.mq5') $ea
    Copy-Item (Join-Path $root 'mql5/Tests/MarketIrisConfigTests.mq5') $test
    Compile-Mql5 $ea $editor $mql
    Compile-Mql5 $test $editor $mql

    # Disposable read-only demo history source, not a trading login.
    $demo = Import-PowerShellDataFile -LiteralPath (Join-Path $PSScriptRoot 'demo-account.psd1')
    $investorPassword = [Environment]::GetEnvironmentVariable('MT5_INVESTOR_PASSWORD')
    $hasCredential = -not [string]::IsNullOrWhiteSpace($investorPassword)
    if ($demo.Login -notmatch '^[0-9]+
    $marker = Join-Path $mql 'Files/marketiris-test-result.txt'
    $probePath = Join-Path $mql 'Files/marketiris-runtime-probe.txt'
    Remove-Item -LiteralPath $marker,$probePath -Force -ErrorAction SilentlyContinue
    $ini = Join-Path $portable 'marketiris-ci.ini'
    $accountIni = if ($hasCredential) {
        "Login=$($demo.Login)`r`nServer=$($demo.Server)`r`nPassword=$investorPassword`r`n"
    } else { '' }
    @"
[Common]
${accountIni}KeepPrivate=0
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
"@ | Set-Content -LiteralPath $ini -Encoding ascii
    $terminal = Start-Process -FilePath $terminalExe -ArgumentList @('/portable', ('/config:"{0}"' -f $ini)) -PassThru
    try { Wait-ProcessBounded $terminal 240 'MetaTrader native test script' } finally { Remove-Item -LiteralPath $ini -Force -ErrorAction SilentlyContinue }
    if (-not (Test-Path -LiteralPath $marker)) {
        throw 'Native test result missing: startup may require a configured chart or account. Runtime test is not passed.'
    }
    Copy-Item -LiteralPath $marker -Destination $reports
    $result = (Get-Content -LiteralPath $marker -Raw).Trim()
    Write-Host $result
    if ($result -ne 'SUMMARY total=68 failed=0') { throw "Native test failed or incomplete: $result" }
    Write-Host 'VERIFY PASS: both compilations and 68 native assertions.'
    if (-not (Test-Path -LiteralPath $probePath)) { throw 'Native runtime probe missing' }
    # Parse key=value without interpreting Windows path backslashes.
    $probe = @{}
    foreach ($line in (Get-Content -LiteralPath $probePath)) {
        $parts = $line -split '=',2
        if ($parts.Count -eq 2) { $probe[$parts[0]] = $parts[1] }
    }
    foreach ($key in @('account_configured','connected','demo_mode','account_server','symbol_selected','series_synchronized','common_path','data_path')) {
        if (-not $probe.ContainsKey($key)) { throw "Runtime probe missing $key" }
    }
    Copy-Item -LiteralPath $probePath -Destination $reports
    Write-Host "RUNTIME PROBE account_configured=$($probe.account_configured) connected=$($probe.connected) symbol_selected=$($probe.symbol_selected) series_synchronized=$($probe.series_synchronized)"
    if (-not $hasCredential) { throw 'BACKTEST_BLOCKED: configure the MT5_INVESTOR_PASSWORD Actions secret; all native assertions passed.' }
    Write-Host "DEMO PROBE mode=$($probe.demo_mode) server=$($probe.account_server)"
    if ($probe.account_configured -ne '1' -or $probe.connected -ne '1' -or
        $probe.demo_mode -ne '1' -or $probe.account_server -ne $demo.Server) {
        Write-Host 'Demo authorization did not complete; inspect terminal journal.'
        $journalRoot = Join-Path $portable 'Logs'
        if (Test-Path -LiteralPath $journalRoot) {
            Get-ChildItem -LiteralPath $journalRoot -Filter '*.log' -File | ForEach-Object {
                Get-Content -LiteralPath $_.FullName -Tail 100 |
                    Where-Object { $_ -notmatch '(?i)password|credential|token|secret' } |
                    ForEach-Object { Write-Host ($_.Replace($investorPassword,'[redacted]').Replace($demo.Login,'[redacted]')) }
            }
        }
        throw 'DEMO_AUTHORIZATION_NOT_CONFIRMED'
    }
    & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo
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
 -or $demo.Server -ne 'LiteFinance-MT5-Demo' -or
        ($hasCredential -and $investorPassword -match '[\r\n]')) {
        throw 'Invalid demo account configuration'
    }
    $marker = Join-Path $mql 'Files/marketiris-test-result.txt'
    $probePath = Join-Path $mql 'Files/marketiris-runtime-probe.txt'
    Remove-Item -LiteralPath $marker,$probePath -Force -ErrorAction SilentlyContinue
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
    if ($result -ne 'SUMMARY total=68 failed=0') { throw "Native test failed or incomplete: $result" }
    Write-Host 'VERIFY PASS: both compilations and 68 native assertions.'
    if (-not (Test-Path -LiteralPath $probePath)) { throw 'Native runtime probe missing' }
    # Parse key=value without interpreting Windows path backslashes.
    $probe = @{}
    foreach ($line in (Get-Content -LiteralPath $probePath)) {
        $parts = $line -split '=',2
        if ($parts.Count -eq 2) { $probe[$parts[0]] = $parts[1] }
    }
    foreach ($key in @('account_configured','connected','symbol_selected','series_synchronized','common_path','data_path')) {
        if (-not $probe.ContainsKey($key)) { throw "Runtime probe missing $key" }
    }
    Copy-Item -LiteralPath $probePath -Destination $reports
    Write-Host "RUNTIME PROBE account_configured=$($probe.account_configured) connected=$($probe.connected) symbol_selected=$($probe.symbol_selected) series_synchronized=$($probe.series_synchronized)"
    & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -AccountConfigured ($probe.account_configured -eq '1')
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
