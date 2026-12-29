-- Magnamalo port: hellfire shells (first pass).
--
-- Rise creates Magnamalo's hellfire with shell tracks in its motions (EmShell001 explosions, 007 bombs and gas
-- mines, 008 ground blasts, 301 bite / tail-stab blasts). shells_data.lua (scripts/build_shells.py) lists every
-- default-path track by motion and frame. When the playing motion crosses one, this module spawns a native Wilds
-- shell from Magnamalo's shell list: Em1089_00_ShellList / ShellCreatorInfo, one package per Rise hit set, so the
-- damage, knockback and Blastblight come from the converted Rise shell collider. The effects are Ajarakan's
-- explosion and warning visuals, recoloured to Magnamalo's purple/pink (scripts/build_hellfire_vfx.py:
-- Em1089 shell OEM -> em1089 effect provider -> recoloured efx, materials and textures).
--
-- Placement (first pass; no flying projectiles yet):
--   here       explodes at the track's joint (+ offset)
--   ground     explodes under Magnamalo
--   thrown     a bomb thrown at the hunter: a warning at their feet, then the blast after the flight time
--   mine       a gas mine left on the ground: a warning, then the blast after cfg.mine_delay
--   at_target  a blast placed on the hunter (with a warning)

local SD = require("magnamalo_port.shells_data")
local SH = {}
local env
local function log(fmt, ...) env.log(string.format(fmt, ...)) end
local PF = require("magnamalo_port.prof")
local F = require("magnamalo_port.fast")
local function XF(s) local h = F.xf(s); return h and h.obj end   -- 0.12.90: his kept transform

local HELLFIRE_OEM = "GameDesign/Enemy/Em1089/00/Shell/em1089_00_ShellOEM.pfb"   -- purple copy of Ajarakan's
local PREP = "prepShellShootingInfo(ace.user_data.ShellCreatorInfoDataBase.ShellCreatorInfoBase, System.Boolean, app.cAppShellShooter.overWriteOffset)"
local SHOOT = "shootShell(System.Int32, app.cShellShootingInfo, System.Action`1<ace.ShellBase>)"
local SHOOT_INFO = "shootShellWithInfo(System.Int32, System.Boolean, app.cAppShellShooter.overWriteOffset)"
local held = {}

-- No preload: the shell list's EffectParams reference the purple OEM, so the game loads it with Magnamalo's
-- shell data. (0.11.1 also called sdk.create_resource on it, which REFramework reported as a missing file at
-- quest load even though the effects themselves loaded fine.)
local function preload()
    if held.noted then return end
    held.noted = true
    log("hellfire: purple shell effects come with the shell data (%s)", HELLFIRE_OEM)
end

-- ------------------------------------------------------------------ positions
local function vec(x, y, z) return Vector3f.new(x, y, z) end
local function rotate(q, v)                       -- v rotated by quaternion q
    local x, y, z, w = q.x, q.y, q.z, q.w
    local tx, ty, tz = 2 * (y * v.z - z * v.y), 2 * (z * v.x - x * v.z), 2 * (x * v.y - y * v.x)
    return { x = v.x + w * tx + (y * tz - z * ty), y = v.y + w * ty + (z * tx - x * tz), z = v.z + w * tz + (x * ty - y * tx) }
end
-- 0.12.86: joints are looked up by name once per Magnamalo and kept (each lookup made a new game string, every frame
-- for every coat and orb). A joint that isn't there is looked up again after 2 s; a kept one that fails is dropped.
local function joint_get(s, tr, name)
    local c = s.jcache
    if not c then c = {}; s.jcache = c end
    local j = c[name]
    if j == nil or (type(j) == "number" and os.clock() >= j) then
        local ok, r = pcall(tr.call, tr, "getJointByName(System.String)", name)
        j = (ok and r and F.bind(r)) or (os.clock() + 2.0)      -- 0.12.90: kept as a cached-method handle
        c[name] = j
    end
    if type(j) == "number" then return nil end
    return j.obj, j
end
local function joint_at(s, tr, name)
    local j, h = joint_get(s, tr, name)
    if not j then return nil end
    local ok, p = pcall(h.call, "get_Position")
    if ok and p then return p end
    s.jcache[name] = nil
    return nil
end
local function joint_pos(s, name, ox, oy, oz)
    local tr = XF(s)
    local base
    -- "A>B" is a point between two joints, cfg.hf_coat_arm_t of the way from A to B (0.12.13: the forearm coats)
    -- 0.12.21: was `name and name:match(...)`, which keeps only match's first result, so b_name was always nil and
    -- the forearm coats were placed from Cog (the hips) and stayed put when he reared up (user screenshot)
    local a_name, b_name
    if name then a_name, b_name = name:match("^(.-)>(.+)$") end
    if a_name then
        local pa, pb = joint_at(s, tr, a_name), joint_at(s, tr, b_name)
        if pa and pb then
            local t = env.cfg.hf_coat_arm_t or 0.45
            base = { x = pa.x + (pb.x - pa.x) * t, y = pa.y + (pb.y - pa.y) * t, z = pa.z + (pb.z - pa.z) * t }
        end
        name = b_name
    end
    if not base and name and name ~= "" then base = joint_at(s, tr, name) end
    if not base then base = joint_at(s, tr, "Cog") or tr:call("get_Position") end
    local q = tr:call("get_Rotation")
    local sc = env.cfg.scale or 1
    local o = rotate(q, { x = ox * sc, y = oy * sc, z = oz * sc })
    return { x = base.x + o.x, y = base.y + o.y, z = base.z + o.z }
end
-- The hunter's position as the moveset sensed it this tick (s.ms.t, the same one homing uses). Up to 0.11.10 this
-- read Target:get_TargetPosition(), whose result had no usable x/y/z here, so every thrown bomb was silently
-- dropped (no warning, no blast) and the panel's test bomb errored.
local bomb_misses = 0
local function target_pos(s)
    local t = s.ms and s.ms.t
    if t and t.valid and t.px then return { x = t.px, y = t.py or 0, z = t.pz } end
    local ok, p = pcall(function()
        local tgt = s.em and s.em:get_field("Target")
        return tgt and tgt:call("get_TargetPosition")
    end)
    if ok and p and p.x then return { x = p.x, y = p.y, z = p.z } end
    if bomb_misses < 5 then
        bomb_misses = bomb_misses + 1
        log("hellfire: no hunter position for a thrown shell (moveset target %s)", t and tostring(t.valid) or "none")
    end
    return nil
end
local function feet(s) local p = XF(s):call("get_Position"); return { x = p.x, y = p.y, z = p.z } end
-- 0.12.29 (user clip: the SeriousWalk wisps started on the ground and slid through the floor): thrown bombs start at
-- the tip of the tail: Tail_05 pushed out along the Tail_04 -> Tail_05 line by cfg.bomb_tip_ext m (the blade), and never
-- lower than cfg.bomb_min_up m above his feet
local function tail_tip(s)
    local tr = XF(s)
    local a, b = joint_at(s, tr, "Tail_04"), joint_at(s, tr, "Tail_05")
    if not (a and b) then return nil end
    local dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
    local l = math.sqrt(dx * dx + dy * dy + dz * dz)
    local ext = (env.cfg.bomb_tip_ext or 1.2) * (env.cfg.scale or 1)
    local p = { x = b.x, y = b.y, z = b.z }
    if l > 1e-3 then p = { x = b.x + dx / l * ext, y = b.y + dy / l * ext, z = b.z + dz / l * ext } end
    local fy = feet(s).y + (env.cfg.bomb_min_up or 3.5)
    if p.y < fy then p.y = fy end
    return p
end

-- ------------------------------------------------------------------ spawning
local function place_shell(shell, pos)
    local go = shell and shell:call("get_GameObject")
    local tr = go and go:call("get_Transform")
    if tr then tr:call("set_Position(via.vec3)", vec(pos.x, pos.y, pos.z)) end
end

local start_pos_off      -- nil: not looked up yet; false: not usable
local function start_pos_offset(info)
    if start_pos_off ~= nil then return start_pos_off or nil end
    start_pos_off = false
    local td = info:get_type_definition()
    while td do
        local f = td:get_field("<StartPos>k__BackingField") or td:get_field("_StartPos") or td:get_field("StartPos")
        if f then
            local ft = f:get_type()
            local fn = ft and ft:get_full_name() or ""
            if fn:find("Nullable", 1, true) and fn:find("via.vec3", 1, true) then
                start_pos_off = f:get_offset_from_base()
                log("hellfire: StartPos at 0x%x (%s)", start_pos_off, fn)
            else
                log("hellfire: StartPos is %s, not Nullable<via.vec3>; start positions set after the shot", fn)
            end
            break
        end
        td = td:get_parent_type()
    end
    if start_pos_off == false then log("hellfire: no StartPos field on the shooting info; start positions set after the shot") end
    return start_pos_off or nil
end

-- Try the native path with an explicit start position first, then simpler ones (logged once).
local function shoot(s, uid, pos)
    local st = s.sh
    local shooter = s.character:get_field("_ShellShooter")
    if not shooter then return nil, "no shooter" end
    if st.path ~= "info" and st.path ~= "create" then
        local ok, shell = pcall(function()
            local data = shooter:get_field("_ShellCreatorInfoData")
            local ci = data:call("getCreatorInfoWithUniqueID(System.Int32)", uid)
            if not ci then error("no creator info " .. uid) end
            local info = shooter:call(PREP, ci, false, nil)
            if not info then error("prepShellShootingInfo returned nil") end
            -- ace.cShellShootingInfoBase.<StartPos>: Nullable<via.vec3> (0x30 today; value 16-aligned at +0x10).
            -- 0.12.77 (review): the offset is read from the type, and nothing is written if the field is gone or
            -- isn't a Nullable<via.vec3> any more (this path then fails and the next one is used)
            local off = start_pos_offset(info)
            if not off then error("StartPos field not found") end
            info:write_byte(off, 1)
            info:write_float(off + 0x10, pos.x); info:write_float(off + 0x14, pos.y); info:write_float(off + 0x18, pos.z)
            local no = shooter:call("getShellInfoNoWithUniqueID(System.Int32)", uid)
            return shooter:call(SHOOT, no, info, nil)
        end)
        if ok and shell then st.path = "shoot"; st.shoot_fails = 0; return shell end
        st.shoot_fails = (st.shoot_fails or 0) + 1
        if not st.warned_shoot then st.warned_shoot = true; log("hellfire: shootShell path failed (%s); this shell via shootShellWithInfo", tostring(shell)) end
        -- one failure (e.g. a full pool) no longer switches the path for the rest of the quest
        if st.shoot_fails >= 5 then st.path = "info"; log("hellfire: shootShell failed 5 times in a row; using shootShellWithInfo from now on") end
        local ok2, shell2 = pcall(shooter.call, shooter, SHOOT_INFO, uid, false, nil)
        if ok2 and shell2 then place_shell(shell2, pos); return shell2 end
        return nil, tostring(shell)
    end
    if st.path == "info" then
        local ok, shell = pcall(shooter.call, shooter, SHOOT_INFO, uid, false, nil)
        if ok and shell then place_shell(shell, pos); return shell end
        if not st.warned_info then st.warned_info = true; log("hellfire: shootShellWithInfo failed (%s); trying createShellWithInfo", tostring(shell)) end
        st.path = "create"
    end
    local ok, shell = pcall(s.character.call, s.character, "createShellWithInfo(System.Int32)", uid)
    if ok and shell then place_shell(shell, pos); return shell end
    return nil, tostring(shell)
end

local function spawn(s, uid, pos, why)
    local st = s.sh
    local shell, err = shoot(s, uid, pos)
    st.count = st.count + 1
    if shell then st.ok = st.ok + 1 else st.failed = st.failed + 1 end
    if st.count <= 12 or (not shell and st.failed <= 5) then
        log("hellfire: %s uid %d at (%.1f, %.1f, %.1f) via %s -> %s", why, uid, pos.x, pos.y, pos.z, tostring(st.path),
            shell and "ok" or ("failed: " .. tostring(err)))
    end
    return shell
end

-- One shell per frame: prepShellShootingInfo hands back shared shooting info, so two spawns in the same frame
-- both took the last start position (two bombs, but their two warnings drawn on one spot).
-- 0.12.88 (user: the hellfire dive's explosions had a light guard knockback, the dive itself a heavy one): shells made
-- for the dive's explosions are tagged (heavy_mark while they're queued); their GameObjects are kept for 6 s and
-- grab.lua turns a guard against them into a heavy (L) guard reaction
SH.heavy_go = {}
local heavy_mark = false
local function enqueue(s, uid, pos, why, cb, always)
    local q = s.sh.queue
    q[#q + 1] = { uid = uid, pos = pos, why = why, cb = cb, always = always, heavy = heavy_mark or nil }   -- always: cb(nil) on failure too
end
local function heavy_note(shell)
    local ok, go = pcall(shell.call, shell, "get_GameObject")
    if not ok or not go then return end
    local t = os.clock()
    for a, exp in pairs(SH.heavy_go) do if exp < t then SH.heavy_go[a] = nil end end
    SH.heavy_go[go:get_address()] = t + 6.0
end
function SH.is_heavy_go(addr)
    local exp = addr and SH.heavy_go[addr]
    return exp ~= nil and exp >= os.clock()
end


-- ------------------------------------------------------------------ flying projectiles (0.11.9)
-- Rise's hellfire bombs (OnibiBomb*) and gas mines (GasAreaBomb*) are EmShell007 projectiles: the bomb leaves along
-- Magnamalo's facing turned by its shot offsets, turns toward the hunter as far as its search cone allows and flies
-- straight, accelerating (3 m/s + 30 m/s^2), until it lands; the mine slides out along the ground, slowing, until its
-- fuse runs out. A purple orb shell (no damage) is moved along that path each frame and the blast shell is made
-- where the flight ends. Up to 0.11.8 nothing travelled: a warning appeared, then the blast.
-- panel: 1 lava rock, 2 ember, 3 soulfire wisp, 4 Rathalos fireball (0.12.14; purple, pink in Fury and the pink
-- stage), 5 none
-- 0.12.16: 5 hellfire gas cloud (the kinsect's blast dust: a hanging cloud that swells, then its detonation), 6 none
local ORB_KIND = { "rock", "ember", "wisp", "fireball", "dust" }
local function hot(s) return s and s.hf and (s.hf.fury or s.hf.level == 2) end
local function orb_kind(look, s)
    local k = ORB_KIND[look or 0]
    if (k == "fireball" or k == "dust") and hot(s) then k = k .. "_pink" end
    return k
end
local function is_dust(look) return ORB_KIND[look or 0] == "dust" end
-- 0.12.61 (user): the gas clouds and their detonations use Teostra's powder (kassent's Wilds Teostra, recoloured);
-- cfg.gas_vfx 2 = the 0.12.16 kinsect blast dust. Only the clouds (gas mines) and their blasts: every other
-- hellfire blast keeps its kinsect explosion.
local function teo_on() return env.cfg.gas_vfx ~= 2 and SD.teo ~= nil end
local function orb_uid(look, s)
    local k = orb_kind(look, s)
    if (k == "dust" or k == "dust_pink") and teo_on() then return k == "dust" and SD.teo.cloud or SD.teo.cloud_pink end
    return k and SD.orb_uid and SD.orb_uid[k] or nil
end
local function facing(s)
    local q = XF(s):call("get_Rotation")
    local fx, fz = 2 * (q.x * q.z + q.w * q.y), 1 - 2 * (q.x * q.x + q.y * q.y)
    local l = math.sqrt(fx * fx + fz * fz); if l > 1e-6 then fx, fz = fx / l, fz / l end
    return fx, fz
end
local function yaw_of(x, z) return math.deg(math.atan(x, z)) end
local function dir_of(yaw, pitch)
    local y, p = math.rad(yaw), math.rad(pitch)
    return { x = math.sin(y) * math.cos(p), y = math.sin(p), z = math.cos(y) * math.cos(p) }
end
local function wrap(a) return (a + 180) % 360 - 180 end
-- The shell's effect is drawn on a separate "body parent" object of its effect component
-- (app.mcShellCallEffect._BodyParentObject), refreshed in its lateUpdate (updateBodyParentTransform) from the
-- shell's move component, which our orbs do not have. Moving only the shell left the purple effect at the launch
-- point (0.11.9 in play). So the body object is moved too, every frame and again right after the game refreshes it.
local ORB_FX = {}            -- effect component address -> flight
local orb_logs = 0
local function set_go_pos(go, p)
    local tr = go and go:call("get_Transform")
    if tr then tr:call("set_Position(via.vec3)", vec(p.x, p.y, p.z)) end
end
-- 0.12.14: coat size. The provider element keeps its own scale; this scales the shell and the effect's parent object.
local function set_go_scale(go, k)
    local tr = go and go:call("get_Transform")
    if tr then tr:call("set_LocalScale(via.vec3)", vec(k, k, k)) end
end
local function move_orb(f)
    local p = f.draw or f.pos
    if f.shell then pcall(place_shell, f.shell, p) end
    local rescale = f.scale and f.scale ~= f.scaled
    if rescale and f.shell then
        local ok, go = pcall(f.shell.call, f.shell, "get_GameObject")
        if ok and go then pcall(set_go_scale, go, f.scale) end
    end
    if f.fxc then
        local ok, body = pcall(f.fxc.get_field, f.fxc, "_BodyParentObject")
        if ok and body then
            pcall(set_go_pos, body, p)
            if rescale then pcall(set_go_scale, body, f.scale) end
        end
    end
    if rescale then f.scaled = f.scale end
end
-- ------------------------------------------------------------------ kinsect explosions (0.12.17)
-- Every hellfire blast is drawn as the kinsect's blast-dust explosion (purple, pink in Fury and the pink stage) on a
-- twin shell with the same hit set, so damage and radius are unchanged; the homing dive's landing (OnibiExplosionB,
-- 2,544) keeps Ajarakan's ember (user). Each one can bring a half-second point-light flash (Nu Udra's light).
local function scale_shell(shell, pos, size)
    if not shell or not size or size == 1 then return end
    local rec = { shell = shell, pos = pos, scale = size }
    local ok, fxc = pcall(shell.get_field, shell, "_CallEffectComponent")
    if ok then rec.fxc = fxc end
    move_orb(rec)
end
local function flash(s, pos, pink, why)
    if env.cfg.blast_light == false or not SD.orb_uid or not SD.orb_uid.flash then return end
    enqueue(s, pink and SD.orb_uid.flash_pink or SD.orb_uid.flash, pos, why .. " flash")
end
-- a kinsect explosion: dust = the dust shell uid; size = the visual's scale before the panel's explosion size
local function dust_boom(s, dust, pos, why, size, pink)
    local k = (size or 1) * (env.cfg.kinsect_size or 1.2)
    enqueue(s, dust, pos, why, function(shell) pcall(scale_shell, shell, pos, k) end)
    flash(s, pos, pink, why)
end
-- 0.12.20: a gas-mine (cloud) detonation. The hit and the look are two shells: the hit is a sphere tier sized to
-- the drawn explosion (cfg.blast_radius m of explosion radius per unit of scale) at ground level, with the flash
-- light as its only look; the dust explosion is a no-damage shell lifted by cfg.blast_lift x its radius, so the whole
-- ball shows above ground (user: "only half of the explosion is seen above ground"). Rise's own mine hit was a 6 m
-- capsule lying along world X, which is why the old hit and the drawn cloud never matched.
local blast_marks = {}
-- blast sounds, spread at least 0.07 s apart so a row of explosions (the topple's) sounds like a row
local function blast_snd(s, snd)
    if not snd or not env.blast_sound then return end
    local st = s.sh
    local now = st.now or (env.clock and env.clock() or os.clock())
    local t = math.max(now, st.snd_next or 0)
    st.snd_next = t + 0.07
    if t <= now then env.blast_sound(s, snd)
    else st.pending[#st.pending + 1] = { at = t, why = "blast sound", fn = function() env.blast_sound(s, snd) end } end
end
local function mine_boom(s, pos, why, size, pink, snd, lift_override)
    local teo = teo_on()
    local k = (size or 1) * (teo and (env.cfg.teo_blast_size or 1.5) or (env.cfg.kinsect_size or 1.5))
    local rvis = (env.cfg.blast_radius or 1.5) * k
    local tiers, tier = SD.mine_tiers, nil
    if tiers and #tiers > 0 then
        tier = tiers[#tiers]
        for _, t in ipairs(tiers) do if t.r >= rvis - 0.5 then tier = t; break end end
    end
    if tier and SD.orb_uid.boom then
        enqueue(s, pink and tier.pink or tier.purple, pos, why .. " hit r" .. tier.r)
        local lift = lift_override or (teo and (env.cfg.teo_blast_lift or 0.33) or (env.cfg.blast_lift or 0.8))
        local up = { x = pos.x, y = pos.y + lift * rvis, z = pos.z }
        local look = teo and (pink and SD.teo.blast_pink or SD.teo.blast) or (pink and SD.orb_uid.boom_pink or SD.orb_uid.boom)
        enqueue(s, look, up, why, function(shell) pcall(scale_shell, shell, up, k) end)
        blast_marks[#blast_marks + 1] = { x = pos.x, y = pos.y, z = pos.z, r = tier.r, vis = rvis, ly = up.y, t = os.clock() }
    else                                                    -- older data: the 0.12.17 single shell
        enqueue(s, pink and SD.dust_blast.pink or SD.dust_blast.purple, pos, why, function(shell) pcall(scale_shell, shell, pos, k) end)
        flash(s, pos, pink, why)
    end
    blast_snd(s, snd)
end
-- debug: the last gas-mine hits (red: hit sphere, white: the explosion's assumed size) for 3 s
function SH.draw_blasts()
    if not env.cfg.show_blast_hits or not draw then return end
    local now = os.clock()
    for i = #blast_marks, 1, -1 do
        local m = blast_marks[i]
        if now - m.t > 3 then table.remove(blast_marks, i)
        elseif draw.sphere then
            draw.sphere(Vector3f.new(m.x, m.y, m.z), m.r, 0x600000FF, true)
            draw.sphere(Vector3f.new(m.x, m.ly, m.z), m.vis, 0x40FFFFFF, true)
        end
    end
end

-- the explosions that keep Ajarakan's ember: the homing dive's landing, and BackBiteExplosion's bite (0.12.18, user)
local function is_ember_kept(uid)
    if env.cfg.dive_ember ~= false and uid == SD.shell_uid.OnibiExplosionB then return true end
    if env.cfg.bite_ember ~= false and uid == SD.shell_uid.BackBiteExplosion then return true end
    return false
end
-- a blast at pos: the kinsect twin when there is one (and the panel has them on), else the shell as it is
local function blast(s, uid, pos, why, snd)
    -- 0.12.65 (user): the hellfire dive's landing (OnibiExplosionB) is a gas explosion (the gas-cloud blast and its
    -- hit), cfg.dive_gas_size x the gas blast size, on the ground (no height offset)
    if env.cfg.dive_gas ~= false and uid == SD.shell_uid.OnibiExplosionB then
        mine_boom(s, pos, why .. " (gas)", env.cfg.dive_gas_size or 2.0, hot(s), "gasmine", 0.0)
        return
    end
    -- 0.12.46 (user): the kept ember explosions (BackBiteExplosion's bite, the dive landing) came from track shells
    -- with no sound of their own; they get the hellfire blast sound
    if not snd and is_ember_kept(uid) and env.cfg.ember_sound ~= false then snd = "mine" end
    blast_snd(s, snd)
    local tw = SD.dust_twin and SD.dust_twin[uid]
    if tw and env.cfg.kinsect_blasts ~= false and not is_ember_kept(uid) then
        local pink = hot(s)
        local r = SD.radius and SD.radius[uid] or 2.0
        local size = math.max(0.8, math.min(4.0, (r > 0 and r or 2.0) / 2.0))
        dust_boom(s, pink and tw.pink or tw.purple, pos, why, size, pink)
        return
    end
    enqueue(s, uid, pos, why)
end

local function orb_report(f)
    if orb_logs >= 4 or not f.shell then return end
    orb_logs = orb_logs + 1
    local function where(go)
        local ok, p = pcall(function() return go:call("get_Transform"):call("get_Position") end)
        return ok and p and string.format("(%.1f, %.1f, %.1f)", p.x, p.y, p.z) or "none"
    end
    local okb, body = pcall(function() return f.fxc and f.fxc:get_field("_BodyParentObject") end)
    log("hellfire: %s orb %.2f s in: path (%.1f, %.1f, %.1f), shell %s, effect object %s, effect component %s", f.why, f.t,
        f.pos.x, f.pos.y, f.pos.z, where(f.shell:call("get_GameObject")), okb and body and where(body) or "none",
        f.fxc and "found" or "missing")
end
local function install_orb_hook()
    local t = sdk.find_type_definition("app.mcShellCallEffect")
    local m = t and t:get_method("updateBodyParentTransform")
    if not m then log("hellfire: updateBodyParentTransform not found; orbs moved per frame only"); return end
    -- 0.12.86: runs for every shell effect in the game each frame; with none of his own effects up, both halves
    -- return at once without touching the hook storage
    sdk.hook(m, PF.wrap("hook: shell effects", function(args)
        if not next(ORB_FX) then return end
        thread.get_hook_storage().f = ORB_FX[sdk.to_int64(args[2])]
    end), PF.wrap("hook: shell effects (after)", function(r)
        if not next(ORB_FX) then return r end
        local st = thread.get_hook_storage()
        local f = st and st.f
        if f and not f.done then move_orb(f) end
        return r
    end))
end

local function kill_orb(f)
    if f.fxc then ORB_FX[f.fxc:get_address()] = nil end
    if f.go_addr then SH.coat_go[f.go_addr] = nil; f.go_addr = nil end
    if not f.shell then return end
    local ok = pcall(f.shell.call, f.shell, "forceLifeEnd")
    if not ok then pcall(function()
        local tr = f.shell:call("get_GameObject"):call("get_Transform")
        tr:call("set_Position(via.vec3)", vec(f.pos.x, f.pos.y - 500, f.pos.z))
    end) end
    f.shell = nil
end
-- 0.12.7: the soulfire (efx 951/952, from Mizutsune's Soulseer eye) is a one-shot burst, not a loop: its glow
-- fades in over 5 frames and out over 60, its flame particles live 50 frames. Mizutsune re-requests it all the time;
-- a shell plays it once. So the wisp bombs went dark after a second or two of flight (user clip) and the coats did
-- too. Soulfire shells are now re-made every hf_aura_renew seconds (default 1.0); the old one keeps following its
-- owner for FADE_TIME while its particles die out, then it is ended.
local FADE_TIME = 0.6     -- 0.12.8: 1.2 kept ~2.2 shells per coat alive; the glow is mostly gone by 0.6 s
local function fade_out(s, old, follow, now)
    if not old or not old.shell then return end
    old.follow, old.kill_at = follow, now + FADE_TIME
    if old.fxc then ORB_FX[old.fxc:get_address()] = old end
    local st = s.sh
    st.fading = st.fading or {}
    st.fading[#st.fading + 1] = old
end
local function fading_tick(s, now)
    local st = s.sh
    for i = #(st.fading or {}), 1, -1 do
        local o = st.fading[i]
        if now >= o.kill_at then
            table.remove(st.fading, i); pcall(kill_orb, o)
        else
            local f = o.follow
            if f then o.pos, o.draw = f.pos or o.pos, f.draw end
            move_orb(o)
        end
    end
end
-- re-make a flight's soulfire orb under it (wisp look only; the rock and ember effects loop on their own)
local function renew_flight_orb(s, f, now)
    local renew = env.cfg.hf_aura_renew or 1.0
    if not f.orb_uid or f.orb_kind ~= "wisp" or not f.shell or f.renewing or renew <= 0 then return end
    if now - (f.orb_t0 or now) < renew then return end
    f.renewing = now
    enqueue(s, f.orb_uid, f.draw or f.pos, f.why .. " orb", function(shell)
        f.renewing = nil
        local t = s.sh.now or now
        f.orb_t0 = t
        if not shell then return end
        if f.done then pcall(kill_orb, { shell = shell, pos = f.pos }); return end
        fade_out(s, { shell = f.shell, fxc = f.fxc, pos = f.pos, draw = f.draw }, f, t)
        f.shell, f.fxc = shell, nil
        local ok, fxc = pcall(shell.get_field, shell, "_CallEffectComponent")
        if ok and fxc then f.fxc = fxc; ORB_FX[fxc:get_address()] = f end
        move_orb(f)
        s.sh.renewed = (s.sh.renewed or 0) + 1
    end, true)
end
local function add_flight(s, f, look)
    local st = s.sh
    st.flights[#st.flights + 1] = f
    local ou = orb_uid(look, s)
    if ou then
        f.orb_uid, f.orb_kind = ou, orb_kind(look, s)
        local size = env.cfg.bomb_size or 1
        if f.kind == "bomb" and size ~= 1 then f.scale = size end
        enqueue(s, ou, f.pos, f.why .. " orb", function(shell)
            if f.done then pcall(kill_orb, { shell = shell, pos = f.pos }); return end
            f.shell = shell
            f.orb_t0 = s.sh.now
            local ok, fxc = pcall(shell.get_field, shell, "_CallEffectComponent")
            if ok and fxc then f.fxc = fxc; ORB_FX[fxc:get_address()] = f end
            move_orb(f)
        end)
    end
    st.flown = (st.flown or 0) + 1
end

local function launch_bomb(s, sid, from, now)
    local b = SD.bomb and (SD.bomb[sid] or SD.bomb.OnibiBomb)
    local t = target_pos(s)
    if not b or not t or not t.x or not from or not from.x then return false end
    local v0, acc, vmax, life, yoff, pup, cl, cr, cu, cd = table.unpack(b)
    local fx, fz = facing(s)
    local syaw, spitch = wrap(yaw_of(fx, fz) + yoff), pup
    -- aim at the hunter's feet + 0.5 m, inside the search cone around the shot direction
    local dx, dy, dz = t.x - from.x, (t.y + 0.5) - from.y, t.z - from.z
    local h = math.sqrt(dx * dx + dz * dz)
    local tyaw, tpitch = yaw_of(dx, dz), math.deg(math.atan(dy, math.max(h, 0.01)))
    local dyaw = math.max(-cr, math.min(cl, wrap(tyaw - syaw)))
    local dpitch = math.max(-cd, math.min(cu, tpitch - spitch))
    local dir = dir_of(syaw + dyaw, spitch + dpitch)
    local fireball = env.cfg.bomb_style ~= "drift"
    if fireball then
        -- 0.12.32 (user): Rathalos-style fireballs: aimed once at the hunter's feet (+0.5 m) when thrown, then a
        -- straight, fast shot with no hover and no steering; they burst on the hunter, on the ground or out of range
        local l = math.sqrt(dx * dx + dy * dy + dz * dz)
        if l > 1e-3 then dir = { x = dx / l, y = dy / l, z = dz / l } end
        local sp = env.cfg.fireball_speed or 24.0
        v0, acc, vmax, life = sp, 0, sp, 45 / sp + 0.5
    end
    local aimed = math.abs(wrap(tyaw - syaw) - dyaw) < 1 and math.abs((tpitch - spitch) - dpitch) < 1
    local ground = math.min(t.y, feet(s).y)
    add_flight(s, { kind = "bomb", why = sid, pos = { x = from.x, y = from.y, z = from.z }, dir = dir, v = v0, acc = acc,
                    vmax = vmax, t = 0, life = life, went = 0, reach = 45, ground = ground, blast = SD.shell_uid[sid], owner = s,
                    g0 = feet(s).y, x0 = from.x, z0 = from.z, y_start = from.y, fireball = fireball or nil,
                    phase = math.random() * 6.28 },
               env.cfg.bomb_look)
    if env.cfg.bomb_look == #ORB_KIND + 1 then        -- no orb ("None"): show where it will land, as before
        local land = aimed and { x = t.x, y = t.y, z = t.z } or nil
        if land then enqueue(s, SD.sign_uid, land, sid .. " warning") end
    end
    return true
end

local BREATH = { [8482] = true, [8483] = true, [8484] = true, [8485] = true }     -- LargeBreath motions
local function launch_mine(s, sid, from, now, flank)
    local mi = SD.mine and SD.mine[sid]
    if not mi then return false end
    local fx, fz = facing(s)
    local dir = dir_of(yaw_of(fx, fz) + mi[1], 0)
    local fuse = mi[3] * (env.cfg.mine_delay / 2.0)   -- the fuse slider (2.0 = Rise) stretches the wait, not the slide
    local slide = mi[2]
    local v0, acc = mi[4] or 7.0, mi[5] or -2.5        -- Rise: 7 m/s, -2.5 m/s^2 (I/J/H); 11 m/s, -4 or -7 (A-G)
    local stop = { x = from.x + dir.x * slide, y = from.y, z = from.z + dir.z * slide }
    local dust = is_dust(env.cfg.mine_look)
    -- the gas cloud is its own warning (Rise: the omen smoke is the mine); the other looks keep the ground sign
    if not dust then enqueue(s, SD.sign_uid, stop, sid .. " warning") end
    if dust and env.mine_sound then env.mine_sound(s) end
    -- only the Large Breath's puffs (2,290-293) burst on the hunter; every other mine slides its full Rise distance
    local key = s.bank and s.bank >= 0 and ((s.bank << 12) | s.mid) or -1
    add_flight(s, { kind = "mine", why = sid, pos = { x = from.x, y = from.y + 0.6, z = from.z }, dir = dir, v = v0, acc = acc,
                    vmax = 100, t = 0, life = fuse, went = 0, reach = slide, blast = SD.shell_uid[sid], ground_y = from.y,
                    stop = stop, contact = BREATH[key] == true, flank = flank }, env.cfg.mine_look)
    return true
end

local function flights_tick(s, now)
    local st = s.sh
    local dt = math.max(0, math.min(0.1, now - (st.flight_now or now)))
    st.flight_now = now
    for i = #st.flights, 1, -1 do
        local f = st.flights[i]
        f.t = f.t + dt
        local acc = f.acc
        if f.kind == "bomb" and not f.fireball then
            -- 0.12.1: Rise's numbers (3 m/s + 30/s^2, 5 s life) taken as m/s^2 made the bombs cross 15 m in about a
            -- second; read as a slow build-up (x0.1 by default) they drift out and pick up speed over ~2 s, as in Rise.
            acc = acc * (env.cfg.bomb_accel or 0.1)
            -- and they keep steering gently toward the hunter's chest
            local ht = s.ms and s.ms.t
            local rate = math.rad(env.cfg.bomb_homing or 40) * dt
            if ht and ht.valid and ht.px and rate > 0 then
                local aim_y = ht.py + 0.9
                -- 0.12.30 (user: still too low): cruise at the launch height and only dive at the hunter in the last
                -- cfg.bomb_dive m (horizontal)
                local hd = math.sqrt((ht.px - f.pos.x) ^ 2 + (ht.pz - f.pos.z) ^ 2)
                if f.y_start and hd > (env.cfg.bomb_dive or 8.0) then aim_y = math.max(aim_y, f.y_start) end
                local tx, ty, tz = ht.px - f.pos.x, aim_y - f.pos.y, ht.pz - f.pos.z
                local tl = math.sqrt(tx * tx + ty * ty + tz * tz)
                if tl > 0.5 then
                    tx, ty, tz = tx / tl, ty / tl, tz / tl
                    local c = math.max(-1, math.min(1, f.dir.x * tx + f.dir.y * ty + f.dir.z * tz))
                    local ang = math.acos(c)
                    if ang > 1e-4 then
                        local k = math.min(1, rate / ang)
                        local nx, ny, nz = f.dir.x + (tx - f.dir.x) * k, f.dir.y + (ty - f.dir.y) * k, f.dir.z + (tz - f.dir.z) * k
                        local nl = math.sqrt(nx * nx + ny * ny + nz * nz)
                        if nl > 1e-6 then f.dir = { x = nx / nl, y = ny / nl, z = nz / nl } end
                    end
                end
            end
        end
        -- 0.12.13: hellfire wisps hang in the air for a moment before they shoot (Rise); panel "Wisp hover"
        local hover = (f.kind == "bomb" and not f.fireball) and (env.cfg.bomb_hover or 0.8) or 0
        local ft = f.t - hover
        local v = ft < 0 and 0 or math.max(0, math.min(f.vmax, f.v + acc * ft))
        local step = math.min(v * dt, math.max(0, f.reach - f.went))
        f.went = f.went + step
        f.pos = { x = f.pos.x + f.dir.x * step, y = f.pos.y + f.dir.y * step, z = f.pos.z + f.dir.z * step }
        if f.kind == "bomb" and f.g0 and (env.cfg.bomb_floor ~= false or f.fireball) then
            -- 0.12.29: stay above the ground between Magnamalo's feet and the hunter's (straight line between the two
            -- heights), cfg.bomb_clear m up, until the last 3 m; the old check only knew one ground height, so over a
            -- rise or onto a raised hunter the bomb flew inside the terrain and was hidden until it went off
            local ht = s.ms and s.ms.t
            if ht and ht.valid and ht.px then
                local tot = math.sqrt((ht.px - f.x0) ^ 2 + (ht.pz - f.z0) ^ 2)
                local left = math.sqrt((ht.px - f.pos.x) ^ 2 + (ht.pz - f.pos.z) ^ 2)
                local u = tot > 0.1 and math.max(0, math.min(1, 1 - left / tot)) or 1
                f.line_y = f.g0 + (ht.py - f.g0) * u
                if left > 3.0 and not f.fireball and env.cfg.bomb_floor ~= false then
                    local floor = f.line_y + (env.cfg.bomb_clear or 1.0)
                    if f.pos.y < floor then
                        f.pos.y = floor
                        if f.dir.y < 0 then
                            local hl = math.sqrt(f.dir.x * f.dir.x + f.dir.z * f.dir.z)
                            if hl > 1e-4 then f.dir = { x = f.dir.x / hl, y = 0, z = f.dir.z / hl } end
                        end
                        f.floored = (f.floored or 0) + 1
                    end
                end
            end
        end
        if f.fireball then
            f.draw = nil
        elseif f.kind == "bomb" and (env.cfg.bomb_wisp or 0.3) > 0 then
            -- a wispy sway across the flight line (drawn only; the path itself stays straight)
            local amp = env.cfg.bomb_wisp or 0.3
            local sx, sz = -f.dir.z, f.dir.x
            local w = math.sin(f.t * 7.0 + (f.phase or 0)) * amp
            local u = math.cos(f.t * 5.0 + (f.phase or 0)) * amp * 0.6
            f.draw = { x = f.pos.x + sx * w, y = f.pos.y + u, z = f.pos.z + sz * w }
        end
        if f.kind == "mine" and f.orb_kind and f.orb_kind:sub(1, 4) == "dust" then
            -- 0.12.16 swell: the cloud grows over Rise's fuse (1.7 / 2.3 / 3.3 s) from mine_swell_from to full size
            -- (eased), then puffs up a little more in the last mine_pop seconds before it goes off
            local life = math.max(0.1, f.life)
            local u = math.min(1, f.t / life)
            local e = u * u * (3 - 2 * u)
            local from = env.cfg.mine_swell_from or 0.55
            local k = from + (1 - from) * e
            local pop = env.cfg.mine_pop or 0.3
            local left = life - f.t
            if pop > 0 and left < pop then k = k * (1 + (env.cfg.mine_pop_scale or 0.2) * (1 - left / pop)) end
            f.scale = (env.cfg.mine_size or 1.0) * k * (teo_on() and (env.cfg.teo_cloud_size or 1.0) or 1.0)
            -- 0.12.61: the cloud is drawn this far above the mine (the mine itself slides on the ground)
            local cy = teo_on() and (env.cfg.teo_cloud_y or 0.0) or (env.cfg.kinsect_cloud_y or 0.0)
            f.draw = cy ~= 0 and { x = f.pos.x, y = f.pos.y + cy, z = f.pos.z } or nil
        end
        move_orb(f)
        pcall(renew_flight_orb, s, f, now)
        if not f.reported and f.t >= 0.25 then f.reported = true; pcall(orb_report, f) end
        local landed
        if f.kind == "bomb" then
            -- explode only on the ground or on the hunter (bombs never touch each other), or when out of range / life
            local ht = s.ms and s.ms.t
            local hit_hunter = false
            if ht and ht.valid and ht.px then
                local d2 = (f.pos.x - ht.px) ^ 2 + (f.pos.y - (ht.py + 0.9)) ^ 2 + (f.pos.z - ht.pz) ^ 2
                hit_hunter = d2 < 1.3 * 1.3
                f.ground = math.min(f.ground, ht.py)
            end
            f.why_end = hit_hunter and "hunter" or (f.pos.y <= math.max(f.ground, f.line_y or f.ground) + 0.1 and "ground") or (f.went >= f.reach - 0.05 and "range")
                        or (f.t >= f.life + hover and "life") or nil
            landed = f.why_end ~= nil
        else
            -- 0.12.3: the Large Breath's gas puffs (EmShell007, like the bombs) go off when they touch the hunter on
            -- their way out; up to 0.12.2 the straight-ahead one (GasAreaBombH) always slid its full 9.4 m and burst
            -- behind a hunter standing under Magnamalo's head. Other mines are unchanged (0.12.3 hotfix).
            local ht = s.ms and s.ms.t
            if f.contact and env.cfg.mine_contact ~= false and ht and ht.valid and ht.px then
                local dh2 = (f.pos.x - ht.px) ^ 2 + (f.pos.z - ht.pz) ^ 2
                if dh2 < 1.6 * 1.6 and math.abs(f.pos.y - (ht.py + 0.6)) < 2.0 then
                    f.why_end = "hunter"; f.stop = nil
                    f.ground_y = ht.py
                end
            end
            landed = f.why_end ~= nil or f.t >= f.life
        end
        if landed then
            f.done = true
            table.remove(st.flights, i)
            pcall(kill_orb, f)
            local at = f.kind == "mine" and { x = f.pos.x, y = f.ground_y, z = f.pos.z } or f.pos
            if f.kind == "bomb" and at.y < f.ground then at = { x = at.x, y = f.ground, z = at.z } end
            local buid = f.blast
            if f.kind == "mine" and f.orb_kind and f.orb_kind:sub(1, 4) == "dust" and SD.dust_blast then
                -- 0.12.16: the dust detonation on the mine's own hit set (same damage and radius), purple or pink by
                -- the state at the moment it goes off, scaled with the cloud
                -- 0.12.17: kinsect explosion size and flash (dust_boom)
                local pink = hot(s)
                local size = (env.cfg.mine_size or 1.0) * (1 + (env.cfg.mine_pop_scale or 0.2))
                mine_boom(s, at, f.why, size, pink)         -- its sound: the blast_sound call below
                -- 0.12.17 FlyGas: two more blasts either side of the cloud, a moment apart (in place of Rise's three
                -- OnibiExplosionD, which drew Ajarakan's ember over the cloud)
                if f.flank then
                    local sx, sz = -f.dir.z, f.dir.x
                    local gap = (env.cfg.flygas_spread or 0.9) * (env.cfg.mine_size or 1.0)
                    local dt = env.cfg.flygas_stagger or 0.15
                    for n, side in ipairs({ 1, -1 }) do
                        local p = { x = at.x + sx * gap * side, y = at.y, z = at.z + sz * gap * side }
                        st.pending[#st.pending + 1] = { at = now + dt * n, why = f.why .. " flank", fn = function()
                            local pk = hot(s)
                            mine_boom(s, p, f.why .. " flank", size, pk, "gasmine")
                        end }
                    end
                end
                buid = nil
            end
            if buid then
                if f.flank then
                    -- other mine looks: the same two side blasts on the mine's own shell
                    local sx, sz = -f.dir.z, f.dir.x
                    local gap = (env.cfg.flygas_spread or 0.9) * (env.cfg.mine_size or 1.0)
                    local dt = env.cfg.flygas_stagger or 0.15
                    for n, side in ipairs({ 1, -1 }) do
                        st.pending[#st.pending + 1] = { at = now + dt * n, uid = buid, why = f.why .. " flank", snd = "mine",
                                                        pos = { x = at.x + sx * gap * side, y = at.y, z = at.z + sz * gap * side } }
                    end
                end
                blast(s, buid, at, f.why)
            end
            -- 0.12.63: the gas clouds' detonation has its own kind (Teostra's sound or the old one, panel)
            local dustmine = f.kind == "mine" and f.orb_kind and f.orb_kind:sub(1, 4) == "dust"
            if env.blast_sound then env.blast_sound(s, f.kind == "bomb" and "wisp" or (dustmine and "gasmine" or "mine")) end
            if (st.flight_logs or 0) < 30 then
                st.flight_logs = (st.flight_logs or 0) + 1
                log("hellfire: %s %s %.1f m in %.2f s, blast at (%.1f, %.1f, %.1f)%s", f.why, f.kind == "bomb" and "flew" or "slid",
                    f.went, f.t, at.x, at.y, at.z, (f.why_end and (" (" .. f.why_end .. ")") or "") ..
                    (f.kind == "bomb" and f.g0 and string.format("; started %.1f m above his feet, held above the ground %d ticks",
                        f.y_start - f.g0, f.floored or 0) or ""))
            end
        end
    end
end

-- ------------------------------------------------------------------ hellfire auras (0.12.0, reworked 0.12.3)
-- A clad part carries a soulfire aura pinned to its joint (moved each frame, and after the effect's own refresh via
-- the orb hook). 0.12.3: the aura shells live an hour (Hellfire_OrbAura / _OrbAuraPink, smaller and translucent in the
-- provider) instead of a 5 s orb re-made every 4.4 s; up to 0.12.2 a single failed re-make left the part bare for
-- good (the callback never came, so the aura stayed "spawning"). The kind ("aura" purple, "aura_pink" in Fury / the
-- pink stage) can change while the part stays clad: the new one is made first, then the old one is ended.
-- 0.12.6: the coats still vanished in play. The shell lives an hour, but the soulfire effect it carries is not a loop
-- (see FADE_TIME), and a shell can also be ended by the game; nothing noticed either. So each coat is re-made every
-- hf_aura_renew seconds (1.0 since 0.12.7; 0.12.6 used 4, longer than the effect lasts) with the old one fading under
-- the new one, and a coat whose shell is gone is re-made at once.
local aura_logs = 0
-- 0.12.88 (user: touching a clad part outside an attack gave blastblight): every shell is Em1089_00_Shell.pfb, with a
-- hit controller and the shell attack collider, so the coat shells sitting on his body could hit the hunter. Coats
-- are only a look (the hellfire hits are separate blast shells), so a coat's hit controller and collider are
-- switched off as it is made.
local disarm_logs = 0
SH.coat_go = {}          -- coat shell GameObject address -> true (hitdebug turns their hits down)
local function disarm(shell, rec)
    local go = shell:call("get_GameObject")
    if not go then return end
    rec.go_addr = go:get_address()
    SH.coat_go[rec.go_addr] = true
    local done = {}
    for _, tn in ipairs({ "app.ShellHitController", "app.HitController", "via.physics.RequestSetCollider" }) do
        local okc, c = pcall(go.call, go, "getComponent(System.Type)", sdk.typeof(tn))
        if okc and c then
            local ok = pcall(c.call, c, "set_Enabled", false)
            done[#done + 1] = tn:match("([^%.]+)$") .. (ok and " off" or " (no switch)")
        end
    end
    if disarm_logs < 3 then disarm_logs = disarm_logs + 1; log("hellfire: coat shell hits disarmed: %s", table.concat(done, ", ")) end
end
local function shell_alive(shell)
    local ok, go = pcall(shell.call, shell, "get_GameObject")
    if not ok or not go then return false end
    local okv, valid = pcall(go.call, go, "get_Valid")
    if okv and valid == false then return false end
    return true
end
-- 0.12.14: per-part placement and size from the panel (body frame: x out to the side, y up, z forward; the right
-- arm mirrors x so "out" is outward for both arms)
local function coat_group(key) return key:sub(1, 3) == "arm" and "arm" or key end
local function aura_adj(key)
    local c, g = env.cfg, coat_group(key)
    local x = c["coat_" .. g .. "_x"] or 0
    if key == "armR" then x = -x end
    return x, c["coat_" .. g .. "_y"] or 0, c["coat_" .. g .. "_z"] or 0,
        (c.coat_size or 1) * (c["coat_" .. g .. "_s"] or 1)
end
local function aura_pos(a, s, key)
    local x, y, z = aura_adj(key or "")
    return joint_pos(s, a.joint, (a.ox or 0) + x, (a.oy or 0) + y, (a.oz or 0) + z)
end
local function auras_tick(s, now)
    local st = s.sh
    local renew = env.cfg.hf_aura_renew or 1.0
    st.aura_made, st.aura_lost = st.aura_made or 0, st.aura_lost or 0
    for key, a in pairs(st.auras) do
        if a.spawning and now - a.spawning > 3.0 then a.spawning = nil end       -- never answered: try again
        if a.want and env.cfg.hf_auras ~= false then
            a.pos = aura_pos(a, s, key)
            local _, _, _, size = aura_adj(key)
            if a.cur and now - (a.checked or 0) > 0.5 then
                a.checked = now
                if a.cur.shell and not shell_alive(a.cur.shell) then
                    st.aura_lost = st.aura_lost + 1
                    if aura_logs < 40 then aura_logs = aura_logs + 1
                        log("hellfire: coat effect %s was gone after %.1f s; re-making it", key, now - a.cur.t0) end
                    if a.cur.fxc then ORB_FX[a.cur.fxc:get_address()] = nil end
                    if a.cur.go_addr then SH.coat_go[a.cur.go_addr] = nil end
                    a.cur = nil
                end
            end
            if a.cur then a.cur.pos = a.pos; a.cur.scale = size; move_orb(a.cur) end
            local kind = a.kind or "aura"
            -- the soulfire is a one-shot burst and is re-made on a timer; Nu Udra's flame loops, so it is only
            -- re-made when its shell is gone
            local looping = kind:sub(1, 5) == "flame"
            local due = a.cur and not looping and renew > 0 and now - a.cur.t0 >= renew
            if not a.spawning and now >= (a.retry_at or 0) and (not a.cur or a.cur.kind ~= kind or due) then
                local uid = SD.orb_uid and SD.orb_uid[kind]
                if uid then
                    a.spawning = now
                    local rec = { pos = a.pos, t0 = now, why = "aura " .. key, t = 0, kind = kind, scale = size }
                    local first = not a.cur
                    enqueue(s, uid, a.pos, rec.why, function(shell)
                        a.spawning = nil
                        if not shell then
                            a.retry_at = (s.sh.now or now) + 1.0     -- 0.12.8: a full shell pool is not hammered every frame
                            if aura_logs < 40 then aura_logs = aura_logs + 1; log("hellfire: coat effect %s could not be made", key) end
                            return
                        end
                        if not a.want then pcall(kill_orb, { shell = shell, pos = a.pos }); return end
                        rec.shell = shell
                        if env.cfg.coat_no_hit ~= false then pcall(disarm, shell, rec) end
                        local ok, fxc = pcall(shell.get_field, shell, "_CallEffectComponent")
                        if ok and fxc then rec.fxc = fxc; ORB_FX[fxc:get_address()] = rec end
                        move_orb(rec)
                        if a.cur then fade_out(s, a.cur, a, s.sh.now or now) end
                        a.cur = rec
                        st.aura_made = st.aura_made + 1
                        if first and aura_logs < 40 then aura_logs = aura_logs + 1; log("hellfire: coat effect %s (%s) on", key, kind) end
                    end, true)
                end
            end
        else
            if a.cur then pcall(kill_orb, a.cur); a.cur = nil end
            if not a.spawning then st.auras[key] = nil end
        end
    end
end
-- on/off: SH.aura(s, "face", "Chin_00", true, ox, oy, oz, kind)
function SH.aura(s, key, joint, on, ox, oy, oz, kind)
    s.sh = s.sh or { pending = {}, queue = {}, count = 0, ok = 0, failed = 0, fired = 0 }
    local st = s.sh
    st.auras = st.auras or {}
    local a = st.auras[key]
    if on then
        if not a then a = {}; st.auras[key] = a end
        a.want, a.joint, a.ox, a.oy, a.oz, a.kind = true, joint, ox, oy, oz, kind
    elseif a then
        a.want = false
    end
end
-- one-off hellfire burst at a joint (a clad part cancelled, the gas detonating): uid is a blast shell id
function SH.burst_at(s, joint, sid, why)
    s.sh = s.sh or { pending = {}, queue = {}, count = 0, ok = 0, failed = 0, fired = 0 }
    s.sh.queue = s.sh.queue or {}
    local uid = SD.shell_uid[sid] or SD.sign_uid
    blast(s, uid, joint_pos(s, joint, 0, 0, 0), why, "mine")    -- 0.12.20: these had no sound (user)
end

-- 0.12.24 hellfire tail thrust (GigaDrillBreak). Rise's hit is a beam: three capsules along the shell's forward
-- axis from -3 to +30 m (r 2-2.5, stacked 2 m apart), so it reaches far past the tail. Our shells were spawned
-- without a rotation, so the beam lay along whatever axis the shell defaulted to. Now the hit shell is turned to
-- Magnamalo's facing and left unscaled (its size is Rise's), and a row of kinsect explosions (no damage) runs down
-- the beam, one after another, so the reach can be seen (user).
local function set_go_rot(go, q)
    local tr = go and go:call("get_Transform")
    if tr then tr:call("set_Rotation(via.Quaternion)", q) end
end
local function thrust_beam(s, uid, pos, why)
    local st = s.sh
    local q = XF(s):call("get_Rotation")
    local fx, fz = facing(s)
    -- 0.12.53 (user clip: the first thrust still missed): the beam went along his body facing, but Rise's first
    -- thrust (1Attack, beam at f38) spends f28-38 turning to the hunter +15 deg (R) / -5 deg (L), an offset for its
    -- tail coming over the shoulder, so the beam left 5-15 deg off (5 m at 19 m). The beam now aims at the hunter
    -- when they are within cfg.beam_aim_cone degrees of his facing.
    local t = target_pos(s)
    local cone = env.cfg.beam_aim_cone or 40
    if t and cone > 0 then
        local dx, dz = t.x - pos.x, t.z - pos.z
        local l = math.sqrt(dx * dx + dz * dz)
        if l > 2 then
            local d = math.rad(yaw_of(dx, dz) - yaw_of(fx, fz))
            d = (d + math.pi) % (2 * math.pi) - math.pi
            if math.abs(math.deg(d)) <= cone then
                local c, sn = math.cos(d * 0.5), math.sin(d * 0.5)
                q = Quaternion.new(c * q.w - sn * q.y, c * q.x + sn * q.z, c * q.y + sn * q.w, c * q.z - sn * q.x)
                fx, fz = dx / l, dz / l
                log("hellfire: %s beam aimed %.0f deg onto the hunter", why, math.deg(d))
            end
        end
    end
    local tw = SD.dust_twin and SD.dust_twin[uid]
    local pink = hot(s)
    local hit = (tw and env.cfg.kinsect_blasts ~= false) and (pink and tw.pink or tw.purple) or uid
    enqueue(s, hit, pos, why .. " beam", function(shell)
        if not shell then return end
        local ok, go = pcall(shell.call, shell, "get_GameObject")
        if ok and go then pcall(set_go_rot, go, q) end
    end)
    blast_snd(s, "mine")
    local boom = SD.orb_uid and (pink and SD.orb_uid.boom_pink or SD.orb_uid.boom)
    if not boom then return end
    local len = env.cfg.thrust_beam_len or 30.0
    local step = env.cfg.thrust_beam_step or 4.5
    local size = (env.cfg.thrust_beam_size or 1.0) * (env.cfg.kinsect_size or 1.5)
    local now = st.now or (env.clock and env.clock() or os.clock())
    local n = 0
    for d = step, len, step do
        n = n + 1
        local p = { x = pos.x + fx * d, y = pos.y, z = pos.z + fz * d }
        st.pending[#st.pending + 1] = { at = now + 0.03 * n, why = why .. " beam boom", fn = function()
            enqueue(s, boom, p, why .. " beam boom", function(shell) pcall(scale_shell, shell, p, size) end)
        end }
    end
end

-- FlyGas (2,411 / 2,412): the gas cloud and its blasts only (0.12.17)
local FLYGAS = { [8603] = true, [8604] = true }
-- the hellfire dive (TurnFallAttackDblJump_*_Burst / Burst_Phase3): the dive 2,542-2,543 and its landing 2,544
local DIVE_MOTS = { [8734] = true, [8735] = true, [8736] = true }
-- SeriousWalk_Onibi (2,338-341): its throws are left at Rise's timing (0.12.104)
local STAGGER_SKIP = { [8530] = true, [8531] = true, [8532] = true, [8533] = true }
local fire_inner
local function fire(s, row, now)
    local key = s.bank and s.bank >= 0 and ((s.bank << 12) | s.mid) or -1
    local prev = heavy_mark
    heavy_mark = DIVE_MOTS[key] and env.cfg.dive_heavy_guard ~= false or false
    local ok, err = pcall(fire_inner, s, row, now)
    heavy_mark = prev
    if not ok then error(err, 0) end
end
function fire_inner(s, row, now)
    local _, sid, joint, ox, oy, oz, placement = table.unpack(row)
    local uid = SD.shell_uid[sid]
    if not uid then return end
    local st = s.sh
    local key = s.bank and s.bank >= 0 and ((s.bank << 12) | s.mid) or -1
    local flygas = FLYGAS[key] and env.cfg.flygas_rework ~= false
    if flygas and sid == "OnibiExplosionD" then return end
    if s.gr and s.gr.held and sid:match("^GasAreaBomb") and env.cfg.grab_defer_mines ~= false then
        -- 0.12.33 (user: the first HeatEndBite of a session dropped them): HeatEndBite lays its two gas mines at f47,
        -- next to the mouth, while the hunter is still held; one hit the held hunter (log: 10.7 damage 3 ticks before
        -- the finisher) and knocked them out. Mines wait until the hunter is let go.
        st.held_defer = st.held_defer or {}
        table.insert(st.held_defer, row)
        return
    end
    if sid == "GigaDrillBreak" and placement == "here" and env.cfg.thrust_beam ~= false then
        thrust_beam(s, uid, joint_pos(s, joint, ox, oy, oz), sid)
        return
    end
    if placement == "here" then
        blast(s, uid, joint_pos(s, joint, ox, oy, oz), sid)
    elseif placement == "ground" then
        blast(s, uid, feet(s), sid)
    elseif placement == "thrown" and SD.bomb and env.cfg.fly_shells ~= false then
        local function go(t, sound)
            local from = (joint == "Tail_05" and env.cfg.bomb_from_tip ~= false and tail_tip(s)) or joint_pos(s, joint, ox, oy, oz)
            if not launch_bomb(s, sid, from, t) then return end
            if sound and env.launch_sound then env.launch_sound(s) end
        end
        -- 0.12.104 (user clip: the wall jump's three fireballs, Rise frames 14/16/18, came out together and read as one
        -- blob): fireballs of one volley leave at least cfg.bomb_stagger s apart (from wherever the tail is by then);
        -- the volley keeps its one launch cue. SeriousWalk's throws keep Rise's timing.
        local gap = env.cfg.bomb_stagger or 0.12
        if gap > 0 and not STAGGER_SKIP[key] and st.bomb_next and now < st.bomb_next then
            local at = st.bomb_next
            st.bomb_next = at + gap
            st.pending[#st.pending + 1] = { at = at, why = sid .. " (staggered)", fn = function() go(st.now or at, false) end }
            st.staggered = (st.staggered or 0) + 1
            if st.staggered <= 6 then log("hellfire: %s launch staggered by %.2f s", sid, at - now) end
            return
        end
        st.bomb_next = now + gap
        go(now, true)
    elseif placement == "thrown" or placement == "at_target" then
        local t = target_pos(s)
        if not t then return end
        -- several bombs in one throw: spread them around the hunter
        local n = st.burst_n or 0
        if now - (st.burst_t or -1) < 0.4 then n = n + 1 else n = 0 end
        st.burst_t, st.burst_n = now, n
        if placement == "at_target" then
            -- Rise EmShell301 GasAreaBomb (Large Breath): made on the hunter, drifts 1.3 m/s for 1.4 s at -120 / 0 /
            -- +120 deg (track order) and bursts as GasAreaEndM where it stops
            local fx, fz = facing(s)
            local yaw = yaw_of(fx, fz) + (({ -120, 0, 120 })[n % 3 + 1])
            local dv = dir_of(yaw, 0)
            t = { x = t.x + dv.x * 1.8, y = t.y, z = t.z + dv.z * 1.8 }
        elseif n > 0 then
            local a = n * 2.39996
            t = { x = t.x + math.cos(a) * 2.5, y = t.y, z = t.z + math.sin(a) * 2.5 }
        end
        local from = joint_pos(s, joint, ox, oy, oz)
        local d = math.sqrt((t.x - from.x) ^ 2 + (t.z - from.z) ^ 2)
        local delay = placement == "thrown" and math.max(0.6, math.min(1.6, 0.45 + d / 22)) or 1.4 * env.cfg.mine_delay / 2.0
        enqueue(s, SD.sign_uid, t, sid .. " warning")
        st.pending[#st.pending + 1] = { at = now + delay, uid = uid, pos = t, why = sid }
    elseif placement == "mine" and env.cfg.fly_shells ~= false and SD.mine and SD.mine[sid] then
        local p = joint_pos(s, joint, ox, oy, oz)
        p.y = feet(s).y
        launch_mine(s, sid, p, now, flygas)
    elseif placement == "mine" then
        -- Rise launches each gas mine at its own yaw from Magnamalo's facing (I/J at +-100, B-G at +-60/90/120,
        -- A/H straight ahead); it slides 8.6-15 m and detonates when its fuse (1.7-3.3 s) runs out. The warning
        -- goes where it will stop. Up to 0.11.7 both warning and blast sat at the launch point.
        local p = joint_pos(s, joint, ox, oy, oz)
        p.y = feet(s).y
        local mi = SD.mine and SD.mine[sid]
        local fuse = env.cfg.mine_delay
        if mi then
            local q = XF(s):call("get_Rotation")
            local fx, fz = 2 * (q.x * q.z + q.w * q.y), 1 - 2 * (q.x * q.x + q.y * q.y)
            local l = math.sqrt(fx * fx + fz * fz); if l > 1e-6 then fx, fz = fx / l, fz / l end
            local a = math.rad(mi[1])
            local dx = fx * math.cos(a) + fz * math.sin(a)      -- + yaw turns toward the left vector (fz, -fx)
            local dz = fz * math.cos(a) - fx * math.sin(a)
            p = { x = p.x + dx * mi[2], y = p.y, z = p.z + dz * mi[2] }
            fuse = mi[3] * (env.cfg.mine_delay / 2.0)          -- the panel's fuse slider (default 2.0) scales Rise's
        end
        enqueue(s, SD.sign_uid, p, sid .. " warning")
        st.pending[#st.pending + 1] = { at = now + fuse, uid = uid, pos = p, why = sid }
    end
end

-- ------------------------------------------------------------------ per frame
function SH.tick(s, now)
    if not env.cfg.hellfire then return end
    s.sh = s.sh or { pending = {}, queue = {}, count = 0, ok = 0, failed = 0, fired = 0 }
    local st = s.sh
    st.queue = st.queue or {}
    st.flights = st.flights or {}
    if not st.preloaded then st.preloaded = true; preload() end
    local holder = s.character:call("get_GameContextHolder")
    if holder and not holder:call("get_IsMaster") then return end      -- shells are made by the host's master
    st.now = now                -- 0.12.104: delayed launches read it
    -- delayed blasts
    for i = #st.pending, 1, -1 do
        local p = st.pending[i]
        if now >= p.at then
            table.remove(st.pending, i)
            if p.fn then pcall(p.fn) elseif p.raw then enqueue(s, p.uid, p.pos, p.why) else blast(s, p.uid, p.pos, p.why, p.snd) end
        end
    end
    if st.held_defer and not (s.gr and s.gr.held) then
        local rows = st.held_defer
        st.held_defer = nil
        for _, row in ipairs(rows) do pcall(fire, s, row, now) end
        env.log(string.format("hellfire: %d mine(s) laid after the grab let go", #rows))
    end
    st.now = now
    local okd, errd = pcall(fading_tick, s, now)
    if not okd then env.warn("hellfire fading", tostring(errd)) end
    local okf, errf = pcall(flights_tick, s, now)
    if not okf then env.warn("hellfire flights", tostring(errf)) end
    st.auras = st.auras or {}
    local oka, erra = pcall(auras_tick, s, now)
    if not oka then env.warn("hellfire auras", tostring(erra)) end
    if #st.queue > 0 then
        local q = table.remove(st.queue, 1)
        local shell = spawn(s, q.uid, q.pos, q.why)
        if q.heavy and shell then pcall(heavy_note, shell) end
        if q.cb and (shell or q.always) then pcall(q.cb, shell) end
    end
    -- shell tracks crossed by the playing motion
    if not s.bank or s.bank < 0 or not s.frame then return end
    local key = (s.bank << 12) | s.mid
    -- 0.12.59: shells keyed in the frames an early-ended attack skipped (moveset program_end, s.ms.tail)
    local tl = s.ms and s.ms.tail
    if tl and tl.key == key and s.frame + 0.5 < tl.f then tl.done = true end         -- the clip was replayed: drop
    if tl and tl.key ~= key and not tl.done then
        if not tl.shl and st.key == tl.key then tl.shl = math.max(tl.f, st.prev or tl.f) end
        local gf = math.min(tl.endf, tl.f + ((env.clock and env.clock() or os.clock()) - tl.t) * (s.mfps or 60))
        for _, r in ipairs(SD.tracks[tl.key] or {}) do
            if (r[8] or 0) == 0 and r[1] > (tl.shl or tl.f) and r[1] <= gf then
                st.fired = st.fired + 1
                local ok, err = pcall(fire, s, r, now)
                if not ok then env.warn("hellfire fire", tostring(err)) end
            end
        end
        tl.shl = gf
        if gf >= tl.endf then tl.done = true end
    end
    local frame = s.frame
    local prev = (st.key == key) and st.prev or -1
    if frame + 0.5 < prev then prev = -1 end
    st.key, st.prev = key, frame
    -- 0.12.60 (user): the Wilds roar screen blur, made at his head when a roar motion reaches its roar hit
    local rf = SD.roar and SD.roar[key]
    if rf and SD.roar_uid and env.cfg.roar_blur ~= false and rf > prev and rf <= frame then
        enqueue(s, SD.roar_uid, joint_pos(s, "Head_00", 0, 0, 0), "roar blur")
        log("hellfire: roar blur at %d,%d f%.0f", s.bank, s.mid, rf)
    end
    local rows = SD.tracks[key]
    if not rows then return end
    -- Rise motion-sequence filters: the action that plays this motion may name a variant (its filter hash). A track
    -- with a filter mask runs only for that variant; one with an invalid mask is switched off by it.
    local bit = 0
    local fh = s.ms and s.ms.prog and s.ms.prog.fh
    if fh and fh ~= 0 and SD.filters and SD.filters[key] then
        local idx = SD.filters[key][fh]
        if idx then bit = 1 << idx end
    end
    for _, r in ipairs(rows) do
        local fm, inv = r[8] or 0, r[9] or 0
        local on = (fm == 0 or (fm & bit) ~= 0) and (inv & bit) == 0
        if on and r[1] > prev and r[1] <= frame then
            st.fired = st.fired + 1
            local ok, err = pcall(fire, s, r, now)
            if not ok then env.warn("hellfire fire", tostring(err)) end
        end
    end
end

-- panel test: the roar blur at his head
function SH.test_roar_blur(s)
    s.sh = s.sh or { pending = {}, queue = {}, count = 0, ok = 0, failed = 0, fired = 0 }
    s.sh.queue = s.sh.queue or {}
    if not SD.roar_uid then log("hellfire: no roar blur shell in shells_data"); return end
    enqueue(s, SD.roar_uid, joint_pos(s, "Head_00", 0, 0, 0), "roar blur test")
end

-- panel test: a blast 6 m in front of Magnamalo, after a warning
function SH.test_bomb(s, now)
    s.sh = s.sh or { pending = {}, queue = {}, count = 0, ok = 0, failed = 0, fired = 0 }
    s.sh.flights = s.sh.flights or {}; s.sh.queue = s.sh.queue or {}
    local from = joint_pos(s, "Tail_05", 0, 0, 0)
    if not launch_bomb(s, "OnibiBomb", from, now) then log("hellfire: test bomb needs a target") end
end

function SH.test(s, now)
    s.sh = s.sh or { pending = {}, count = 0, ok = 0, failed = 0, fired = 0 }
    preload()
    local p = joint_pos(s, "", 0, 0, 6 / (env.cfg.scale or 1))
    p.y = feet(s).y
    spawn(s, SD.sign_uid, p, "panel test warning")
    s.sh.pending[#s.sh.pending + 1] = { at = now + 1.0, uid = SD.shell_uid.OnibiExplosionD or SD.sign_uid, pos = p, why = "panel test" }
end

function SH.status(s)
    local st = s.sh
    if not st then return "hellfire: nothing yet" end
    local on = 0
    for _, a in pairs(st.auras or {}) do if a.cur then on = on + 1 end end
    return string.format("hellfire: %d tracks hit, %d shells made, %d failed, %d waiting, %d in flight (%d flown) (path %s); coat effects %d on, %d made, %d found gone; wisps re-lit %d, fading %d",
        st.fired, st.ok, st.failed, #st.pending, #(st.flights or {}), st.flown or 0, tostring(st.path), on, st.aura_made or 0, st.aura_lost or 0,
        st.renewed or 0, #(st.fading or {}))
end

-- 0.12.23 grab: a hellfire blast at a world position (the held hunter), and joint positions for grab.lua
function SH.blast_at(s, sid, pos, why, snd)
    s.sh = s.sh or { pending = {}, queue = {}, count = 0, ok = 0, failed = 0, fired = 0 }
    s.sh.flights = s.sh.flights or {}; s.sh.queue = s.sh.queue or {}; s.sh.pending = s.sh.pending or {}
    local uid = SD.shell_uid[sid]
    if not uid then return false end
    -- 0.12.88: the dive-hit ember is one of the dive's explosions too
    local prev = heavy_mark
    if why == "dive hit ember" and env.cfg.dive_heavy_guard ~= false then heavy_mark = true end
    local ok, err = pcall(blast, s, uid, pos, why, snd)
    heavy_mark = prev
    if not ok then error(err, 0) end
    return true
end
function SH.blast_uid(s, which, pos, why, snd)
    s.sh = s.sh or { pending = {}, queue = {}, count = 0, ok = 0, failed = 0, fired = 0 }
    s.sh.flights = s.sh.flights or {}; s.sh.queue = s.sh.queue or {}; s.sh.pending = s.sh.pending or {}
    local t = which == "heavy" and SD.grab_heavy
    if not t then return false end
    local pink = hot(s)
    dust_boom(s, pink and t.pink or t.purple, pos, why, 1.5, pink)
    blast_snd(s, snd)
    return true
end
-- 0.12.45 (user): Fury entry roar - a staggered ring of large hellfire explosions under his body, visual only
-- (kinsect dust twins carry no hit) with the blast sound on a few of them
-- 0.12.61 (user: the ring stuttered): Teostra's hot-air release (the burst he gives off as his flame aura comes on)
-- in place of the ring. cfg.fury_fx_style: 1 body burst + ground blast, 2 body burst only, 3 hot-air powder blast,
-- 4 the 0.12.45 ring of kinsect explosions.
local function teo_burst(s, now)
    local st = s.sh
    local style = env.cfg.fury_fx_style or 1
    local tr = XF(s):call("get_Position")
    local sc = (env.cfg.scale or 1) * (env.cfg.fury_teo_size or 1.0)
    local ground = { x = tr.x, y = tr.y, z = tr.z }
    local body = { x = tr.x, y = tr.y + (env.cfg.fury_teo_y or 2.0) * (env.cfg.scale or 1), z = tr.z }
    -- 0.12.65 (user: it lingered and hid him): the burst shells are ended after cfg.fury_teo_time s (their
    -- elements end with the shell)
    local life = env.cfg.fury_teo_time or 2.0
    local function put(uid, pos, why)
        enqueue(s, uid, pos, why, function(shell)
            pcall(scale_shell, shell, pos, sc)
            st.pending[#st.pending + 1] = { at = now + life, why = why .. " end", fn = function()
                pcall(shell.call, shell, "forceLifeEnd")
            end }
        end)
    end
    if style == 1 or style == 2 then put(SD.teo.emit, body, "fury hot-air release") end
    if style == 1 then
        st.pending[#st.pending + 1] = { at = now + (env.cfg.fury_teo_gap or 0.1), why = "fury hot-air blast", fn = function()
            put(SD.teo.land, ground, "fury hot-air blast")
        end }
    end
    if style == 3 then put(SD.teo.hot, ground, "fury hot-air powder blast") end
    blast_snd(s, "mine")
    log("hellfire: fury burst (Teostra hot-air, style %d, size %.2f)", style, sc)
    return true
end
function SH.fury_burst(s, now)
    s.sh = s.sh or { pending = {}, queue = {}, count = 0, ok = 0, failed = 0, fired = 0 }
    local st = s.sh
    st.pending = st.pending or {}; st.queue = st.queue or {}; st.flights = st.flights or {}
    if (env.cfg.fury_fx_style or 1) ~= 4 and SD.teo then return teo_burst(s, now) end
    local tw = SD.dust_twin and SD.dust_twin[108905]
    if not tw then return false end
    local tr = XF(s):call("get_Position")
    local fx, fz = facing(s)
    fx, fz = fx or 0, fz or 1
    local rx, rz = -fz, fx
    local n = env.cfg.fury_fx_count or 9
    local sc = env.cfg.scale or 1
    for i = 1, n do
        -- centre first, then out along the body in a loose spiral (body frame: f forward, r right)
        local ang = i * 2.4
        local rad = (i == 1) and 0 or (1.5 + 3.5 * (i - 1) / math.max(1, n - 1)) * sc
        local f, r = math.cos(ang) * rad * 1.4, math.sin(ang) * rad
        local pos = Vector3f.new(tr.x + fx * f + rx * r, tr.y, tr.z + fz * f + rz * r)
        st.pending[#st.pending + 1] = { at = now + (i - 1) * (env.cfg.fury_fx_gap or 0.09), fn = function()
            local pink = hot(s)
            dust_boom(s, pink and tw.pink or tw.purple, pos, "fury roar burst", (env.cfg.fury_fx_size or 2.2) * (i == 1 and 1.3 or 1), pink)
            if i % 3 == 1 then blast_snd(s, "mine") end
        end }
    end
    log("hellfire: fury roar burst (%d explosions, no damage)", n)
    return true
end
function SH.facing(s) return facing(s) end
function SH.joint_world(s, name, ox, oy, oz) return joint_pos(s, name, ox or 0, oy or 0, oz or 0) end

function SH.install(e)
    env = e
    local ok, err = pcall(install_orb_hook)
    if not ok then log("hellfire: orb hook failed: %s", tostring(err)) end
end
-- 0.12.86: for the profiler's summary: coats burning, how many of them carry a light, and other shell effects up
function SH.effect_counts(s)
    local st = s.sh
    if not st then return 0, 0, 0 end
    local coats, lit = 0, 0
    for _, a in pairs(st.auras or {}) do
        if a.cur and a.cur.shell then
            coats = coats + 1
            if (a.cur.kind or ""):find("lit") then lit = lit + 1 end
        end
    end
    local fx = #(st.flights or {}) + #(st.fading or {})
    return coats, lit, fx
end
return SH
