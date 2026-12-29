-- 0.12.90 (user: REFramework's best practices - object:call / get_field look the method or field up by name in a
-- hashmap on every call; cache the definitions once and call them): cached method and field definitions for objects
-- that stay the same for the whole hunt (his transform, mesh, motion layer, collider switcher, ...).
--
-- F.bind(obj) -> handle h:   h.call(name, ...)   h.get(name)   h.set(name, value)   h.obj (the object itself)
-- Definitions are looked up once per type (on the object's own type, so overrides are found first) and kept. A name
-- the type can't resolve falls back to the by-name call, so a handle is never less capable than the object.
-- F.of(s, key) -> the handle for s[key], made again if s[key] has been replaced.
local F = {}
local TYPES = {}         -- type full name -> { td, m = { name -> method | false }, f = { name -> field | false } }

local function entry(obj)
    local td = obj:get_type_definition()
    local k = td:get_full_name()
    local e = TYPES[k]
    if not e then e = { td = td, m = {}, f = {} }; TYPES[k] = e end
    return e
end

-- an object that can't report its type (a native object) gets a handle that calls by name, as before
local function plain(obj)
    return { obj = obj,
             call = function(name, ...) return obj:call(name, ...) end,
             get = function(name) return obj:get_field(name) end,
             set = function(name, v) return obj:set_field(name, v) end }
end

function F.bind(obj)
    if obj == nil then return nil end
    local oke, e = pcall(entry, obj)
    if not oke or not e then return plain(obj) end
    local ms, fs, td = e.m, e.f, e.td
    local h = { obj = obj }
    function h.call(name, ...)
        local m = ms[name]
        if m == nil then m = td:get_method(name) or false; ms[name] = m end
        if m then return m:call(obj, ...) end
        return obj:call(name, ...)
    end
    function h.get(name)
        local f = fs[name]
        if f == nil then f = td:get_field(name) or false; fs[name] = f end
        if f then return f:get_data(obj) end
        return obj:get_field(name)
    end
    function h.set(name, v)
        local f = fs[name]
        if f == nil then f = td:get_field(name) or false; fs[name] = f end
        if f then return f:set_data(obj, v) end
        return obj:set_field(name, v)
    end
    return h
end

function F.of(s, key)
    local o = s[key]
    if o == nil then return nil end
    local hs = s._fh
    if not hs then hs = {}; s._fh = hs end
    local h = hs[key]
    if not h or not rawequal(h.obj, o) then h = F.bind(o); hs[key] = h end
    return h
end

-- his transform (the GameObject's transform never changes), as a handle
function F.xf(s)
    if not s._xf then
        local go = s.go
        s._xf = go and go:call("get_Transform") or nil
    end
    return F.of(s, "_xf")
end

-- his base motion layer (layer 0 of the motion component), kept and refetched once a second; a handle
function F.layer(s)
    local t = s.ticks or 0
    if not s._layer or t - (s._layer_t or -999) >= 60 then
        local sup = s.supporter
        local m = sup and sup:call("get_MotionComponent")
        s._layer = m and m:call("getLayer", 0) or nil
        s._layer_t = t
    end
    return F.of(s, "_layer")
end

-- drop the kept transform / layer (after an error with them)
function F.forget(s)
    s._xf, s._layer, s._fh = nil, nil, nil
end

return F
