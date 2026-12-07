param([int]$Port = 3000)
# Stop whatever is listening on $Port. Never fails (used by the Makefile),
# so `make run` / `make clean` work even when nothing is running.
Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
exit 0
