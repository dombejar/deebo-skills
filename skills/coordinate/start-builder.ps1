# Start a builder that outlives the coordinator's window. Prints the builder's PID. Windows only.
# The builder gets its own hidden console. Its brief comes in on stdin, so the bytes stay as they are in the file.
# -Model and -Effort are required (HQ #49: with none named, every builder took the account default, Fable at xhigh).
# The pick is checked by `run.py pick` against the routing table in -Rules (the run's BUILD-RULES.md), for -Role (default builder),
# so the model names and the rules live only in page.py and run.py (HQ #66). Above the default needs -Reason; xhigh and max need -DomsWord.
param(
    [Parameter(Mandatory)][string]$Worktree,
    [Parameter(Mandatory)][string]$Brief,
    [Parameter(Mandatory)][string]$Log,
    # Not Mandatory: PowerShell would prompt, or fail with a long error. The checks below refuse in one sentence.
    [string]$Rules = '',
    [string]$Role = 'builder',
    [string]$Model = '',
    [string]$Effort = '',
    [string]$Reason = '',
    [switch]$DomsWord
)
$ErrorActionPreference = 'Stop'
$Reason = ($Reason -replace '\s+', ' ' -replace '"', "'").Trim() -replace '\\+$', ''  # PowerShell 5.1 splits an argument at a double quote, or after a last backslash
$Log = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Log)
$why = if (-not $Rules) { "-Rules must name the run's BUILD-RULES.md, which holds the routing table" }
  elseif ($Log -eq $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Brief)) { '-Log must not be the brief, because writing the log would wipe it' }
  elseif ($Log.Contains('%')) { '-Log must not hold a % sign, because cmd would read it as a variable' }
if (-not $why) {
    # name=value, because PowerShell 5.1 drops an empty argument. Continue, because 5.1 turns a native stderr line into a stop.
    $ErrorActionPreference = 'Continue'
    $said = & python -I "$PSScriptRoot\run.py" pick "--rules=$Rules" "--role=$Role" "--model=$Model" "--effort=$Effort" "--model-reason=$Reason" "--brief=$Brief" $(if ($DomsWord) { '--doms-word' }) 2>&1
    $ErrorActionPreference = 'Stop'
    $said = (($said | ForEach-Object { "$_" }) -join ' ').Trim()
    if ($LASTEXITCODE -ne 0 -or $said -ne 'pick ok') {  # a missing python leaves no exit code, so the words must say ok too
        $why = $said -replace '^run\.py: ', '' -replace '--model-reason', '-Reason' -replace '--doms-word', '-DomsWord' -replace '\.$', ''
    }
}
if ($why) { [Console]::Error.WriteLine("Nothing started: $why."); exit 2 }
# A session started from inside another inherits markers that turn transcript saving off.
# So clear every CLAUDE* variable, and keep only the config folder.
Get-ChildItem Env: | Where-Object { $_.Name -match '^CLAUDE' -and $_.Name -ne 'CLAUDE_CONFIG_DIR' } | ForEach-Object { Remove-Item "Env:$($_.Name)" }
New-Item -ItemType Directory -Force (Split-Path $Log) | Out-Null
$head = "start-builder: model=$Model effort=$Effort" + $(if ($Reason) { " reason=$Reason" })
[IO.File]::WriteAllText($Log, "$head`r`n", (New-Object Text.UTF8Encoding $false))
# Start-Process -RedirectStandardOutput would truncate the log and lose that first line, so cmd appends instead.
# The PID is cmd's, which lives exactly as long as the builder.
$p = Start-Process cmd -ArgumentList "/d /v:off /c claude -p --permission-mode auto --model $Model --effort $Effort >> `"$Log`"" `
    -WorkingDirectory $Worktree -WindowStyle Hidden -PassThru -RedirectStandardInput $Brief -RedirectStandardError "$Log.err"
$p.Id
