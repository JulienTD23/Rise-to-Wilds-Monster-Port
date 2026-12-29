-- 0.12.104 fireball stagger: runs shells.lua's real SH.tick / fire path over the wall jump (2,51: Rise frames 14/16/18),
-- the tail onibi (2,510: 26/28/76) and SeriousWalk (2,338: 86/88/164), with the launch itself recorded.
package.path = (os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/?.lua;" .. package.path
local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_port/shells.lua"):read("a")
local n
src, n = src:gsub("local from = %(joint == \"Tail_05\" and env%.cfg%.bomb_from_tip ~= false and tail_tip%(s%)%) or joint_pos%(s, joint, ox, oy, oz%)\n            if not launch_bomb%(s, sid, from, t%) then return end",
    "if not _G.TEST_LAUNCH(s, sid, t) then return end")
assert(n == 1, "patch point not found")
sdk = sdk or setmetatable({}, { __index = function() return function() return nil end end })
package.preload["magnamalo_port.shells"] = function() return assert(load(src, "shells", "t"))() end
local SH = require("magnamalo_port.shells")
local logs = {}
SH.install({ cfg = { hellfire = true, fly_shells = true, bomb_stagger = 0.12 }, log = function(l) logs[#logs + 1] = l end,
             warn = function() end, launch_sound = function(s) s.snd = (s.snd or 0) + 1 end })
local function run(label, bank, mid, frames, fh)
    local T, launches = 0, {}
    _G.TEST_LAUNCH = function(s, sid, t) launches[#launches + 1] = string.format("%s @%.3f", sid, t); return true end
    local s = { bank = bank, mid = mid, frame = 0,
                character = { call = function() return { call = function() return true end } end },
                ms = fh and { prog = { fh = fh } } or nil }
    for k = 1, 400 do
        T = k / 60
        s.frame = k / 2                         -- 30 fps clip frames on 60 Hz ticks
        if s.frame > frames then s.frame = frames end
        pcall(SH.tick, s, T)
    end
    print(string.format("== %-26s %s  (launch cues %d)", label, table.concat(launches, ", "), s.snd or 0))
end
run("wall jump 2,51", 2, 51, 40, 1944167144)
run("tail onibi 2,510", 2, 510, 90, 1944167144)
run("SeriousWalk 2,338", 2, 338, 170, 1944167144)
for _, l in ipairs(logs) do if l:find("stagger") then print("    " .. l) end end
