package.path = (os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/?.lua;" .. package.path
local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_runtime.lua"):read("a")
local i = src:find("local perf = { frames", 1, true); local j = src:find("\nend\n", i, true)
local code = [[
local PF = require("magnamalo_port.prof")
local cfg = { log = true, coat_lights = 2 }
local LOG = {}
local function add_log(l) LOG[#LOG + 1] = l end
local actors = { [99] = { sh = {} } }
local SH = { effect_counts = function() return 4, 1, 3 end }
local T = 0
local os = { clock = function() return T end }
]] .. src:sub(i, j + 4) .. [[
return { tick = perf_tick, PF = PF, LOG = LOG, adv = function(d) T = T + d end }
]]
local R = assert(load(code, "perf", "t", setmetatable({}, { __index = _G })))()
local hook = R.PF.wrap("hook: enemy updates", function() end)
for f = 1, 1300 do
    R.adv(f % 100 == 0 and 0.040 or 0.0166)
    R.tick()
    R.PF.add("hook: enemy updates", 0.0008)
    R.PF.add("tick", 0.0006)
end
for _, l in ipairs(R.LOG) do print(l) end
