$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
. (Join-Path $PSScriptRoot 'comparison-history-retry.ps1')

$cancelled=@('LE','0','07:37:07.320','Tester','EURUSD_o: preliminary downloading of history ticks canceled') -join [char]9
$started=@('KO','0','07:37:06.318','Tester','EURUSD_o: preliminary downloading of history ticks started, it may take quite a long time') -join [char]9
$base=@{
    Lines=@($started,$cancelled)
    Symbol='EURUSD_o'
    IsComparison=$true
    TickModel='real'
    NativeExists=$false
    Attempt=1
    MaxAttempts=3
}
$cases=@(
    @{Name='observed cancellation';Expected=$true;Override=@{}},
    @{Name='second attempt';Expected=$true;Override=@{Attempt=2}},
    @{Name='retry bound';Expected=$false;Override=@{Attempt=3}},
    @{Name='existing native evidence';Expected=$false;Override=@{NativeExists=$true}},
    @{Name='generated ticks';Expected=$false;Override=@{TickModel='generated'}},
    @{Name='standard regression';Expected=$false;Override=@{IsComparison=$false}},
    @{Name='other symbol';Expected=$false;Override=@{Symbol='XAUUSD_o'}},
    @{Name='download started only';Expected=$false;Override=@{Lines=@($started)}},
    @{Name='empty evidence';Expected=$false;Override=@{Lines=@()}},
    @{Name='wrong journal source';Expected=$false;Override=@{Lines=@($cancelled.Replace("Tester","Network"))}},
    @{Name='unknown cancellation';Expected=$false;Override=@{Lines=@('no history data, stop testing')}},
    @{Name='retry budget exceeds cap';Expected=$false;Override=@{MaxAttempts=4}}
)
foreach($case in $cases){
    $params=$base.Clone()
    foreach($key in $case.Override.Keys){$params[$key]=$case.Override[$key]}
    $actual=Test-MIHistoryDownloadRetry @params
    if($actual -ne $case.Expected){throw "History retry fixture failed: $($case.Name)"}
    Write-Host "PASS $($case.Name)"
}
Write-Host "HISTORY RETRY TESTS PASS: $($cases.Count) fixtures"
