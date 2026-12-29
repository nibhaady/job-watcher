"""Job watcher: alerts your phone when a target company posts a new
internship or new grad role in software, data or AI.

Two sources:
  1. Direct: companies whose jobs run on Greenhouse, Lever or Ashby are checked
     straight from those official public job feeds (no delay).
  2. Backup: the SimplifyJobs GitHub lists, for companies with no public feed
     (Google, Amazon, Microsoft...). These lag a few hours behind.
Alerts go to the free ntfy app on your phone.
"""
import json, os, re, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SEEN_FILE = os.path.join(HERE, "seen.json")
BOARDS_FILE = os.path.join(HERE, "boards.json")
TOPIC = os.environ.get("NTFY_TOPIC", "").strip()

SIMPLIFY = {
    "Internship": "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json",
    "New grad": "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json",
}
ATS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}
ROLE_WORDS = ["software", "engineer", "developer", "data", "machine learning", "ml ", " ai", "ai ",
              "analytics", "scientist", "sde", "swe", "backend", "full stack", "full-stack", "platform"]
LEVEL_WORDS = ["intern", "co-op", "coop", "new grad", "new graduate", "university", "graduate",
               "early career", "early-career", "entry level", "entry-level", "2027", "2028", "student"]
RETRY_MISSING_BOARDS_DAYS = 7


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def fetch_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "job-watcher (personal job alerts)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


# ---------- filters ----------
def outside_us_only(locations, cfg):
    skip = [c.lower() for c in cfg.get("skip_if_only_in", [])]
    locs = [l for l in locations if l]
    return bool(locs) and all(any(c in l.lower() for c in skip) for l in locs)


def title_ok(title, cfg, need_level):
    t = " " + title.lower() + " "
    if any(w in t for w in cfg["skip_title_words"]):
        return False
    if not any(w in t for w in ROLE_WORDS):
        return False
    return (not need_level) or any(w in t for w in LEVEL_WORDS)


# ---------- direct company feeds ----------
def candidates(company):
    base = company.lower().replace("&", "and")
    words = re.sub(r"[^a-z0-9 ]", "", base).split()
    c = ["".join(words), "-".join(words)]
    for drop in ("inc", "technologies", "group", "ai", "labs", "investments", "co"):
        if len(words) > 1 and words[-1] == drop:
            c += ["".join(words[:-1]), "-".join(words[:-1])]
    if len(words) > 1:
        c.append(words[0])
    return list(dict.fromkeys(x for x in c if x))


def board_exists(ats, token):
    try:
        data = fetch_json(ATS[ats].format(token), timeout=15)
    except Exception:
        return False
    jobs = data if isinstance(data, list) else data.get("jobs")
    return isinstance(jobs, list) and len(jobs) > 0


def discover(company, overrides):
    if company in overrides:
        return overrides[company]
    for token in candidates(company):
        for ats in ATS:
            if board_exists(ats, token):
                return {"ats": ats, "token": token}
    return None


def read_board(company, ats, token):
    data = fetch_json(ATS[ats].format(token))
    out = []
    if ats == "greenhouse":
        for j in data.get("jobs", []):
            out.append({"id": f"gh:{token}:{j['id']}", "title": j.get("title", ""),
                        "url": j.get("absolute_url", ""), "locations": [(j.get("location") or {}).get("name", "")]})
    elif ats == "lever":
        for j in data:
            loc = (j.get("categories") or {}).get("location", "")
            out.append({"id": f"lv:{token}:{j['id']}", "title": j.get("text", ""),
                        "url": j.get("hostedUrl", ""), "locations": [loc]})
    elif ats == "ashby":
        for j in data.get("jobs", []):
            if j.get("isListed") is False:
                continue
            out.append({"id": f"ab:{token}:{j['id']}", "title": j.get("title", ""),
                        "url": j.get("jobUrl", ""), "locations": [j.get("location", "")]})
    for j in out:
        j["company"] = company
        j["source"] = "direct"
    return out


def direct_jobs(cfg):
    boards = load_json(BOARDS_FILE, {})
    now = time.time()
    overrides = cfg.get("board_overrides", {})
    for c, b in overrides.items():  # your manual corrections always win
        boards[c] = b
        boards[f"_checked:{c}"] = now
    todo = [c for c in cfg["companies"]
            if c not in overrides and (c not in boards or (boards[c] is None and now - boards.get(f"_checked:{c}", 0) > RETRY_MISSING_BOARDS_DAYS * 86400))]
    if todo:
        with ThreadPoolExecutor(16) as ex:
            for c, found in zip(todo, ex.map(lambda c: discover(c, {}), todo)):
                boards[c] = found
                boards[f"_checked:{c}"] = now
                print(f"  board for {c}: {found['ats'] + '/' + found['token'] if found else 'none (Simplify only)'}")
    with open(BOARDS_FILE, "w") as f:
        json.dump(boards, f, indent=1, sort_keys=True)

    live = [(c, b) for c, b in boards.items() if not c.startswith("_checked:") and b and c in cfg["companies"]]
    jobs, ok = [], set()

    def grab(item):
        c, b = item
        try:
            return c, read_board(c, b["ats"], b["token"])
        except Exception as e:
            print(f"  could not read {c}: {e}")
            return c, None

    with ThreadPoolExecutor(16) as ex:
        for c, res in ex.map(grab, live):
            if res is not None:
                ok.add(c)
                jobs += [j for j in res if title_ok(j["title"], cfg, need_level=True)
                         and not outside_us_only(j["locations"], cfg)]
    return jobs, ok


# ---------- Simplify backup ----------
def simplify_jobs(cfg):
    companies = {norm(c) for c in cfg["companies"]}
    jobs = []
    for kind, url in SIMPLIFY.items():
        try:
            data = fetch_json(url, timeout=90)
        except Exception as e:
            print(f"  could not load Simplify {kind} list: {e}")
            continue
        for j in data:
            if not j.get("active") or not j.get("is_visible", True):
                continue
            if j.get("category") not in cfg["categories"]:
                continue
            if kind == "Internship" and not set(j.get("terms", [])) & set(cfg["internship_terms"]):
                continue
            if time.time() - (j.get("date_posted") or 0) > cfg["only_posted_within_days"] * 86400:
                continue
            locs = j.get("locations", [])
            in_place = any(p in " | ".join(locs) for p in cfg["also_any_company_in"])
            if norm(j.get("company_name")) not in companies and not in_place:
                continue
            if not title_ok(j.get("title", ""), cfg, need_level=False) or outside_us_only(locs, cfg):
                continue
            jobs.append({"id": f"sp:{j['id']}", "title": j["title"], "url": j["url"], "locations": locs,
                         "company": j["company_name"], "source": "simplify"})
    return jobs


# ---------- alerts ----------
def notify(title, message, url):
    if not TOPIC:
        print(f"  [would send] {title} | {message.splitlines()[0]} | {url}")
        return
    body = json.dumps({"topic": TOPIC, "title": title, "message": message, "click": url,
                       "tags": ["briefcase"], "priority": 4}).encode("utf-8")
    req = urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=30)
    except Exception as e:
        print(f"  alert failed: {e}")


def main():
    cfg = load_json(os.path.join(HERE, "config.json"), None)
    state = load_json(SEEN_FILE, None)
    first_run = state is None
    state = state or {"ids": [], "titles": []}
    seen_ids, seen_titles = set(state["ids"]), set(state["titles"])

    print("Checking company job feeds directly...")
    direct, direct_ok = direct_jobs(cfg)
    print(f"  {len(direct_ok)} companies checked directly, {len(direct)} matching roles open")
    print("Checking Simplify lists...")
    backup = simplify_jobs(cfg)
    print(f"  {len(backup)} matching roles")

    new = []
    for j in direct + backup:
        tkey = norm(j["company"]) + "|" + norm(j["title"])
        if j["id"] in seen_ids or tkey in seen_titles:
            seen_ids.add(j["id"])
            continue
        seen_ids.add(j["id"])
        seen_titles.add(tkey)
        new.append(j)

    if first_run:
        print(f"First run: saved {len(seen_ids)} open roles. You'll be alerted about new ones from now on.")
        notify("Job watcher is on ✅",
               f"Checking {len(direct_ok)} companies directly, plus Simplify for the rest, every 5 minutes.",
               "https://simplify.jobs")
    else:
        new.sort(key=lambda j: j["source"] != "direct")
        for j in new[: cfg["max_alerts_per_run"]]:
            loc = ", ".join([l for l in j["locations"] if l][:2]) or "Location not listed"
            fast = " ⚡ just posted" if j["source"] == "direct" else ""
            notify(f"{j['company']}: new role{fast}", f"{j['title']}\n{loc}\nTap to open and apply.", j["url"])
        extra = len(new) - cfg["max_alerts_per_run"]
        if extra > 0:
            notify(f"+{extra} more new roles", "Too many to send one by one. Check the Simplify lists.",
                   "https://github.com/SimplifyJobs/Summer2027-Internships")
        print(f"{len(new)} new roles.")

    with open(SEEN_FILE, "w") as f:
        json.dump({"ids": sorted(seen_ids)[-50000:], "titles": sorted(seen_titles)[-50000:]}, f)


if __name__ == "__main__":
    main()
