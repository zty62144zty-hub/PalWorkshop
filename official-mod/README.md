# 帕鲁工坊单机热键 · RC4 实验扩展

只面向 Windows Steam 版 1.1 系列的离线单机测试世界。请在游戏中启用与该版本兼容的 UE4SS 4 和 UEHelpers。桌面程序不下载、不替换加载器，不修改全局 Mod 配置或其他扩展。游戏版本和加载器的接口可能改变，当前只完成了 Lua 模拟和隔离目录测试。

## 安装与移除

1. 先完全退出游戏和其他编辑器，等待 Steam 云同步，备份整个 SaveGames 目录。若通过创意工坊安装 UE4SS，请先在游戏的 Mod 管理中启用框架、重启游戏一次并退出。
2. 从「控制台 → 单机热键」点击「重新检测」。程序检查 Steam 游戏目录下官方 Mod 目录或本地 Win64 目录中已有的 UE4SS。未检测到加载器或存在多个加载器时不会写入。
3. 选择四个不同的功能键及步行倍率，确认安装目录后点击「安装单机热键」。只会安装 PalWorkshopSolo 目录内的 Scripts/main.lua 和 enabled.txt。配置变更后重启游戏。目录内容如被手动修改，工坊会停止覆盖和删除。
4. 在单机测试世界逐项切换按键，查看屏幕提示和 UE4SS 日志中的 PalWorkshopSolo 记录。面板仅显示本地脚本的安装状态，不显示游戏实时效果。单机或版本判断失败、已有冲突键、接口缺失时可能无法启用。
5. 按 Ctrl + End 尝试撤销全部效果，再按正常流程退出游戏。移除时回到同一面板点击「移除扩展」。请先移除再联机或卸载桌面程序。

| 默认按键 | 操作 |
| --- | --- |
| F5 | 切换普通受击保护标记，无法保证抵御特殊死亡机制 |
| F6 | 切换本机角色耐力标记 |
| F7 | 尝试临时提高本机角色的背包重量上限至 100 万，不修改物品和角色配点。其他系统改变该值时放弃覆盖 |
| F8 | 切换步行倍率，默认 1.5 倍 |
| Ctrl + End | 尝试撤销当前角色的全部扩展效果 |

每项会检查游戏接口返回的数值。骑乘、死亡或移动输入受限时尝试解除。切换世界后不会向新角色重复施加。异常退出、游戏更新、与其他 Mod 同时修改相同字段等情况会影响还原。如果提示状态未确认，请重试撤销，退出测试世界并检查存档。不要在官方服务器、他人房间或自己开房时使用。

## 接口与测试

在本目录运行 `lua tests.lua`，需要 Lua 5.4。覆盖单机关卡、按键冲突、版本限制、写入与回读失败、撤销重试、负重被其他系统改变。实际游戏效果和跨版本兼容性尚待实测。

- [Pocketpair 打包规范](https://github.com/pocketpairjp/PalworldModUploader/blob/main/PalworldModUploader/docs/en/04-Tech.md)及[官方 Mod 指南](https://guideline.palworldgame.com/guideline-pdf/palworld/mod_20260708_zh-Hans.pdf)。
- UE4SS 4.0 的[键位接口](https://docs.ue4ss.com/v4.0.0/lua-api.html)、[游戏线程计时器](https://docs.ue4ss.com/v4.0.0/lua-api/global-functions/delayedactions.html)。
- 社区 SDK e663245 中的[角色参数](https://github.com/localcc/PalworldModdingKit/blob/e6632458b97af0083eb81715775651b08104ef6a/Source/Pal/Public/PalCharacterParameterComponent.h)、[背包](https://github.com/localcc/PalworldModdingKit/blob/e6632458b97af0083eb81715775651b08104ef6a/Source/Pal/Public/PalPlayerInventoryData.h)、[移动组件](https://github.com/localcc/PalworldModdingKit/blob/e6632458b97af0083eb81715775651b08104ef6a/Source/Pal/Public/PalCharacterMovementComponent.h)及[世界判断](https://github.com/localcc/PalworldModdingKit/blob/e6632458b97af0083eb81715775651b08104ef6a/Source/Pal/Public/PalUtility.h)。这些是社区整理的声明，未确证与当前游戏版本一致。
