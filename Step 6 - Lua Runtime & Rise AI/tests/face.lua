local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_port/grab.lua"):read("a")
local i = src:find("function GR.hunter_face", 1, true); local j = src:find("\nend\n", i, true)
local ROT = { w = math.cos(math.rad(90) / 2), x = 0, y = math.sin(math.rad(90) / 2), z = 0 }   -- hunter facing +x (yaw 90)
Quaternion = { new = function(w, x, y, z) return { w = w, x = x, y = y, z = z } end }
local tr = { call = function(self, m, q) if m:find("^set_Rotation") then ROT = q else return ROT end end }
local code = "local GR = {} local function master_hunter() return 1 end local function hunter_parts() return nil, TR end\n"
    .. src:sub(i, j + 4) .. " return GR"
TR = tr
local GR = assert(load(code, "g", "t", setmetatable({}, { __index = _G })))()
local function yaw() return math.deg(math.atan(2 * (ROT.x * ROT.z + ROT.w * ROT.y), 1 - 2 * (ROT.x ^ 2 + ROT.y ^ 2))) end
-- Magnamalo faces -z (yaw 180), so the hunter should face +z (yaw 0)
local mf = { x = 0, z = -1 }
local target = math.atan(-mf.x, -mf.z)
for t = 1, 6 do local e = GR.hunter_face(target, t <= 4 and 0.35 or 1.0); print(string.format("tick %d: error before %.1f, yaw now %.1f", t, e, yaw())) end
-- wrap-around: hunter at yaw 170, target -170 -> should turn +20, not -340
ROT = { w = math.cos(math.rad(170) / 2), x = 0, y = math.sin(math.rad(170) / 2), z = 0 }
print(string.format("wrap: error %.1f, yaw now %.1f", GR.hunter_face(math.rad(-170), 1.0), yaw()))
