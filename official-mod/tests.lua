-- Run from desktop/official-mod with Lua 5.4. No game, DLLs or UE4SS required.
local script = "PalWorkshopSolo/Scripts/main.lua"
local function fixture(opts)
    opts = opts or {}
    local keys, log, poll, deferred = {}, {}
    local function valid() return true end
    local world = { IsValid = valid }
    local state = { IsValid = valid, bIsInfinitySP = false, guard = false, MaxInventoryWeight = 300, speed = 1.0 }
    function state:GetMaxItemWeight() return opts.noCarry and 300 or self.MaxInventoryWeight end
    function state:OnRep_maxInventoryWeight() self.updated = true end
    function state:IsMuteki() return self.guard end
    function state:SetMuteki(tag, on)
        assert(tag == "PalWorkshopSolo")
        if not on and opts.failClear then error("mock") end
        if not on and opts.silentFailure then return end
        self.guard = on
    end
    function state:IsInfinitySP() return self.bIsInfinitySP and not opts.noStamina end
    function state:GetWalkSpeedMultiplier() return self.speed end
    function state:SetWalkSpeedMultiplier(tag, value)
        assert(tag == "PalWorkshopSolo")
        self.speed = value
    end
    local player = { IsValid = valid }
    function player:GetWorld() return world end
    function player:IsA(name) return name == "/Script/Pal.PalPlayerCharacter" end
    function player:GetCharacterParameterComponent() return state end
    function player:GetPalCharacterMovementComponent() return state end
    local pc = { IsValid = valid, Pawn = player, GetWorld = player.GetWorld }
    function pc:IsLocalPlayerController() return not opts.remote end
    function pc:IsMoveInputIgnored() return opts.ignored or false end
    local system = { IsValid = valid }
    function system:IsStandalone() return not opts.network end
    local pal = { IsValid = valid }
    function pal:GetPlayerCharacter() return player end
    function pal:GetLocalInventoryData() return state end
    function pal:IsMultiplayer() return opts.multi or false end
    function pal:IsWorldOwner() return not opts.guest end
    function pal:GetDisplayVersion() return opts.version or "v1.1.0.100000" end
    function pal:IsDead() return opts.dead or false end
    function pal:IsDyingPlayer() return false end
    function pal:GetRidePal() if opts.riding then return { IsValid = valid } end end
    local env = setmetatable({
        print = function(line) log[#log+1] = line end,
        require = function(name)
            assert(name == "UEHelpers")
            return { GetPlayerController = function() return pc end, GetKismetSystemLibrary = function() return system end }
        end,
        FName = function(name) return name end,
        StaticFindObject = function(name)
            assert(name == "/Script/Pal.Default__PalUtility")
            if not opts.missing then return pal end
        end,
        Key = { END = "END", F5 = "F5", F6 = "F6", F7 = "F7", F8 = "F8" },
        ModifierKey = { CONTROL = "CTRL" },
        IsKeyBindRegistered = function(key) return opts.conflict == key end,
        RegisterKeyBind = function(key, a, b)
            if key == "END" then assert(a[1] == "CTRL" and b) end
            keys[key] = b or a
        end,
        ExecuteInGameThread = function(callback) deferred = callback end,
        LoopInGameThreadWithDelay = function(ms, callback) assert(ms == 500) poll = callback end
    }, { __index = _G })
    assert(loadfile(script, "t", env))()
    local function press(key)
        keys[key]()
        assert(deferred)()
        deferred = nil
    end
    return state, press, poll, keys, log
end

local function initial(s) assert(not s.guard and not s.bIsInfinitySP and s.MaxInventoryWeight == 300 and s.speed == 1.0) end
local function on(s) assert(s.guard and s.bIsInfinitySP and s.MaxInventoryWeight == 1000000 and s.speed == 1.5) end
local function toggle(press) press("F5") press("F6") press("F7") press("F8") end
local opts = {}
local s, press, poll, keys = fixture(opts)
assert(keys.F7)
toggle(press) on(s) poll() on(s)
toggle(press) initial(s)
toggle(press) press("END") initial(s)
toggle(press) opts.riding = true poll() initial(s)
opts.riding = false
toggle(press) opts.network = true press("END") poll() on(s)
opts.network = false press("END") initial(s)
opts.failClear = true toggle(press) press("END")
assert(s.guard and not s.bIsInfinitySP and s.speed == 1)
opts.failClear = false press("END") initial(s)
opts.silentFailure = true press("F5") press("END") assert(s.guard)
opts.silentFailure = false press("END") initial(s)
for _, case in ipairs({
    {network = true}, {multi = true}, {guest = true}, {remote = true}, {missing = true},
    {version = "v1.10.1"}, {version = "1.0"}, {ignored = true}, {dead = true}, {riding = true}
}) do
    local a, fire = fixture(case)
    toggle(fire) initial(a)
end
for _, key in ipairs({"END", "F5", "F6", "F7", "F8"}) do
    local _, _, _, registered = fixture({ conflict = key })
    assert(next(registered) == nil)
end
local a, fire = fixture({noStamina = true})
fire("F6") initial(a)
a.guard, a.bIsInfinitySP, a.speed = true, true, 1.2
toggle(fire) fire("END")
assert(a.guard and a.bIsInfinitySP and a.speed == 1.2)
local inv, key, watch = fixture({})
key("F7")
assert(inv.MaxInventoryWeight == 1000000 and inv.updated)
inv.MaxInventoryWeight = 320
watch() key("END")
assert(inv.MaxInventoryWeight == 320)
local no, fail = fixture({noCarry = true})
fail("F7")
initial(no)
print("Lua mock tests passed")
