# Tạo .env (khóa ngẫu nhiên) nếu chưa có rồi khởi động. Chạy lại an toàn.
Set-Location $PSScriptRoot
function New-Secret { -join ((48..57 + 97..122) * 4 | Get-Random -Count 32 | ForEach-Object { [char]$_ }) }
if (-not (Test-Path .env)) {
    $password = (New-Secret).Substring(0, 12)
    $text = [IO.File]::ReadAllText("$PSScriptRoot\.env.example")
    $text = $text -replace 'API_KEY=change-me', "API_KEY=$(New-Secret)" -replace '(?m)^DASHBOARD_PASSWORD=', "DASHBOARD_PASSWORD=$password"
    [IO.File]::WriteAllText("$PSScriptRoot\.env", $text)
    Write-Host "Mật khẩu dashboard: $password"
}
docker compose up -d --build
Write-Host "Dashboard: http://127.0.0.1:8010"
