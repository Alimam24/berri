# Prints this laptop's address on the Wi-Fi / LAN (the network that has a router).
$cfg = Get-NetIPConfiguration |
  Where-Object { $_.IPv4DefaultGateway -ne $null -and $_.NetAdapter.Status -eq 'Up' } |
  Select-Object -First 1
if ($cfg) {
  $cfg.IPv4Address | Select-Object -First 1 -ExpandProperty IPAddress
} else {
  '127.0.0.1'
}
