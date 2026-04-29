import os
import time
import requests
from discord import Embed

_MAX_RETRIES = 3

_ENG_TERMS = ["engineer", "engineering", "ingenieur"]
_INTERN_TERMS = ["intern", "internship", "praktikum", "werkstudent", "co-op", "trainee", "stage"]


def fetch_jobs_arbeitnow(label: str = "") -> list[dict]:
    url = "https://www.arbeitnow.com/api/job-board-api"
    results = []
    for page in range(1, 3):
        try:
            resp = requests.get(url, params={"page": page}, timeout=30)
            resp.raise_for_status()
            data = resp.json().get("data", [])
            if not data:
                break
            results.extend(data)
        except Exception as e:
            print(f"Error fetching Arbeitnow page {page}: {e}")
            break

    filtered = []
    for r in results:
        title = (r.get("title") or "").lower()
        if any(t in title for t in _ENG_TERMS) and any(t in title for t in _INTERN_TERMS):
            filtered.append(_parse_arbeitnow(r, label))
    return filtered


def _parse_arbeitnow(r: dict, label: str) -> dict:
    return {
        "id": r.get("slug", ""),
        "title": r.get("title", "Unknown"),
        "company": r.get("company_name", "Unknown"),
        "location": r.get("location", "Unknown"),
        "salary_min": None,
        "salary_max": None,
        "salary_currency": "EUR",
        "description": (r.get("description") or "")[:300],
        "url": r.get("url", ""),
        "employment_type": ", ".join(r.get("job_types", [])),
        "keyword": label,
    }


def fetch_jobs(query: str, label: str = "", location: str = None, country: str = "") -> list[dict]:
    api_key = os.getenv("JSEARCH_API_KEY")
    if location is None:
        location = os.getenv("LOCATION", "British Columbia, Canada")
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }
    url = "https://jsearch.p.rapidapi.com/search"
    params = {
        "query": f"{query} in {location}" if location else query,
        "page": "1",
        "num_pages": "2",
    }
    if country:
        params["country"] = country
    allowed_cities = [c.strip().lower() for c in os.getenv("LOCATION_CITIES", "").split(",") if c.strip()]

    for attempt in range(_MAX_RETRIES):
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=30)
            resp.raise_for_status()
            results = resp.json().get("data", [])
            if allowed_cities and location:
                results = [r for r in results if _city_allowed(r, allowed_cities)]
            return [_parse(r, label or query) for r in results]
        except requests.exceptions.Timeout:
            wait = 5 * (attempt + 1)
            print(f"Timeout fetching '{label or query}' (attempt {attempt + 1}/{_MAX_RETRIES}), retrying in {wait}s…")
            if attempt < _MAX_RETRIES - 1:
                time.sleep(wait)
        except Exception as e:
            print(f"Error fetching jobs for '{label or query}': {e}")
            return []
    print(f"Giving up on '{label or query}' after {_MAX_RETRIES} attempts.")
    return []


def _city_allowed(r: dict, allowed: list[str]) -> bool:
    city = (r.get("job_city") or "").lower()
    return not city or any(a in city for a in allowed)


def _parse(r: dict, keyword: str) -> dict:
    location_parts = filter(None, [r.get("job_city"), r.get("job_state"), r.get("job_country")])
    return {
        "id": r["job_id"],
        "title": r.get("job_title", "Unknown"),
        "company": r.get("employer_name", "Unknown"),
        "location": ", ".join(location_parts) or "Unknown",
        "salary_min": r.get("job_min_salary"),
        "salary_max": r.get("job_max_salary"),
        "salary_currency": r.get("job_salary_currency", "CAD"),
        "description": (r.get("job_description") or "")[:300],
        "url": r.get("job_apply_link", ""),
        "employment_type": r.get("job_employment_type", ""),
        "keyword": keyword,
    }


def format_embed(job: dict) -> Embed:
    embed = Embed(title=job["title"], url=job["url"] or None, color=0x5865F2)
    embed.add_field(name="Company", value=job["company"], inline=True)
    embed.add_field(name="Location", value=job["location"], inline=True)

    if job["employment_type"]:
        embed.add_field(name="Type", value=job["employment_type"].title(), inline=True)

    if job["salary_min"] and job["salary_max"]:
        currency = job["salary_currency"] or "CAD"
        salary = f"{currency} ${job['salary_min']:,.0f} – ${job['salary_max']:,.0f}"
        embed.add_field(name="Salary", value=salary, inline=True)

    if job["description"]:
        embed.add_field(name="Description", value=job["description"] + "…", inline=False)

    embed.set_footer(text=f"Keyword: {job['keyword']}")
    return embed
