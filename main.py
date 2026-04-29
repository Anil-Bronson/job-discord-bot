import asyncio
import discord
from discord.ext import commands, tasks
import os
from dotenv import load_dotenv
from jobs import fetch_jobs, fetch_jobs_arbeitnow, format_embed
from seen import load_seen, save_seen

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
FALLBACK_CHANNEL_ID = int(os.getenv("DISCORD_CHANNEL_ID"))
CHECK_INTERVAL_HOURS = int(os.getenv("CHECK_INTERVAL_HOURS", "24"))


def parse_groups(keywords_env: str = "SEARCH_KEYWORDS") -> list[tuple[str, str, int]]:
    groups = []
    for entry in os.getenv(keywords_env, "").split("|"):
        label, _, query = entry.strip().partition(":")
        label, query = label.strip(), query.strip()
        cid_str = os.getenv(f"CHANNEL_{label.upper()}_ID")
        channel_id = int(cid_str) if cid_str else FALLBACK_CHANNEL_ID
        groups.append((label, query, channel_id))
    return groups


intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


async def run_job_check(keywords_env: str = "SEARCH_KEYWORDS"):
    seen = load_seen()
    per_group_env = keywords_env.replace("SEARCH_KEYWORDS", "JOBS_PER_GROUP")
    per_group = int(os.getenv(per_group_env, os.getenv("JOBS_PER_GROUP", "10")))
    groups = parse_groups(keywords_env)
    location = os.getenv(keywords_env.replace("SEARCH_KEYWORDS", "LOCATION"))
    countries_raw = os.getenv(keywords_env.replace("SEARCH_KEYWORDS", "COUNTRIES"), "")
    countries = [c.strip() for c in countries_raw.split(",") if c.strip()] or [""]
    total_new = 0

    call_index = 0
    for country in countries:
        for label, query, channel_id in groups:
            if call_index > 0:
                await asyncio.sleep(2)
            call_index += 1

            channel = bot.get_channel(channel_id)
            if channel is None:
                print(f"Channel not found for '{label}' (ID {channel_id})")
                continue

            new_jobs = []
            fetcher = (
                asyncio.to_thread(fetch_jobs_arbeitnow, label)
                if country == "eu"
                else asyncio.to_thread(fetch_jobs, query, label, location, country)
            )
            for job in await fetcher:
                if job["id"] not in seen:
                    new_jobs.append(job)
                    seen.add(job["id"])

            if not new_jobs:
                print(f"No new jobs for '{label}'.")
                await channel.send(f"No new **{label}** jobs found this run.")
                continue

            total_new += len(new_jobs)
            posting = new_jobs[:per_group]
            skipped = len(new_jobs) - len(posting)
            summary = f"**{len(new_jobs)} new {label} job(s)!**"
            if skipped:
                summary += f" (top {per_group} shown, {skipped} saved)"
            await channel.send(summary)

            for job in posting:
                try:
                    await channel.send(embed=format_embed(job))
                    await asyncio.sleep(0.5)
                except Exception as e:
                    print(f"Failed to post '{job['title']}': {e}")

    if total_new == 0:
        print("No new jobs found this run.")
        seen_channel_ids = {cid for _, _, cid in groups}
        for cid in seen_channel_ids:
            ch = bot.get_channel(cid)
            if ch:
                await ch.send("No new jobs found this run.")

    save_seen(seen)


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash command(s)")
    except Exception as e:
        print(f"Slash command sync failed: {e}")
    # check_jobs.start()


@tasks.loop(hours=CHECK_INTERVAL_HOURS)
async def check_jobs():
    await run_job_check()


@bot.tree.command(name="chup", description="Search for new jobs now")
async def slash_chup(interaction: discord.Interaction):
    await interaction.response.send_message("Searching for film/animal/fashion jobs, check the channels shortly...")
    await run_job_check()


@bot.tree.command(name="eng", description="Search for chemical engineering internships now")
async def slash_eng(interaction: discord.Interaction):
    await interaction.response.send_message("Searching for engineering jobs, check #engineering-jobs shortly...")
    await run_job_check("SEARCH_KEYWORDS_ENG")


bot.run(TOKEN)
