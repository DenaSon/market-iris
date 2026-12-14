$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
. (Join-Path $PSScriptRoot 'broker-journal.ps1')
$login='12345678'
$server='Test-MT5-Demo'
function Record([string]$Message,[string]$Source='Network'){
    return (@('AA','0','12:00:00.000',$Source,$Message) -join [char]9)
}
$auth=Record "'$login': authorized on $server through Access Point 1"
$sync=Record "'$login': terminal synchronized with Test Broker: 0 positions, 0 orders, 380 symbols, 0 spreads"
$investor=Record "'$login': trading has been disabled - investor mode"
$ok=@($auth,$sync,$investor)
$cases=@(
    @{name='valid';lines=$ok;expected=$true},
    @{name='missing-investor';lines=@($auth,$sync);expected=$false},
    @{name='missing-sync';lines=@($auth,$investor);expected=$false},
    @{name='wrong-account';lines=@($ok | ForEach-Object {$_.Replace($login,'87654321')});expected=$false},
    @{name='wrong-server';lines=@($ok | ForEach-Object {$_.Replace($server,'Other-MT5-Demo')});expected=$false},
    @{name='non-network';lines=@((Record "'$login': authorized on $server through Access Point 1" 'Scripts'),$sync,$investor);expected=$false},
    @{name='disconnect';lines=@($ok+(Record "'$login': disconnected from $server"));expected=$false},
    @{name='reconnect-needs-evidence';lines=@($ok+$auth);expected=$false},
    @{name='invalid-account';lines=@($ok+(Record "'$login': authorization failed (invalid account)"));expected=$false},
    @{name='enabled-trading';lines=@($ok+(Record "'$login': trading has been enabled"));expected=$false},
    @{name='service-unavailable-resets';lines=@($ok+(Record "'$login': authorization on $server failed (Service is not available)"));expected=$false},
    @{name='named-connection-lost-resets';lines=@($ok+(Record "'$login': connection to $server lost"));expected=$false},
    @{name='lost-connection-no-reauth';lines=@($ok+(Record "'$login': connection to $server lost")+$sync+$investor);expected=$false},
    # Wrap the first record in an array before concatenating: a scalar
    # string on the left of + would coerce the other journal rows to text.
    @{name='service-recovery-fresh-evidence';lines=(@((Record "'$login': authorization on $server failed (Service is not available)"))+$ok);expected=$true},
    @{name='reconnect-fresh-evidence';lines=@($ok+(Record "'$login': connection to $server lost")+$ok);expected=$true}
)
foreach($case in $cases){
    $state=Get-BrokerJournalState -Lines $case.lines -Login $login -Server $server
    if($state.ready -ne $case.expected){throw "Journal parser failed: $($case.name)"}
    Write-Host "JOURNAL TEST PASS $($case.name)"
}
