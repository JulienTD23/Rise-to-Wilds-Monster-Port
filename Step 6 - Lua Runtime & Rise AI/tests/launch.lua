package.path = (os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/?.lua;" .. package.path
local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_runtime.lua"):read("a")
local i = src:find("local LAUNCH_CUE", 1, true); local j = src:find("\nend\n", i, true)
local code = [[
local SND = require("magnamalo_port.sounds")
local cfg = { sounds = true }
local FIRED = {}
local function fire_trigger(s, t, f) FIRED[#FIRED + 1] = string.format("%d,%d f%.0f", s.bank, s.mid, f) end
local function add_log() end
]] .. src:sub(i, j + 4) .. " return { go = launch_sound, fired = FIRED }"
local R = assert(load(code, "l", "t", setmetatable({}, { __index = _G })))()
local function throw(bank, mid, f) R.go({ snd_cues = {}, bank = bank, mid = mid, frame = f }) end
-- a shared actor across throws to test the per-volley rule
local s = { snd_cues = {} }
local function th(b, m, f) s.bank, s.mid, s.frame = b, m, f; R.go(s) end
th(2, 37, 14); th(2, 37, 16); th(2, 37, 18)      -- short wall jump: one cue
th(2, 51, 14); th(2, 51, 16); th(2, 51, 18)      -- wall jump: one cue
th(2, 338, 86); th(2, 338, 88); th(2, 338, 164)  -- SeriousWalk: none (has its own)
th(2, 510, 26); th(2, 510, 76)                   -- TailOnibiAttack: none
for _, l in ipairs(R.fired) do print("launch cue at " .. l) end
