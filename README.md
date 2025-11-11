# MaiMai Wifegacha

MaiMBot 平台上的 “抽老婆” 游戏插件，参考 [koishi-plugin-wifegacha](https://github.com/Bear-biscuit/koishi-plugin-wifegacha) 实现。支持抽卡、亲亲、牛老婆、换老婆、老婆/用户档案等完整玩法，并可直接复用 Koishi 侧已有的 SQLite 数据及图片资产。

## 功能概览

- **抽老婆/日老婆/换老婆/牛老婆/离婚**：完整的互动指令与冷却、次数限制。
- **老婆管理**：添加、更新、重命名、删除、同步（自动扫描素材目录生成数据库与缩略图）。
- **档案与图鉴**：查看个人老婆图鉴、老婆档案、用户档案以及群内统计。
- **消息撤回、语音、权限控制**：对应开关与权限组均可在配置中细化。

## 使用方式

1. 将本插件目录放入 `data/MaiMBot/plugins/` 下，并在 `bot_config.toml` 中启用。
2. 复制 `config.template.toml` 为 `config.toml`，逐条修改注释中提到的路径（建议使用相对路径）。
3. 准备 Koishi 侧的 `koishi.db` 及 `assets/wifegacha` 等资源，确保与配置中的目录一致。
4. 所有指令统一使用前缀 `/`（如 `/抽老婆`、`/查老婆 @某人`），避免与其它插件冲突。
5. 重载 MaiMBot，即可在群聊中体验抽老婆玩法。

## 配置说明

参考 `config.template.toml`，每个字段都附带中文注释。常见项包括：

- `database.path`：wifegacha SQLite 文件。
- `ntr.max_attempts`、`divorce.limit`：玩法限制。
- `permissions.*`：不同管理命令所需的账号列表。
- `assets.*`：老婆图片/缩略图/合成海报目录。
- `draw.image_reply` / `draw.image_sources`：抽老婆时是否附带图片及查找顺序（`render_mix`、`resized`、`wifegacha`）。
- `limits.daily_limit` / `limits.cooldown`：所有命令统一的每日次数与冷却时间（单位秒）。
- `recall.*`：对不同指令消息启用自动撤回。

## 目录结构

```
commands/   # 各指令实现
utils/      # DB/素材/概率/日志等辅助工具
plugin.py   # 插件入口与配置 Schema
config.template.toml # 配置模板
```

## 致谢

- [Bear-biscuit/koishi-plugin-wifegacha](https://github.com/Bear-biscuit/koishi-plugin-wifegacha) 提供了原始玩法逻辑与素材结构。

如遇问题，可在配置中开启更详细的日志，并按照 README 指引检查数据库、素材与权限设置。祝抽到心仪的老婆！
