<#
.SYNOPSIS
  Kopierar utgående mailserver för ett eller flera konton till Odoo 19-databaser.

.DESCRIPTION
  Alla inställningar, även lösenordet, hämtas på servern ur källdatabasen när
  scriptet körs. Inga hemligheter finns i filen och lösenordet visas aldrig.
  Varje konto sparas bara om inloggningen lyckas. Inget mail skickas.

.PARAMETER TargetDb (-target-db)
  Måldatabaser, kommaseparerade.

.PARAMETER Accounts (-accounts)
  SMTP-användare som ska kopieras, t.ex. info@arvas.international.

.PARAMETER SourceDb (-source-db)
  Databas där kontona redan fungerar. Standard: uap.

.PARAMETER DryRun (-dry-run)
  Provkörning: testar inloggningen men sparar inget.

.EXAMPLE
  .\installera_mailserver.ps1 -source-db uap -target-db db1,db2 -accounts info@arvas.international -dry-run

.EXAMPLE
  .\installera_mailserver.ps1 -source-db uap -target-db db1 -accounts info@arvas.international,clio@arvas.international
#>
param(
    [Parameter(Mandatory)][Alias('target-db')][string[]]$TargetDb,
    [Parameter(Mandatory)][string[]]$Accounts,
    [Alias('source-db')][string]$SourceDb = 'uap',
    [Alias('dry-run')][switch]$DryRun,
    [string]$Server = 'clioadmin@100.107.127.104',
    [string]$Container = 'odoo19-odoo-1',
    [string]$DbContainer = 'odoo19-db-1'
)

# -File skickar "a,b" som en enda sträng, därför delas listorna här
function Split-Lista([string[]]$Varden) {
    @($Varden | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}
$TargetDb = Split-Lista $TargetDb
$Accounts = Split-Lista $Accounts

foreach ($namn in @($TargetDb) + $SourceDb) {
    if ($namn -notmatch '^[A-Za-z0-9_.-]+$') { throw "Ogiltigt databasnamn: $namn" }
}
foreach ($konto in $Accounts) {
    if ($konto -notmatch '^[A-Za-z0-9_.+@-]+$') { throw "Ogiltigt kontonamn: $konto" }
}

$mall = @'
import base64
import json
from odoo.sql_db import db_connect

ARGS = json.loads(base64.b64decode("__ARGS__"))
FIELDS = ["name", "smtp_host", "smtp_port", "smtp_encryption",
          "smtp_authentication", "smtp_user", "smtp_pass", "from_filter",
          "sequence"]

def read_source(account):
    with db_connect(ARGS["source"]).cursor() as cr:
        cr.execute(
            "SELECT " + ", ".join(FIELDS) + " FROM ir_mail_server "
            "WHERE smtp_user = %s AND active AND coalesce(smtp_pass, '') <> '' "
            "ORDER BY sequence, id LIMIT 1", (account,))
        row = cr.fetchone()
    if not row:
        raise ValueError("kontot saknas (eller saknar lösenord) i " + ARGS["source"])
    return dict(zip(FIELDS, row), active=True)

for account in ARGS["accounts"]:
    try:
        values = read_source(account)
        values["from_filter"] = values["from_filter"] or False
        model = env["ir.mail_server"].with_context(active_test=False)
        record = model.search([("smtp_user", "=", account),
                               ("smtp_host", "=", values["smtp_host"])], limit=1)
        action = "uppdaterad" if record else "skapad"
        if record:
            record.write(values)
        else:
            record = model.create(values)
        record.test_smtp_connection()
        if ARGS["dry_run"]:
            env.cr.rollback()
            print("RESULTAT", account, "ok - inget sparat (skulle ha blivit " + action + ")")
        else:
            env.cr.commit()
            print("RESULTAT", account, "ok - " + action)
    except Exception as error:
        env.cr.rollback()
        print("RESULTAT", account, "FEL - inget sparat:", str(error)[:200])
'@

$json = @{ source = $SourceDb; accounts = @($Accounts); dry_run = [bool]$DryRun } | ConvertTo-Json -Compress
$argumentB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))
$python = $mall.Replace('__ARGS__', $argumentB64).Replace("`r", '')
$pythonB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($python))

foreach ($databas in $TargetDb) {
    # Kontrollera att databasen finns, annars kan Odoo skapa en ny tom
    $fjarr = "docker exec $DbContainer psql -U odoo -d $databas -Atc 'select 1' >/dev/null 2>&1 || { echo 'RESULTAT databasen finns inte - FEL'; exit 0; }; " +
             "echo $pythonB64 | base64 -d | docker exec -i $Container odoo shell -c /etc/odoo/odoo.conf -d $databas --no-http --http-port=18070 --gevent-port=18073 --log-level=warn 2>&1"

    $utdata = ssh $Server $fjarr
    $svar = @($utdata | Where-Object { $_ -match '^RESULTAT' })
    if ($svar.Count -eq 0) {
        Write-Host "${databas}: inget svar. Sista raderna från servern:" -ForegroundColor Red
        $utdata | Select-Object -Last 10
        continue
    }
    foreach ($rad in $svar) {
        $farg = if ($rad -cmatch 'FEL') { 'Red' } else { 'Green' }
        Write-Host "${databas}: $($rad -replace '^RESULTAT ', '')" -ForegroundColor $farg
    }
}
