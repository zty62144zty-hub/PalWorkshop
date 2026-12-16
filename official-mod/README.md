# 单机热键开发预览

这里仅提供独立 Lua 源码与打包示例。桌面程序不加载这些文件，也不安装 UE4SS。清单保留为 `Info.json.example`，避免被加载器自动识别。没有在游戏中测试，不能据此判断与 1.1 兼容。请先备份存档，只在一次性单机测试世界验证，切勿带着 Mod 进入官方服务器。

| 按键 | 预览行为 | 待实测 |
|---|---|---|
| F5 | 请求启用角色保护标记，再按一次撤销 | 普通受击能否受到保护，特殊死亡机制未知 |
| F6 | 切换本地角色的耐力标志 | 冲刺、攀爬是否生效，其他 Mod 若同时修改该标志，无法区分来源 |
| F7 | 未注册 | 暂未核实可以单独撤销超重惩罚的接口 |
| F8 | 为步行倍率添加独立标记，目标值为 1.5，撤销时设回 1.0 | 冲刺是否共用倍率，撤销后中性标记是否留在组件内 |
| Ctrl+End | 在同一单机世界对同一角色逐项撤销 | 请在退出或卸载前执行，并查看 UE4SS 日志 |

仅当引擎与游戏都确认单机、本机拥有世界、版本显示为 1.1 系列时才处理角色操作。开房同样禁止。角色骑乘、死亡或无法移动时，定时检查会尝试撤销。世界或角色变更后不对新对象补写。世界状态未知、崩溃或热卸载时无法保证撤销，请完全退出测试世界。接口回读不等于实际游戏效果，日志不会同步到桌面程序。

在此目录运行 `lua tests.lua` 可用 Lua 5.4 模拟按键、单机限制、回读失败和撤销。实际验证仍需确认当前游戏接口、键位冲突、切换世界以及重载存档后的表现。

## 接口依据

- [Pocketpair 打包规范](https://github.com/pocketpairjp/PalworldModUploader/blob/main/PalworldModUploader/docs/en/04-Tech.md)及[官方 Mod 指南](https://guideline.palworldgame.com/guideline-pdf/palworld/mod_20260708_zh-Hans.pdf)。
- UE4SS 4.0 的[键位接口](https://docs.ue4ss.com/v4.0.0/lua-api.html)、[游戏线程计时器](https://docs.ue4ss.com/v4.0.0/lua-api/global-functions/delayedactions.html)。
- 社区 SDK e663245 中的[角色参数](https://github.com/localcc/PalworldModdingKit/blob/e6632458b97af0083eb81715775651b08104ef6a/Source/Pal/Public/PalCharacterParameterComponent.h)、[移动组件](https://github.com/localcc/PalworldModdingKit/blob/e6632458b97af0083eb81715775651b08104ef6a/Source/Pal/Public/PalCharacterMovementComponent.h)及[世界判断](https://github.com/localcc/PalworldModdingKit/blob/e6632458b97af0083eb81715775651b08104ef6a/Source/Pal/Public/PalUtility.h)。这些是社区整理的声明，未确证与当前游戏版本一致。
