# Connecting the dashboard to live data

The dashboard is at **https://snoking-water-quality.pages.dev**, behind a shared password. Right now it shows a demonstration built from the April 13, 2026 export. Once it is connected to the council's Survey123 data, it rebuilds itself every Monday morning.

## What the council provides

1. **The two survey layers.** In ArcGIS Online, open the bacteria survey's feature layer and the chemistry survey's feature layer, and copy each layer's URL. Each ends in `/FeatureServer/0` or a similar number. In Survey123 they are listed under the survey's **Settings** or **Data** tab, or as "Survey123 results" items in **Content**.
2. **Read-only access**, one of:
   - an ArcGIS **viewer account** (username and password) that can see both layers; or
   - an ArcGIS **API key** limited to reading those two layers.
3. **A decision on who may see the dashboard:** anyone with the shared password, specific email addresses, or the public.

The dashboard never shows names, emails, access codes or comments. It shows only site codes, creek names, dates, measurement values and record IDs. The raw survey data stays on the machine that runs the update and is never stored on the website or in GitHub.

## Connecting (whoever runs the update)

From the project folder:

```sh
export BACTERIA_LAYER_URL='https://services….arcgis.com/…/FeatureServer/0'
export CHEMISTRY_LAYER_URL='https://services….arcgis.com/…/FeatureServer/0'
export ARCGIS_USERNAME='…' ARCGIS_PASSWORD='…'      # or: export ARCGIS_TOKEN='…'
.venv/bin/python feed.py --check
```

`--check` writes nothing. For each layer it reports:

- whether the layer could be reached;
- how many records it has, and their date range;
- how many sites, and how many records have map coordinates;
- whether every column the dashboard needs is present.

It ends with one line saying whether both layers can be used. If a column is missing, the field names in the live survey differ from the export; send the report to Rishabh.

When the check passes:

```sh
export CLOUDFLARE_API_TOKEN='…' CLOUDFLARE_ACCOUNT_ID='…'
./publish.sh          # pull the layers, rebuild as of today, update the website
```

`./publish.sh demo` puts the April demonstration back.

## Weekly automatic updates

The GitHub workflow `.github/workflows/publish.yml` runs `./publish.sh` every Monday at 06:00 Pacific. To turn it on, open the repository's **Settings → Secrets and variables → Actions**:

1. Add these secrets:
   - `BACTERIA_LAYER_URL`
   - `CHEMISTRY_LAYER_URL`
   - `ARCGIS_USERNAME` and `ARCGIS_PASSWORD`, or `ARCGIS_TOKEN`
   - `CLOUDFLARE_API_TOKEN`: create it in the Cloudflare dashboard under **My Profile → API Tokens**, from the "Edit Cloudflare Workers" template or with the Pages Edit permission only.
   - `CLOUDFLARE_ACCOUNT_ID`: `6f108a463ec5ca91022940b14288f172`.
2. Add the variable `PUBLISH_ENABLED` set to `true`.
3. Run the workflow once by hand (**Actions → Weekly site build → Run workflow**) and confirm the site updates.

If a weekly run fails, for example because a password changed or a survey field was renamed, GitHub emails whoever last changed the workflow file. The website keeps showing the last good build.

## Who can see it

- **Now:** anyone with the shared password. It is stored as the Cloudflare Pages secret `DASHBOARD_PASSWORD`. To change it:

  ```sh
  npx wrangler pages secret put DASHBOARD_PASSWORD --project-name snoking-water-quality
  ```

  Then run `./publish.sh` or redeploy. Changing it signs everyone out.
- **Sign-in by email** (Cloudflare Access, free for up to 50 people):
  1. In the Cloudflare dashboard, open **Zero Trust**, choose a team name and the Free plan.
  2. Under **Access → Applications**, add a *self-hosted* application for `snoking-water-quality.pages.dev` and `*.snoking-water-quality.pages.dev`.
  3. Allow the council's email addresses, with "One-time PIN" as the login method.
  4. Delete the password gate: `npx wrangler pages secret delete DASHBOARD_PASSWORD --project-name snoking-water-quality` (and the same with `--env preview`), then redeploy.
- **Public:** delete the `DASHBOARD_PASSWORD` secret and redeploy. Pages still ask search engines not to index them (`noindex`); removing that is a code change in `functions/_middleware.js`.
