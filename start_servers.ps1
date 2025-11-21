# Start All Servers Script
# Save as: start_servers.ps1

Write-Host "Starting All Servers..." -ForegroundColor Green

# 1. Main Server (port 8000)
Write-Host "1. Starting Main Server on port 8000..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "python manage.py runserver 127.0.0.1:8000"

Start-Sleep -Seconds 3

# 2. Worker Server 1 (port 8001)
Write-Host "2. Starting Worker Server 1 on port 8001..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:SERVER_PORT='8001'; python manage.py runserver 127.0.0.1:8001"

# 3. Worker Server 2 (port 8002)
Write-Host "3. Starting Worker Server 2 on port 8002..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:SERVER_PORT='8002'; python manage.py runserver 127.0.0.1:8002"

Start-Sleep -Seconds 5

# 4. Task Processor 1
Write-Host "4. Starting Task Processor 1..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:SERVER_PORT='8001'; python manage.py process_tasks"

# 5. Task Processor 2
Write-Host "5. Starting Task Processor 2..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:SERVER_PORT='8002'; python manage.py process_tasks"

Start-Sleep -Seconds 2

Write-Host "`nAll servers started successfully!" -ForegroundColor Green
Write-Host "Frontend: http://localhost:8000/" -ForegroundColor Yellow
Write-Host "Check the opened terminal windows for logs." -ForegroundColor Yellow