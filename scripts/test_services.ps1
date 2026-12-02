Write-Host "Checking main API..."
Invoke-RestMethod http://localhost:8000/health
Write-Host "Checking separate A2A service..."
Invoke-RestMethod http://localhost:8100/health
Write-Host "Agent card..."
Invoke-RestMethod http://localhost:8100/.well-known/agent.json | ConvertTo-Json -Depth 5
