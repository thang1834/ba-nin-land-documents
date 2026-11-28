# Tao CSDL PostgreSQL cho may chu trung tam tren may dev (chay MOT lan; chay lai thi doi mat khau role va ghi lai file env).
#   powershell -ExecutionPolicy Bypass -File trung_tam\tao_csdl_dev.ps1 [-Cong 5432] [-PsqlExe "C:\Program Files\PostgreSQL\18\bin\psql.exe"]
# psql se hoi mat khau tai khoan "postgres" ngay trong cua so nay (khong luu, khong ghi vao dau).
# Tao role banin_dev (mat khau ngau nhien sinh tai cho; quyen CREATEDB tu 29/11/2026 - pytest chay song song tu tao banin_thu_gw0...)
# + hai CSDL banin_dev (chay thu) va banin_thu (pytest),
# ghi chuoi ket noi vao .secrets\trung_tam.env (thu muc .secrets khong vao git). docs/may-chu-trung-tam.md muc 2.
param(
    [int]$Cong = 5432,
    [string]$PsqlExe = "C:\Program Files\PostgreSQL\18\bin\psql.exe"
)
$ErrorActionPreference = 'Stop'
$goc = Split-Path -Parent $PSScriptRoot
# Chay tu worktree (.claude\worktrees\<ten>) thi ghi vao .secrets cua thu muc du an chinh - noi giu moi bi mat
$cha = Split-Path -Parent $goc
if ((Split-Path -Leaf $cha) -eq 'worktrees' -and (Split-Path -Leaf (Split-Path -Parent $cha)) -eq '.claude') {
    $goc = Split-Path -Parent (Split-Path -Parent $cha)
}
if (-not (Test-Path $PsqlExe)) { throw "Khong thay psql: $PsqlExe (dung -PsqlExe de chi duong dan)" }

$byte = New-Object byte[] 24
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($byte)
$mk = -join ($byte | ForEach-Object { $_.ToString('x2') })

$sql = @"
DO `$`$BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'banin_dev') THEN
    CREATE ROLE banin_dev LOGIN PASSWORD '$mk';
  ELSE
    ALTER ROLE banin_dev LOGIN PASSWORD '$mk';
  END IF;
END`$`$;
ALTER ROLE banin_dev CREATEDB;
SELECT 'CREATE DATABASE banin_dev OWNER banin_dev ENCODING ''UTF8''' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'banin_dev')\gexec
SELECT 'CREATE DATABASE banin_thu OWNER banin_dev ENCODING ''UTF8''' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'banin_thu')\gexec
"@
$tam = Join-Path $env:TEMP ("banin_tao_csdl_" + [guid]::NewGuid().ToString('N') + ".sql")
[IO.File]::WriteAllText($tam, $sql, (New-Object Text.UTF8Encoding $false))
try {
    Write-Host "Nhap mat khau tai khoan postgres khi psql hoi:"
    & $PsqlExe -h 127.0.0.1 -p $Cong -U postgres -d postgres -v ON_ERROR_STOP=1 -q -f $tam
    if ($LASTEXITCODE -ne 0) { throw "psql bao loi (ma $LASTEXITCODE) - chua ghi file env" }
} finally {
    Remove-Item -Force $tam -ErrorAction SilentlyContinue
}

$bi_mat = Join-Path $goc '.secrets'
New-Item -ItemType Directory -Force $bi_mat | Out-Null
$env_file = Join-Path $bi_mat 'trung_tam.env'
$noi_dung = @"
# May chu trung tam - CSDL dev (tao boi trung_tam/tao_csdl_dev.ps1 luc $(Get-Date -Format 'yyyy-MM-dd HH:mm'))
TRUNG_TAM_DB_URL=postgresql+psycopg://banin_dev:$mk@127.0.0.1:$Cong/banin_dev
TRUNG_TAM_DB_THU=postgresql+psycopg://banin_dev:$mk@127.0.0.1:$Cong/banin_thu
"@
[IO.File]::WriteAllText($env_file, $noi_dung + "`n", (New-Object Text.UTF8Encoding $false))
Write-Host "Xong: role banin_dev, CSDL banin_dev + banin_thu; chuoi ket noi ghi o $env_file"
