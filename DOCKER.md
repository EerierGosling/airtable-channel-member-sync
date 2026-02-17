# Docker Setup Guide

## Quick Start

1. **Make sure your `.env` file is configured** with all required tokens
2. **Build and run:**
   ```bash
   docker-compose up -d
   ```
3. **Check logs:**
   ```bash
   docker-compose logs -f
   ```
4. **Stop the bot:**
   ```bash
   docker-compose down
   ```

## Docker Commands

### Build the image
```bash
docker-compose build
```

### Run in foreground (see logs immediately)
```bash
docker-compose up
```

### Run in background (detached mode)
```bash
docker-compose up -d
```

### View logs
```bash
# Follow logs in real-time
docker-compose logs -f

# View last 100 lines
docker-compose logs --tail=100

# View logs from specific time
docker-compose logs --since 30m
```

### Restart the bot
```bash
docker-compose restart
```

### Stop and remove container
```bash
docker-compose down
```

### Rebuild and restart (after code changes)
```bash
docker-compose up -d --build
```

## Running Manual Checks

To run a one-time check instead of continuous mode:

```bash
docker-compose run --rm slack-bot python app.py --manual
```

Or update `docker-compose.yml` and uncomment the command line:
```yaml
command: python app.py --manual
```

## Environment Variables

The container reads from your `.env` file. Make sure it contains:

```bash
SLACK_BOT_TOKEN=xoxb-...
SLACK_APP_TOKEN=xapp-...
SLACK_CHANNEL_ID=C...
ADMIN_USER_ID=U...
AIRTABLE_API_KEY=key...
AIRTABLE_BASE_ID=app...
AIRTABLE_TABLE_NAME=...
AIRTABLE_SLACK_ID_COLUMN=Slack ID
```

## Production Deployment

### Using Docker Compose on a server

1. Copy files to your server:
   ```bash
   scp -r . user@server:/path/to/slack-bot/
   ```

2. SSH into server and start:
   ```bash
   cd /path/to/slack-bot
   docker-compose up -d
   ```

3. Set up auto-restart on server reboot:
   ```bash
   # The restart: unless-stopped in docker-compose.yml handles this
   # Docker daemon should be set to start on boot
   sudo systemctl enable docker
   ```

### Using just Docker (without compose)

```bash
# Build
docker build -t slack-attendee-syncer .

# Run
docker run -d \
  --name slack-bot \
  --env-file .env \
  --restart unless-stopped \
  slack-attendee-syncer
```

## Troubleshooting

### Container keeps restarting
```bash
# Check logs for errors
docker-compose logs

# Common issues:
# - Missing environment variables in .env
# - Invalid tokens
# - Network connectivity issues
```

### Update after code changes
```bash
# Rebuild and restart
docker-compose up -d --build
```

### Enter the container for debugging
```bash
docker-compose exec slack-bot /bin/sh
```

### Remove everything and start fresh
```bash
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

## Scheduled Checks with Docker

If you want to run checks on a schedule instead of Socket Mode:

### Option 1: Cron on host machine
```bash
# Add to crontab (crontab -e)
0 9 * * * docker-compose -f /path/to/docker-compose.yml run --rm slack-bot python app.py --manual
```

### Option 2: Create a cron container
Create `docker-compose.cron.yml`:
```yaml
version: '3.8'

services:
  slack-bot-cron:
    build: .
    container_name: slack-attendee-syncer-cron
    restart: unless-stopped
    env_file:
      - .env
    entrypoint: ["/bin/sh", "-c"]
    command:
      - |
        echo "0 9 * * * python /app/app.py --manual" | crontab -
        crond -f -l 2
```

Run with:
```bash
docker-compose -f docker-compose.cron.yml up -d
```

## Resource Limits

To limit CPU and memory usage, add to `docker-compose.yml`:

```yaml
services:
  slack-bot:
    # ... existing config ...
    deploy:
      resources:
        limits:
          cpus: '0.5'
          memory: 256M
        reservations:
          cpus: '0.25'
          memory: 128M
```

## Health Checks

Add health check to `docker-compose.yml`:

```yaml
services:
  slack-bot:
    # ... existing config ...
    healthcheck:
      test: ["CMD", "python", "-c", "import sys; sys.exit(0)"]
      interval: 1m
      timeout: 10s
      retries: 3
      start_period: 10s
```
