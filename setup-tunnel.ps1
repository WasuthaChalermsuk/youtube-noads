# Setup Cloudflare Tunnel for youtube-noads
# Requires: cloudflared installed (https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)

Write-Host "=== Cloudflare Tunnel Setup for youtube-noads ===" -ForegroundColor Cyan

# Check if cloudflared is installed
if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) {
    Write-Host "cloudflared not found. Installing via winget..." -ForegroundColor Yellow
    winget install Cloudflare.cloudflared
    Write-Host "Please restart PowerShell after installation, then run this script again." -ForegroundColor Yellow
    exit
}

Write-Host "cloudflared found!" -ForegroundColor Green

# Login to Cloudflare (opens browser)
Write-Host "`nStep 1: Login to Cloudflare (browser will open)..." -ForegroundColor Cyan
cloudflared tunnel login

# Create tunnel
Write-Host "`nStep 2: Creating tunnel 'youtube-noads'..." -ForegroundColor Cyan
$tunnelName = "youtube-noads"
cloudflared tunnel create $tunnelName

# Get tunnel ID
$tunnelId = (cloudflared tunnel list | Select-String $tunnelName | ForEach-Object { ($_ -split '\s+')[2] })
Write-Host "Tunnel ID: $tunnelId" -ForegroundColor Green

# Create config file
$configDir = "$env:USERPROFILE\.cloudflared"
$configFile = "$configDir\config.yml"

Write-Host "`nStep 3: Creating config at $configFile..." -ForegroundColor Cyan
@"
tunnel: $tunnelId
credentials-file: $configDir\$tunnelId.json

ingress:
  - hostname: noads.yourdomain.com
    service: http://localhost:8765
  - service: http_status:404
"@ | Out-File -FilePath $configFile -Encoding UTF8

Write-Host "Config created!" -ForegroundColor Green
Write-Host "`nIMPORTANT: Edit $configFile and replace 'noads.yourdomain.com' with your actual domain" -ForegroundColor Yellow
Write-Host "You need a domain managed by Cloudflare DNS" -ForegroundColor Yellow

# DNS route
Write-Host "`nStep 4: Setting up DNS route..." -ForegroundColor Cyan
Write-Host "Run this command after editing config:" -ForegroundColor Yellow
Write-Host "  cloudflared tunnel route dns $tunnelId noads.yourdomain.com" -ForegroundColor White

# Run tunnel
Write-Host "`nStep 5: Starting tunnel..." -ForegroundColor Cyan
Write-Host "Run: cloudflared tunnel run $tunnelName" -ForegroundColor White
Write-Host "Or install as service: cloudflared service install" -ForegroundColor White

Write-Host "`n=== Setup Complete ===" -ForegroundColor Green
