package.path = (os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/?.lua;" .. package.path
local P = require("magnamalo_port.prof")
P.on = true
local cb = P.wrap("hook: test", function() local t = {} for i = 1, 100 do t[i] = { i } end return #t end)
local junk = {}
for frame = 1, 600 do cb(); for i = 1, 200 do junk[i] = string.rep("x", 64) .. i end end
local heap, alloc, cycles = P.take_gc()
print(string.format("heap %.1f MB, %d collector cycles, callback allocated %.1f KB/frame (100 small tables ~ 6-9 KB)", heap, cycles, alloc / 600))
