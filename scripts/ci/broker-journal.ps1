# Parse current-session native terminal journal records, not arbitrary text.
function Get-BrokerJournalState {
    param([string[]]$Lines,[string]$Login,[string]$Server)
    $prefix="^'"+[regex]::Escape($Login)+"':\s*"
    $auth=$false
    $sync=$false
    $investor=$false
    foreach($line in $Lines){
        $parts=$line -split '\t',5
        if($parts.Count -ne 5 -or $parts[3] -ne 'Network'){continue}
        $message=$parts[4]
        if($message -notmatch $prefix){continue}
        $body=$message -replace $prefix,''
        if($body -match '^authorized on (.+?) through '){
            $auth=($Matches[1] -ceq $Server)
            $sync=$false
            $investor=$false
        }elseif($body -match '(?i)disconnected|authorization(?: on .+?)? failed|invalid account|not authorized|connection(?: to .+?)? lost'){
            $auth=$false
            $sync=$false
            $investor=$false
        }elseif($auth -and $body -match '^terminal synchronized with .+:\s*\d+ positions,\s*\d+ orders,\s*[1-9]\d* symbols,'){
            $sync=$true
        }elseif($auth -and $body -eq 'trading has been disabled - investor mode'){
            $investor=$true
        }elseif($body -match '^trading has been enabled'){
            $investor=$false
        }
    }
    return @{authorized=$auth;synchronized=$sync;investor=$investor;ready=($auth -and $sync -and $investor)}
}

function Read-BrokerJournal {
    param([string]$Root)
    if(Test-Path -LiteralPath $Root){
        Get-ChildItem -LiteralPath $Root -File -Filter '*.log' |
            Sort-Object Name |
            ForEach-Object {Get-Content -LiteralPath $_.FullName -ErrorAction SilentlyContinue}
    }
}
