-- Single-player source preview. No game or desktop component installs this file.
-- All game object access is executed on the game thread, never in a key callback.
local function report(message)
    print("[PeachWorkshopSoloPreview] " .. message .. "\n")
end

local active = {}
local keys = { "F5", "F6", "F8" }
local tag = "PeachWorkshopSoloPreview"
local helpers

local function valid(object)
    return object ~= nil and object:IsValid() == true
end

local function context()
    local pc = helpers.GetPlayerController()
    assert(valid(pc) and pc:IsLocalPlayerController() == true, "没有本地玩家")
    local world = pc:GetWorld()
    assert(valid(world), "世界尚未就绪")
    local system = helpers.GetKismetSystemLibrary()
    assert(valid(system) and system:IsStandalone(pc) == true, "仅限单机")
    local pal = StaticFindObject("/Script/Pal.Default__PalUtility")
    assert(valid(pal) and pal:IsMultiplayer(pc) == false and pal:IsWorldOwner(pc) == true,
        "无法确认单机世界所有者")
    local version = pal:GetDisplayVersion(pc)
    if type(version) ~= "string" then version = version:ToString() end
    assert(version:match("^[vV]?1%.1%f[%D]"), "仅面向 1.1 系列测试")
    local player = pal:GetPlayerCharacter(pc)
    assert(valid(player) and player:IsA("/Script/Pal.PalPlayerCharacter") == true
        and player:GetWorld() == world, "本地角色尚未就绪")
    return { pc = pc, world = world, pal = pal, player = player }
end

local function canActivate(c)
    return c.pc.Pawn == c.player and c.pc:IsMoveInputIgnored() == false
        and c.pal:IsDead(c.player) == false and c.pal:IsDyingPlayer(c.player) == false
        and not valid(c.pal:GetRidePal(c.player))
end

local function component(c, key)
    if key == "F8" then return c.player:GetPalCharacterMovementComponent() end
    return c.player:GetCharacterParameterComponent()
end

local function near(a, b)
    return type(a) == "number" and math.abs(a - b) < 0.0001
end

-- No stored UObject is dereferenced. Resolve each target again and compare
-- identity before clearing a flag, including after respawn or world travel.
local function release(c, key)
    local old = active[key]
    if not old then return end
    if old.world ~= c.world or old.player ~= c.player then
        active[key] = nil
        report(key .. " 角色或世界已变化，旧状态无法核实")
        return
    end
    local target = component(c, key)
    assert(valid(target), "组件暂不可用，请重试 Ctrl+End")
    if target ~= old.target then
        active[key] = nil
        report(key .. " 组件已更换，未写入新组件")
        return
    end
    local confirmed
    if key == "F5" then
        target:SetMuteki(FName(tag), false)
        confirmed = target:IsMuteki() == false
    elseif key == "F6" then
        -- Only claim an initially false flag. Never clear pre-existing stamina.
        if target.bIsInfinitySP == true then target.bIsInfinitySP = false end
        confirmed = target.bIsInfinitySP == false and target:IsInfinitySP() == false
    elseif key == "F8" then
        target:SetWalkSpeedMultiplier(FName(tag), 1.0)
        confirmed = near(target:GetWalkSpeedMultiplier(), 1.0)
    end
    active[key] = nil
    report(key .. (confirmed and " 已读回初始值" or " 已请求撤销，合计值未恢复，请退出测试世界检查"))
end

local function releaseAll(c)
    for _, key in ipairs(keys) do
        local ok, err = pcall(release, c, key)
        if not ok then report(key .. " 撤销失败，请重试 Ctrl+End · " .. tostring(err)) end
    end
end

local function enable(c, key)
    local target = component(c, key)
    assert(valid(target), "组件不可用")
    if key == "F5" then
        assert(target:IsMuteki() == false, "已有保护效果或状态未知")
    elseif key == "F6" then
        assert(target.bIsInfinitySP == false and target:IsInfinitySP() == false,
            "已有耐力效果或状态未知")
    elseif key == "F8" then
        assert(near(target:GetWalkSpeedMultiplier(), 1.0), "当前步行倍率非默认值")
    end
    active[key] = { world = c.world, player = c.player, target = target }
    local ok, result = pcall(function()
        if key == "F5" then
            target:SetMuteki(FName(tag), true)
            return target:IsMuteki() == true
        elseif key == "F6" then
            target.bIsInfinitySP = true
            return target.bIsInfinitySP == true and target:IsInfinitySP() == true
        elseif key == "F8" then
            target:SetWalkSpeedMultiplier(FName(tag), 1.5)
            return near(target:GetWalkSpeedMultiplier(), 1.5)
        end
    end)
    if not ok or result ~= true then
        report(key .. " 写入或回读失败，正在撤销 · " .. tostring(result))
        release(c, key)
        return
    end
    report(key .. " 接口回读通过，请核对实际效果")
end

local function dispatch(key)
    local c = context()
    if key == "reset" then
        releaseAll(c)
        return
    end
    if key and active[key] then
        release(c, key)
        return
    end
    -- A periodic check only revokes effects. It never enables or reapplies them.
    for _, entry in pairs(active) do
        if entry.world ~= c.world or entry.player ~= c.player then
            releaseAll(c)
            return
        end
    end
    local ok, allowed = pcall(canActivate, c)
    if not ok or not allowed then
        releaseAll(c)
        if key then report("需要可自由行动、未骑乘的单机角色") end
        return
    end
    if key then enable(c, key) end
end

local warned = false
local function guarded(key)
    local ok, err = pcall(dispatch, key)
    if not ok and (key or not warned) then report("操作中止 · " .. tostring(err)) end
    warned = not ok
end

local function enqueue(key)
    return function()
        local ok, err = pcall(ExecuteInGameThread, function() guarded(key) end)
        if not ok then report("调度失败 · " .. tostring(err)) end
    end
end

local function start()
    helpers = require("UEHelpers")
    assert(type(ExecuteInGameThread) == "function" and type(LoopInGameThreadWithDelay) == "function",
        "需要带有游戏线程计时器的 UE4SS")
    local ctrl = { assert(ModifierKey.CONTROL) }
    assert(IsKeyBindRegistered(Key.END, ctrl) == false, "Ctrl+End 已被占用，未注册功能键")
    for _, key in ipairs(keys) do
        assert(IsKeyBindRegistered(Key[key]) == false, key .. " 已被占用，未注册功能键")
    end
    RegisterKeyBind(Key.END, ctrl, enqueue("reset"))
    LoopInGameThreadWithDelay(500, function()
        if next(active) ~= nil then guarded(nil) end
    end)
    for _, key in ipairs(keys) do RegisterKeyBind(Key[key], enqueue(key)) end
    report("开发预览 · 单机 F5 保护、F6 耐力、F8 步行倍率、Ctrl+End 撤销")
end

local started, reason = pcall(start)
if not started then report("初始化中止 · " .. tostring(reason)) end
