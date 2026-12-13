param(
    [Parameter(Mandatory)][string]$Portable,
    [Parameter(Mandatory)][string]$Reports,
    [Parameter(Mandatory)][hashtable]$Demo
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$secret=[Environment]::GetEnvironmentVariable('MT5_INVESTOR_PASSWORD')
if([string]::IsNullOrWhiteSpace($secret)){throw 'BROKER_BLOCKED: configure MT5_PASSWORD Actions secret (investor password)'}
if($secret -match '[\r\n]' -or $Demo.Login -notmatch '^[0-9]+$' -or $Demo.Server -ne 'LiteFinance-MT5-Demo'){
    throw 'Invalid demo account configuration'
}
$ini=Join-Path $Portable 'broker-probe.ini'
$marker=Join-Path $Portable 'MQL5/Files/marketiris-broker-probe.txt'
$progress=Join-Path $Portable 'MQL5/Files/marketiris-broker-progress.txt'
Remove-Item -LiteralPath $marker,$progress -Force -ErrorAction SilentlyContinue
# The account-specific installer provides broker discovery metadata.
# Use the known script-startup mechanism without the /login override.
@"
[Common]
Login=$($Demo.Login)
Server=$($Demo.Server)
Password=$secret
KeepPrivate=0
NewsEnable=0
[Experts]
Enabled=1
AllowLiveTrading=0
AllowDllImport=0
[StartUp]
Symbol=EURUSD
Period=M15
Script=MarketIrisBrokerProbe
ShutdownTerminal=1
"@ | Set-Content -LiteralPath $ini -Encoding ascii
$process=$null
$journal=Join-Path $Reports 'broker-journal.log'
try{
    Write-Host 'BROKER PROBE START (read-only demo)'
    $process=Start-Process -FilePath (Join-Path $Portable 'terminal64.exe') -WorkingDirectory $Portable -ArgumentList @('/portable',('/config:"{0}"' -f $ini)) -PassThru
    $watch=[Diagnostics.Stopwatch]::StartNew()
    $lastProgress=''
    $lastHeartbeat=-30
    while(-not $process.WaitForExit(2000)){
        if(Test-Path -LiteralPath $progress){
            $latest=Get-Content -LiteralPath $progress -Tail 1 -ErrorAction SilentlyContinue
            if($latest -and $latest -ne $lastProgress){
                Write-Host "BROKER PROGRESS $latest"
                $lastProgress=$latest
            }
        }
        if($watch.Elapsed.TotalSeconds-$lastHeartbeat -ge 30){
            Write-Host "BROKER HEARTBEAT elapsed=$([int]$watch.Elapsed.TotalSeconds)s"
            $lastHeartbeat=$watch.Elapsed.TotalSeconds
        }
        if($watch.Elapsed.TotalSeconds -ge 360){
            Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
            throw "BROKER_PROBE_TIMEOUT: last progress=$lastProgress"
        }
    }
    Write-Host "BROKER PROCESS EXIT code=$($process.ExitCode)"
}finally{
    Remove-Item -LiteralPath $ini -Force -ErrorAction SilentlyContinue
    if(Test-Path -LiteralPath $progress){
        Copy-Item -LiteralPath $progress -Destination $Reports
        Get-Content -LiteralPath $progress | ForEach-Object {Write-Host "BROKER TRACE $_"}
    }
    if(Test-Path -LiteralPath $marker){Copy-Item -LiteralPath $marker -Destination $Reports -Force}
    # Always collect startup/network journal, including missing-marker failures.
    foreach($folder in @('Logs','MQL5/Logs')){
        $path=Join-Path $Portable $folder
        if(Test-Path -LiteralPath $path){
            Get-ChildItem -LiteralPath $path -Filter '*.log' -File | ForEach-Object {
                Get-Content -LiteralPath $_.FullName |
                    Where-Object {$_ -match '(?i)Network|authoriz|connect|server|login|account|proxy|startup|terminal|MarketIrisProbe|script|symbol|history'} |
                    Where-Object {$_ -notmatch '(?i)password|credential|token|secret'} |
                    ForEach-Object {$_.Replace($secret,'[redacted]').Replace($Demo.Login,'[redacted]')} |
                    Add-Content -LiteralPath $journal
            }
        }
    }
    if(Test-Path -LiteralPath $journal){Get-Content -LiteralPath $journal -Tail 100 | ForEach-Object {Write-Host $_}}
}
if(-not (Test-Path -LiteralPath $marker)){throw 'BROKER_PROBE_NOT_EXECUTED: inspect broker-journal.log'}
Copy-Item -LiteralPath $marker -Destination $Reports
$probe=@{}
foreach($line in (Get-Content -LiteralPath $marker)){
    $parts=$line -split '=',2
    if($parts.Count -eq 2){$probe[$parts[0]]=$parts[1]}
}
foreach($key in @('account_configured','connected','demo_mode','account_server','symbol_selected','series_synchronized','history_ready','history_bars','history_first','history_last','history_error','common_path','data_path')){
    if(-not $probe.ContainsKey($key)){throw "Broker probe missing $key"}
}
Write-Host "BROKER PROBE connected=$($probe.connected) demo=$($probe.demo_mode) history_bars=$($probe.history_bars) first=$($probe.history_first) last=$($probe.history_last) error=$($probe.history_error)"
if($probe.connected -ne '1' -or $probe.account_configured -ne '1' -or $probe.demo_mode -ne '1' -or $probe.account_server -ne $Demo.Server){throw 'BROKER_AUTHORIZATION_NOT_CONFIRMED'}
if($probe.symbol_selected -ne '1' -or $probe.series_synchronized -ne '1' -or $probe.history_ready -ne '1'){throw 'BROKER_HISTORY_NOT_READY'}
$start=[DateTimeOffset]::Parse('2025-01-06T00:00:00Z').ToUnixTimeSeconds()
$end=[DateTimeOffset]::Parse('2025-02-01T00:00:00Z').ToUnixTimeSeconds()
$first=[long]$probe.history_first
$last=[long]$probe.history_last
if([int]$probe.history_bars -le 1000 -or $first -lt $start -or $first -gt ($start+86400) -or
   $last -lt ($end-172800) -or $last -ge $end -or $last -le $first){
    throw 'BROKER_HISTORY_COVERAGE_INCOMPLETE'
}
if($process.ExitCode -ne 0){throw "BROKER_PROCESS_EXIT_NONZERO: $($process.ExitCode)"}
Write-Host 'BROKER CONNECTION PASS'
return $probe
