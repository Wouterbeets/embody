#!/bin/sh
set -eu

bin="$HOME/.local/bin"
real="${CLAUDE_REAL:-$(command -v claude)}"
case "$real" in
  "$bin/claude-bedrock" | "") echo "set CLAUDE_REAL to the real claude binary" >&2; exit 1 ;;
esac

mkdir -p "$bin"
cat > "$bin/claude-bedrock" <<EOF
#!/bin/sh
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN
export CLAUDE_CODE_USE_BEDROCK=1
export AWS_PROFILE="\${CLAUDE_BEDROCK_PROFILE:-services}"
export AWS_REGION="\${CLAUDE_BEDROCK_REGION:-eu-west-3}"
case " \$* " in
  *" --model "*) exec "$real" "\$@" ;;
  *) exec "$real" --model opus "\$@" ;;
esac
EOF
chmod +x "$bin/claude-bedrock"
echo "installed $bin/claude-bedrock -> $real"
"$bin/claude-bedrock" --version
