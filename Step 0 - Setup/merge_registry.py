"""Registry for reading the host's rcol.28 collision files (host_layout_rcol.py's V28).

  python merge_registry.py OLD_RSZ_JSON NEW_RSZ_JSON OUT_JSON

The host's collision files on disk are rcol.28. Since then the game added a 'v2' field (the request-set index)
to every collision user-data type, which is why the .28 files don't parse with the current registry
(rszmhwilds_v38.json). The older dump (rszmhwilds.json) does read them, but it spells nullable structs as two flat
fields (STRUCT__<name>__HasValue / __Value: app.col_user_data.ActBtnParam._OwnRangeDegreeRiding), where the
current dump and the patched REasy use one inline 'Struct' field; a file read that way would not write back in the
current layout.
The merge takes, for every type both dumps have, the CURRENT field list without 'v2' (and the old CRC), so a .28
reads with current field objects; host_layout_rcol.to_v38() then inserts v2 and the current CRCs and the result
writes and re-reads as rcol.38. Types only one dump has are copied as they are.
Used: rszmhwilds.json (older dump) + rszmhwilds_v38.json -> rszmhwilds_merged2.json.
"""
import sys, json, copy
old, new, dst = sys.argv[1:4]
a = json.load(open(old)); b = json.load(open(new))
out, merged = {}, 0
for k in set(a) | set(b):
    if k in a and k in b and any(f['name'] == 'v2' for f in b[k]['fields']):
        e = copy.deepcopy(b[k]); e['fields'] = [f for f in e['fields'] if f['name'] != 'v2']; e['crc'] = a[k]['crc']
        out[k] = e; merged += 1
    else:
        out[k] = a.get(k) or b[k]
json.dump(out, open(dst, 'w'), indent='\t')
print(f'{len(out)} types ({merged} collision types in the current layout without v2) -> {dst}')
