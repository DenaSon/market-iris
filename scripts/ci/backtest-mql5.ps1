param(
    [Parameter(Mandatory)][string]$Portable,
    [Parameter(Mandatory)][string]$Reports,
    [Parameter(Mandatory)][string]$CompilerVersion,
    [Parameter(Mandatory)][string]$CommonRoot,
    [Parameter(Mandatory)][string]$DataRoot,
    [Parameter(Mandatory)][hashtable]$Demo,
    [Parameter(Mandatory)][string]$Symbol,
    [ValidatePattern('^[a-z0-9-]+$')][string]$Window='development',
    [ValidateSet('generated','real')][string]$TickModel='generated',
    [string]$ResearchSpec,
    [ValidateSet('EURUSD','XAUUSD')][string]$Canonical='EURUSD',
    [string]$ComparisonSpec
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
. (Join-Path $PSScriptRoot 'comparison-history-retry.ps1')
if($Symbol -cnotmatch '^[A-Za-z0-9._#-]{1,63}$'){throw 'Invalid resolved symbol'}
Write-Host "BACKTEST SYMBOL canonical=$Canonical actual=$Symbol"
$ciCulture=[Globalization.CultureInfo]::InvariantCulture
$investorPassword=[Environment]::GetEnvironmentVariable('MT5_INVESTOR_PASSWORD')
if ([string]::IsNullOrWhiteSpace($investorPassword)) {throw 'BACKTEST_BLOCKED: missing investor access'}
$terminalExe=Join-Path $Portable 'terminal64.exe'
$profiles=Join-Path $Portable 'MQL5/Profiles/Tester'
$commonFiles=Join-Path $CommonRoot 'Files'
New-Item -ItemType Directory -Force -Path $profiles,$commonFiles | Out-Null
$adxResearch=$false
$regimeResearch=$false
$spreadPoints=30
$deviationPoints=10
if($ComparisonSpec){
    $goldResearch=($Canonical -eq 'XAUUSD' -and (
        ($TickModel -eq 'generated' -and $Window -cmatch '^wf-(train-0[12]|forward-0[12]|final)$') -or
        $Window -ceq 'gold-coverage'))
    $adxResearch=($Canonical -eq 'XAUUSD' -and (($TickModel -eq 'generated' -and $Window -cmatch '^adx-eval-0[123]$') -or $Window -ceq 'adx-coverage'))
    $regimeResearch=($Canonical -eq 'XAUUSD' -and $Window -cmatch '^regime-eval-0[123] '^compare-(historical|recent)$' -and -not $goldResearch -and -not $adxResearch -and -not $regimeResearch)){throw 'Invalid comparison mode'}
    $plan=Get-Content -LiteralPath $ComparisonSpec -Raw | ConvertFrom-Json
    if($plan.canonical -cne $Canonical -or $plan.symbol -cne $Symbol -or @($plan.windows).Count -ne 1 -or $plan.tick_model -cne $TickModel){throw 'Comparison spec does not match actual symbol or model'}
    $spreadPoints=[int]$plan.spread_points
    $deviationPoints=[int]$plan.deviation_points
    if($spreadPoints -lt 1 -or $spreadPoints -gt 100 -or $deviationPoints -lt 0 -or $deviationPoints -gt 30){throw 'Invalid comparison quote limits'}
    $out=Join-Path $Reports "runs/$Canonical/$TickModel/$Window"
}elseif($ResearchSpec){
    if($Canonical -ne 'EURUSD'){throw 'Existing research is EURUSD only'}
    if($TickModel -ne 'generated' -or $Window -cnotmatch '^wf-(train-0[12]|forward-0[12]|final)$'){
        throw 'Invalid research run configuration'
    }
    $plan=Get-Content -LiteralPath $ResearchSpec -Raw | ConvertFrom-Json
    if(@($plan.windows).Count -ne 1){throw 'Research spec must contain exactly one window'}
    $out=Join-Path $Reports "runs/$Window"
}else{
    if($Canonical -ne 'EURUSD'){throw 'Existing regression is EURUSD only'}
    if($Window -notin @('development','holdout-01','holdout-02','recent-coverage')){throw 'Invalid standard evaluation window'}
    $plan=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'evaluation-plan.json') -Raw | ConvertFrom-Json
    $out=if($TickModel -eq 'real'){Join-Path $Reports "real-ticks/$Window"}elseif($Window -eq 'development'){Join-Path $Reports 'backtests'}else{Join-Path $Reports "evaluation/$Window"}
}
$specs=@($plan.windows | Where-Object {$_.id -ceq $Window})
if($plan.schema -ne 1 -or $specs.Count -ne 1){throw 'Invalid evaluation window'}
$spec=$specs[0]
$modelNumber=if($TickModel -eq 'real'){4}else{0}
$modelName=if($TickModel -eq 'real'){'every_tick_real_requested'}else{'every_tick_generated'}
$timeoutMs=if($TickModel -eq 'real'){720000}else{480000}
New-Item -ItemType Directory -Force -Path $out | Out-Null
$from=$spec.from
$to=$spec.to
$start=[DateTimeOffset]::ParseExact($from,'yyyy.MM.dd',$ciCulture,[Globalization.DateTimeStyles]::AssumeUniversal).ToUnixTimeSeconds()
$end=[DateTimeOffset]::ParseExact($to,'yyyy.MM.dd',$ciCulture,[Globalization.DateTimeStyles]::AssumeUniversal).ToUnixTimeSeconds()
if($start -ge $end){throw 'Invalid evaluation dates'}
$cases=@($plan.scenarios)
$expectedCount=if($regimeResearch){2}elseif(($ResearchSpec -or ($ComparisonSpec -and $Canonical -eq 'XAUUSD')) -and $Window -match '^wf-train-'){5}else{3}
if($cases.Count -ne $expectedCount){throw 'Invalid evaluation scenario count'}
if($cases[0].name -ne 'signal-only' -or $cases[0].execution -ne 0){throw 'Missing inactive control'}
if($adxResearch){
    $expectedNames=@('signal-only','baseline','adx25')
    for($i=0;$i -lt 3;$i++){
        if($cases[$i].name -cne $expectedNames[$i] -or $cases[$i].fast -ne 9 -or $cases[$i].slow -ne 21 -or
           $cases[$i].execution -ne [int]($i -gt 0)){throw 'Invalid fixed ADX experiment case'}
    }
}
if($regimeResearch){
    $expectedNames=@('signal-only','baseline')
    for($i=0;$i -lt 2;$i++){
        if($cases[$i].name -cne $expectedNames[$i] -or $cases[$i].fast -ne 9 -or $cases[$i].slow -ne 21 -or
           $cases[$i].execution -ne [int]($i -gt 0)){throw 'Invalid observational regime case'}
    }
}
$seenNames=@{}
foreach($case in $cases){
    if($case.name -cnotmatch '^[a-z0-9-]{1,40}$' -or $seenNames.ContainsKey($case.name) -or
       $case.execution -notin @(0,1) -or $case.fast -lt 2 -or $case.slow -le $case.fast -or $case.slow -gt 100){
        throw 'Invalid or duplicate scenario'
    }
    $seenNames[$case.name]=$true
}
Write-Host "EVALUATION WINDOW $Window role=$($spec.role) model=$modelName from=$from to=$to"

function Read-Number($row,[string]$key) {
    $value=[double]::Parse([string]$row.$key,[Globalization.NumberStyles]::Float,$ciCulture)
    if(-not [double]::IsFinite($value)) {throw "Non-finite tester statistic: $key"}
    return $value
}

$results=@()
foreach($case in $cases) {
    $name=$case.name
    # Retry only a known transient download cancellation, never a failed audit.
    $maxAttempts=if($ComparisonSpec -and $TickModel -eq 'real'){3}else{1}
    for($attempt=1;$attempt -le $maxAttempts;$attempt++){
        $id=[guid]::NewGuid().ToString('N')
        $stem=if($ComparisonSpec){"marketiris-$Canonical-$Window-$TickModel-$name-attempt$attempt"}else{"marketiris-$Window-$TickModel-$name"}
        $auditPrefix=Join-Path $commonFiles "marketiris-audit-$id"
        $auditFiles=@(
            @{path="$auditPrefix-deals.csv";name='audit-deals.csv'},
            @{path="$auditPrefix-fills.csv";name='audit-fills.csv'},
            @{path="$auditPrefix-quotes.csv";name='audit-quotes.csv'}
        )
        $researchContext=($Canonical -eq 'XAUUSD' -and [bool]$ComparisonSpec -and $Window -cmatch '^(wf-(train-0[12]|forward-0[12]|final)|gold-coverage)$')
        $researchContext=($researchContext -or $adxResearch -or $regimeResearch)
        $adxEnabled=($adxResearch -and $name -ceq 'adx25')
        $adxInput=if($adxEnabled){'true'}else{'false'}
        if($researchContext){
            $contextPrefix=Join-Path $commonFiles "marketiris-context-$id"
            $auditFiles+=@(
                @{path="$contextPrefix.csv";name='signal-context.csv'},
                @{path="$contextPrefix-counts.csv";name='signal-context-counts.csv'}
            )
        }
        $contextEnabled=if($researchContext){'true'}else{'false'}
        $caseDir=Join-Path $out $name
        New-Item -ItemType Directory -Force -Path $caseDir | Out-Null
        $marker=Join-Path $commonFiles "marketiris-backtest-$id.csv"
        $presetName="$stem.set"
        $preset=Join-Path $profiles $presetName
        $enabled=if($case.execution -eq 1){'true'}else{'false'}
        @"
InpTimeframe=0
InpLogFirstTick=true
InpFastEMA=$($case.fast)
InpSlowEMA=$($case.slow)
InpATRPeriod=14
InpDemoExecution=$enabled
InpRiskPercent=0.5
InpDailyLossPercent=2.0
InpMaxLots=0.1
InpStopATR=2.0
InpRewardRatio=2.0
InpMaxSpreadPoints=$spreadPoints
InpDeviationPoints=$deviationPoints
InpMaxSignalAgeSeconds=60
InpMagic=20260101
InpBacktestRunId=$id
InpResearchContext=$contextEnabled
InpResearchAdxFilter=$adxInput
"@ | Set-Content -LiteralPath $preset -Encoding ascii
        Copy-Item $preset $caseDir
        $reportName="$stem.htm"
        $report=Join-Path $Portable $reportName
        $ini=Join-Path $Portable "$stem.ini"
        @"
[Common]
Login=$($Demo.Login)
Server=$($Demo.Server)
Password=$investorPassword
KeepPrivate=0
NewsEnable=0
[Experts]
Enabled=1
AllowLiveTrading=0
AllowDllImport=0
[Tester]
Login=$($Demo.Login)
Expert=MarketIris.ex5
ExpertParameters=$presetName
Symbol=$Symbol
Period=M15
Model=$modelNumber
ExecutionMode=0
Optimization=0
ForwardMode=0
FromDate=$from
ToDate=$to
Deposit=10000
Currency=USD
Leverage=1:100
UseLocal=1
UseRemote=0
UseCloud=0
Visual=0
Report=$reportName
ReplaceReport=1
ShutdownTerminal=1
"@ | Set-Content -LiteralPath $ini -Encoding ascii
        # Do not publish the runtime INI containing account access.
        (Get-Content -LiteralPath $ini | Where-Object { $_ -notmatch '^(Login|Password)=' }) |
            Set-Content -LiteralPath (Join-Path $caseDir "$stem.ini") -Encoding ascii
        Remove-Item -LiteralPath $report,$marker -Force -ErrorAction SilentlyContinue
        # Snapshot line offsets before launch, so quality evidence cannot come from an earlier run.
        $logRoots=@((Join-Path $Portable 'Tester'),(Join-Path $Portable 'Logs'),
                    (Join-Path $DataRoot 'Tester'),(Join-Path $DataRoot 'Logs')) | Select-Object -Unique
        $logOffsets=@{}
        foreach($logRoot in $logRoots){
            if(Test-Path -LiteralPath $logRoot){
                Get-ChildItem -LiteralPath $logRoot -Filter '*.log' -File -Recurse | ForEach-Object {
                    $logOffsets[$_.FullName]=@(Get-Content -LiteralPath $_.FullName -ErrorAction SilentlyContinue).Count
                }
            }
        }
        $historyEvidence=Join-Path $caseDir 'history-evidence.log'
        Set-Content -LiteralPath $historyEvidence -Value '' -Encoding utf8
        foreach($audit in $auditFiles){Remove-Item -LiteralPath $audit.path -Force -ErrorAction SilentlyContinue}
        Write-Host "BACKTEST START $Window $TickModel $name run=$id"
        $process=Start-Process -FilePath $terminalExe -WorkingDirectory $Portable -ArgumentList @('/portable',('/config:"{0}"' -f $ini)) -PassThru
        try {
            if(-not $process.WaitForExit($timeoutMs)) {
                Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
                throw "Strategy Tester timed out: $name"
            }
            Write-Host "TESTER PROCESS EXIT code=$($process.ExitCode)"
        } finally {
            if(Test-Path -LiteralPath $marker) {Copy-Item $marker (Join-Path $caseDir 'native-statistics.csv')}
            foreach($audit in $auditFiles){
                if(Test-Path -LiteralPath $audit.path){Copy-Item -LiteralPath $audit.path -Destination (Join-Path $caseDir $audit.name)}
            }
            Get-ChildItem -LiteralPath $Portable -File -Filter "$stem*" |
                Where-Object {$_.Extension -in @('.htm','.html','.png','.gif','.jpg')} |
                Copy-Item -Destination $caseDir
            # Preserve diagnostic excerpts even when startup/history download fails.
            $logRoots=@((Join-Path $Portable 'Tester'),(Join-Path $Portable 'Logs'),
                        (Join-Path $DataRoot 'Tester'),(Join-Path $DataRoot 'Logs')) | Select-Object -Unique
            $diagnostics=Join-Path $caseDir 'tester-diagnostics.log'
            foreach($logRoot in $logRoots) {
                if(Test-Path -LiteralPath $logRoot) {
                    Get-ChildItem -LiteralPath $logRoot -Filter '*.log' -File -Recurse |
                        ForEach-Object {
                            $allLines=@(Get-Content -LiteralPath $_.FullName -ErrorAction SilentlyContinue)
                            $offset=if($logOffsets.ContainsKey($_.FullName)){$logOffsets[$_.FullName]}else{0}
                            if($offset -gt $allLines.Count){$offset=0}
                            $allLines | Select-Object -Skip $offset |
                                Where-Object {$_ -match '(?i)real ticks|real tick|ticks data begins|history ticks|ticks downloaded|tick generating|tick generation|generating based|ticks synchronized|minute bars|history quality|ticks,.*bars generated|tick volumes|tick data|testing of|InpBacktestRunId'} |
                                Where-Object {$_ -notmatch '(?i)password|credential|token|secret'} |
                                ForEach-Object {$_.Replace($investorPassword,'[redacted]').Replace($Demo.Login,'[redacted]')} |
                                Add-Content -LiteralPath $historyEvidence -Encoding utf8
                            # Redact account identifiers and access before publishing diagnostic output.
                            Get-Content -LiteralPath $_.FullName -Tail 250 |
                                Where-Object {$_ -match '(?i)Tester|MarketIris|history|synchroniz|error|failed|testing|ticks|quality|account|authoriz|login|connect|agent|symbol|shutdown|config'} |
                                Where-Object {$_ -notmatch '(?i)password|credential|token|secret'} |
                                ForEach-Object {$_ -replace "(?i)'\d{4,}'","'[redacted]'" -replace '(?i)(account|login)(\s*[=:]?\s*)\d+','$1$2[redacted]'} |
                                ForEach-Object { $_.Replace($investorPassword,'[redacted]').Replace($Demo.Login,'[redacted]') } |
                                Add-Content -LiteralPath $diagnostics
                        }
                }
            }
            Remove-Item -LiteralPath $ini -Force -ErrorAction SilentlyContinue
            Write-Host "TESTER OUTPUT native_csv=$(Test-Path -LiteralPath $marker) html=$(Test-Path -LiteralPath $report)"
            if(Test-Path -LiteralPath $diagnostics) {
                Write-Host '--- Tester diagnostics (redacted) ---'
                Get-Content -LiteralPath $diagnostics -Tail 100 | ForEach-Object {Write-Host $_}
            }
        }
        if(-not (Test-Path -LiteralPath $marker) -or -not (Test-Path -LiteralPath $report)) {
            $freshLines=@(Get-Content -LiteralPath $historyEvidence)
            $retry=Test-MIHistoryDownloadRetry -Lines $freshLines -Symbol $Symbol -IsComparison ([bool]$ComparisonSpec) -TickModel $TickModel -NativeExists (Test-Path -LiteralPath $marker) -Attempt $attempt -MaxAttempts $maxAttempts
            if($retry){
                $archive=Join-Path $Reports "retry-diagnostics/$Canonical/$TickModel/$Window/$name/attempt-$attempt-$id"
                New-Item -ItemType Directory -Force -Path (Split-Path -Parent $archive) | Out-Null
                Move-Item -LiteralPath $caseDir -Destination $archive
                $delay=15*$attempt
                Write-Host "HISTORY_DOWNLOAD_RETRY symbol=$Symbol window=$Window scenario=$name attempt=$attempt delay_seconds=$delay"
                Start-Sleep -Seconds $delay
                continue
            }
            throw "Missing fresh native statistics or MT5 HTML report: $name; see tester diagnostics"
        }
        if($process.ExitCode -ne 0){throw "Strategy Tester exited unsuccessfully: $name code=$($process.ExitCode)"}
        foreach($audit in $auditFiles){
            if(-not (Test-Path -LiteralPath $audit.path)){throw "Missing native audit/context evidence: $($audit.name) in $Window/$TickModel/$name"}
        }
        $rows=@(Import-Csv -LiteralPath $marker -Delimiter ';')
        if($rows.Count -ne 1) {throw "Expected exactly one native result: $name"}
        $row=$rows[0]
        if($row.schema -ne '1' -or $row.run_id -ne $id -or $row.symbol -cne $Symbol -or
           $row.timeframe -ne 'PERIOD_M15' -or $row.currency -ne 'USD' -or
           (Read-Number $row 'leverage') -ne 100 -or
           $row.server -ne $Demo.Server) {throw "Unexpected tester environment: $name"}
        $expected=@{execution=$case.execution;fast_ema=$case.fast;slow_ema=$case.slow;atr_period=14;
            risk_pct=0.5;daily_pct=2;max_lots=0.1;stop_atr=2;reward=2;research_adx=[int]$adxEnabled;spread_points=$spreadPoints;
            deviation_points=$deviationPoints;max_age_seconds=60;deposit=10000}
        foreach($key in $expected.Keys){
            if([Math]::Abs((Read-Number $row $key)-$expected[$key]) -gt 1e-8){
                throw "Tester ignored expected input $key in $name"
            }
        }
        $ticks=Read-Number $row 'ticks'
        $first=Read-Number $row 'first_tick'
        $last=Read-Number $row 'last_tick'
        if($ticks -lt 1000 -or $first -lt $start -or $first -gt ($start+86400) -or
           $last -lt ($end-2*86400) -or $last -gt $end -or $last -le $first) {
            throw "Incomplete or unexpected history coverage: $name ticks=$ticks first=$first last=$last"
        }
        $trades=Read-Number $row 'trades'
        $deals=Read-Number $row 'deals'
        $wins=Read-Number $row 'winning_trades'
        $losses=Read-Number $row 'losing_trades'
        $net=Read-Number $row 'net_profit'
        $gp=Read-Number $row 'gross_profit'
        $gl=Read-Number $row 'gross_loss'
        $dd=Read-Number $row 'equity_dd_money'
        $ddpct=Read-Number $row 'equity_dd_pct'
        $exp=Read-Number $row 'expectancy'
        if($trades -lt 0 -or $deals -lt 0 -or $wins -lt 0 -or $losses -lt 0 -or
           ($wins+$losses) -gt $trades -or $gp -lt 0 -or $gl -gt 0 -or
           $dd -lt 0 -or $ddpct -lt 0) {throw "Invalid native statistics: $name"}
        if($case.execution -eq 0 -and ($trades -ne 0 -or $deals -ne 0 -or [Math]::Abs($net) -gt 0.000001)) {
            throw 'Signal-only mode unexpectedly traded'
        }
        if($case.execution -eq 1 -and (-not $ComparisonSpec) -and ($trades -lt 1 -or $deals -lt 2)) {
            throw "Execution path not exercised: $name (zero completed trades)"
        }
        $pf=if($gl -lt 0){$gp/(-$gl)}else{$null}
        $winRate=if($trades -gt 0){100*$wins/$trades}else{$null}
        $results+= [pscustomobject]@{
            scenario=$name;window=$Window;window_role=$spec.role;run_id=$id;source_commit=$env:GITHUB_SHA;compiler_version=$CompilerVersion;
            server=$row.server;canonical_symbol=$Canonical;symbol=$row.symbol;timeframe=$row.timeframe;currency=$row.currency;
            from_requested=$from;to_requested_exclusive=$to;
            first_tick_server_time=[DateTimeOffset]::FromUnixTimeSeconds([long]$first).ToString('yyyy-MM-dd HH:mm:ss');
            last_tick_server_time=[DateTimeOffset]::FromUnixTimeSeconds([long]$last).ToString('yyyy-MM-dd HH:mm:ss');
            model=$modelName;execution_mode='no_delay';deposit=10000;leverage=100;
            execution_enabled=($case.execution -eq 1);fast_ema=$case.fast;slow_ema=$case.slow;research_adx=$adxEnabled;
            risk_pct=0.5;daily_loss_pct=2;max_lots=0.1;stop_atr=2;reward_ratio=2;
            spread_points=$spreadPoints;deviation_points=$deviationPoints;
            ticks=[long]$ticks;trades=[long]$trades;deals=[long]$deals;winning_trades=[long]$wins;
            losing_trades=[long]$losses;net_profit=$net;gross_profit=$gp;gross_loss=$gl;
            win_rate_pct=$winRate;profit_factor=$pf;expectancy=$exp;
            max_equity_drawdown_money=$dd;max_equity_drawdown_pct=$ddpct
        }
        ConvertTo-Json -InputObject @($results) -Depth 5 | Set-Content -LiteralPath (Join-Path $out 'summary.json') -Encoding utf8
        $results | Export-Csv -LiteralPath (Join-Path $out 'summary.csv') -NoTypeInformation -Encoding utf8
        Remove-Item -LiteralPath $marker -Force
        foreach($audit in $auditFiles){Remove-Item -LiteralPath $audit.path -Force}
        Write-Host "BACKTEST PASS $name trades=$trades net=$net equity_dd_pct=$ddpct"
        break
    }
}
if($results.Count -ne $expectedCount) {throw 'Incomplete backtest matrix'}
$control=$results[0]
foreach($r in ($results | Select-Object -Skip 1)) {
    if($r.server -ne $control.server -or $r.symbol -cne $control.symbol -or $r.ticks -ne $control.ticks -or
       $r.first_tick_server_time -ne $control.first_tick_server_time -or
       $r.last_tick_server_time -ne $control.last_tick_server_time) {
        throw 'Scenario history differs; comparison is not valid'
    }
}
$lines=@("# MarketIris — $Window",'',
    "Role: $($spec.role); $from to $to (exclusive). Model: $modelName, no execution delay. Not evidence of future profitability.",'',
    '| Scenario | Trades | Net P/L (USD) | Win rate (%) | Profit factor | Max equity drawdown (%) |',
    '| --- | ---: | ---: | ---: | ---: | ---: |')
foreach($r in $results) {
    $win=if($null -eq $r.win_rate_pct){'N/A'}else{$r.win_rate_pct.ToString('F2',$ciCulture)}
    $pf=if($null -eq $r.profit_factor){'N/A'}else{$r.profit_factor.ToString('F2',$ciCulture)}
    $lines+=("| {0} | {1} | {2:F2} | {3} | {4} | {5:F2} |" -f $r.scenario,$r.trades,$r.net_profit,$win,$pf,$r.max_equity_drawdown_pct)
}
$lines | Set-Content -LiteralPath (Join-Path $out 'summary.md') -Encoding utf8
if($env:GITHUB_STEP_SUMMARY){$lines | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY}
Write-Host "BACKTEST MATRIX PASS: $Window/$TickModel; $expectedCount native historical runs; control did not trade."
)
    if($ResearchSpec -or ($Window -cnotmatch '^compare-(historical|recent)$' -and -not $goldResearch -and -not $adxResearch)){throw 'Invalid comparison mode'}
    $plan=Get-Content -LiteralPath $ComparisonSpec -Raw | ConvertFrom-Json
    if($plan.canonical -cne $Canonical -or $plan.symbol -cne $Symbol -or @($plan.windows).Count -ne 1 -or $plan.tick_model -cne $TickModel){throw 'Comparison spec does not match actual symbol or model'}
    $spreadPoints=[int]$plan.spread_points
    $deviationPoints=[int]$plan.deviation_points
    if($spreadPoints -lt 1 -or $spreadPoints -gt 100 -or $deviationPoints -lt 0 -or $deviationPoints -gt 30){throw 'Invalid comparison quote limits'}
    $out=Join-Path $Reports "runs/$Canonical/$TickModel/$Window"
}elseif($ResearchSpec){
    if($Canonical -ne 'EURUSD'){throw 'Existing research is EURUSD only'}
    if($TickModel -ne 'generated' -or $Window -cnotmatch '^wf-(train-0[12]|forward-0[12]|final)$'){
        throw 'Invalid research run configuration'
    }
    $plan=Get-Content -LiteralPath $ResearchSpec -Raw | ConvertFrom-Json
    if(@($plan.windows).Count -ne 1){throw 'Research spec must contain exactly one window'}
    $out=Join-Path $Reports "runs/$Window"
}else{
    if($Canonical -ne 'EURUSD'){throw 'Existing regression is EURUSD only'}
    if($Window -notin @('development','holdout-01','holdout-02','recent-coverage')){throw 'Invalid standard evaluation window'}
    $plan=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'evaluation-plan.json') -Raw | ConvertFrom-Json
    $out=if($TickModel -eq 'real'){Join-Path $Reports "real-ticks/$Window"}elseif($Window -eq 'development'){Join-Path $Reports 'backtests'}else{Join-Path $Reports "evaluation/$Window"}
}
$specs=@($plan.windows | Where-Object {$_.id -ceq $Window})
if($plan.schema -ne 1 -or $specs.Count -ne 1){throw 'Invalid evaluation window'}
$spec=$specs[0]
$modelNumber=if($TickModel -eq 'real'){4}else{0}
$modelName=if($TickModel -eq 'real'){'every_tick_real_requested'}else{'every_tick_generated'}
$timeoutMs=if($TickModel -eq 'real'){720000}else{480000}
New-Item -ItemType Directory -Force -Path $out | Out-Null
$from=$spec.from
$to=$spec.to
$start=[DateTimeOffset]::ParseExact($from,'yyyy.MM.dd',$ciCulture,[Globalization.DateTimeStyles]::AssumeUniversal).ToUnixTimeSeconds()
$end=[DateTimeOffset]::ParseExact($to,'yyyy.MM.dd',$ciCulture,[Globalization.DateTimeStyles]::AssumeUniversal).ToUnixTimeSeconds()
if($start -ge $end){throw 'Invalid evaluation dates'}
$cases=@($plan.scenarios)
$expectedCount=if(($ResearchSpec -or ($ComparisonSpec -and $Canonical -eq 'XAUUSD')) -and $Window -match '^wf-train-'){5}else{3}
if($cases.Count -ne $expectedCount){throw 'Invalid evaluation scenario count'}
if($cases[0].name -ne 'signal-only' -or $cases[0].execution -ne 0){throw 'Missing inactive control'}
if($adxResearch){
    $expectedNames=@('signal-only','baseline','adx25')
    for($i=0;$i -lt 3;$i++){
        if($cases[$i].name -cne $expectedNames[$i] -or $cases[$i].fast -ne 9 -or $cases[$i].slow -ne 21 -or
           $cases[$i].execution -ne [int]($i -gt 0)){throw 'Invalid fixed ADX experiment case'}
    }
}
$seenNames=@{}
foreach($case in $cases){
    if($case.name -cnotmatch '^[a-z0-9-]{1,40}$' -or $seenNames.ContainsKey($case.name) -or
       $case.execution -notin @(0,1) -or $case.fast -lt 2 -or $case.slow -le $case.fast -or $case.slow -gt 100){
        throw 'Invalid or duplicate scenario'
    }
    $seenNames[$case.name]=$true
}
Write-Host "EVALUATION WINDOW $Window role=$($spec.role) model=$modelName from=$from to=$to"

function Read-Number($row,[string]$key) {
    $value=[double]::Parse([string]$row.$key,[Globalization.NumberStyles]::Float,$ciCulture)
    if(-not [double]::IsFinite($value)) {throw "Non-finite tester statistic: $key"}
    return $value
}

$results=@()
foreach($case in $cases) {
    $name=$case.name
    # Retry only a known transient download cancellation, never a failed audit.
    $maxAttempts=if($ComparisonSpec -and $TickModel -eq 'real'){3}else{1}
    for($attempt=1;$attempt -le $maxAttempts;$attempt++){
        $id=[guid]::NewGuid().ToString('N')
        $stem=if($ComparisonSpec){"marketiris-$Canonical-$Window-$TickModel-$name-attempt$attempt"}else{"marketiris-$Window-$TickModel-$name"}
        $auditPrefix=Join-Path $commonFiles "marketiris-audit-$id"
        $auditFiles=@(
            @{path="$auditPrefix-deals.csv";name='audit-deals.csv'},
            @{path="$auditPrefix-fills.csv";name='audit-fills.csv'},
            @{path="$auditPrefix-quotes.csv";name='audit-quotes.csv'}
        )
        $researchContext=($Canonical -eq 'XAUUSD' -and [bool]$ComparisonSpec -and $Window -cmatch '^(wf-(train-0[12]|forward-0[12]|final)|gold-coverage)$')
        $researchContext=($researchContext -or $adxResearch)
        $adxEnabled=($adxResearch -and $name -ceq 'adx25')
        $adxInput=if($adxEnabled){'true'}else{'false'}
        if($researchContext){
            $contextPrefix=Join-Path $commonFiles "marketiris-context-$id"
            $auditFiles+=@(
                @{path="$contextPrefix.csv";name='signal-context.csv'},
                @{path="$contextPrefix-counts.csv";name='signal-context-counts.csv'}
            )
        }
        $contextEnabled=if($researchContext){'true'}else{'false'}
        $caseDir=Join-Path $out $name
        New-Item -ItemType Directory -Force -Path $caseDir | Out-Null
        $marker=Join-Path $commonFiles "marketiris-backtest-$id.csv"
        $presetName="$stem.set"
        $preset=Join-Path $profiles $presetName
        $enabled=if($case.execution -eq 1){'true'}else{'false'}
        @"
InpTimeframe=0
InpLogFirstTick=true
InpFastEMA=$($case.fast)
InpSlowEMA=$($case.slow)
InpATRPeriod=14
InpDemoExecution=$enabled
InpRiskPercent=0.5
InpDailyLossPercent=2.0
InpMaxLots=0.1
InpStopATR=2.0
InpRewardRatio=2.0
InpMaxSpreadPoints=$spreadPoints
InpDeviationPoints=$deviationPoints
InpMaxSignalAgeSeconds=60
InpMagic=20260101
InpBacktestRunId=$id
InpResearchContext=$contextEnabled
InpResearchAdxFilter=$adxInput
"@ | Set-Content -LiteralPath $preset -Encoding ascii
        Copy-Item $preset $caseDir
        $reportName="$stem.htm"
        $report=Join-Path $Portable $reportName
        $ini=Join-Path $Portable "$stem.ini"
        @"
[Common]
Login=$($Demo.Login)
Server=$($Demo.Server)
Password=$investorPassword
KeepPrivate=0
NewsEnable=0
[Experts]
Enabled=1
AllowLiveTrading=0
AllowDllImport=0
[Tester]
Login=$($Demo.Login)
Expert=MarketIris.ex5
ExpertParameters=$presetName
Symbol=$Symbol
Period=M15
Model=$modelNumber
ExecutionMode=0
Optimization=0
ForwardMode=0
FromDate=$from
ToDate=$to
Deposit=10000
Currency=USD
Leverage=1:100
UseLocal=1
UseRemote=0
UseCloud=0
Visual=0
Report=$reportName
ReplaceReport=1
ShutdownTerminal=1
"@ | Set-Content -LiteralPath $ini -Encoding ascii
        # Do not publish the runtime INI containing account access.
        (Get-Content -LiteralPath $ini | Where-Object { $_ -notmatch '^(Login|Password)=' }) |
            Set-Content -LiteralPath (Join-Path $caseDir "$stem.ini") -Encoding ascii
        Remove-Item -LiteralPath $report,$marker -Force -ErrorAction SilentlyContinue
        # Snapshot line offsets before launch, so quality evidence cannot come from an earlier run.
        $logRoots=@((Join-Path $Portable 'Tester'),(Join-Path $Portable 'Logs'),
                    (Join-Path $DataRoot 'Tester'),(Join-Path $DataRoot 'Logs')) | Select-Object -Unique
        $logOffsets=@{}
        foreach($logRoot in $logRoots){
            if(Test-Path -LiteralPath $logRoot){
                Get-ChildItem -LiteralPath $logRoot -Filter '*.log' -File -Recurse | ForEach-Object {
                    $logOffsets[$_.FullName]=@(Get-Content -LiteralPath $_.FullName -ErrorAction SilentlyContinue).Count
                }
            }
        }
        $historyEvidence=Join-Path $caseDir 'history-evidence.log'
        Set-Content -LiteralPath $historyEvidence -Value '' -Encoding utf8
        foreach($audit in $auditFiles){Remove-Item -LiteralPath $audit.path -Force -ErrorAction SilentlyContinue}
        Write-Host "BACKTEST START $Window $TickModel $name run=$id"
        $process=Start-Process -FilePath $terminalExe -WorkingDirectory $Portable -ArgumentList @('/portable',('/config:"{0}"' -f $ini)) -PassThru
        try {
            if(-not $process.WaitForExit($timeoutMs)) {
                Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
                throw "Strategy Tester timed out: $name"
            }
            Write-Host "TESTER PROCESS EXIT code=$($process.ExitCode)"
        } finally {
            if(Test-Path -LiteralPath $marker) {Copy-Item $marker (Join-Path $caseDir 'native-statistics.csv')}
            foreach($audit in $auditFiles){
                if(Test-Path -LiteralPath $audit.path){Copy-Item -LiteralPath $audit.path -Destination (Join-Path $caseDir $audit.name)}
            }
            Get-ChildItem -LiteralPath $Portable -File -Filter "$stem*" |
                Where-Object {$_.Extension -in @('.htm','.html','.png','.gif','.jpg')} |
                Copy-Item -Destination $caseDir
            # Preserve diagnostic excerpts even when startup/history download fails.
            $logRoots=@((Join-Path $Portable 'Tester'),(Join-Path $Portable 'Logs'),
                        (Join-Path $DataRoot 'Tester'),(Join-Path $DataRoot 'Logs')) | Select-Object -Unique
            $diagnostics=Join-Path $caseDir 'tester-diagnostics.log'
            foreach($logRoot in $logRoots) {
                if(Test-Path -LiteralPath $logRoot) {
                    Get-ChildItem -LiteralPath $logRoot -Filter '*.log' -File -Recurse |
                        ForEach-Object {
                            $allLines=@(Get-Content -LiteralPath $_.FullName -ErrorAction SilentlyContinue)
                            $offset=if($logOffsets.ContainsKey($_.FullName)){$logOffsets[$_.FullName]}else{0}
                            if($offset -gt $allLines.Count){$offset=0}
                            $allLines | Select-Object -Skip $offset |
                                Where-Object {$_ -match '(?i)real ticks|real tick|ticks data begins|history ticks|ticks downloaded|tick generating|tick generation|generating based|ticks synchronized|minute bars|history quality|ticks,.*bars generated|tick volumes|tick data|testing of|InpBacktestRunId'} |
                                Where-Object {$_ -notmatch '(?i)password|credential|token|secret'} |
                                ForEach-Object {$_.Replace($investorPassword,'[redacted]').Replace($Demo.Login,'[redacted]')} |
                                Add-Content -LiteralPath $historyEvidence -Encoding utf8
                            # Redact account identifiers and access before publishing diagnostic output.
                            Get-Content -LiteralPath $_.FullName -Tail 250 |
                                Where-Object {$_ -match '(?i)Tester|MarketIris|history|synchroniz|error|failed|testing|ticks|quality|account|authoriz|login|connect|agent|symbol|shutdown|config'} |
                                Where-Object {$_ -notmatch '(?i)password|credential|token|secret'} |
                                ForEach-Object {$_ -replace "(?i)'\d{4,}'","'[redacted]'" -replace '(?i)(account|login)(\s*[=:]?\s*)\d+','$1$2[redacted]'} |
                                ForEach-Object { $_.Replace($investorPassword,'[redacted]').Replace($Demo.Login,'[redacted]') } |
                                Add-Content -LiteralPath $diagnostics
                        }
                }
            }
            Remove-Item -LiteralPath $ini -Force -ErrorAction SilentlyContinue
            Write-Host "TESTER OUTPUT native_csv=$(Test-Path -LiteralPath $marker) html=$(Test-Path -LiteralPath $report)"
            if(Test-Path -LiteralPath $diagnostics) {
                Write-Host '--- Tester diagnostics (redacted) ---'
                Get-Content -LiteralPath $diagnostics -Tail 100 | ForEach-Object {Write-Host $_}
            }
        }
        if(-not (Test-Path -LiteralPath $marker) -or -not (Test-Path -LiteralPath $report)) {
            $freshLines=@(Get-Content -LiteralPath $historyEvidence)
            $retry=Test-MIHistoryDownloadRetry -Lines $freshLines -Symbol $Symbol -IsComparison ([bool]$ComparisonSpec) -TickModel $TickModel -NativeExists (Test-Path -LiteralPath $marker) -Attempt $attempt -MaxAttempts $maxAttempts
            if($retry){
                $archive=Join-Path $Reports "retry-diagnostics/$Canonical/$TickModel/$Window/$name/attempt-$attempt-$id"
                New-Item -ItemType Directory -Force -Path (Split-Path -Parent $archive) | Out-Null
                Move-Item -LiteralPath $caseDir -Destination $archive
                $delay=15*$attempt
                Write-Host "HISTORY_DOWNLOAD_RETRY symbol=$Symbol window=$Window scenario=$name attempt=$attempt delay_seconds=$delay"
                Start-Sleep -Seconds $delay
                continue
            }
            throw "Missing fresh native statistics or MT5 HTML report: $name; see tester diagnostics"
        }
        if($process.ExitCode -ne 0){throw "Strategy Tester exited unsuccessfully: $name code=$($process.ExitCode)"}
        foreach($audit in $auditFiles){
            if(-not (Test-Path -LiteralPath $audit.path)){throw "Missing native audit/context evidence: $($audit.name) in $Window/$TickModel/$name"}
        }
        $rows=@(Import-Csv -LiteralPath $marker -Delimiter ';')
        if($rows.Count -ne 1) {throw "Expected exactly one native result: $name"}
        $row=$rows[0]
        if($row.schema -ne '1' -or $row.run_id -ne $id -or $row.symbol -cne $Symbol -or
           $row.timeframe -ne 'PERIOD_M15' -or $row.currency -ne 'USD' -or
           (Read-Number $row 'leverage') -ne 100 -or
           $row.server -ne $Demo.Server) {throw "Unexpected tester environment: $name"}
        $expected=@{execution=$case.execution;fast_ema=$case.fast;slow_ema=$case.slow;atr_period=14;
            risk_pct=0.5;daily_pct=2;max_lots=0.1;stop_atr=2;reward=2;research_adx=[int]$adxEnabled;spread_points=$spreadPoints;
            deviation_points=$deviationPoints;max_age_seconds=60;deposit=10000}
        foreach($key in $expected.Keys){
            if([Math]::Abs((Read-Number $row $key)-$expected[$key]) -gt 1e-8){
                throw "Tester ignored expected input $key in $name"
            }
        }
        $ticks=Read-Number $row 'ticks'
        $first=Read-Number $row 'first_tick'
        $last=Read-Number $row 'last_tick'
        if($ticks -lt 1000 -or $first -lt $start -or $first -gt ($start+86400) -or
           $last -lt ($end-2*86400) -or $last -gt $end -or $last -le $first) {
            throw "Incomplete or unexpected history coverage: $name ticks=$ticks first=$first last=$last"
        }
        $trades=Read-Number $row 'trades'
        $deals=Read-Number $row 'deals'
        $wins=Read-Number $row 'winning_trades'
        $losses=Read-Number $row 'losing_trades'
        $net=Read-Number $row 'net_profit'
        $gp=Read-Number $row 'gross_profit'
        $gl=Read-Number $row 'gross_loss'
        $dd=Read-Number $row 'equity_dd_money'
        $ddpct=Read-Number $row 'equity_dd_pct'
        $exp=Read-Number $row 'expectancy'
        if($trades -lt 0 -or $deals -lt 0 -or $wins -lt 0 -or $losses -lt 0 -or
           ($wins+$losses) -gt $trades -or $gp -lt 0 -or $gl -gt 0 -or
           $dd -lt 0 -or $ddpct -lt 0) {throw "Invalid native statistics: $name"}
        if($case.execution -eq 0 -and ($trades -ne 0 -or $deals -ne 0 -or [Math]::Abs($net) -gt 0.000001)) {
            throw 'Signal-only mode unexpectedly traded'
        }
        if($case.execution -eq 1 -and (-not $ComparisonSpec) -and ($trades -lt 1 -or $deals -lt 2)) {
            throw "Execution path not exercised: $name (zero completed trades)"
        }
        $pf=if($gl -lt 0){$gp/(-$gl)}else{$null}
        $winRate=if($trades -gt 0){100*$wins/$trades}else{$null}
        $results+= [pscustomobject]@{
            scenario=$name;window=$Window;window_role=$spec.role;run_id=$id;source_commit=$env:GITHUB_SHA;compiler_version=$CompilerVersion;
            server=$row.server;canonical_symbol=$Canonical;symbol=$row.symbol;timeframe=$row.timeframe;currency=$row.currency;
            from_requested=$from;to_requested_exclusive=$to;
            first_tick_server_time=[DateTimeOffset]::FromUnixTimeSeconds([long]$first).ToString('yyyy-MM-dd HH:mm:ss');
            last_tick_server_time=[DateTimeOffset]::FromUnixTimeSeconds([long]$last).ToString('yyyy-MM-dd HH:mm:ss');
            model=$modelName;execution_mode='no_delay';deposit=10000;leverage=100;
            execution_enabled=($case.execution -eq 1);fast_ema=$case.fast;slow_ema=$case.slow;research_adx=$adxEnabled;
            risk_pct=0.5;daily_loss_pct=2;max_lots=0.1;stop_atr=2;reward_ratio=2;
            spread_points=$spreadPoints;deviation_points=$deviationPoints;
            ticks=[long]$ticks;trades=[long]$trades;deals=[long]$deals;winning_trades=[long]$wins;
            losing_trades=[long]$losses;net_profit=$net;gross_profit=$gp;gross_loss=$gl;
            win_rate_pct=$winRate;profit_factor=$pf;expectancy=$exp;
            max_equity_drawdown_money=$dd;max_equity_drawdown_pct=$ddpct
        }
        ConvertTo-Json -InputObject @($results) -Depth 5 | Set-Content -LiteralPath (Join-Path $out 'summary.json') -Encoding utf8
        $results | Export-Csv -LiteralPath (Join-Path $out 'summary.csv') -NoTypeInformation -Encoding utf8
        Remove-Item -LiteralPath $marker -Force
        foreach($audit in $auditFiles){Remove-Item -LiteralPath $audit.path -Force}
        Write-Host "BACKTEST PASS $name trades=$trades net=$net equity_dd_pct=$ddpct"
        break
    }
}
if($results.Count -ne $expectedCount) {throw 'Incomplete backtest matrix'}
$control=$results[0]
foreach($r in ($results | Select-Object -Skip 1)) {
    if($r.server -ne $control.server -or $r.symbol -cne $control.symbol -or $r.ticks -ne $control.ticks -or
       $r.first_tick_server_time -ne $control.first_tick_server_time -or
       $r.last_tick_server_time -ne $control.last_tick_server_time) {
        throw 'Scenario history differs; comparison is not valid'
    }
}
$lines=@("# MarketIris — $Window",'',
    "Role: $($spec.role); $from to $to (exclusive). Model: $modelName, no execution delay. Not evidence of future profitability.",'',
    '| Scenario | Trades | Net P/L (USD) | Win rate (%) | Profit factor | Max equity drawdown (%) |',
    '| --- | ---: | ---: | ---: | ---: | ---: |')
foreach($r in $results) {
    $win=if($null -eq $r.win_rate_pct){'N/A'}else{$r.win_rate_pct.ToString('F2',$ciCulture)}
    $pf=if($null -eq $r.profit_factor){'N/A'}else{$r.profit_factor.ToString('F2',$ciCulture)}
    $lines+=("| {0} | {1} | {2:F2} | {3} | {4} | {5:F2} |" -f $r.scenario,$r.trades,$r.net_profit,$win,$pf,$r.max_equity_drawdown_pct)
}
$lines | Set-Content -LiteralPath (Join-Path $out 'summary.md') -Encoding utf8
if($env:GITHUB_STEP_SUMMARY){$lines | Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY}
Write-Host "BACKTEST MATRIX PASS: $Window/$TickModel; $expectedCount native historical runs; control did not trade."
