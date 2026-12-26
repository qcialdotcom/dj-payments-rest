# Use Tunnel

> Note: Most Providers webhooks require a public URL to send the webhook payload. If you are running the server locally, you can use a tunnel to expose your local server to the internet.

## Start the tunnel

### Terminal 1

```bash
uv run src/manage.py runserver
```

### Terminal 2 (starts the tunnel and prints your webhook link)

```bash
mkdir -p docker/cloudflare && chmod 777 docker/cloudflare && rm -f docker/cloudflare/tunnel.log
docker compose -f docker/docker-compose.tunnel.yml up -d --force-recreate
sleep 10
echo "$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' docker/cloudflare/tunnel.log | tail -1)/razorpay/random_string/webhook/"
```

## Stop the tunnel

### Terminal 2

```bash
docker compose -f docker/docker-compose.tunnel.yml down
```

### Terminal 1

Press `Ctrl+C` to stop the Django server.
