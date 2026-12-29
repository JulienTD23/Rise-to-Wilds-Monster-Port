-- Mock test for hitdebug.lua: one attack set on for 3 ticks, then off; a held group released at program start.
package.path = (os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/?.lua;" .. package.path
local logs = {}
Vector3f = { new = function(x, y, z) return { x = x, y = y, z = z } end }
sdk = { find_type_definition = function() return nil end, typeof = function(n) return n end, to_int64 = function(x) return x end }
draw = { world_to_screen = function(p) return { x = 0, y = 0 } end, capsule = function() end, text = function() end }
local function obj(fields, methods, addr)
    return { get_field = function(_, k) return fields[k] end,
             call = function(self, m, ...) local f = methods[m]; if not f then error("no method " .. m) end; return f(self, ...) end,
             get_address = function() return addr or 1 end }
end
local function arr(t) return { get_element = function(_, i) return t[i + 1] end, get_size = function() return #t end } end
local requests = { 10 }
local sw = obj({ _AttackResourceIndex = 1, _AttackActivateRequest_SetID = arr(requests), _AttackActivateRequest_Num = 1,
                 _AttackActivateRequest_SetIDPrev = arr({}), _AttackActivateRequest_NumPrev = 0 }, {}, 100)
local holds = { false, true, false }
local released = {}
local hc = obj({ _IsHoldGroup = arr(holds) }, { setHoldGroup = function(_, g, v) released[#released + 1] = g; holds[g + 1] = v end,
                                                getGroupHitID = function(_, g) return 4242 end, clearGroupHitIDs = function() end }, 200)
local cap = obj({ p0 = { x = 0, y = 0.5, z = 1 }, p1 = { x = 0, y = 0.5, z = 2 }, r = 0.6 }, {}, 0)
local shape = { get_type_definition = function() return { get_full_name = function() return "via.physics.CapsuleShape" end } end,
                call = function(_, m) return cap end }
local coll = obj({}, { get_TransformedShape = function() return shape end }, 0)
local rsc = obj({}, { ["getNumCollidables(System.UInt32, System.UInt32)"] = function() return 2 end,
                     ["getCollidable(System.UInt32, System.UInt32, System.UInt32)"] = function() return coll end,
                     ["getNumRequestSetIds(System.UInt32)"] = function() return 3 end,
                     ["getRequestSetId(System.UInt32, System.UInt32)"] = function(_, r, i) return ({ 10, 9, 15 })[i + 1] end }, 0)
local layer = obj({}, { get_MotionBankID = function() return 2 end, get_MotionID = function() return 222 end, get_Frame = function() return 3 end })
local motion = obj({}, { getLayer = function() return layer end })
local go = obj({}, { ["getComponent(System.Type)"] = function(_, t) return t == "app.ColliderSwitcher" and sw or hc end, get_Name = function() return "Em0152_00_1" end }, 300)
local s = { go = go, rsc = rsc, sw = sw, supporter = obj({}, { get_MotionComponent = function() return motion end }),
            ms = { t = { valid = true, px = 0, py = 0, pz = 1.5 }, prog = nil } }
local HD = dofile((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_port/hitdebug.lua")
local cfg = { show_attacks = 3, hold_reset = true }
HD.install({ cfg = cfg, log = function(l) logs[#logs + 1] = l end })
HD.tick(s)
s.ms.prog = { p = { name = "HandPunch1st" } }
for i = 1, 3 do HD.tick(s) end
assert(s.hd.draw and #s.hd.draw >= 2, "nothing to draw")
HD.draw(s)
requests[1] = nil; sw:get_field("_AttackActivateRequest_SetID"); -- off
local sw_fields = getmetatable(sw)
s.sw = obj({ _AttackResourceIndex = 1, _AttackActivateRequest_SetID = arr({}), _AttackActivateRequest_Num = 0,
             _AttackActivateRequest_SetIDPrev = arr({}), _AttackActivateRequest_NumPrev = 0 }, {}, 100)
HD.tick(s)
for _, l in ipairs(logs) do print(l) end
print("released groups:", table.concat(released, ","))
