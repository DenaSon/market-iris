param([ValidateSet('connection','backtest','walkforward','comparison','goldresearch','adxresearch','regimeresearch','breakoutresearch','pullbackresearch','dataaudit','prospectivebatch')][string]$Mode='connection', [string]$CollectionDay, [switch]$CollectionSmoke)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$reports = Join-Path $root ('ci-artifacts/'+$Mode)
New-Item -ItemType Directory -Force -Path $reports | Out-Null
Start-Transcript -Path (Join-Path $reports ('broker-'+$Mode+'.log')) -Force | Out-Null

$portable = Join-Path $env:RUNNER_TEMP ('marketiris-mt5-' + [guid]::NewGuid().ToString('N'))
$installer = Join-Path $env:RUNNER_TEMP 'litefinance5setup.exe'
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
    Write-Host 'Downloading official LiteFinance MT5 installer.'
    $url = 'https://download.terminal.free/cdn/web/18670/mt5/litefinance5setup.exe?v=2e884130'
    Invoke-WebRequest -Uri $url -OutFile $installer -TimeoutSec 120
    $signature = Get-AuthenticodeSignature -FilePath $installer
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'MetaQuotes') {
        throw "Untrusted installer signature: $($signature.Status)"
    }
    # Install directly into the isolated terminal directory, retaining broker provisioning.
    $setup = Start-Process -FilePath $installer -ArgumentList @('/auto', ('/path:"{0}"' -f $portable)) -PassThru
    Wait-ProcessBounded $setup 600 'LiteFinance MetaTrader installation'
    Get-Process terminal64, metaeditor64 -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    if (-not (Test-Path (Join-Path $portable 'metaeditor64.exe')) -or
        -not (Test-Path (Join-Path $portable 'terminal64.exe'))) {
        throw 'LiteFinance executables not found in isolated installation directory'
    }
    Write-Host 'BROKER INSTALL PASS'
    $editor = Join-Path $portable 'metaeditor64.exe'
    $terminalExe = Join-Path $portable 'terminal64.exe'
    $compilerVersion = (Get-Item $editor).VersionInfo.FileVersion
    Write-Host "MetaEditor version: $compilerVersion"

    if($Mode -notin @('connection','dataaudit','prospectivebatch')){
        $mql = Join-Path $portable 'MQL5'
        foreach($subdir in @('Include','Experts','Files')){
            New-Item -ItemType Directory -Force -Path (Join-Path $mql $subdir) | Out-Null
        }
        Copy-Item -Path (Join-Path $root 'mql5/Include/MarketIris') -Destination (Join-Path $mql 'Include') -Recurse -Force
        $ea=Join-Path $mql 'Experts/MarketIris.mq5'
        Copy-Item (Join-Path $root 'mql5/Experts/MarketIris.mq5') $ea
        Compile-Mql5 $ea $editor $mql
    }
    $demo=Import-PowerShellDataFile -LiteralPath (Join-Path $PSScriptRoot 'demo-account.psd1')
    $discoveryPython=if($Mode -ne 'connection'){Join-Path $env:RUNNER_TEMP 'marketiris-discovery/Scripts/python.exe'}else{''}
    if($discoveryPython -and -not (Test-Path -LiteralPath $discoveryPython)){throw 'SYMBOL_DISCOVERY_ENVIRONMENT_MISSING'}
    if($Mode -eq 'prospectivebatch'){
        if(-not $CollectionDay){throw 'CollectionDay required'}
        $symbolReports=Join-Path $reports 'symbols/XAUUSD'
        New-Item -ItemType Directory -Force -Path $symbolReports | Out-Null
        $probe=& (Join-Path $PSScriptRoot 'broker-session.ps1') -Portable $portable -Reports $symbolReports -Demo $demo -DiscoveryPython $discoveryPython -Canonical XAUUSD -CollectionDay $CollectionDay -CollectionSmoke:$CollectionSmoke
        return
    }
    if($Mode -eq 'dataaudit'){
        $symbolReports=Join-Path $reports 'symbols/XAUUSD'
        New-Item -ItemType Directory -Force -Path $symbolReports | Out-Null
        $probe=& (Join-Path $PSScriptRoot 'broker-session.ps1') -Portable $portable -Reports $symbolReports -Demo $demo -DiscoveryPython $discoveryPython -Canonical XAUUSD -HistoryAudit
        if($env:GITHUB_STEP_SUMMARY){
            Get-Content -LiteralPath (Join-Path $symbolReports 'data-audit.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
        }
        return
    }
    if($Mode -eq 'adxresearch'){
        $research=Join-Path $PSScriptRoot 'adx_research.py'
        $symbolReports=Join-Path $reports 'symbols/XAUUSD'
        New-Item -ItemType Directory -Force -Path $symbolReports | Out-Null
        $probe=& (Join-Path $PSScriptRoot 'broker-session.ps1') -Portable $portable -Reports $symbolReports -Demo $demo -DiscoveryPython $discoveryPython -Canonical XAUUSD
        & $discoveryPython -B $research prepare --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'ADX preregistration failed'}
        foreach($file in (Get-ChildItem -LiteralPath (Join-Path $reports 'specs') -Filter '*.json' -File | Sort-Object Name)){
            $spec=Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
            & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo -Symbol $probe.symbol -Canonical XAUUSD -Window $spec.windows[0].id -TickModel $spec.tick_model -ComparisonSpec $file.FullName
        }
        & $discoveryPython -B $research report --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'ADX experiment evidence validation failed'}
        if($env:GITHUB_STEP_SUMMARY){
            Get-Content -LiteralPath (Join-Path $reports 'adx-research.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
        }
        return
    }
    if($Mode -eq 'breakoutresearch'){
        $research=Join-Path $PSScriptRoot 'breakout_research.py'
        $symbolReports=Join-Path $reports 'symbols/XAUUSD'
        New-Item -ItemType Directory -Force -Path $symbolReports | Out-Null
        $probe=& (Join-Path $PSScriptRoot 'broker-session.ps1') -Portable $portable -Reports $symbolReports -Demo $demo -DiscoveryPython $discoveryPython -Canonical XAUUSD
        & $discoveryPython -B $research prepare --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Breakout preregistration failed'}
        foreach($file in (Get-ChildItem -LiteralPath (Join-Path $reports 'specs') -Filter '*.json' -File | Sort-Object Name)){
            $spec=Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
            & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo -Symbol $probe.symbol -Canonical XAUUSD -Window $spec.windows[0].id -TickModel $spec.tick_model -ComparisonSpec $file.FullName
        }
        & $discoveryPython -B $research report --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Breakout experiment evidence validation failed'}
        if($env:GITHUB_STEP_SUMMARY){
            Get-Content -LiteralPath (Join-Path $reports 'breakout-research.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
        }
        return
    }
    if($Mode -eq 'pullbackresearch'){
        $research=Join-Path $PSScriptRoot 'pullback_research.py'
        $symbolReports=Join-Path $reports 'symbols/XAUUSD'
        New-Item -ItemType Directory -Force -Path $symbolReports | Out-Null
        $probe=& (Join-Path $PSScriptRoot 'broker-session.ps1') -Portable $portable -Reports $symbolReports -Demo $demo -DiscoveryPython $discoveryPython -Canonical XAUUSD
        & $discoveryPython -B $research prepare --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Pullback preregistration failed'}
        foreach($file in (Get-ChildItem -LiteralPath (Join-Path $reports 'specs') -Filter '*.json' -File | Sort-Object Name)){
            $spec=Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
            & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo -Symbol $probe.symbol -Canonical XAUUSD -Window $spec.windows[0].id -TickModel $spec.tick_model -ComparisonSpec $file.FullName
        }
        & $discoveryPython -B $research report --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Pullback experiment evidence validation failed'}
        if($env:GITHUB_STEP_SUMMARY){
            Get-Content -LiteralPath (Join-Path $reports 'pullback-research.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
        }
        return
    }
    if($Mode -eq 'regimeresearch'){
        $research=Join-Path $PSScriptRoot 'regime_research.py'
        $symbolReports=Join-Path $reports 'symbols/XAUUSD'
        New-Item -ItemType Directory -Force -Path $symbolReports | Out-Null
        $probe=& (Join-Path $PSScriptRoot 'broker-session.ps1') -Portable $portable -Reports $symbolReports -Demo $demo -DiscoveryPython $discoveryPython -Canonical XAUUSD
        & $discoveryPython -B $research prepare --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Regime preregistration failed'}
        foreach($model in @('generated','real')){
        foreach($file in (Get-ChildItem -LiteralPath (Join-Path $reports 'specs') -Filter '*.json' -File | Sort-Object Name)){
            $spec=Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
            if($spec.tick_model -cne $model){continue}
            & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo -Symbol $probe.symbol -Canonical XAUUSD -Window $spec.windows[0].id -TickModel $spec.tick_model -ComparisonSpec $file.FullName
        }
        & $discoveryPython -B $research report --reports $reports --commit $env:GITHUB_SHA --model $model
        if($LASTEXITCODE -ne 0){throw 'Regime experiment evidence validation failed'}
        if($env:GITHUB_STEP_SUMMARY){
            Get-Content -LiteralPath (Join-Path $reports 'regime-research.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
        }
        }
        return
    }
    if($Mode -eq 'goldresearch'){
        $research=Join-Path $PSScriptRoot 'gold_research.py'
        $symbolReports=Join-Path $reports 'symbols/XAUUSD'
        New-Item -ItemType Directory -Force -Path $symbolReports | Out-Null
        $probe=& (Join-Path $PSScriptRoot 'broker-session.ps1') -Portable $portable -Reports $symbolReports -Demo $demo -DiscoveryPython $discoveryPython -Canonical XAUUSD
        & $discoveryPython -B $research prepare --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Gold research protocol preparation failed'}
        foreach($stage in @('training-specs','evaluation-specs','coverage-specs')){
            if($stage -eq 'evaluation-specs'){
                & $discoveryPython -B $research lock --reports $reports --commit $env:GITHUB_SHA
                if($LASTEXITCODE -ne 0){throw 'Gold training evidence or selection lock failed'}
            }
            foreach($file in (Get-ChildItem -LiteralPath (Join-Path $reports $stage) -Filter '*.json' -File | Sort-Object @{Expression={if($_.BaseName -eq 'wf-final'){1}else{0}}},Name)){
                $spec=Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
                & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo -Symbol $probe.symbol -Canonical XAUUSD -Window $spec.windows[0].id -TickModel $spec.tick_model -ComparisonSpec $file.FullName
            }
        }
        & $discoveryPython -B $research report --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Gold research evidence validation failed; inspect retained artifacts'}
        if($env:GITHUB_STEP_SUMMARY){
            Get-Content -LiteralPath (Join-Path $reports 'gold-research.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
        }
        return
    }
    if($Mode -eq 'comparison'){
        $comparison=Join-Path $PSScriptRoot 'symbol_comparison.py'
        foreach($canonical in @('EURUSD','XAUUSD')){
            $discoveryReports=Join-Path $reports "symbols/$canonical"
            New-Item -ItemType Directory -Force -Path $discoveryReports | Out-Null
            $probe=& (Join-Path $PSScriptRoot 'broker-session.ps1') -Portable $portable -Reports $discoveryReports -Demo $demo -DiscoveryPython $discoveryPython -Canonical $canonical
            & $discoveryPython -B $comparison prepare --reports $reports --canonical $canonical --commit $env:GITHUB_SHA
            if($LASTEXITCODE -ne 0){throw "Symbol comparison specification failed: $canonical"}
            foreach($file in (Get-ChildItem -LiteralPath (Join-Path $reports "specs/$canonical") -Filter '*.json' -File | Sort-Object Name)){
                $spec=Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
                & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo -Symbol $probe.symbol -Canonical $canonical -Window $spec.windows[0].id -TickModel $spec.tick_model -ComparisonSpec $file.FullName
            }
        }
        & $discoveryPython -B $comparison report --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Symbol comparison evidence failed; inspect retained artifacts'}
        if($env:GITHUB_STEP_SUMMARY){
            Get-Content -LiteralPath (Join-Path $reports 'comparison.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
        }
        return
    }
    $probe=& (Join-Path $PSScriptRoot 'broker-session.ps1') -Portable $portable -Reports $reports -Demo $demo -DiscoveryPython $discoveryPython
    if($Mode -eq 'backtest'){
        $planPath=Join-Path $PSScriptRoot 'evaluation-plan.json'
        $plan=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
        foreach($model in @('generated','real')){
            foreach($window in $plan.windows){
                & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo -Symbol $probe.symbol -Window $window.id -TickModel $model
            }
        }
        & $discoveryPython -B (Join-Path $PSScriptRoot 'evaluation_report.py') --plan $planPath --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Evaluation evidence validation failed'}
        & $discoveryPython -B (Join-Path $PSScriptRoot 'cost_audit.py') --reports $reports --commit $env:GITHUB_SHA
        $auditExit=$LASTEXITCODE
        if($auditExit -ne 0){
            $auditSummary=Join-Path $reports 'cost-audit/audit.md'
            if($env:GITHUB_STEP_SUMMARY -and (Test-Path -LiteralPath $auditSummary)){
                Get-Content -LiteralPath $auditSummary | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
            }
            throw 'Cost or real-tick data evidence validation failed; see retained reports'
        }
        if($env:GITHUB_STEP_SUMMARY){
            Get-Content -LiteralPath (Join-Path $reports 'evaluation/evaluation.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
            Get-Content -LiteralPath (Join-Path $reports 'cost-audit/audit.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
        }
    }elseif($Mode -eq 'walkforward'){
        $research=Join-Path $PSScriptRoot 'walkforward.py'
        & $discoveryPython -B $research prepare --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Research plan validation failed'}
        foreach($file in (Get-ChildItem -LiteralPath (Join-Path $reports 'training-specs') -Filter '*.json' -File | Sort-Object Name)){
            & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo -Symbol $probe.symbol -Window $file.BaseName -ResearchSpec $file.FullName
        }
        & $discoveryPython -B $research lock --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Training evidence or selection lock failed'}
        # Only after the lock exists may the evaluator run forward and final windows.
        foreach($file in (Get-ChildItem -LiteralPath (Join-Path $reports 'evaluation-specs') -Filter '*.json' -File | Sort-Object @{Expression={if($_.BaseName -eq 'wf-final'){1}else{0}}},Name)){
            & (Join-Path $PSScriptRoot 'backtest-mql5.ps1') -Portable $portable -Reports $reports -CompilerVersion $compilerVersion -CommonRoot $probe.common_path -DataRoot $probe.data_path -Demo $demo -Symbol $probe.symbol -Window $file.BaseName -ResearchSpec $file.FullName
        }
        & $discoveryPython -B $research report --reports $reports --commit $env:GITHUB_SHA
        if($LASTEXITCODE -ne 0){throw 'Walk-forward research evidence validation failed'}
        if($env:GITHUB_STEP_SUMMARY){
            Get-Content -LiteralPath (Join-Path $reports 'walkforward.md') | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY
        }
    }
} finally {
    # GitHub-hosted ephemeral runner; never publish account config or terminal data.
    Get-Process terminal64, metaeditor64 -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Stop-Transcript | Out-Null
}
