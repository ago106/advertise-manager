import asyncio
from dataclasses import dataclass
from pathlib import Path

import discord
from discord.ext import commands, tasks


ENV_FILE = Path(__file__).with_name(".env")


def load_env():
    if not ENV_FILE.exists():
        raise ValueError("Create .env from .env.example before starting the bot")
    values = {}
    for number, raw_line in enumerate(ENV_FILE.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or not key.strip():
            raise ValueError(f".env:{number}: invalid setting")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass(frozen=True)
class VoiceBotConfig:
    name: str
    token: str
    channel_id: int


def load_config():
    values = load_env()
    required = ("BOT_TOKEN", "ADMIN_ID", "ALLOWED_CHANNEL_ID", "VOICE_BOTS")
    missing = [key for key in required if not values.get(key)]
    if missing:
        raise ValueError("Missing .env settings: " + ", ".join(missing))
    try:
        admin_id = int(values["ADMIN_ID"])
        allowed_channel_id = int(values["ALLOWED_CHANNEL_ID"])
        voice_bots = []
        for entry in values["VOICE_BOTS"].split(";"):
            name, token, channel_id = (part.strip() for part in entry.split("|"))
            if not name or not token:
                raise ValueError("Empty voice bot name or token")
            voice_bots.append(VoiceBotConfig(name, token, int(channel_id)))
    except (ValueError, TypeError) as error:
        raise ValueError("Invalid ID or VOICE_BOTS format in .env") from error
    if not voice_bots or len({item.name for item in voice_bots}) != len(voice_bots):
        raise ValueError("VOICE_BOTS must contain unique names")
    if any(item.channel_id <= 0 for item in voice_bots) or admin_id <= 0 or allowed_channel_id <= 0:
        raise ValueError("Discord IDs must be positive integers")
    return values["BOT_TOKEN"], admin_id, allowed_channel_id, voice_bots


class VoiceBot(discord.Client):
    def __init__(self, config):
        intents = discord.Intents.none()
        intents.guilds = True
        intents.voice_states = True
        super().__init__(intents=intents)
        self.config = config

    async def setup_hook(self):
        self.keep_connected.start()

    async def on_ready(self):
        print(f"Voice bot {self.config.name} connected as {self.user}")

    @tasks.loop(seconds=30)
    async def keep_connected(self):
        channel = self.get_channel(self.config.channel_id)
        if not isinstance(channel, discord.VoiceChannel):
            print(f"Voice bot {self.config.name}: channel not found")
            return
        current = discord.utils.get(self.voice_clients, guild=channel.guild)
        if current and current.is_connected() and current.channel == channel:
            return
        try:
            if current:
                await current.disconnect(force=True)
            await channel.connect(reconnect=True)
            print(f"Voice bot {self.config.name}: joined {channel.name}")
        except (discord.DiscordException, asyncio.TimeoutError) as error:
            print(f"Voice bot {self.config.name}: connection failed ({type(error).__name__})")

    @keep_connected.before_loop
    async def before_keep_connected(self):
        await self.wait_until_ready()

    async def close(self):
        self.keep_connected.cancel()
        await super().close()


class VoiceManager:
    def __init__(self, configs):
        self.configs = {config.name: config for config in configs}
        self.clients = {}
        self.running = {}

    async def start(self, name):
        if name in self.clients:
            return
        client = VoiceBot(self.configs[name])
        self.clients[name] = client
        self.running[name] = asyncio.create_task(self.run_client(name, client))

    async def run_client(self, name, client):
        try:
            await client.start(self.configs[name].token)
        except (discord.DiscordException, OSError) as error:
            print(f"Voice bot {name}: startup failed ({type(error).__name__})")
        finally:
            await client.close()
            if self.clients.get(name) is client:
                self.clients.pop(name, None)
                self.running.pop(name, None)

    async def stop(self, name):
        client = self.clients.get(name)
        if not client:
            return
        await client.close()
        running = self.running.get(name)
        if running:
            running.cancel()
            await asyncio.gather(running, return_exceptions=True)
        self.clients.pop(name, None)
        self.running.pop(name, None)

    async def restart(self, name):
        await self.stop(name)
        await self.start(name)


def create_controller(admin_id, allowed_channel_id, manager):
    intents = discord.Intents.default()
    intents.message_content = True
    bot = commands.Bot(command_prefix=".", intents=intents, help_command=None)
    initialized = False

    def is_admin(ctx):
        return ctx.author.id == admin_id and ctx.channel.id == allowed_channel_id

    @bot.event
    async def on_ready():
        nonlocal initialized
        if initialized:
            return
        initialized = True
        for name in manager.configs:
            await manager.start(name)
        print(f"Controller connected as {bot.user}")

    @bot.command(name="commands")
    @commands.check(is_admin)
    async def commands_list(ctx):
        await ctx.send("Commands: `.status`, `.on <name>`, `.off <name>`, `.restart <name>`, `.restart_all`, `.commands`")

    @bot.command(name="status")
    @commands.check(is_admin)
    async def status(ctx):
        lines = []
        for name, config in manager.configs.items():
            client = manager.clients.get(name)
            connected = bool(client and any(voice.is_connected() for voice in client.voice_clients))
            state = "in voice" if connected else "running" if client else "stopped"
            lines.append(f"{name}: {state} (channel {config.channel_id})")
        await ctx.send("\n".join(lines))

    @bot.command(name="on")
    @commands.check(is_admin)
    async def turn_on(ctx, name: str):
        if name not in manager.configs:
            await ctx.send("Unknown voice bot")
            return
        await manager.start(name)
        await ctx.send(f"Started {name}")

    @bot.command(name="off")
    @commands.check(is_admin)
    async def turn_off(ctx, name: str):
        if name not in manager.configs:
            await ctx.send("Unknown voice bot")
            return
        await manager.stop(name)
        await ctx.send(f"Stopped {name}")

    @bot.command(name="restart")
    @commands.check(is_admin)
    async def restart(ctx, name: str):
        if name not in manager.configs:
            await ctx.send("Unknown voice bot")
            return
        await manager.restart(name)
        await ctx.send(f"Restarted {name}")

    @bot.command(name="restart_all")
    @commands.check(is_admin)
    async def restart_all(ctx):
        for name in manager.configs:
            await manager.restart(name)
        await ctx.send("Restarted all voice bots")

    @bot.event
    async def on_command_error(ctx, error):
        if isinstance(error, commands.CheckFailure):
            return
        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send("Missing bot name. Use `.commands` for syntax.")
            return
        await ctx.send(f"Command failed: {type(error).__name__}")

    return bot


def main():
    token, admin_id, allowed_channel_id, configs = load_config()
    controller = create_controller(admin_id, allowed_channel_id, VoiceManager(configs))
    controller.run(token)


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        print(error)
