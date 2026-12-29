# Step 9: Quests

[← Back to the guide](../README.md)

Each quest is a pair of JSON files for the PermanentEventQuest plugin: `<id>.raw.json` (the whole quest data) and `<id>.ext.json` (dates and GUID). Build each one by copying a working quest and changing only the fields that differ, found by diffing two vanilla or pack quests that differ only in what you’re changing.

| Quest | Stage | Area | Time, season |
| --- | --- | --- | --- |
| 10189 Elegy of the Barbarous Beast | Wounded Hollow (arena, ST401) | Arena | Arena |
| 10190 Barbarous Beast: Cliffs | Iceshard Cliffs (st104) | 16 | 22:00, Plenty |
| 10191 Barbarous Beast: Basin | Oilwell Basin (st103) | 15 | 14:00, Inclemency |
| 10192 Barbarous Beast: Dragon Capital | Ruins of Wyveria (ST105, value 327401792) | 15 | 18:00, Inclemency |

All four are slay quests: `_DataList._QuestType` 1 (KILL) and `_ClearCondition._TargetType` 2 (EM\_BOSS\_KILL). Hunt quests are 0 and 1. A slay quest refuses captures by design.

Fields to change for a new map (the diff of two 10-star pack quests showed these are the only map-specific ones):

- **Six stage references:** boss and small-monster `FieldID`, `_DataList` stage, endemic-life `FieldID`, the monster-set stage and the environment stage.
- `_SetAreaNo` (the area), `_AreaNo` 255, time of day, `_EnvType` season (FERTILITY 1272023808, ABNORMAL −1111779072, RUIN 1961958400).
- Quest text and message GUIDs, numbered per quest (`10191xxxx`).
- `_TargetIDValue` = the fixed ID (900089).

**The game ignores `_SetAreaNo` for a ported monster.** It places monsters from the species’ own spawn data, and to the game he’s a Chatacabra variant with no spot in Wyveria’s area 15, so he spawned by a camp. The runtime’s `area_fix` reads his area (`cEmModuleArea.get_CurrentAreaNo`), compares it with the quest’s area, and warps him to the game’s move point: `EnemyManager.get_FieldInfoManager().getAreaMovePos(stage, area)`, called with the `app.FieldDef.STAGE` number (4 for Wyveria, not the hashed value the quest file uses) and the area number.

Outside the arena (“locale” quests) the runtime also adds an area leash: a hunter in another area, or very far away, makes him drop the fight and search where he stands, instead of chasing across the map.

**Check:** the quest appears on the board, starts on the right map and area, and clears on the kill. The log shows `moveset: in area 15, the quest's area` or the warp line.

## Files in this folder

| File | What it is |
| --- | --- |
| `gen_quest_variants.py` | Quests 10190-10192 (Cliffs, Basin, Dragon Capital) as variants of 10189 (gen_registration.py). |
| `quest_variants.json` | Shared module used by the scripts here |

## Run

What the repo's `build_all.sh` runs for this step (variables and paths as set up in [Step 0](../Step%200%20-%20Setup/README.md)):

```sh
$P3 -I "$S9/gen_quest_variants.py" "$PORT/reframework/plugins/PermanentEventQuest/MagnamaloPort" "$S9/quest_variants.json"
```

---

[← Step 8 - Sound & Music](../Step%208%20-%20Sound%20%26%20Music/README.md) · [Step 10 - Gameplay Systems →](../Step%2010%20-%20Gameplay%20Systems/README.md)
