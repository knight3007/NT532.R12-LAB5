# Mo cong 8000 cho Pi goi server Flask tren laptop. Chay bang PowerShell quyen Administrator.
#   Mo:       powershell -ExecutionPolicy Bypass -File scripts\open_firewall.ps1 -PiIp 172.31.10.183
#   Hoan tac: powershell -ExecutionPolicy Bypass -File scripts\open_firewall.ps1 -Undo
# Chi mo cong 8000 cho dung IP cua Pi. Pi doi IP (DHCP) thi chay lai voi -PiIp moi.
# Script chi dung luat co ten "Lab5 Flask 8000" va cac luat Block cua python.exe; khong tat tuong lua.
# Tat luat Block cua python khong mo them gi: mac dinh Windows da chan moi ket noi vao,
# sau do chi con luat "8000 tu IP Pi" cho qua.
param([string]$PiIp = "172.31.10.183", [switch]$Undo)

$ErrorActionPreference = "Stop"
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host "Can chay bang PowerShell 'Run as administrator'." -ForegroundColor Red
    exit 1
}

$name = "Lab5 Flask 8000"
$marker = "Lab5: tat tam de Pi goi cong 8000"  # Ghi vao Description de -Undo biet luat nao do script tat

# Luat Block cho chuong trinh python (moi ban Python/Anaconda co luat rieng)
$pythonBlocks = Get-NetFirewallRule -Direction Inbound -Action Block | Where-Object {
    ($_ | Get-NetFirewallApplicationFilter).Program -match 'python(w)?\.exe$'
}

if ($Undo) {
    Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    $pythonBlocks | Where-Object Description -eq $marker | ForEach-Object {
        Set-NetFirewallRule -Name $_.Name -Enabled True -Description ""
        Write-Host "Bat lai: $($_.DisplayName) [$($_.Profile)]"
    }
    Write-Host "Da hoan tac." -ForegroundColor Green
    exit 0
}

# 1. Luat cho phep TCP 8000, chi tu IP cua Pi, tren moi loai mang
$rule = Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue
if ($rule) {
    $rule | Set-NetFirewallRule -Enabled True -Action Allow -Direction Inbound -Profile Any
    $rule | Get-NetFirewallPortFilter | Set-NetFirewallPortFilter -Protocol TCP -LocalPort 8000
    $rule | Get-NetFirewallAddressFilter | Set-NetFirewallAddressFilter -RemoteAddress $PiIp
    Write-Host "Da co luat '$name', da cap nhat: TCP 8000 tu $PiIp."
} else {
    New-NetFirewallRule -DisplayName $name -Direction Inbound -Protocol TCP -LocalPort 8000 `
        -RemoteAddress $PiIp -Action Allow -Profile Any | Out-Null
    Write-Host "Da tao luat '$name': TCP 8000 tu $PiIp."
}

# 2. Luat Block thang luat Allow, nen tat cac luat Block cua python.exe dang bat
$active = $pythonBlocks | Where-Object Enabled -eq True
foreach ($r in $active) {
    Set-NetFirewallRule -Name $r.Name -Enabled False -Description $marker
    Write-Host "Tat luat chan: $($r.DisplayName) [$($r.Profile)] $(($r | Get-NetFirewallApplicationFilter).Program)"
}
if (-not $active) { Write-Host "Khong con luat chan python nao dang bat." }

# 3. In trang thai de doi chieu
Write-Host ""
Get-NetFirewallRule -DisplayName $name | Format-Table DisplayName, Enabled, Action, Profile -AutoSize
Write-Host "Chi nhan tu: $((Get-NetFirewallRule -DisplayName $name | Get-NetFirewallAddressFilter).RemoteAddress)"
$left = Get-NetFirewallRule -Direction Inbound -Action Block -Enabled True | Where-Object {
    ($_ | Get-NetFirewallPortFilter).LocalPort -contains '8000' -or ($_ | Get-NetFirewallApplicationFilter).Program -match 'python'
}
if ($left) {
    Write-Host "Van con luat chan lien quan:" -ForegroundColor Yellow
    $left | Format-Table DisplayName, Profile -AutoSize
} else {
    Write-Host "Xong: cong 8000 da mo cho $PiIp, khong con luat chan python/8000." -ForegroundColor Green
}
Get-NetConnectionProfile | Format-Table Name, NetworkCategory -AutoSize
