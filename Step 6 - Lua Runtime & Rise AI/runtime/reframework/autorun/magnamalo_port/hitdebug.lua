-- Attack hitbox viewer and hit diagnostics for the Magnamalo port.
--
-- Attack hitboxes (Em1089_00_Attack.rcol request sets) are switched on by the AttackCollision_Em tracks in the
-- motions, through the host's app.ColliderSwitcher, which queues the requested set IDs per frame
-- (_AttackActivateRequest_SetID / ...Prev). This module reads that queue, so it sees exactly what the game
-- switched on, and:
--   * draws the active attack shapes (red; yellow when the game reported a contact this window), optionally
--     every attack shape dimly, and labels each active set with its ID
--   * logs one line per attack window: set, motion and frame, how long it was on, how close any shape came to
--     the hunter, and how many contacts the hit system checked and accepted
--   * counts app.HitController.checkHitSuccess calls for Magnamalo's attacks (contact found -> accepted or not)
--   * logs app.ColliderSwitcher.activateAttack calls (first few), to show the tracks reach the switcher at all
--   * hit-ID groups: logs the group hit ID at each window and clears a hold flag left on between attacks
local HD = {}
local env
local SW_T = "app.ColliderSwitcher"
local HC_T = "app.HitController"
local MAX_LOG = 120

local function log(fmt, ...) if env and env.log then env.log(string.format(fmt, ...)) end end
local PF = require("magnamalo_port.prof")
local SHL = require("magnamalo_port.shells")
local coat_blocks = 0

-- ---------------------------------------------------------------- helpers
local function elem(arr, i)
    local ok, v = pcall(arr.get_element, arr, i)
    if ok and v ~= nil then
        if type(v) == "number" or type(v) == "boolean" then return v end
        local ok2, x = pcall(v.get_field, v, "mValue")
        if ok2 and x ~= nil then return x end
    end
    local ok3, x = pcall(arr.call, arr, "Get", i)
    if ok3 then return x end
end

local function v3(v) return v and Vector3f.new(v.x, v.y, v.z) end

local function seg_point_dist(ax, ay, az, bx, by, bz, px, py, pz)
    local ux, uy, uz = bx - ax, by - ay, bz - az
    local l2 = ux * ux + uy * uy + uz * uz
    local t = 0
    if l2 > 1e-9 then t = math.max(0, math.min(1, ((px - ax) * ux + (py - ay) * uy + (pz - az) * uz) / l2)) end
    local cx, cy, cz = ax + ux * t - px, ay + uy * t - py, az + uz * t - pz
    return math.sqrt(cx * cx + cy * cy + cz * cz)
end

-- gap between a shape and the hunter (a 1.7 m vertical segment from the feet), <= 0 = overlapping the hunter's
-- centre line; a hunter's own hurtbox is roughly 0.4-0.6 m around that line
local function gap_to_hunter(e, t)
    local best = 1e9
    local p1 = e.p1 or e.p0
    for k = 0, 8 do
        local hy = t.py + 1.7 * k / 8
        local d = seg_point_dist(e.p0.x, e.p0.y, e.p0.z, p1.x, p1.y, p1.z, t.px, hy, t.pz) - e.r
        if d < best then best = d end
    end
    return best
end

local function read_shape(c)
    local sh = c and c:call("get_TransformedShape")
    if not sh then return end
    local tn = sh:get_type_definition():get_full_name()
    if tn:find("Capsule") then
        local cap = sh:call("get_Capsule")
        return { p0 = v3(cap:get_field("p0")), p1 = v3(cap:get_field("p1")), r = cap:get_field("r") }
    elseif tn:find("Sphere") then
        local sp = sh:call("get_Sphere")
        if sp then return { p0 = v3(sp:get_field("pos") or sp:get_field("p")), r = sp:get_field("r") } end
        return { p0 = v3(sh:call("get_Center")), r = sh:call("get_Radius") }
    end
end

local function set_shapes(s, res, id)
    local out = {}
    local n = s.rsc:call("getNumCollidables(System.UInt32, System.UInt32)", res, id) or 0
    for i = 0, n - 1 do
        local ok, e = pcall(read_shape, s.rsc:call("getCollidable(System.UInt32, System.UInt32, System.UInt32)", res, id, i))
        if ok and e and e.p0 and e.r then out[#out + 1] = e end
    end
    return out
end

local function hunter(s)
    local t = s.ms and s.ms.t
    if t and t.valid and t.px then return t end
end

local function layer_info(s)
    local m = s.supporter and s.supporter:call("get_MotionComponent")
    local l = m and m:call("getLayer", 0)
    if not l then return "?" end
    return string.format("%d,%d f%.0f", l:call("get_MotionBankID"), l:call("get_MotionID"), l:call("get_Frame"))
end

local function prog_name(s)
    local p = s.ms and s.ms.prog
    return p and p.p and p.p.name or (s.action or "host")
end

-- ---------------------------------------------------------------- hooks
local by_switcher, by_hc, by_go = {}, {}, {}      -- address -> actor state
local hook_logs, check_logs = 0, 0

local function install_hooks()
    local sw = sdk.find_type_definition(SW_T)
    if sw then
        local n = 0
        for _, m in ipairs(sw:get_methods()) do
            if m:get_name() == "activateAttack" then
                n = n + 1
                local np = m:get_num_params()
                sdk.hook(m, PF.wrap("hook: attack activation", function(args)
                    local s = by_switcher[sdk.to_int64(args[2])]
                    if not s then return end
                    s.hd.calls = (s.hd.calls or 0) + 1
                    if hook_logs < 12 then
                        hook_logs = hook_logs + 1
                        log("hitdebug: activateAttack(%d params) args %s, %s during %s (%s)", np,
                            tostring(sdk.to_int64(args[3]) & 0xffffffff), tostring(sdk.to_int64(args[4]) & 0xffffffff),
                            prog_name(s), layer_info(s))
                    end
                end), function(r) return r end)
            end
        end
        log("hitdebug: hooked %d activateAttack overloads", n)
    end
    local hc = sdk.find_type_definition(HC_T)
    local m = hc and hc:get_method("checkHitSuccess")
    if m then
        sdk.hook(m, PF.wrap("hook: hit checks", function(args)
            local st = thread.get_hook_storage()
            st.s, st.block = nil, nil
            if next(by_go) == nil then return end
            local hi = sdk.to_managed_object(args[5])
            if not hi then return end
            local ok, ao = pcall(hi.get_field, hi, "<AttackOwner>k__BackingField")
            -- 0.12.88: a hit whose attacker is one of his hellfire coat shells is turned down (blastblight on contact)
            if ok and ao and SHL.coat_go and SHL.coat_go[ao:get_address()] then st.block = true; return end
            local s = ok and ao and by_go[ao:get_address()]
            if not s then return end
            st.s = s
            local okd, dobj = pcall(hi.get_field, hi, "<DamageOwner>k__BackingField")
            st.victim = okd and dobj and dobj:call("get_Name") or "?"
            st.vgo = okd and dobj or nil
            st.layer = sdk.to_int64(args[4]) & 0xffffffff
            local oki, idx = pcall(hi.get_field, hi, "<AttackIndex>k__BackingField")
            st.idx = oki and idx or "?"
            local okh, hid = pcall(hi.get_field, hi, "<HitID>k__BackingField")
            st.hid = okh and hid or "?"
        end), PF.wrap("hook: hit checks (after)", function(retval)
            local st = thread.get_hook_storage()
            if st and st.block then
                st.block = nil
                coat_blocks = coat_blocks + 1
                if coat_blocks <= 5 then log("hitdebug: a coat shell's hit on %s turned down", "the hunter") end
                return sdk.to_ptr(0)
            end
            local s = st and st.s
            if s then
                st.s = nil
                local okr = (sdk.to_int64(retval) & 1) == 1
                local h = s.hd
                h.checks = (h.checks or 0) + 1
                if okr then
                    h.hits = (h.hits or 0) + 1
                    -- 0.12.23: grab.lua listens for Magnamalo's hits (the bite that catches the hunter)
                    if env and env.on_hit and st.vgo then pcall(env.on_hit, s, st.vgo, st.idx, st.layer) end
                end
                h.contact = true
                if check_logs < 40 then
                    check_logs = check_logs + 1
                    log("hitdebug: hit check %s vs %s (layer %s, attack index %s, hit ID %s) -> %s",
                        prog_name(s), tostring(st.victim), tostring(st.layer), tostring(st.idx), tostring(st.hid),
                        okr and "HIT" or "rejected")
                end
            end
            return retval
        end))
        log("hitdebug: hooked HitController.checkHitSuccess")
    else
        log("hitdebug: HitController.checkHitSuccess not found")
    end
end

function HD.install(e)
    env = e
    local ok, err = pcall(install_hooks)
    if not ok then log("hitdebug: hook install failed: %s", tostring(err)) end
end

-- ---------------------------------------------------------------- per tick
local function active_sets(s)
    local sw = s.sw
    local out = {}
    for _, pair in ipairs({ { "_AttackActivateRequest_SetID", "_AttackActivateRequest_Num" },
                            { "_AttackActivateRequest_SetIDPrev", "_AttackActivateRequest_NumPrev" } }) do
        local arr, n = sw:get_field(pair[1]), sw:get_field(pair[2]) or 0
        if arr then
            for i = 0, n - 1 do
                local id = elem(arr, i)
                if id then out[id] = true end
            end
        end
    end
    return out
end

local function hold_reset(s)
    local hc = s.hc
    if not hc then return end
    local holds = hc:get_field("_IsHoldGroup")
    if not holds then return end
    local n = holds:get_size()
    local fixed = {}
    for g = 0, n - 1 do
        if elem(holds, g) == true then
            pcall(hc.call, hc, "setHoldGroup", g, false)
            fixed[#fixed + 1] = g
        end
    end
    if #fixed > 0 then
        s.hd.hold_fixes = (s.hd.hold_fixes or 0) + 1
        if s.hd.hold_fixes <= 10 then
            log("hitdebug: hit-ID group(s) %s were still held when %s started; released", table.concat(fixed, ","), prog_name(s))
        end
    end
end

local function group_hit_id(s, g)
    local ok, v = pcall(s.hc.call, s.hc, "getGroupHitID", g or 0)
    return ok and v or "?"
end

function HD.bind(s)
    s.hd = { win = {}, logs = 0 }
    local comps = { sw = SW_T, hc = HC_T }
    for k, tn in pairs(comps) do
        local c = s.go:call("getComponent(System.Type)", sdk.typeof(tn))
        s[k == "sw" and "sw_hd" or "hc"] = c
    end
    if s.sw_hd then by_switcher[s.sw_hd:get_address()] = s end
    if s.hc then by_hc[s.hc:get_address()] = s end
    by_go[s.go:get_address()] = s
end

function HD.unbind(s)
    if s.sw_hd then by_switcher[s.sw_hd:get_address()] = nil end
    if s.hc then by_hc[s.hc:get_address()] = nil end
    if s.go then by_go[s.go:get_address()] = nil end
end

function HD.tick(s)
    if not s.hd then HD.bind(s) end
    local h = s.hd
    local cfg = env.cfg
    if not (s.rsc and s.sw) then return end
    local res = h.res or s.sw:get_field("_AttackResourceIndex")
    h.res = res
    -- program change: release stuck hit-ID holds before the next attack
    local prog = s.ms and s.ms.prog
    if prog ~= h.prog then
        h.prog = prog
        if prog and cfg.hold_reset ~= false then hold_reset(s) end
        -- a new hit ID per attack: without this a hunter already hit by an earlier attack in the same group
        -- was never hit again (confirmed in play, 0.11.6)
        if prog and cfg.fresh_hit_ids and s.hc then pcall(s.hc.call, s.hc, "clearGroupHitIDs") end
    end
    local want_draw = (cfg.show_attacks or 1) >= 2
    -- 0.12.77 (review): the attack windows below are diagnostics (log lines, the drawn boxes); with nothing drawn and
    -- logging off they're skipped. The hit-ID handling above stays: it is gameplay.
    -- 0.12.86: they read every active attack box each frame, so the bug-report log no longer turns them on; only the
    -- dev setting hit_diag (or the drawn boxes) does
    if not want_draw and not cfg.hit_diag then
        h.win, h.all, h.draw = {}, nil, nil
        h.contact_frame, h.contact = h.contact, false
        return
    end
    local on = active_sets(s)
    local t = hunter(s)
    local vis = {}
    -- windows
    for id in pairs(on) do
        local w = h.win[id]
        if not w then
            w = { start = os.clock(), frames = 0, where = layer_info(s), prog = prog_name(s), best = 1e9,
                  checks0 = h.checks or 0, hits0 = h.hits or 0, hid = group_hit_id(s, 0) }
            h.win[id] = w
        end
        w.frames = w.frames + 1
        w.seen = true
        local shapes = set_shapes(s, res, id)
        w.nshapes = #shapes
        for _, e in ipairs(shapes) do
            if t then
                local g = gap_to_hunter(e, t)
                if g < w.best then w.best = g end
            end
            if want_draw then e.kind = "atk"; e.id = id; vis[#vis + 1] = e end
        end
    end
    for id, w in pairs(h.win) do
        if not w.seen then
            h.win[id] = nil
            if h.logs < MAX_LOG then
                h.logs = h.logs + 1
                local checks, hits = (h.checks or 0) - w.checks0, (h.hits or 0) - w.hits0
                log("hitdebug: attack set %d (%d shapes) on %d frames in %s from %s; closest %s; hit checks %d, hits %d; group hit ID %s",
                    id, w.nshapes or 0, w.frames, w.prog, w.where,
                    w.best < 1e8 and string.format("%.2f m from the hunter's centre line", w.best) or "no hunter",
                    checks, hits, tostring(w.hid))
            end
        else
            w.seen = nil
        end
    end
    -- all shapes, dim (heavy: refreshed every 4th tick)
    if want_draw and cfg.show_attacks >= 3 then
        h.all_tick = (h.all_tick or 0) + 1
        if h.all_tick % 4 == 1 or not h.all then
            h.all = {}
            local n = s.rsc:call("getNumRequestSetIds(System.UInt32)", res) or 0
            for i = 0, n - 1 do
                local id = s.rsc:call("getRequestSetId(System.UInt32, System.UInt32)", res, i)
                if id and not on[id] then
                    for _, e in ipairs(set_shapes(s, res, id)) do e.kind = "dim"; h.all[#h.all + 1] = e end
                end
            end
        end
        for _, e in ipairs(h.all) do vis[#vis + 1] = e end
    else
        h.all = nil
    end
    h.contact_frame = h.contact
    h.contact = false
    h.draw = want_draw and vis or nil
end

-- ---------------------------------------------------------------- drawing (on_frame)
local COL = { atk = 0xA00000FF, hit = 0xC000FFFF, dim = 0x300080FF }   -- ABGR
local function draw_one(e, col)
    if e.p1 and draw.capsule then
        draw.capsule(e.p0, e.p1, e.r, col, true)
    elseif draw.sphere then
        draw.sphere(e.p0, e.r, col, true)
        if e.p1 then draw.sphere(e.p1, e.r, col, true) end
    else
        local a = draw.world_to_screen(e.p0)
        local b = e.p1 and draw.world_to_screen(e.p1)
        if a and b then draw.line(a.x, a.y, b.x, b.y, col) end
        if a then draw.outline_circle(a.x, a.y, 4, col, 8) end
    end
end

function HD.draw(s)
    local h = s.hd
    if not h or not h.draw then return end
    local labelled = {}
    for _, e in ipairs(h.draw) do
        local col = e.kind == "dim" and COL.dim or (h.contact_frame and COL.hit or COL.atk)
        pcall(draw_one, e, col)
        if e.kind == "atk" and not labelled[e.id] then
            labelled[e.id] = true
            local p = draw.world_to_screen(e.p0)
            if p then pcall(draw.text, "set " .. e.id, p.x + 6, p.y - 6, 0xFFFFFFFF) end
        end
    end
end

HD.active_sets = function(s) return active_sets(s) end
return HD
