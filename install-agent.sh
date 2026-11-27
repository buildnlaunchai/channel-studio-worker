#!/usr/bin/env bash
# Channel Studio: install the agent on this Mac (or Linux) in one go.
#   curl -fsSL https://raw.githubusercontent.com/buildnlaunchai/channel-studio-worker/main/install-agent.sh | bash -s -- <agent token>
# It gets a private Node.js when the computer has none, the agent, signs it in with the token, gets its render tools
# once and starts it at every login. Running it again updates the agent. Nothing outside ~/.channel-studio-render-agent
# and the agent's login item is touched.
set -euo pipefail

TOKEN="${1:-}"
HUB_URL="https://vlriwrwboanzghwydvuu.supabase.co/functions/v1/ytch-worker"
REPO_TGZ="https://codeload.github.com/buildnlaunchai/channel-studio-worker/tar.gz/refs/heads/main"
NODE_VERSION="v22.12.0"
DIR="$HOME/.channel-studio-render-agent"
APP="$DIR/app"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
mkdir -p "$DIR"

node_ok() {
  command -v node >/dev/null 2>&1 &&
    node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>18||(a===18&&b>=17)?0:1)'
}

if node_ok; then
  NODE="$(command -v node)"
else
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) PLAT=darwin-arm64 ;;
    Darwin-x86_64) PLAT=darwin-x64 ;;
    Linux-x86_64) PLAT=linux-x64 ;;
    Linux-aarch64 | Linux-arm64) PLAT=linux-arm64 ;;
    *) echo "This computer is not supported yet ($(uname -s) $(uname -m))."; exit 1 ;;
  esac
  say "Getting Node.js $NODE_VERSION (once, only for Channel Studio)…"
  rm -rf "$DIR/node.new" && mkdir -p "$DIR/node.new"
  curl -fsSL "https://nodejs.org/dist/$NODE_VERSION/node-$NODE_VERSION-$PLAT.tar.gz" | tar -xz -C "$DIR/node.new" --strip-components=1
  rm -rf "$DIR/node" && mv "$DIR/node.new" "$DIR/node"
  NODE="$DIR/node/bin/node"
fi

say "Getting the Channel Studio agent…"
rm -rf "$APP.new" && mkdir -p "$APP.new"
curl -fsSL "$REPO_TGZ" | tar -xz -C "$APP.new" --strip-components=2 "channel-studio-worker-main/ytch-render-agent"
rm -rf "$APP" && mv "$APP.new" "$APP"
cd "$APP"

if [ -n "$TOKEN" ]; then
  printf %s "$TOKEN" | "$NODE" bin/agent.mjs login --url "$HUB_URL"
elif [ ! -s "$DIR/token" ]; then
  printf 'Paste your agent token from Channel Studio, then press Enter: '
  read -rs T < /dev/tty; echo
  printf %s "$T" | "$NODE" bin/agent.mjs login --url "$HUB_URL"
  unset T
fi

say "Getting the render tools (once, a few minutes)…"
"$NODE" bin/agent.mjs prepare

say "Starting it at every login…"
if [ "$(uname -s)" = "Darwin" ]; then
  "$NODE" bin/agent.mjs install-service
else
  echo "On Linux, keep it running with: $NODE $APP/bin/agent.mjs start (systemd or tmux)."
fi
"$NODE" bin/agent.mjs status || true
say "Done. Your computer is connected to Channel Studio. You can close this window."
