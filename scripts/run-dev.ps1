param(
  [switch]$Dns,
  [int]$DnsPort = 5353
)

$backend = Join-Path $PSScriptRoot "..\backend"
Push-Location $backend
try {
  if ($Dns) {
    python dns_proxy.py --listen 0.0.0.0 --port $DnsPort
  } else {
    python app.py
  }
} finally {
  Pop-Location
}
