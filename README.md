# Advertise Manager

A Discord controller bot that keeps configured bot accounts connected to selected voice channels. An admin can check their status and start, stop, or restart each connection from one designated text channel.

## Setup

Install Python 3.10 or newer and the voice dependencies:

```bash
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in these settings:

| Variable | Description |
| --- | --- |
| `BOT_TOKEN` | Controller bot token |
| `ADMIN_ID` | Discord user ID allowed to send commands |
| `ALLOWED_CHANNEL_ID` | Text channel ID for commands |
| `VOICE_BOTS` | Semicolon separated `name|bot_token|voice_channel_id` entries |

For example, the format of `VOICE_BOTS` is `lobby|TOKEN_A|123456789;music|TOKEN_B|987654321`. Use bot application tokens, not user account tokens. Each configured bot must be invited to the server with permission to view and connect to its target voice channel. Enable **Message Content Intent** for the controller bot in the Discord Developer Portal so its prefix commands work.

Run:

```bash
python main.py
```

## Commands

Only `ADMIN_ID` in `ALLOWED_CHANNEL_ID` can use these commands:

| Command | Action |
| --- | --- |
| `.commands` | Show available commands |
| `.status` | Show connection state |
| `.on <name>` | Start a voice bot |
| `.off <name>` | Stop a voice bot |
| `.restart <name>` | Restart a voice bot |
| `.restart_all` | Restart all voice bots |

Voice bots start with the controller and check their target channel every 30 seconds. Changes to `.env` take effect after restarting the program. Tokens are never accepted as Discord command arguments or written to application files.

The old `config.json` is no longer used and is excluded from Git. Keep `.env` private. If a token has previously appeared in source code or messages, regenerate it before using this project.
