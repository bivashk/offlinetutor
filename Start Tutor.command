#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1
export NO_PROXY="127.0.0.1,localhost"
if [[ ! -x .venv/bin/streamlit ]] || ! command -v ollama >/dev/null; then
  print -u2 "Complete the one-time setup in README.md before launching."
  exit 1
fi
if ! curl -fsS --max-time 2 "http://$OLLAMA_HOST/api/tags" >/dev/null 2>&1; then
  mkdir -p data
  ollama serve >data/ollama-launch.log 2>&1 &
  for attempt in {1..30}; do
    curl -fsS --max-time 1 "http://$OLLAMA_HOST/api/tags" >/dev/null 2>&1 && break
    sleep 1
  done
fi
for model in "${TUTOR_CHAT_MODEL:-llama3.2}" "${TUTOR_EMBED_MODEL:-nomic-embed-text}"; do
  ollama show "$model" >/dev/null || { print -u2 "Install $model during one-time setup, then try again."; exit 1; }
done
port=8510
while pid=$(lsof -nP -t -iTCP:$port -sTCP:LISTEN) && [[ -n "$pid" ]]; do
  if [[ "$(lsof -a -p "$pid" -d cwd -Fn)" == *$'\n'n"$PWD" ]] &&
     [[ "$(ps -p "$pid" -o command=)" == *streamlit*app.py* ]] &&
     curl -fsS --max-time 2 "http://127.0.0.1:$port/_stcore/health" >/dev/null; then
    break
  fi
  (( port++ ))
done
url="http://127.0.0.1:$port"
print "Local AI Tutor: $url"
if [[ -n "${pid:-}" ]]; then
  [[ "${TUTOR_NO_BROWSER:-0}" == 1 ]] || open "$url"
else
  exec .venv/bin/streamlit run app.py --server.address 127.0.0.1 --server.port "$port" --server.headless=false
fi
