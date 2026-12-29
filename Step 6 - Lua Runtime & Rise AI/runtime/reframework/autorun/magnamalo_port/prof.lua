-- 0.12.86 (user: frame drops in the fight): a light profiler. While logging is on, the runtime's sections and the
-- mod's hooks on busy game methods add their time here, and every 10 s the runtime writes one "perf:" summary to the
-- log with the game's frame time next to it. Off (logging off) it costs one boolean test per call.
-- os.clock has about 1 ms resolution on Windows; summing thousands of short samples still averages out to the right
-- total, which is what the summary reports (milliseconds per frame).
local P = { on = false, t = {}, n = {}, alloc = 0, gc_cycles = 0 }
local clock = os.clock
P.clock = clock

function P.add(name, dt)
    P.t[name] = (P.t[name] or 0) + dt
    P.n[name] = (P.n[name] or 0) + 1
end

-- 0.12.92: all REFramework scripts share one Lua state and one garbage collector. While logging is on, the memory
-- the mod's own callbacks allocate is added up (a collector step inside a callback can make one reading negative;
-- those are skipped, so this is a floor), and finished collector cycles are counted with a sentinel object.
local gcount = collectgarbage
local function sentinel()
    setmetatable({}, { __gc = function()
        P.gc_cycles = P.gc_cycles + 1
        if not P.closing then sentinel() end
    end })
end
sentinel()

-- wraps a hook callback (pre or post); a callback returns at most one value
function P.wrap(name, fn)
    if not fn then return nil end
    return function(...)
        if not P.on then return fn(...) end
        local k0, t0 = gcount("count"), clock()
        local r = fn(...)
        P.add(name, clock() - t0)
        local dk = gcount("count") - k0
        if dk > 0 then P.alloc = P.alloc + dk end
        return r
    end
end

-- Lua heap in MB, KB the mod allocated, collector cycles since the last call (and clears the last two)
function P.take_gc()
    local heap, alloc, cycles = gcount("count") / 1024, P.alloc, P.gc_cycles
    P.alloc, P.gc_cycles = 0, 0
    return heap, alloc, cycles
end

-- name -> { ms per frame, calls per frame }, and clears the counters
function P.take(frames)
    local out = {}
    for k, v in pairs(P.t) do
        out[#out + 1] = { name = k, ms = v * 1000 / math.max(1, frames), calls = (P.n[k] or 0) / math.max(1, frames) }
    end
    table.sort(out, function(a, b) return a.ms > b.ms end)
    P.t, P.n = {}, {}
    return out
end

return P
