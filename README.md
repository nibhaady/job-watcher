# Job watcher

Sends a notification to your phone when one of your target companies posts a new
**Summer 2027 internship** or **new grad** role in software, data or AI.

It checks every 5 minutes, for free, using GitHub Actions, from two sources:

- **Directly from the company (fastest).** Many companies post jobs through Greenhouse, Lever or Ashby,
  which have official public job feeds. The watcher finds these feeds by itself and checks them directly,
  so you hear about a role within minutes of it going live. These alerts say "⚡ just posted".
- **Simplify lists (backup).** For companies with no public feed, like Google, Amazon and Microsoft,
  it reads the SimplifyJobs lists on GitHub, which add roles within a few hours.

You never get the same job twice, even if both sources list it.

## Setup (about 10 minutes)

### 1. Get the app on your phone
1. Install **ntfy** from the App Store or Google Play. It's free and needs no account.
2. Open it, tap **+**, and subscribe to this topic name:

   `nibha-jobs-5c894672b6`

   Anyone who knows this name can see your alerts, so don't share it.

### 2. Put the watcher on GitHub
1. On github.com, click **+ → New repository**. Name it `job-watcher`, set it to **Public**, and click **Create repository**.
   Public repos get unlimited free GitHub Actions time; your alert topic stays secret (step 3).
2. Click **uploading an existing file**, and drag in everything from this folder:
   `watcher.py`, `config.json`, `README.md` and the `.github` folder.
   If your computer hides the `.github` folder, press Cmd+Shift+. on a Mac to show it,
   or turn on "Hidden items" in Windows File Explorer.
3. Click **Commit changes**.

### 3. Connect it to your phone
1. In the repo, go to **Settings → Secrets and variables → Actions → New repository secret**.
2. Name: `NTFY_TOPIC`. Secret: `nibha-jobs-5c894672b6`. Click **Add secret**.

### 4. Turn it on
1. Go to the **Actions** tab. If GitHub asks, click **I understand my workflows, go ahead and enable them**.
2. Click **Job watcher → Run workflow**.
3. Within a minute your phone should get **"Job watcher is on ✅"**.

From then on it runs by itself every 5 minutes. Tap an alert to open the application page.

After the first run, a file called `boards.json` appears in your repo. It lists which companies
the watcher found a direct feed for. Companies marked `null` are covered by Simplify only.

## Changing what it watches

Edit `config.json` on GitHub (click it, then the pencil icon):

- `companies`: add or remove companies. Use the name as Simplify writes it.
- `also_any_company_in`: places where you want alerts from *any* company (Boston and Cambridge by default).
- `skip_title_words`: roles to ignore, such as PhD-only roles.
- `internship_terms`: change to `"Summer 2028"` etc. when you move on to the next cycle.
- `board_overrides`: if `boards.json` shows a company matched to the wrong feed, or missed one you know of,
  set it by hand, e.g. `"board_overrides": {"Wayfair": {"ats": "greenhouse", "token": "wayfair"}}`.
  The token is the part after `boards.greenhouse.io/`, `jobs.lever.co/` or `jobs.ashbyhq.com/` in the company's job links.

## Good to know

- GitHub sometimes runs scheduled jobs a few minutes late, so alerts can lag a little.
- Google, Amazon, Microsoft, Meta and Apple have no public job feed, so for those the watcher relies on
  Simplify (a few hours behind). Also turn on job alerts on their own careers pages, which are quick.
- To pause it: **Actions → Job watcher → ⋯ → Disable workflow**.
