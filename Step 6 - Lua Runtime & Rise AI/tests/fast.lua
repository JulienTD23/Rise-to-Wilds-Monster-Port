package.path = (os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/?.lua;" .. package.path
local F = require("magnamalo_port.fast")
local lookups, bynames = 0, 0
local function obj(tname, val)
    local o = { v = val }
    function o:get_type_definition()
        return { get_full_name = function() return tname end,
                 get_method = function(_, m) lookups = lookups + 1
                     if m == "missing" then return nil end
                     return { call = function(_, ob, ...) return ob.v .. ":" .. m end } end,
                 get_field = function(_, k) lookups = lookups + 1; return { get_data = function(_, ob) return ob.v .. "." .. k end } end }
    end
    function o:call(m) bynames = bynames + 1; return "byname " .. m end
    function o:get_field(k) return "byname ." .. k end
    return o
end
local s = { mesh = obj("via.render.Mesh", "m1"), ticks = 0 }
for i = 1, 100 do F.of(s, "mesh").call("setPartsEnable") end
print("100 calls: lookups " .. lookups .. " (want 1), result " .. F.of(s, "mesh").call("setPartsEnable"))
print("missing name falls back: " .. F.of(s, "mesh").call("missing") .. ", by-name calls " .. bynames)
s.mesh = obj("via.render.Mesh", "m2")
print("replaced object: " .. F.of(s, "mesh").call("setPartsEnable") .. " (same type: no new lookup, lookups " .. lookups .. ")")
print("field: " .. F.of(s, "mesh").get("_Context"))
-- layer: refetched once a second
local fetches = 0
s.supporter = { call = function(_, m) return { call = function(_, m2) fetches = fetches + 1; return obj("via.motion.TreeLayer", "L" .. fetches) end } end }
for t = 1, 130 do s.ticks = t; F.layer(s) end
print("layer fetched " .. fetches .. " times in 130 ticks (want 3); now " .. F.layer(s).call("get_Frame"))
