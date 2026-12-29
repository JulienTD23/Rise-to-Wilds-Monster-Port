#!/bin/sh
# Unpack the registries and build the derived ones into $PORT_ROOT/ref (see README.md, "Registries").
set -e
PORT_ROOT=${PORT_ROOT:-$HOME/rise2wilds}
D=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$PORT_ROOT/ref" "$PORT_ROOT/tools" "$PORT_ROOT/input" "$PORT_ROOT/out"
gzip -dc "$D/ref/rszmhwilds_v38.json.gz" > "$PORT_ROOT/ref/rszmhwilds_v38.json"
gzip -dc "$D/ref/rszmhwilds.json.gz" > "$PORT_ROOT/ref/rszmhwilds.json"
python3 -I "$D/merge_registry.py" "$PORT_ROOT/ref/rszmhwilds.json" "$PORT_ROOT/ref/rszmhwilds_v38.json" "$PORT_ROOT/ref/rszmhwilds_merged2.json"
if [ -f "$PORT_ROOT/ref/rszmhrise.json" ]; then
    python3 -I "$D/fix_rise_registry.py" "$PORT_ROOT/ref/rszmhrise.json" "$PORT_ROOT/ref/rszmhrise_fixed.json"
else
    echo "rszmhrise.json not found: download it from https://github.com/alphazolam/RE_RSZ into $PORT_ROOT/ref/ and run again"
fi
if [ -f "$PORT_ROOT/input/sdk/json/il2cpp_dump.json" ]; then
    python3 -I "$D/compact_dump.py" "$PORT_ROOT/input/sdk/json/il2cpp_dump.json" "$PORT_ROOT/input/sdk/wilds_types.jsonl"
else
    echo "il2cpp_dump.json not found: dump it with REFramework (Dump SDK) into $PORT_ROOT/input/sdk/json/ and run again"
fi
echo "registries ready in $PORT_ROOT/ref"
