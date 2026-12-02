"""A privacy-conscious Discord bot for passive, public-source OSINT.

This bot only queries public IP metadata, DNS-over-HTTPS, and public RDAP records.
It does not perform raids, account/member lookups, breach searches, port scans,
subdomain enumeration, or other bulk/active discovery.
"""

import ipaddress
import os
import re
from urllib.parse import quote

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

TOKEN = os.environ.get("DISCORD_TOKEN")
HTTP_TIMEOUT = aiohttp.ClientTimeout(total=10)
DOMAIN_RE = re.compile(r"(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}\Z")
DNS_TYPES = ("A", "AAAA", "CNAME", "MX", "NS", "TXT")


class OSINTBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(command_prefix="!", intents=discord.Intents.none())
        self.http: aiohttp.ClientSession | None = None

    async def setup_hook(self) -> None:
        self.http = aiohttp.ClientSession(timeout=HTTP_TIMEOUT)
        await self.tree.sync()
        print("[+] OSINT command tree synced")

    async def close(self) -> None:
        if self.http is not None:
            await self.http.close()
        await super().close()


bot = OSINTBot()


def clean_domain(value: str) -> str:
    """Normalize and validate a public DNS name (not a URL or IP literal)."""
    value = value.strip().rstrip(".")
    try:
        domain = value.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError("Please enter a valid domain name.") from exc
    if not DOMAIN_RE.fullmatch(domain):
        raise ValueError("Enter a domain such as `example.com` (not a URL or IP address).")
    return domain


def clean_public_ip(value: str) -> str:
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError as exc:
        raise ValueError("Enter a valid IPv4 or IPv6 address.") from exc
    if not address.is_global:
        raise ValueError("For privacy and safety, lookups are limited to globally routable IP addresses.")
    return str(address)


async def get_json(url: str, *, params: dict[str, str] | None = None) -> dict:
    if bot.http is None:
        raise RuntimeError("The HTTP client is not ready yet.")
    async with bot.http.get(url, params=params) as response:
        if response.status != 200:
            raise RuntimeError(f"Lookup provider returned HTTP {response.status}.")
        result = await response.json(content_type=None)
        if not isinstance(result, dict):
            raise RuntimeError("Lookup provider returned an unexpected response.")
        return result


def make_embed(title: str) -> discord.Embed:
    return discord.Embed(title=title, color=discord.Color.blurple())


def field_value(value: object, limit: int = 1000) -> str:
    text = str(value).strip()
    return (text[: limit - 1] + "…") if len(text) > limit else (text or "Not reported")


@bot.event
async def on_ready() -> None:
    print(f"[+] Logged in as {bot.user}")


@bot.tree.command(name="help", description="Show the bot's passive OSINT commands")
async def help_command(interaction: discord.Interaction) -> None:
    embed = make_embed("Public-source OSINT")
    embed.description = (
        "Lookups are limited to public infrastructure data. Results may be incomplete "
        "or approximate. Use these commands only for lawful, authorized research."
    )
    embed.add_field(name="/ipinfo", value="Public registration, location, and network metadata for a public IP.", inline=False)
    embed.add_field(name="/domainip", value="Resolve a domain using public DNS-over-HTTPS.", inline=False)
    embed.add_field(name="/dns", value="Query one public DNS record type (A, AAAA, CNAME, MX, NS, or TXT).", inline=False)
    embed.add_field(name="/whois", value="Retrieve public domain registration data through RDAP.", inline=False)
    embed.set_footer(text="No raids, personal-data lookups, breach searches, port scans, or bulk enumeration.")
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="ipinfo", description="Look up public metadata for a globally routable IP")
@app_commands.describe(ip="Public IPv4 or IPv6 address")
async def ipinfo(interaction: discord.Interaction, ip: str) -> None:
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        address = clean_public_ip(ip)
        data = await get_json(f"https://ipwho.is/{quote(address, safe=':')}")
        if data.get("success") is False:
            raise ValueError(data.get("message", "No public metadata was found."))
        connection = data.get("connection") or {}
        timezone = data.get("timezone") or {}
        embed = make_embed(f"Public IP information: {address}")
        embed.add_field(name="Country", value=field_value(data.get("country")), inline=True)
        embed.add_field(name="Region", value=field_value(data.get("region")), inline=True)
        embed.add_field(name="City", value=field_value(data.get("city")), inline=True)
        embed.add_field(name="Coordinates", value=field_value(f"{data.get('latitude', '?')}, {data.get('longitude', '?')}"), inline=True)
        embed.add_field(name="Organization / ISP", value=field_value(connection.get("org") or connection.get("isp")), inline=True)
        embed.add_field(name="ASN", value=field_value(connection.get("asn")), inline=True)
        embed.add_field(name="Timezone", value=field_value(timezone.get("id")), inline=True)
        embed.set_footer(text="IP geolocation is approximate and does not identify a person or precise address.")
        await interaction.followup.send(embed=embed, ephemeral=True)
    except (ValueError, RuntimeError, aiohttp.ClientError, TimeoutError) as exc:
        await interaction.followup.send(f"Lookup failed: {field_value(exc, 500)}", ephemeral=True)


@bot.tree.command(name="domainip", description="Resolve a domain using public DNS-over-HTTPS")
@app_commands.describe(domain="Domain name, such as example.com")
async def domainip(interaction: discord.Interaction, domain: str) -> None:
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        domain = clean_domain(domain)
        answers: list[str] = []
        for record_type in ("A", "AAAA"):
            data = await get_json("https://dns.google/resolve", params={"name": domain, "type": record_type})
            for answer in data.get("Answer", []):
                value = str(answer.get("data", ""))
                try:
                    parsed = ipaddress.ip_address(value)
                except ValueError:
                    continue
                if parsed.is_global and value not in answers:
                    answers.append(value)
        embed = make_embed(f"Public DNS addresses: {domain}")
        embed.description = "\n".join(f"`{address}`" for address in answers) if answers else "No globally routable A/AAAA answers were returned."
        embed.set_footer(text="Source: Google Public DNS-over-HTTPS")
        await interaction.followup.send(embed=embed, ephemeral=True)
    except (ValueError, RuntimeError, aiohttp.ClientError, TimeoutError) as exc:
        await interaction.followup.send(f"Lookup failed: {field_value(exc, 500)}", ephemeral=True)


@bot.tree.command(name="dns", description="Query a public DNS record for a domain")
@app_commands.describe(domain="Domain name, such as example.com", record_type="DNS record type")
@app_commands.choices(record_type=[app_commands.Choice(name=value, value=value) for value in DNS_TYPES])
async def dns_lookup(
    interaction: discord.Interaction,
    domain: str,
    record_type: app_commands.Choice[str],
) -> None:
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        domain = clean_domain(domain)
        data = await get_json("https://dns.google/resolve", params={"name": domain, "type": record_type.value})
        answers = data.get("Answer", [])
        rows = [field_value(item.get("data", ""), 300) for item in answers[:15] if isinstance(item, dict)]
        embed = make_embed(f"{record_type.value} records: {domain}")
        embed.description = "\n".join(f"`{row}`" for row in rows) if rows else "No records returned."
        embed.set_footer(text="Source: Google Public DNS-over-HTTPS")
        await interaction.followup.send(embed=embed, ephemeral=True)
    except (ValueError, RuntimeError, aiohttp.ClientError, TimeoutError) as exc:
        await interaction.followup.send(f"Lookup failed: {field_value(exc, 500)}", ephemeral=True)


@bot.tree.command(name="whois", description="Retrieve public domain registration data using RDAP")
@app_commands.describe(domain="Domain name, such as example.com")
async def whois_lookup(interaction: discord.Interaction, domain: str) -> None:
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        domain = clean_domain(domain)
        data = await get_json(f"https://rdap.org/domain/{quote(domain, safe='')}")
        events = data.get("events", [])
        event_map = {
            item.get("eventAction", "").lower(): item.get("eventDate", "")
            for item in events if isinstance(item, dict)
        }
        registrar = "Not reported"
        for entity in data.get("entities", []):
            if not isinstance(entity, dict) or "registrar" not in entity.get("roles", []):
                continue
            for item in entity.get("vcardArray", [None, []])[1]:
                if isinstance(item, list) and len(item) > 3 and item[0] == "fn":
                    registrar = str(item[3])
                    break
        nameservers = [item.get("ldhName", "") for item in data.get("nameservers", []) if isinstance(item, dict)]
        embed = make_embed(f"Public RDAP registration: {domain}")
        embed.add_field(name="Registrar", value=field_value(registrar), inline=False)
        embed.add_field(name="Created", value=field_value(event_map.get("registration")), inline=True)
        embed.add_field(name="Updated", value=field_value(event_map.get("last changed")), inline=True)
        embed.add_field(name="Expires", value=field_value(event_map.get("expiration")), inline=True)
        embed.add_field(name="Nameservers", value=field_value(", ".join(nameservers[:10])), inline=False)
        embed.set_footer(text="RDAP data is public and may be redacted or incomplete.")
        await interaction.followup.send(embed=embed, ephemeral=True)
    except (ValueError, RuntimeError, aiohttp.ClientError, TimeoutError) as exc:
        await interaction.followup.send(f"Lookup failed: {field_value(exc, 500)}", ephemeral=True)


if not TOKEN:
    raise RuntimeError("Set the DISCORD_TOKEN environment variable before starting the bot.")

bot.run(TOKEN)
