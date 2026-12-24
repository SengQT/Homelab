set -euo pipefail

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git ls-files -z -co --exclude-standard | xargs -0 cp --parents -t "$tmp"

if grep -rnIE '\b100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]+\.[0-9]+\b' "$tmp" | grep -vF 100.64.0.0/10; then
  echo "A real Tailscale address is in the repo: use 100.x.y.z"
  exit 1
fi
if grep -rnIoE '[a-z0-9-]+\.ts\.net' "$tmp" | grep -v ':your-tailnet\.ts\.net$'; then
  echo "A real tailnet name is in the repo: use your-tailnet.ts.net"
  exit 1
fi
gitleaks git --no-banner --redact .
gitleaks dir --no-banner --redact "$tmp"

find "$tmp" -name .env.example -execdir cp {} .env \;
find "$tmp" -name compose.yaml -print0 | while IFS= read -r -d '' file; do
  docker compose -f "$file" config -q
done
find "$tmp" -name '*.sh' -print0 | xargs -0 -n1 bash -n
python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' "$tmp/stacks/downloader/app.py"
