-- 0.12.103 offset growl: runs the runtime's real offset_growl_check over action sequences.
local src = io.open((os.getenv("PORT_ROOT") or ((os.getenv("HOME") or os.getenv("USERPROFILE") or ".") .. "/rise2wilds")) .. "/out/MagnamaloPort/reframework/autorun/magnamalo_runtime.lua"):read("a")
local i = assert((src:find("local function offset_growl_check(s, old, new)", 1, true)))
local j = assert((src:find("\nend\n", i, true)))
local block = src:sub(i, j + 4)
local REACT = { "^cDamage", "^cToDamage", "^cDie", "^cToDie", "^cCapture", "^cRide" }
local MS = { is_reaction = function(n) for _, p in ipairs(REACT) do if n:find(p) then return true end end return false end }
local function seq(label, list)
    local logs, played = {}, {}
    MS.play_now = function(_, c, n) played[#played + 1] = c .. " " .. n end
    local f = assert(load("local cfg, MS, add_log = ...\n" .. block .. "\nreturn offset_growl_check", "o", "t", setmetatable({}, { __index = _G })))(
        { offset_growl = true }, MS, function(l) logs[#logs + 1] = l end)
    local s, old = {}, nil
    for _, a in ipairs(list) do f(s, old, a); old = a end
    print(string.format("== %-44s growl: %s", label, #played > 0 and table.concat(played, ", ") or "none"))
    for _, l in ipairs(logs) do print("    " .. l) end
end
seq("big offset flinch -> host attack", { "cWait", "cDamageParry", "cBite" })
seq("big offset topple -> get-up -> wait", { "cWait", "cDamageParryFallDown", "cToDamageBlowFallDown", "cWait" })
seq("big offset -> trapped", { "cWait", "cDamageParry", "cDamageTrapParalyse", "cWait" })
seq("ordinary flinch (no offset)", { "cWait", "cDamageMax", "cWait" })
seq("power clash (cDamageBlock)", { "cWait", "cDamageBlock", "cToDamageBlockReturn", "cJumpAttackNoGap" })
