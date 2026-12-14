# Classify only the exact, fresh native tester cancellation observed in Run 1.
function Test-MIHistoryDownloadRetry {
    param(
        [AllowEmptyCollection()][AllowEmptyString()][string[]]$Lines,
        [Parameter(Mandatory)][string]$Symbol,
        [Parameter(Mandatory)][bool]$IsComparison,
        [Parameter(Mandatory)][string]$TickModel,
        [Parameter(Mandatory)][bool]$NativeExists,
        [Parameter(Mandatory)][int]$Attempt,
        [Parameter(Mandatory)][int]$MaxAttempts
    )
    if(-not $IsComparison -or $TickModel -ne 'real' -or $NativeExists -or
       $Attempt -lt 1 -or $MaxAttempts -gt 3 -or $Attempt -ge $MaxAttempts){
        return $false
    }
    $pattern='\tTester\t'+[regex]::Escape($Symbol)+': preliminary downloading of history ticks canceled\s*$'
    return (@($Lines | Where-Object {$_ -cmatch $pattern}).Count -gt 0)
}
