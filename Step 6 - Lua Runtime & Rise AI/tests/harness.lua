-- pulls add_log / flush_log / apply_parts / activate_sets / perf_tick out of the real runtime source and runs them on mocks
local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_runtime.lua"):read("a")
local function grab(startpat)
    local i = assert(src:find(startpat, 1, true), startpat)
    local j = src:find("\nend\n", i, true)
    return src:sub(i, j + 4)
end
local chunks = {
    grab("local function add_log(line)"),
    grab("local log_file_lines, log_file_new"), grab("local function find_append_path(text)"), grab("local function flush_log(force)"),
    grab("local function set_part(s, id, on)"), grab("local function part_state(s, id)"),
    grab("-- 0.12.86: the 16 parts were set every frame"),
    grab("local function activate_sets(s, sets, res, what)"),
}
local pre = [[
local cfg = { log = true, parts = true, coat_lights = 1 }
local frame = 0
local LOG_DIR = "data/MagnamaloPort/"
local log_lines, log_dirty, last_flush = {}, false, 0
local log_seq, log_seq_written = 0, 0
local fs = { write = function(p, t) local f = io.open(p, "w"); f:write(t); f:close(); _G.FULL = (_G.FULL or 0) + 1 end }
local PARTS_ON = { 0, 2, 100, 101, 102, 103, 105 }
local PARTS_OFF = { 1, 90, 104, 200, 201, 202, 203, 204, 205 }
local ACT_DMG, ACT_PRESS, REG = "act", "press", "reg"
local function component() return nil end
local F = { of = function(s, k) local o = s[k]; return o and { obj = o, call = function(n, ...) return o:call(n, ...) end } end }
]]
local code = pre .. table.concat(chunks, "\n") .. [[
return { add_log = add_log, flush = flush_log, apply_parts = apply_parts, activate_sets = activate_sets,
         set_frame = function(f) frame = f end, lines = function() return #log_lines end }
]]
local R = assert(load(code, "rt", "t", setmetatable({}, { __index = _G })))()
-- log: 3 flushes; first full, then appends
for i = 1, 50 do R.add_log("line " .. i) end
R.flush(true)
for i = 51, 80 do R.add_log("line " .. i) end
R.flush(true)
for i = 81, 81 do R.add_log("line " .. i) end
R.flush(true)
local n = 0; for _ in io.lines("data/MagnamaloPort/motion_log.txt") do n = n + 1 end
print(string.format("log: %d lines in file (want 81), full writes %d (want 1)", n, FULL))
-- parts: a mesh that counts sets; mode A never resets, mode B resets part 1 every frame
local function run(reset)
    local st, sets = {}, 0
    local mesh = { call = function(self, m, id, on)
        if m:find("^setParts") then st[id] = on; sets = sets + 1 return end
        return st[id]
    end }
    local s = { ticks = 0, parts_override = {}, mesh = mesh, go = {} }
    LOGS = {}
    for t = 1, 1200 do
        s.ticks = t
        if reset and t > 5 then st[1] = true end
        if t == 900 then s.parts_override[104] = true end      -- a part break
        R.apply_parts(s)
    end
    return sets, st[104], st[1]
end
local a, p104, p1 = run(false); print(string.format("parts, game leaves them: %d sets in 1200 updates (was 19,200); part 104 after break %s", a, tostring(p104)))
local b, _, p1b = run(true); print(string.format("parts, game resets one: %d sets, part 1 held off: %s", b, tostring(p1b == false)))
-- activate sets: switcher where REG is always false
local calls = { act = 0, reg = 0, press = 0, go = 0 }
local sw = { call = function(self, m) if m == "get_GameObject" then calls.go = calls.go + 1; return {} end calls[m] = (calls[m] or 0) + 1; return true end }
local rsc = { call = function(self, m) calls[m] = (calls[m] or 0) + 1; return false end }
local s = { ticks = 0, rsc = rsc, sw = sw, registered = {}, drops = {} }
local sets = {}; for i = 1, 12 do sets[i] = true end
for t = 1, 1200 do s.ticks = t; R.activate_sets(s, sets, 0, "hurtbox") end
print(string.format("hurtbox upkeep 1200 updates: activate %d (want 14,400), registered checks %d (was ~14,400), GameObject %d (was 1,200)", calls.act, calls.reg, calls.go))
