<#
.SYNOPSIS
    Exports EODHD's answers and the rankings the ledger kept, for the Joe 20's first ranking and the parity check.

.DESCRIPTION
    Reads the ledger's database (TangentAtlas.LedgerService): market.VendorAnswer, every answer EODHD gave the ledger's
    ranking runs (tools\Show-Ranking.ps1 keeps them), and market.Ranking, the top 150 of each ranking kept with -Store.

    Writes, in the folder given:
      <sha256 of the request>.gz   each request's latest answer (or its latest at or before -AsOf), as the ledger keeps it
      index.tsv                    the request, when it was fetched (UTC) and its file, one line each
      rankings.csv                 the kept rankings (RankingDay, TradingDay, Rank, Code, Cik, Name, Exchange, MarketValue)

    This is the format of the forward test's own stores of answers (forward\answers.py), so the forward test can rank from
    exactly the answers the ledger used.

    The folder holds EODHD's licensed data: keep it out of the public repository (answers-private\ is ignored by git) and
    put only what the Joe 20 needs into the private archive repository (python -m forward.joe20 prepare does that).

    Runs in Windows PowerShell 5.1 or PowerShell 7, with Windows authentication to the local SQL Server.

.PARAMETER Folder
    Where to write (created if missing).  Default: answers-private\ledger-export in this repository.

.PARAMETER Connection
    The ledger's database (the default of TangentAtlas.LedgerService\tools\Start-LocalLedger.ps1).

.PARAMETER AsOf
    Only answers fetched at or before this time (UTC); by default the latest of each.

.EXAMPLE
    .\tools\Export-LedgerAnswers.ps1
    After the ledger's run on the evening of December 11, 2026: everything it kept, then
    python -m forward.joe20 prepare answers-private\ledger-export
#>
[CmdletBinding()]
param(
    [string]$Folder = (Join-Path (Split-Path $PSScriptRoot -Parent) 'answers-private\ledger-export'),
    [string]$Connection = 'Server=localhost;Database=AtlasLedger;Trusted_Connection=True;TrustServerCertificate=True',
    [Nullable[datetime]]$AsOf = $null
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Data
New-Item -ItemType Directory -Force -Path $Folder | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)
$sha = [System.Security.Cryptography.SHA256]::Create()

function Get-Hex([byte[]]$bytes) { -join ($bytes | ForEach-Object { $_.ToString('x2') }) }

$connection = New-Object System.Data.SqlClient.SqlConnection($Connection)
$connection.Open()
try {
    $command = $connection.CreateCommand()
    $command.CommandTimeout = 600
    $command.CommandText = @'
SELECT Request, FetchedAt, Body
FROM (SELECT Request, FetchedAt, Body, ROW_NUMBER() OVER (PARTITION BY Request ORDER BY FetchedAt DESC) AS Newest
      FROM market.VendorAnswer
      WHERE Source = N'EODHD' AND (@asOf IS NULL OR FetchedAt <= @asOf)) AS answers
WHERE Newest = 1;
'@
    $parameter = $command.Parameters.Add('@asOf', [System.Data.SqlDbType]::DateTime2)
    $parameter.Value = if ($AsOf) { $AsOf } else { [DBNull]::Value }
    $index = New-Object System.Text.StringBuilder
    $count = 0
    $reader = $command.ExecuteReader([System.Data.CommandBehavior]::SequentialAccess)
    try {
        while ($reader.Read()) {
            $request = $reader.GetString(0)
            $fetched = $reader.GetDateTime(1).ToString('yyyy-MM-ddTHH:mm:ss.fff', [System.Globalization.CultureInfo]::InvariantCulture)
            $body = [byte[]]$reader.GetValue(2)
            $name = (Get-Hex $sha.ComputeHash($utf8.GetBytes($request))) + '.gz'
            [System.IO.File]::WriteAllBytes((Join-Path $Folder $name), $body)
            [void]$index.Append("$request`t$fetched`t$name`n")
            $count++
        }
    }
    finally { $reader.Close() }
    [System.IO.File]::WriteAllText((Join-Path $Folder 'index.tsv'), $index.ToString(), $utf8)

    $command = $connection.CreateCommand()
    $command.CommandText = "SELECT RankingDay, TradingDay, [Rank], Code, Cik, [Name], Exchange, MarketValue FROM market.Ranking WHERE IndexCode = N'TA500' ORDER BY RankingDay, [Rank];"
    $rows = New-Object System.Text.StringBuilder
    [void]$rows.Append("RankingDay,TradingDay,Rank,Code,Cik,Name,Exchange,MarketValue`n")
    $ranked = 0
    $reader = $command.ExecuteReader()
    try {
        while ($reader.Read()) {
            $name = '"' + ($reader.GetString(5) -replace '"', '""') + '"'
            $value = ([decimal]$reader.GetValue(7)).ToString([System.Globalization.CultureInfo]::InvariantCulture)
            $day = ([datetime]$reader.GetValue(0)).ToString('yyyy-MM-dd')
            $traded = ([datetime]$reader.GetValue(1)).ToString('yyyy-MM-dd')
            [void]$rows.Append("$day,$traded,$($reader.GetInt32(2)),$($reader.GetString(3)),$($reader.GetString(4)),$name,$($reader.GetString(6)),$value`n")
            $ranked++
        }
    }
    finally { $reader.Close() }
    [System.IO.File]::WriteAllText((Join-Path $Folder 'rankings.csv'), $rows.ToString(), $utf8)
}
finally { $connection.Close() }

Write-Host "Exported $count answers and $ranked ranking rows to $Folder."
