# Runbook: 72 hours on one box, free

Scoring days are 10, 11 and 12 December 2026 (UTC), which is 10 Dec 05:30 IST to 13 Dec 05:29
IST. Each day needs 24 hourly returns, so the bot has to be up for every hour of every day.

## Once, before 10 December

1. In the FairVenue Arena, open the **Hackathon** tab and choose **Create API key & download
   JSON**. Save the file as `bot-key.json` in a folder outside this repository and run
   `chmod 600 bot-key.json`.
2. Copy the public installation pins next to it and check the hash:

   ```bash
   cp <agent-kit>/experimental/native-testnet/fairvenue_schema6/deployments/arbitrum-sepolia-ts2.json installation.json
   sha256sum installation.json   # ba25da81e3ebc9f6679a184993dbc4a64fd089684f54e174e8ad654b725232d4
   ```

3. Copy `config.example.toml`, point `bot_key_path` at the key, then:

   ```bash
   fairquote check -c fairquote.toml          # key present and private, market readable
   fairquote paper -c fairquote.toml --steps 40
   ```

4. A short live test before the scoring days (trades before them also break ties):

   ```bash
   timeout 600 fairquote live -c fairquote.toml --i-understand-this-signs-orders
   fairquote report -c fairquote.toml
   ```

## Start for the event (any time on 9 December)

```bash
setsid nohup ops/watchdog.sh live fairquote.toml >/dev/null 2>&1 &
ops/status.sh live <state_dir>
```

## What keeps it up

| Failure | What catches it |
| --- | --- |
| Python crash | watchdog restarts within 30 s |
| Hung loop (journal quiet 5 min) | watchdog sends SIGTERM, then SIGKILL, then restarts |
| Bot dead with orders resting | the venue's dead man's switch cancels them within 90 s |
| Venue maintenance (about 20 min) | engine stops signing, backs off read-only with jitter, resumes on open admission |
| Lost reply to a signed order | `recover_original()` resolves it before anything else; never resent |
| Restart mid-day | start-of-day equity and the halt flag are kept in `state_dir` |
| Whole machine restarted | an hourly scheduled check runs `ops/status.sh` and starts the watchdog if it is down |

## Stop

```bash
ops/stop.sh live <state_dir>   # watchdog first, then SIGTERM so the bot cancels its orders
```
