# AI Employee Scheduler Setup

## Quick Start

### Run Manually
```bash
# Single run
python scripts/run_ai_employee.py --mode once

# Continuous mode (5 minutes)
python scripts/run_ai_employee.py --mode continuous --interval 300

# Verbose mode
python scripts/run_ai_employee.py --mode once --verbose
```

---

## Linux / macOS - Cron Job Setup

### Step 1: Open Terminal

### Step 2: Edit Crontab
```bash
crontab -e
```

### Step 3: Add Cron Entry

**Option A: Every 5 minutes**
```cron
*/5 * * * * cd /path/to/Personal-AI-Employee && /usr/bin/python3 scripts/run_ai_employee.py --mode once >> Logs/cron.log 2>&1
```

**Option B: Every hour**
```cron
0 * * * * cd /path/to/Personal-AI-Employee && /usr/bin/python3 scripts/run_ai_employee.py --mode once >> Logs/cron.log 2>&1
```

**Option C: Specific times (e.g., 9 AM and 5 PM)**
```cron
0 9,17 * * * cd /path/to/Personal-AI-Employee && /usr/bin/python3 scripts/run_ai_employee.py --mode once >> Logs/cron.log 2>&1
```

### Step 4: Replace Path
Replace `/path/to/Personal-AI-Employee` with your actual path:
```bash
pwd  # Run this to get your current path
```

### Verify Cron is Running
```bash
crontab -l  # List your cron jobs
```

### View Cron Logs
```bash
tail -f AI_Employee_Vault/Logs/cron.log
```

---

## Windows - Task Scheduler Setup

### Method 1: Task Scheduler (GUI)

1. **Open Task Scheduler**
   - Press `Win + R`, type `taskschd.msc`, press Enter

2. **Create Basic Task**
   - Click "Create Basic Task..." in right panel
   - Name: `AI_Employee_Scheduler`
   - Description: `AI Employee task processing`
   - Click Next

3. **Set Trigger**
   - Choose: "Daily" or "When the computer starts"
   - Click Next

4. **Set Action**
   - Choose: "Start a program"
   - Click Next

5. **Configure Program**
   - Program/script:
     ```
     python
     ```
   - Add arguments (optional):
     ```
     "C:\path\to\Personal-AI-Employee\scripts\run_ai_employee.py" --mode once
     ```
   - Start in:
     ```
     C:\path\to\Personal-AI-Employee
     ```

6. **Finish**
   - Click Finish

### Method 2: Command Line (PowerShell)

```powershell
# Open PowerShell as Administrator

# Create scheduled task (runs every 5 minutes)
$action = New-ScheduledTaskAction -Execute "python" -Argument "C:\path\to\Personal-AI-Employee\scripts\run_ai_employee.py --mode once" -WorkingDirectory "C:\path\to\Personal-AI-Employee"

$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration ([TimeSpan]::MaxValue)

Register-ScheduledTask -Action $action -Trigger $trigger -TaskName "AI_Employee_Scheduler" -Description "AI Employee task processing" -RunLevel Limited
```

### Method 3: Windows Service (Always Running)

```powershell
# For 24/7 running with recovery options
$action = New-ScheduledTaskAction -Execute "python" -Argument "C:\path\to\Personal-AI-Employee\scripts\run_ai_employee.py --mode continuous --interval 300" -WorkingDirectory "C:\path\to\Personal-AI-Employee"

$trigger = New-ScheduledTaskTrigger -AtStartup

$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RunOnlyIfNetworkAvailable:$false

Register-ScheduledTask -Action $action -Trigger $trigger -Settings $settings -TaskName "AI_Employee_Scheduler" -Description "AI Employee continuous task processing"
```

### Check Task Status
```powershell
# View scheduled tasks
Get-ScheduledTask | Where-Object {$_.TaskName -like "*AI_Employee*"}

# View last run result
Get-ScheduledTaskInfo -TaskName "AI_Employee_Scheduler"

# Manually run task
Start-ScheduledTask -TaskName "AI_Employee_Scheduler"

# Stop task
Stop-ScheduledTask -TaskName "AI_Employee_Scheduler"
```

---

## Docker (Alternative)

### Dockerfile
```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install -r requirements.txt

# Copy project
COPY . .

# Run scheduler
CMD ["python", "scripts/run_ai_employee.py", "--mode", "continuous", "--interval", "300"]
```

### Docker Compose
```yaml
version: '3.8'

services:
  ai-employee:
    build: .
    volumes:
      - ./AI_Employee_Vault:/app/AI_Employee_Vault
      - ./.env:/app/.env
    environment:
      - TZ=UTC
    restart: unless-stopped
```

---

## Troubleshooting

### Cron Issues
```bash
# Check if cron is running
systemctl status cron

# View system logs
tail -f /var/log/syslog

# Test Python path
which python3
```

### Windows Issues
```powershell
# Check Python is in PATH
python --version

# Run manually to see errors
python scripts/run_ai_employee.py --verbose

# Check task scheduler logs
Get-WinEvent -FilterHashtable @{LogName="Microsoft-Windows-TaskScheduler/Operational"} -MaxEvents 10
```

### Common Errors

| Error | Solution |
|-------|----------|
| `Vault not found` | Run `python setup_check.py --fix` |
| `Module not found` | Run `pip install -r requirements.txt` |
| `Permission denied` | Check file permissions |
| `Cron not running` | `systemctl enable cron` |

---

## Best Practices

1. **Use Dry-Run First**: Test with `DRY_RUN=true` in .env
2. **Monitor Logs**: Check `Logs/scheduler_*.log` regularly
3. **Set Appropriate Interval**: 5 minutes is good for most use cases
4. **Resource Management**: Stop scheduler when not needed
5. **Backup**: Regularly backup your vault
