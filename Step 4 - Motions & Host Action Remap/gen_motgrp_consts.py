"""Motion-group constants from the il2cpp dump, for build_motion_ext.py and gen_host_groups.py.

  python gen_motgrp_consts.py IL2CPP_DUMP_JSON OUT_JSON [HOST_ID]

Wilds actions ask for motions by group ID: enum app.emXXXX_YY_MotGrp.SetID, a UInt64 whose top bits are the
group bank (value >> 44) and whose low 44 bits are the group ID. The names (DashLoop, BackMin_180, ...) exist only
in the game code, so they come from REFramework's il2cpp dump. Output: {"app.em0152_00_MotGrp.SetID": {"DashLoop":
17270129080950, ...}, ...} for every MotGrp enum of the host (HOST_ID, default em0152). The dump is ~2 GB: it is
streamed line by line (it is pretty-printed with a fixed indent), never loaded whole.
"""
import sys, re, json

src, dst = sys.argv[1], sys.argv[2]
host = sys.argv[3] if len(sys.argv) > 3 else 'em0152'
type_rx = re.compile(r'^    "(app\.%s_\w+_MotGrp\.SetID)": \{$' % re.escape(host))
field_rx = re.compile(r'^            "([^"]+)": \{$')
default_rx = re.compile(r'^                "default": (-?\d+),?$')
out, cur, fname, in_fields = {}, None, None, False
with open(src, encoding='utf-8', errors='replace') as f:
    for line in f:
        if line.startswith('    "'):
            m = type_rx.match(line)
            cur = m.group(1) if m else None
            in_fields = False
            if cur:
                out[cur] = {}
            continue
        if cur is None:
            continue
        if line.startswith('        "fields": {'):
            in_fields = True
            continue
        if in_fields and line.startswith('        }'):
            in_fields = False
            continue
        if in_fields:
            m = field_rx.match(line)
            if m:
                fname = m.group(1)
                continue
            m = default_rx.match(line)
            if m and fname and fname != 'value__':
                out[cur][fname] = int(m.group(1))
json.dump(out, open(dst, 'w'), indent=1)
print({k: len(v) for k, v in out.items()})
