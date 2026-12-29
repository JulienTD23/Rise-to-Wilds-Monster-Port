package.path = (os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/?.lua;" .. package.path
local MODE = ...
local function obj(t) t = t or {}; t.m = t.m or {}; t.f = t.f or {}
  function t:call(n, ...) local fn = self.m[n]; if not fn then error("no method " .. n) end; return fn(self, ...) end
  function t:get_field(k) return self.f[k] end
  function t:write_byte() end; function t:write_float() end
  return t end
Vector3f = { new = function(x, y, z) return { x = x, y = y, z = z } end }
sdk = { create_resource = function() return obj({ m = {} , add_ref = function(self) return self end, create_holder = function() return obj({add_ref=function(s) return s end}) end }) end }
local SD = require("magnamalo_port.shells_data")
local SH = require("magnamalo_port.shells")
local logs = {}
SH.install({ cfg = { hellfire = true, mine_delay = 2.0, scale = 0.85 }, log = function(l) logs[#logs+1] = l end, warn = function(k, m) logs[#logs+1] = "WARN " .. k .. m end })
local made = {}
local shellobj = obj({ m = { get_GameObject = function() return obj({ m = { get_Transform = function() return obj({ m = { ["set_Position(via.vec3)"] = function() end } }) end } }) end } })
local shooter = obj({ f = { _ShellCreatorInfoData = obj({ m = { ["getCreatorInfoWithUniqueID(System.Int32)"] = function(_, u) return { uid = u } end } }) },
  m = { ["prepShellShootingInfo(ace.user_data.ShellCreatorInfoDataBase.ShellCreatorInfoBase, System.Boolean, app.cAppShellShooter.overWriteOffset)"] = function() if MODE == "noprep" then error("boom") end return obj() end,
        ["getShellInfoNoWithUniqueID(System.Int32)"] = function(_, u) return u end,
        ["shootShell(System.Int32, app.cShellShootingInfo, System.Action`1<ace.ShellBase>)"] = function(_, n) made[#made+1] = n; return shellobj end,
        ["shootShellWithInfo(System.Int32, System.Boolean, app.cAppShellShooter.overWriteOffset)"] = function(_, u) made[#made+1] = u; return shellobj end } })
local joint = obj({ m = { get_Position = function() return { x = 1, y = 2, z = 3 } end } })
local tr = obj({ m = { ["getJointByName(System.String)"] = function() return joint end, get_Position = function() return { x = 0, y = 0, z = 0 } end,
  get_Rotation = function() return { x = 0, y = 0, z = 0, w = 1 } end } })
local s = { go = obj({ m = { get_Transform = function() return tr end } }),
  character = obj({ f = { _ShellShooter = shooter }, m = { get_GameContextHolder = function() return obj({ m = { get_IsMaster = function() return true end } }) end } }),
  em = obj({ f = { Target = obj({ m = { get_TargetPosition = function() return { x = 0, y = 0, z = 10 } end } }) } }) }
-- play every motion that has shell tracks once
local n, clock = 0, 0
for key, rows in pairs(SD.tracks) do
  s.bank, s.mid = key >> 12, key & 0xfff
  for fr = 0, 260 do s.frame = fr; clock = clock + 1 / 60; SH.tick(s, clock) end
  n = n + 1
end
for i = 1, 300 do clock = clock + 1 / 60; SH.tick(s, clock) end
print(n, "motions;", SH.status(s), "made", #made)
for i = 1, 6 do print(logs[i]) end
