
import asyncio
import datetime
import os
import socket
import ssl
from typing import Any

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands


TOKEN = os.environ["DISCORD_TOKEN"]
PHONE_API_KEY = os.environ.get("PHONE_API_KEY")
HIBP_API_KEY = os.environ.get("HIBP_API_KEY")


class OSINTBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self) -> None:
        await self.tree.sync()
        print("[+] command tree synced")


bot = OSINTBot()


async def fetch_json(
    session: aiohttp.ClientSession,
    url: str,
    *,
    params: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    timeout = aiohttp.ClientTimeout(total=10)

    async with session.get(
        url,
        params=params,
        headers=headers,
        timeout=timeout,
    ) as response:
        return await response.json(content_type=None)


@bot.event
async def on_ready() -> None:
    print(f"[+] logged in as {bot.user}")


@bot.tree.command(name="help", description="List all available OSINT commands")
async def help_command(interaction: discord.Interaction) -> None:
    commands = [
        ("ipinfo", "IP location, ISP, and proxy information"),
        ("geoip", "Coordinates, city, country, and timezone"),
        ("asn", "ASN and network information"),
        ("reverseip", "Find domains hosted on an IP"),
        ("portscan", "Check a small set of authorized common ports"),
        ("whois", "Domain WHOIS lookup"),
        ("domainip", "Resolve a domain to IP addresses"),
        ("dnsrecords", "A, MX, TXT, NS, and CNAME records"),
        ("sslinfo", "SSL certificate details"),
        ("headers", "HTTP response headers"),
        ("subdomains", "Enumerate publicly visible subdomains"),
        ("usernamesearch", "Check username availability across platforms"),
        ("phonelookup", "Carrier and number-type lookup"),
        ("emailcheck", "Check HIBP breach results"),
        ("pastebin", "Search Pastebin for public leaks"),
        ("sociallinks", "Build social-media profile URLs"),
        ("userinfo", "Discord user information"),
        ("serverinfo", "Discord server information"),
Use Control + Shift + m to toggle the tab key moving focus. Alternatively, use esc then tab to move to the next interactive element on the page.
