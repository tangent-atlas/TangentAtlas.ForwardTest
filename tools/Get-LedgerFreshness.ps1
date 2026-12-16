<#
.SYNOPSIS
    Read-only: what the ledger's database holds for the rankings and EODHD's answers.
    Set -Target to 'local' (this PC's SQL Server, AtlasLedger) or 'production' (sql-tangentatlas-prod / sqldb-ledger-prod,
    signed in with Connect-AzAccount as the database's Entra admin; your IP must be allowed in the server's firewall).

.EXAMPLE
    .\tools\Get-LedgerFreshness.ps1 -Target local
#>
[CmdletBinding()]
param([ValidateSet('local', 'production')][string]$Target)
if (-not $Target) { $Target = Read-Host "Which ledger database? Type local or production" }
$ErrorActionPreference = 'Stop'

Import-Module SqlServer -ErrorAction Stop
$queries = [ordered]@{
    'Rankings kept (latest 10 days)' = @'
SELECT TOP 10 IndexCode, RankingDay, MIN(TradingDay) AS TradingDay, COUNT(*) AS Companies
FROM market.Ranking
GROUP BY IndexCode, RankingDay
ORDER BY RankingDay DESC, IndexCode;
'@
    'EODHD answers by day fetched (UTC, since Dec 1)' = @'
SELECT CAST(FetchedAt AS date) AS FetchedOn, COUNT(*) AS Answers, MIN(FetchedAt) AS First, MAX(FetchedAt) AS Last
FROM market.VendorAnswer
WHERE Source = N'EODHD' AND FetchedAt >= '2026-12-01'
GROUP BY CAST(FetchedAt AS date)
ORDER BY FetchedOn DESC;
'@
    'Daily price files asked for (which closes each run priced)' = @'
SELECT TOP 20 Request, FetchedAt
FROM market.VendorAnswer
WHERE Source = N'EODHD' AND Request LIKE N'eod-bulk-last-day%'
ORDER BY FetchedAt DESC;
'@
}

switch ($Target) {
    'local' {
        $run = { param($q) Invoke-Sqlcmd -ServerInstance 'localhost' -Database 'AtlasLedger' -TrustServerCertificate -Query $q -QueryTimeout 120 }
    }
    'production' {
        if (-not (Get-AzContext)) { Connect-AzAccount | Out-Null }
        $token = (Get-AzAccessToken -ResourceUrl 'https://database.windows.net').Token
        if ($token -is [securestring]) { $token = [System.Net.NetworkCredential]::new('', $token).Password }
        $run = { param($q) Invoke-Sqlcmd -ServerInstance 'sql-tangentatlas-prod.database.windows.net' -Database 'sqldb-ledger-prod' -AccessToken $token -Query $q -QueryTimeout 120 }
    }
    default { throw "Type local or production." }
}

foreach ($name in $queries.Keys) {
    Write-Host "`n== $name ($Target)" -ForegroundColor Cyan
    & $run $queries[$name] | Format-Table -AutoSize | Out-String -Width 200 | Write-Host
}
