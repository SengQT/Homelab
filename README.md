# Lab

One folder per app in `stacks/` (Dockge manages them). Dockge itself lives in `dockge/`.
All containers join the shared Docker network `lab` (create once: `docker network create lab`).

## Add a new app (shows up on the dashboard automatically)

1. Create `stacks/<app>/compose.yaml` (or use Dockge → "+ Compose").
2. Add these labels to the service — Homepage discovers it, no dashboard edits needed:

```yaml
services:
  myapp:
    image: someone/myapp:1.2.3        # pin a version, avoid :latest
    container_name: myapp
    restart: unless-stopped
    ports:
      - "5240:8080"                   # pick a free host port
    volumes:
      - ./data:/data
    labels:
      homepage.group: "Apps"          # Apps | Infrastructure (or a new name)
      homepage.name: "My App"
      homepage.icon: "myapp.png"      # names from https://dashboardicons.com, or mdi-<icon>
      homepage.href: "https://homelab.your-tailnet.ts.net:8449"
      homepage.description: "What it does"
      homepage.weight: "20"           # order inside the group (lower = first)
    networks: [lab]
networks:
  lab:
    external: true
```

3. If the app runs as your user (`user: "1000:1000"`), create its data folder first: `mkdir data`
4. `docker compose up -d`
5. HTTPS over Tailscale: `sudo tailscale serve --bg --https=<844x> http://127.0.0.1:<host port>`
6. At home (no Tailscale): http://192.168.1.10:<host port>

## Addresses (Tailscale HTTPS)
| App | URL | Host port |
|---|---|---|
| Homepage | https://homelab.your-tailnet.ts.net | 3000 |
| Uptime Kuma | :8444 | 3001 |
| Dockge | :8445 | 5001 |
| Diary (Memos) | :8446 | 5230 |
| Notifications (ntfy) | :8447 | 2586 |
| Music (Navidrome) | :8448 | 4533 |
| Manhwa (Kavita) | :8449 | 5000 |
| Downloader | :8450 | 5050 |
| Obsidian Sync (CouchDB) | :8451 | 5984 |

Next free HTTPS port: 8452.

## Security
- Firewall: Docker ports only accept home network (192.168.1.0/24) + Tailscale (100.64.0.0/10) —
  rule lives in `/etc/ufw/after.rules` (DOCKER-USER chain).
- Never commit `.env` files.

## Notifications
ntfy topic `lab-alerts` (login required). Login + API token: `stacks/ntfy/.env`.
Send from any script: `curl -H "Authorization: Bearer $NTFY_TOKEN" -d "message" https://homelab.your-tailnet.ts.net:8447/lab-alerts`
Uptime Kuma sends to it automatically (default notification, applied to all monitors).

## Music
- `song "URL"`: YouTube or Spotify track link → original audio + official cover + synced lyrics into `~/media/music` (album "Songs").
- `song -a "Album Name" "URL"`: same, into `~/media/music/Album Name/` (album "Album Name").
- Spotify playlists / albums work too (public ones): every track gets downloaded.
- Version not on YouTube (sped up, slowed, remix, acoustic, cover...)? It downloads the original song
  instead (e.g. "Speedy Jack – Treat You Better (Sped Up)" → Shawn Mendes – Treat You Better), skipped if you already have it.
- Nothing found at all? It skips the song and adds it to `~/song-not-found.txt` (name + Spotify link).
  Find a YouTube link yourself and run `song "<link>"`; the song drops off the list once it is in your library.
- No duplicates: songs already in the library are skipped (or moved into the -a album).
  `song --dedupe` cleans up existing duplicates → extras go to `~/media/music-duplicates/` (not deleted).
- Files added by hand: in `~/media/music` → album "Songs"; in a subfolder → album = folder name.
  Applied by `music-tags` (run it after copying files, or schedule it). Deleted songs disappear from Navidrome automatically.
- iPhone: Amperfy app → server https://homelab.your-tailnet.ts.net:8448

## Manhwa
- Files go in `~/media/manhwa/<Series>/` as `.cbz` (or folders of images); Kavita mounts it read-only; folder watching is on (Admin → General), so new files appear on their own.
- Kavita library "Manhwa" → folder `/manhwa`, type Manga (scans on its own; "Scan Library" in the UI to force).
- `manhwa "URL"`: series link → every chapter (chapter link → that chapter) as `~/media/manhwa/<Series>/<Series> Ch.001.cbz`.
  Any site gallery-dl supports (Webtoons etc.), manhwa or manhua. `-c 1-50` range, `-n "Name"` folder name, `-j 8` parallel.
  Already-downloaded chapters are skipped; `manhwa --update` fetches new chapters of every series and notifies via ntfy.
  `manhwa --list` / `--forget URL`. Runs nightly at 03:00 (`crontab -l`): `manhwa --update`, then Kavita rescans (key in `~/.config/manhwa/kavita.env`). Only one manhwa run at a time (lock). Progress: `manhwa-progress` (`-w` to keep watching); log `~/.cache/manhwa/download.log`. Logins/cookies: `~/.config/manhwa/gallery-dl.conf`.
- iPhone: Paperback app → add the Kavita source (server https://homelab.your-tailnet.ts.net:8449) → download chapters for offline.

## Books & novels
- `~/media/books/PDF/<Book or Author>/<file>.pdf` → Kavita library "PDF Books" (Manga type) → readable in Paperback/Kavya, offline too.
- `~/media/books/EPUB/<Book or Author>/<file>.epub` → Kavita library "Novels" (Book type) → read in Readest (OPDS) or Kavita in Safari.
- Kavya setting "Exclude Book & Novel Type Libraries" ON hides Novels in Paperback.
- Readest OPDS catalog URL: https://homelab.your-tailnet.ts.net:8449/api/opds/<auth key> (OPDS enabled in Kavita).

## Downloader (phone page for song + manhwa)
- https://homelab.your-tailnet.ts.net:8450 (home: http://192.168.1.10:5050). Paste links, pick Music / Manhwa → runs `song-batch` / `manhwa`.
  Shows `song-progress` / `manhwa-progress`; jobs of one kind queue behind each other and behind terminal runs.
  "Find" buttons open the search of sites that work (Webtoons EN / 中文, Naver Webtoon; YouTube Music, Spotify).
- Container `stacks/downloader` (Arch image, same tools as host), host network + pid, runs as uid 1000 with ~ mounted.
  Phone links (m.webtoons.com, m.comic.naver.com) are converted by `manhwa`. Tapas: lists but images fail — not offered.
- `rebuild.sh` rebuilds with fresh yt-dlp/gallery-dl (skips while a download runs); cron runs it Sundays 04:30.

## Obsidian (notes sync)
- `stacks/obsidian-sync`: CouchDB for the **Self-hosted LiveSync** community plugin (free Obsidian Sync replacement).
  Login in `stacks/obsidian-sync/.env`; plugin settings it needs are in `stacks/obsidian-sync/etc/livesync.ini`.
- Each device (iPhone, PC): Obsidian → Settings → Community plugins → install "Self-hosted LiveSync" → Setup wizard → CouchDB:
  URI `https://homelab.your-tailnet.ts.net:8451`, username/password from `.env`, database `obsidian`.
  Turn on End-to-End encryption (same passphrase on every device) and LiveSync mode. Set up one device first, then copy its
  "Setup URI" to the others. Tailscale must be on (home without it: http://192.168.1.10:5984 works on desktop only).
- Ready-made setup link: `stacks/obsidian-sync/setup-uri.txt` (private file) holds the `obsidian://setuplivesync?...` link,
  its passphrase, and the ID recovery code. End-to-end encryption passphrase = `LIVESYNC_PASSPHRASE` in `.env`.
  On a device: install + enable the plugin first, then open the link (or copy it → command "Use the copied setup URI") → enter the passphrase.
- Server-side writing (official LiveSync CLI, accepted as its own device): local db + settings in `stacks/obsidian-sync/cli/` (private), drafts in `notes/`.
  `L="docker run --rm -i --network host --add-host homelab.your-tailnet.ts.net:$(tailscale ip -4) --user 1000:1000 -e HOME=/tmp -v ~/lab/stacks/obsidian-sync/cli:/data -v ~/lab/stacks/obsidian-sync/notes:/notes:ro ghcr.io/vrtmrz/livesync-cli:1.0.40-cli --settings /data/settings.json"`
  then `$L sync` · `$L push /notes/X.md X.md && $L sync` · `$L ls` · `$L cat X.md`. Needs host network + the add-host line (no MagicDNS in containers).
- Admin UI (Fauxton): https://homelab.your-tailnet.ts.net:8451/_utils

## Docker storage (400 GB cap)
The root partition is only 50 GB, so Docker/containerd data lives in a 400 GB ext4 image on /home:
`/home/var-lib/docker.img` → loop-mounted at `/srv/docker-store` → bind-mounted onto `/var/lib/containerd` and `/var/lib/docker` (see `/etc/fstab`; `containerd`/`docker` units have `RequiresMountsFor` drop-ins). Check usage: `df -h /srv/docker-store`. Moved 2026-12-14.
