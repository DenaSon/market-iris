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
Remove-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue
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
    if(-not $process.WaitForExit(150000)){
        Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
        throw 'BROKER_PROBE_TIMEOUT'
    }
    Write-Host "BROKER PROCESS EXIT code=$($process.ExitCode)"
}finally{
    Remove-Item -LiteralPath $ini -Force -ErrorAction SilentlyContinue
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
foreach($key in @('account_configured','connected','demo_mode','account_server','symbol_selected','series_synchronized','history_ready','history_bars','common_path','data_path')){
    if(-not $probe.ContainsKey($key)){throw "Broker probe missing $key"}
}
Write-Host "BROKER PROBE connected=$($probe.connected) demo=$($probe.demo_mode) history_bars=$($probe.history_bars)"
if($probe.connected -ne '1' -or $probe.account_configured -ne '1' -or $probe.demo_mode -ne '1' -or $probe.account_server -ne $Demo.Server){throw 'BROKER_AUTHORIZATION_NOT_CONFIRMED'}
if($probe.symbol_selected -ne '1' -or $probe.series_synchronized -ne '1' -or $probe.history_ready -ne '1'){throw 'BROKER_HISTORY_NOT_READY'}
Write-Host 'BROKER CONNECTION PASS'
return $probe
