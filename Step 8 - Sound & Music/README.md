# Step 8: Sound: SE bank, music bank, external SFX

[← Back to the guide](../README.md)

Sound effects and music go through different systems. Effects come from the monster’s own bank, fired by the runtime at motion frames. Music lives in one resident bank that the whole game shares, which you have to extend rather than replace.

## Sound effects

Three files, under `natives/STM/Sound/`:

- `Wwise/MagnamaloPort/MagnamaloPort.sbnk.1.x64`: the monster’s bank (Wwise v145). Rise’s sounds are stored as they are: Rise’s Wwise Vorbis media plays in Wilds’ Wwise. Each Rise sound became one Sound + Play action + Event (161 of each), all under one parent with three attenuations.
- `UserData/11_TriggerInfoList/Enemy/EnemyBoss/Em1089_00_0_SoundTriggerInfoListData.user.3`: one `soundlib.SoundTriggerInfo` per cue: trigger ID → event ID, the joint it sounds from, follow on/off. Its `_Bank` field names the bank.
- `UserData/02_Container/Enemy/EnemyBoss/Em1089_00_0_ContainerListData.user.3`: the monster’s sound container list, pointing at the trigger list and the host’s sound helpers (foot materials, joint velocity, water depth).

The builder for these (`build_se_bank.py`, after `rise_sound_triggers.py`) reads each Rise motion’s sound tracks and the Rise sound lists, copies the media (and Teostra’s blast sounds from the Ascendance shell bank), builds the objects, and writes `sounds.lua` (motion → frame, Rise trigger; Rise trigger → alternative cues). The runtime finds the container’s cue list on spawn (`sound: found Magnamalo's cue list (173 cues)`) and calls `soundlib.SoundContainer.trigger(cue)` as each frame passes.

**Adding one new sound** is scripted: `add_sfx.py SRC BANK_IN BANK_OUT TRIG_IN TRIG_OUT --name NAME --volume DB` trims and encodes any audio as a 48 kHz PCM `.wem`, clones a template sound’s routing and attenuation, and appends a trigger. Wilds’ Vorbis needs Audiokinetic’s encoder, so new audio is stored as PCM: about 0.7 MB for 3.6 s stereo. Magnamalo’s grab warning is built this way.

## Music

`bgm_resident_ev.sbnk` holds all battle, title, hub and result music. The battle theme is picked by a **state** on the battle switch (224923306): the game reads the monster’s state from `SoundMusicEmDefine`, and the runtime rewrites that define for the port.

| Script | Adds |
| --- | --- |
| `build_music_bank.py` | A Rise battle theme (Rise bank v140 objects converted to v145; streamed tracks moved into the bank; a new state cloned from Zinogre’s branch). `--playlist/--wem/--tag` pick other Rise tracks (the Lava Caverns theme) |
| `build_remix_bank.py` | A second theme from a WAV (PCM): intro once, then a loop with a baked 20 ms crossfade |
| `build_clear_bank.py` | A quest-clear theme under both clear switches |
| `merge_bgm_banks.py` | Other monster mods’ additions to the same bank, so one bank carries all of them |

Wwise rules that broke music during development:

- **A node has exactly one parent.** One playlist under two switches made the whole resident bank fail to load: no title or hub music.
- **Walk each container’s parameter block field by field.** Stripping Rise’s RTPC curves at a fixed offset left half an entry, and all music went silent. `rtpc_offset()` in `build_music_bank.py` parses it properly and asserts every new container.
- After every bank build, check that every other object and media is byte-identical to the input.

**Check:** title, hub and result music still play; the battle theme starts on discovery; the log shows `battle theme: state A -> B`.

## Files in this folder

| File | What it is |
| --- | --- |
| `add_sfx.py` | Add one external sound effect to Magnamalo's SE bank and trigger list (0.12.104). |
| `build_clear_bank.py` | Add Rise's 'Quest Complete' as a quest-clear theme to bgm_resident_ev.sbnk (0.12.83). |
| `build_music_bank.py` | Add Magnamalo's Rise battle theme to Wilds' resident music bank (bgm_resident_ev.sbnk). |
| `build_remix_bank.py` | Add the 'Barbarous Beast - Dance Remix' as a second Magnamalo battle theme to bgm_resident_ev.sbnk. |
| `build_se_bank.py` | Build Magnamalo's sound bank for Wilds from the Rise banks, plus the trigger list and the runtime table. |
| `build_sound_userdata.py` | Trigger list and container list for Magnamalo's sound bank (see build_se_bank.py). |
| `merge_bgm_banks.py` | Merge other monster mods' additions to bgm_resident_ev.sbnk into ours. |
| `rcol_wilds.py` | REasy rcol access with a Wilds fix: MH Wilds rcol.28 shape records have no cmat block. |
| `reasy_env.py` | Shared module used by the scripts here |
| `rise_extract_bgm.py` | Extract Monster Hunter Rise music files (Wwise banks and packages) straight from the game's .pak files. |
| `rise_pull_wem.py` | Pull single Wwise tracks (.wem) out of Monster Hunter Rise's streamed music packages. |
| `rise_sound_triggers.py` | Collect Rise sound trigger keys from Magnamalo's motions and resolve them through the WEL event lists. |
| `rise_wwise.py` | Read Rise (Wwise bank v140) sound structure: events -> actions -> containers -> sounds, with parents, |
| `rsz_user.py` | REasy-backed .user file editing: load, clone instance subgraphs, set fields, rebuild. |
| `rszparse.py` | Minimal RSZ parser: walks every instance's fields with a template and checks byte consumption. |
| `templates/` | Template files the scripts fill in (see each script) |
| `wwise.py` | Minimal Wwise bank / AKPK package reader. |
| `wwtree.py` | Parse / rebuild a Wwise music-switch decision tree (bank v140/v145, 12-byte nodes). |

## Run

What the repo's `build_all.sh` runs for this step (variables and paths as set up in [Step 0](../Step%200%20-%20Setup/README.md)):

```sh
$PY -I "$S8/rise_sound_triggers.py"
$PY -I "$S8/build_se_bank.py"
$PY -I "$S8/build_sound_userdata.py"
B=$STM/Sound/Wwise/MagnamaloPort/MagnamaloPort.sbnk.1.x64
T=$STM/Sound/UserData/11_TriggerInfoList/Enemy/EnemyBoss/Em1089_00_0_SoundTriggerInfoListData.user.3
if [ -f "$PERILOUS" ]; then      # the grab warning sound (optional)
    $P3 -I "$S8/add_sfx.py" "$PERILOUS" "$B" "$B.new" "$T" "$T.new" --name magnamalo_perilous --volume -11
    mv "$B.new" "$B"; mv "$T.new" "$T"
fi
$P3 -I - "$REL" "$PORT" <<'EOF'
import sys, zipfile, os
rel, port = sys.argv[1:3]
z = zipfile.ZipFile(rel)
keep = ('natives/STM/Sound/Wwise/bgm_resident_ev.sbnk.1.X64',
        'natives/STM/gui/custom/enemyregistry/tiles/900089.tex.241106027',
        'natives/STM/gui/ui_texture/tex000000/tex_emicon_00/tex_emicon_em0152_00_1_imlm4.tex.241106027')
n = 0
for name in z.namelist():
    rel_name = name.split('/', 1)[1] if '/' in name else name
    if rel_name in keep:
        dst = os.path.join(port, rel_name); os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(z.read(name)); n += 1
assert n == len(keep), f'{n} of {len(keep)} found in {rel}'
print(n, 'files from the release')
EOF
echo; echo "done: $PORT"
```

---

[← Step 7 - Shells, Projectiles & VFX](../Step%207%20-%20Shells%2C%20Projectiles%20%26%20VFX/README.md) · [Step 9 - Quests →](../Step%209%20-%20Quests/README.md)
