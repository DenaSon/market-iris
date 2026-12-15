param(
    [Parameter(Mandatory)][string]$Portable,
    [Parameter(Mandatory)][string]$Reports,
    [Parameter(Mandatory)][hashtable]$Demo,
    [string]$DiscoveryPython,
    [ValidateSet('EURUSD','XAUUSD')][string]$Canonical='EURUSD',
    [switch]$HistoryAudit,
    [string]$CollectionDay,
    [switch]$CollectionSmoke
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
. (Join-Path $PSScriptRoot 'broker-journal.ps1')
$secret=[Environment]::GetEnvironmentVariable('MT5_INVESTOR_PASSWORD')
if([string]::IsNullOrWhiteSpace($secret)){throw 'BROKER_BLOCKED: configure MT5_PASSWORD Actions secret (investor password)'}
if($secret -match '[\r\n]' -or $Demo.Login -notmatch '^[0-9]+$' -or $Demo.Server -ne 'LiteFinance-MT5-Demo'){
    throw 'Invalid demo account configuration'
}
$ini=Join-Path $Portable 'broker-session.ini'
$logRoot=Join-Path $Portable 'Logs'
$journal=Join-Path $Reports 'broker-journal.log'
# The runner is disposable and installation processes have already stopped.
# Remove old journal files so no previous login can satisfy this check.
if(Test-Path -LiteralPath $logRoot){
    Get-ChildItem -LiteralPath $logRoot -File -Filter '*.log' | Remove-Item -Force
}
# Only the disposable history-audit terminal receives the enlarged chart cache.
# Official MT5 custom configuration: [Charts] MaxBars, applied on fresh start.
$chartSettings=if($HistoryAudit -or $CollectionDay){"[Charts]`r`nMaxBars=1000000"}else{''}
@"
[Common]
Login=$($Demo.Login)
Server=$($Demo.Server)
Password=$secret
KeepPrivate=0
NewsEnable=0
$chartSettings
[Experts]
Enabled=0
AllowLiveTrading=0
AllowDllImport=0
"@ | Set-Content -LiteralPath $ini -Encoding ascii
$process=$null
$state=@{authorized=$false;synchronized=$false;investor=$false;ready=$false}
try{
    Write-Host 'BROKER AUTHORIZATION START (native journal, investor only)'
    $process=Start-Process -FilePath (Join-Path $Portable 'terminal64.exe') -WorkingDirectory $Portable -ArgumentList @('/portable',('/config:"{0}"' -f $ini)) -PassThru
    $watch=[Diagnostics.Stopwatch]::StartNew()
    $heartbeat=-15
    $consecutive=0
    # Run 39 and both research jobs saw delayed journal synchronization
    # after temporary broker service unavailability. Keep the same strict
    # readiness predicate and three consecutive observations; extend only
    # the bounded time available for the native connection to settle.
    $authorizationTimeoutSeconds=240
    while($watch.Elapsed.TotalSeconds -lt $authorizationTimeoutSeconds){
        if($process.HasExited){throw "BROKER_TERMINAL_EXITED: $($process.ExitCode)"}
        $state=Get-BrokerJournalState -Lines @(Read-BrokerJournal -Root $logRoot) -Login $Demo.Login -Server $Demo.Server
        if($state.ready){$consecutive++}else{$consecutive=0}
        if($consecutive -ge 3){break}
        if($watch.Elapsed.TotalSeconds-$heartbeat -ge 15){
            Write-Host "BROKER STATUS elapsed=$([int]$watch.Elapsed.TotalSeconds)s authorized=$($state.authorized) synchronized=$($state.synchronized) investor=$($state.investor)"
            $heartbeat=$watch.Elapsed.TotalSeconds
        }
        Start-Sleep -Seconds 2
    }
    if($consecutive -lt 3){
        Write-Host "BROKER AUTHORIZATION TIMEOUT elapsed=$([int]$watch.Elapsed.TotalSeconds)s authorized=$($state.authorized) synchronized=$($state.synchronized) investor=$($state.investor) consecutive=$consecutive"
        throw 'BROKER_AUTHORIZATION_NOT_CONFIRMED'
    }
    Write-Host 'BROKER CONNECTION PASS: expected demo login and server, synchronized account, investor-only access'
    $evidence=[ordered]@{
        authorized=$state.authorized
        synchronized=$state.synchronized
        investor=$state.investor
        server=$Demo.Server
        source='fresh native terminal network journal'
        historical_data_verified=$false
        checked_at_utc=[DateTime]::UtcNow.ToString('o')
    }
    $evidence | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Reports 'broker-evidence.json') -Encoding utf8
    if($DiscoveryPython){
        $resolution=Join-Path $Reports 'symbol-resolution.json'
        Remove-Item -LiteralPath $resolution -Force -ErrorAction SilentlyContinue
        $script=Join-Path $PSScriptRoot 'discover_symbols.py'
        $args=@(('-B'),('"{0}"' -f $script),'--terminal',('"{0}"' -f (Join-Path $Portable 'terminal64.exe')),
                '--login',$Demo.Login,'--server',$Demo.Server,'--canonical',$Canonical,'--reports',('"{0}"' -f $Reports))
        $overrideKey=if($Canonical -eq 'XAUUSD'){'GoldSymbolOverride'}else{'SymbolOverride'}
        if($Demo.ContainsKey($overrideKey) -and $Demo[$overrideKey]){
            if($Demo[$overrideKey] -cnotmatch '^[A-Za-z0-9._#-]{1,63}$'){throw 'Invalid SymbolOverride'}
            $args+=@('--preferred',$Demo[$overrideKey])
        }
        Write-Host 'SYMBOL DISCOVERY START'
        $discover=Start-Process -FilePath $DiscoveryPython -ArgumentList $args -PassThru -NoNewWindow
        if(-not $discover.WaitForExit(90000)){
            Stop-Process -Id $discover.Id -Force -ErrorAction SilentlyContinue
            throw 'SYMBOL_DISCOVERY_TIMEOUT'
        }
        if($discover.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $resolution)){
            throw 'SYMBOL_DISCOVERY_FAILED: see catalog and adapter output'
        }
        $resolved=Get-Content -LiteralPath $resolution -Raw | ConvertFrom-Json
        if($resolved.schema -ne 1 -or $resolved.canonical -cne $Canonical -or
           $resolved.server -cne $Demo.Server -or $resolved.symbol -cnotmatch '^[A-Za-z0-9._#-]{1,63}$' -or
           [string]::IsNullOrWhiteSpace($resolved.common_path) -or
           [IO.Path]::GetFullPath($resolved.data_path) -ne [IO.Path]::GetFullPath($Portable)){
            throw 'Invalid symbol resolution evidence'
        }
        if($CollectionDay){
            if($HistoryAudit -or $Canonical -ne 'XAUUSD' -or $CollectionDay -notmatch '^\d{4}-\d{2}-\d{2}$'){throw 'Invalid native collection mode'}
            $batchScript=Join-Path $PSScriptRoot 'prospective_batch.py'
            $batchArgs=@('-B',('"{0}"' -f $batchScript),'--terminal',('"{0}"' -f (Join-Path $Portable 'terminal64.exe')),
                '--login',$Demo.Login,'--server',$Demo.Server,'--reports',('"{0}"' -f $Reports),'--commit',$env:GITHUB_SHA,'--day',$CollectionDay)
            if($CollectionSmoke){$batchArgs+='--smoke'}
            $batch=Start-Process -FilePath $DiscoveryPython -ArgumentList $batchArgs -PassThru -NoNewWindow
            if(-not $batch.WaitForExit(900000)){
                Stop-Process -Id $batch.Id -Force -ErrorAction SilentlyContinue
                throw 'NATIVE_COLLECTION_TIMEOUT'
            }
            if($batch.ExitCode -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $Reports 'batch/manifest.json'))){
                throw 'NATIVE_COLLECTION_FAILED'
            }
        }elseif($HistoryAudit){
            if($Canonical -ne 'XAUUSD'){throw 'History audit requires resolved gold instrument'}
            $auditScript=Join-Path $PSScriptRoot 'data_audit.py'
            $auditArgs=@('-B',('"{0}"' -f $auditScript),'--terminal',('"{0}"' -f (Join-Path $Portable 'terminal64.exe')),
                '--login',$Demo.Login,'--server',$Demo.Server,'--reports',('"{0}"' -f $Reports),'--commit',$env:GITHUB_SHA)
            $auditProcess=Start-Process -FilePath $DiscoveryPython -ArgumentList $auditArgs -PassThru -NoNewWindow
            if(-not $auditProcess.WaitForExit(3600000)){
                Stop-Process -Id $auditProcess.Id -Force -ErrorAction SilentlyContinue
                throw 'HISTORY_AUDIT_TIMEOUT'
            }
            if($auditProcess.ExitCode -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $Reports 'data-audit.json'))){
                throw 'HISTORY_AUDIT_FAILED: see retained evidence'
            }
        }
    }elseif($HistoryAudit -or $CollectionDay){throw 'History collection requires discovery adapter'}
}finally{
    try{
        if($null -ne $process -and -not $process.HasExited){
            $null=$process.CloseMainWindow()
            if(-not $process.WaitForExit(15000)){
                Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
                $null=$process.WaitForExit(5000)
            }
        }
        $lines=@(Read-BrokerJournal -Root $logRoot)
        $lines | Where-Object {$_ -match '(?i)Network|Startup|Terminal|HistoryCenter|Tester'} |
            Where-Object {$_ -notmatch '(?i)password|credential|token|secret'} |
            ForEach-Object {$_.Replace($secret,'[redacted]').Replace($Demo.Login,'[redacted]')} |
            Set-Content -LiteralPath $journal -Encoding utf8
        if(Test-Path -LiteralPath $journal){Get-Content -LiteralPath $journal -Tail 100 | ForEach-Object {Write-Host $_}}
    }finally{
        Remove-Item -LiteralPath $ini -Force -ErrorAction SilentlyContinue
    }
}
# Documented shared folder, identical for normal and portable installations.
# The unique native tester CSV remains mandatory evidence; a wrong path cannot pass.
$common=Join-Path ([Environment]::GetFolderPath('ApplicationData')) 'MetaQuotes/Terminal/Common'
if($DiscoveryPython){
    return @{common_path=$resolved.common_path;data_path=$resolved.data_path;symbol=$resolved.symbol;properties=$resolved.properties;canonical=$resolved.canonical}
}
return @{common_path=$common;data_path=$Portable}
