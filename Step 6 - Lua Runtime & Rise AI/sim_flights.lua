-- Flight test for shells.lua (0.11.9): a bomb motion, the two-mine tail flick and the panel test bomb.
package.path = (os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/?.lua;" .. package.path
local function obj(t) t = t or {}; t.m = t.m or {}; t.f = t.f or {}
  function t:call(n, ...) local fn = self.m[n]; if not fn then error("no method " .. n) end; return fn(self, ...) end
  function t:get_field(k) return self.f[k] end
  function t:write_byte() end; function t:write_float() end
  return t end
Vector3f = { new = function(x, y, z) return { x = x, y = y, z = z } end }
local SD = require("magnamalo_port.shells_data")
local SH = require("magnamalo_port.shells")
local logs = {}
local cfg = { hellfire = true, mine_delay = 2.0, scale = 0.9, fly_shells = true, bomb_look = 2, mine_look = 1 }
sdk = { find_type_definition = function() return nil end }
SH.install({ cfg = cfg, log = function(l) logs[#logs+1] = l end, warn = function(k, m) logs[#logs+1] = "WARN " .. k .. " " .. m end })
local made, shells = {}, {}
local function new_shell(uid, pos)
  local sh = { uid = uid, path = {}, ended = false, pos = pos }
  local trf = obj({ m = { ["set_Position(via.vec3)"] = function(_, v) sh.path[#sh.path + 1] = { x = v.x, y = v.y, z = v.z } end } })
  sh.body = {}
  local btr = obj({ m = { ["set_Position(via.vec3)"] = function(_, v) sh.body[#sh.body + 1] = { x = v.x, y = v.y, z = v.z } end,
                          get_Position = function() local b = sh.body[#sh.body] or pos; return b end } })
  local body = obj({ m = { get_Transform = function() return btr end } })
  local fxc = obj({ f = { _BodyParentObject = body } }); function fxc:get_address() return 7000 + #shells end
  local gtr = obj({ m = { ["set_Position(via.vec3)"] = function(_, v) sh.path[#sh.path + 1] = { x = v.x, y = v.y, z = v.z } end,
                          get_Position = function() return sh.path[#sh.path] or pos end } })
  local o = obj({ f = { _CallEffectComponent = fxc }, m = { get_GameObject = function() return obj({ m = { get_Transform = function() return gtr end } }) end,
                        forceLifeEnd = function() sh.ended = true end } })
  sh.obj = o; shells[#shells + 1] = sh
  return o
end
local last_pos
local shooter = obj({ f = { _ShellCreatorInfoData = obj({ m = { ["getCreatorInfoWithUniqueID(System.Int32)"] = function(_, u) return { uid = u } end } }) },
  m = { ["prepShellShootingInfo(ace.user_data.ShellCreatorInfoDataBase.ShellCreatorInfoBase, System.Boolean, app.cAppShellShooter.overWriteOffset)"] = function()
          local info = obj(); function info:write_float(off, v) if off == 0x40 then last_pos = { x = v } elseif off == 0x44 then last_pos.y = v else last_pos.z = v end end; return info end,
        ["getShellInfoNoWithUniqueID(System.Int32)"] = function(_, u) return u end,
        ["shootShell(System.Int32, app.cShellShootingInfo, System.Action`1<ace.ShellBase>)"] = function(_, n) made[#made+1] = { uid = n, pos = last_pos }; return new_shell(n, last_pos) end } })
local joint = obj({ m = { get_Position = function() return { x = 0, y = 4, z = -3 } end } })
local tr = obj({ m = { ["getJointByName(System.String)"] = function() return joint end, get_Position = function() return { x = 0, y = 0, z = 0 } end,
  get_Rotation = function() return { x = 0, y = 0, z = 0, w = 1 } end } })
local s = { go = obj({ m = { get_Transform = function() return tr end } }),
  character = obj({ f = { _ShellShooter = shooter }, m = { get_GameContextHolder = function() return obj({ m = { get_IsMaster = function() return true end } }) end } }),
  ms = { t = { valid = true, px = 3, py = 0, pz = 14 } },
  em = obj({ f = { Target = obj({ m = { get_TargetPosition = function() return {} end } }) } }) }
local clock = 0
local function run(bank, mid, frames)
  s.bank, s.mid = bank, mid
  for fr = 0, frames do s.frame = fr; clock = clock + 1 / 60; SH.tick(s, clock) end
end
run(2, 37, 60)            -- OnibiBomb at frame 14 from Tail_05
s.bank = -1
for i = 1, 120 do clock = clock + 1 / 60; SH.tick(s, clock) end
run(2, 209, 60)           -- GasAreaBombI/J at frame 47
s.bank = -1
for i = 1, 300 do clock = clock + 1 / 60; SH.tick(s, clock) end
SH.test_bomb(s, clock)
for i = 1, 120 do clock = clock + 1 / 60; SH.tick(s, clock) end
for _, l in ipairs(logs) do print(l) end
print(SH.status(s))
local names = {}
for k, v in pairs(SD.orb_uid) do names[v] = "orb " .. k end
names[SD.sign_uid] = "warning"
for _, sh in ipairs(shells) do
  local a, b = sh.path[1], sh.path[#sh.path]
  local c = sh.body[#sh.body]
  print(string.format("%-12s uid %d made at (%.1f, %.1f, %.1f)  moves %d  last (%s)  effect object moves %d last (%s)  ended %s", names[sh.uid] or "blast", sh.uid,
    sh.pos.x, sh.pos.y, sh.pos.z, #sh.path, b and string.format("%.1f, %.1f, %.1f", b.x, b.y, b.z) or "-", #sh.body,
    c and string.format("%.1f, %.1f, %.1f", c.x, c.y, c.z) or "-", tostring(sh.ended)))
end
