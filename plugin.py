"""MaiMai Wifegacha 插件入口。

第一阶段将 koishi wifegacha 的各个指令、工具一对一拆分成 Python 组件，
方便后续逐步补齐实际逻辑并与 MaiMai Bot 的插件系统整合。
"""

from typing import List, Tuple, Type

try:  # MaiMai 运行环境
    from src.plugin_system import BasePlugin, BaseCommand, register_plugin, CommandInfo, ConfigField
except Exception:  # 方便在编辑器中静态检查
    class BasePlugin:  # type: ignore
        pass
    class BaseCommand:  # type: ignore
        pass
    def register_plugin(cls):  # type: ignore
        return cls
    class CommandInfo:  # type: ignore
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)
    class ConfigField:  # type: ignore
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

from .commands.chalp_command import ChalpCommand
from .commands.clp_command import ClpCommand
from .commands.cmmlp_command import CmmlpCommand
from .commands.gxlp_command import GxlpCommand
from .commands.gxlpsj_command import GxlpsjCommand
from .commands.jhlp_command import JhlpCommand
from .commands.lh_command import LhCommand
from .commands.lpda_command import LpdaCommand
from .commands.lptj_command import LptjCommand
from .commands.nlp_command import NlpCommand
from .commands.rlp_command import RlpCommand
from .commands.sclp_command import SclpCommand
from .commands.tjlp_command import TjlpCommand
from .commands.yhda_command import YhdaCommand
from .utils import DEFAULT_DB_PATH

COMMAND_CLASSES: List[Type[BaseCommand]] = [
    ChalpCommand,
    ClpCommand,
    CmmlpCommand,
    GxlpCommand,
    GxlpsjCommand,
    JhlpCommand,
    LhCommand,
    LpdaCommand,
    LptjCommand,
    NlpCommand,
    RlpCommand,
    SclpCommand,
    TjlpCommand,
    YhdaCommand,
]


@register_plugin
class MaiMaiWifegachaPlugin(BasePlugin):
    """MaiMai 版 wifegacha 插件（骨架阶段）。"""

    plugin_name = "maimai_wifegacha"
    enable_plugin = True
    dependencies: List[str] = []
    python_dependencies: List[str] = ["httpx"]
    config_file_name = "config.toml"

    config_schema = {
        "plugin": {
            "enabled": ConfigField(type=bool, default=True, description="是否启用整套指令"),
            "block_groups": ConfigField(type=list, default=[], description="禁用整套指令的群号列表"),
        },
        "database": {
            "path": ConfigField(type=str, default=DEFAULT_DB_PATH, description="wifegacha SQLite 数据库路径"),
        },
        "affection": {
            "enabled": ConfigField(type=bool, default=True, description="是否开启亲亲指令"),
            "cooldown": ConfigField(type=int, default=5400, description="亲亲冷却时间（秒）"),
            "block_groups": ConfigField(type=list, default=[], description="禁用亲亲的群号列表"),
            "detailed_reply": ConfigField(type=bool, default=True, description="是否发送详细好感度信息"),
            "voice_reply": ConfigField(type=bool, default=False, description="亲亲是否播放语音"),
            "voice_dir": ConfigField(type=str, default="/home/user/docker/koishi/data/assets/wifeVoice", description="亲亲语音资源目录"),
        },
        "draw": {
            "enabled": ConfigField(type=bool, default=True, description="是否开启抽老婆"),
            "block_groups": ConfigField(type=list, default=[], description="禁用抽老婆的群号列表"),
        },
        "query": {
            "enabled": ConfigField(type=bool, default=True, description="是否开启查老婆"),
            "block_groups": ConfigField(type=list, default=[], description="禁用查老婆的群号列表"),
        },
        "album": {
            "enabled": ConfigField(type=bool, default=True, description="是否开启老婆图鉴"),
            "block_groups": ConfigField(type=list, default=[], description="禁用图鉴的群号列表"),
            "include_ntr": ConfigField(type=bool, default=False, description="图鉴是否包含牛老婆记录"),
        },
        "archives": {
            "cooldown": ConfigField(type=int, default=10, description="档案查询冷却（秒）"),
        },
        "ntr": {
            "enabled": ConfigField(type=bool, default=True, description="是否开启牛老婆"),
            "block_groups": ConfigField(type=list, default=[], description="禁用牛老婆的群号列表"),
            "max_attempts": ConfigField(type=int, default=5, description="每日牛老婆次数"),
            "probability_mode": ConfigField(type=str, default="direct", description="成功率模式 direct/dynamic"),
            "direct_probability": ConfigField(type=int, default=50, description="direct 模式下的基础成功率"),
        },
        "divorce": {
            "enabled": ConfigField(type=bool, default=True, description="是否开启离婚"),
            "block_groups": ConfigField(type=list, default=[], description="禁用离婚的群号列表"),
            "limit": ConfigField(type=int, default=10, description="每日离婚次数限制"),
            "cooldown": ConfigField(type=int, default=10, description="离婚冷却（秒）"),
        },
        "exchange": {
            "enabled": ConfigField(type=bool, default=True, description="是否开启交换老婆功能"),
            "block_groups": ConfigField(type=list, default=[], description="禁用交换老婆的群号列表"),
            "request_ttl": ConfigField(type=int, default=30, description="交换请求等待秒数"),
        },
        "permissions": {
            "admin_ids": ConfigField(type=list, default=[], description="管理员账号"),
            "all_operation_ids": ConfigField(type=list, default=[], description="拥有全部老婆管理权限的账号"),
            "upload_ids": ConfigField(type=list, default=[], description="允许添加老婆的账号"),
            "update_ids": ConfigField(type=list, default=[], description="允许更新老婆的账号"),
            "delete_ids": ConfigField(type=list, default=[], description="允许删除老婆的账号"),
            "name_separator": ConfigField(type=str, default="+", description="老婆来源与名字分隔符"),
        },
        "assets": {
            "wifegacha_dir": ConfigField(type=str, default="/home/user/docker/koishi/data/assets/wifegacha", description="老婆图片目录"),
            "resized_dir": ConfigField(type=str, default="/home/user/docker/koishi/data/assets/resized", description="缩略图输出目录"),
            "render_mix_dir": ConfigField(type=str, default="/home/user/docker/koishi/data/assets/render_mix", description="混合海报目录"),
            "image_quality": ConfigField(type=int, default=75, description="图像压缩质量"),
        },
        "recall": {
            "enabled": ConfigField(type=bool, default=False, description="是否开启自动撤回"),
            "delay": ConfigField(type=int, default=60, description="撤回延迟（秒）"),
            "draw": ConfigField(type=bool, default=True, description="抽老婆消息撤回"),
            "ntr": ConfigField(type=bool, default=True, description="牛老婆消息撤回"),
            "query": ConfigField(type=bool, default=True, description="查老婆消息撤回"),
            "album": ConfigField(type=bool, default=True, description="老婆图鉴消息撤回"),
            "divorce": ConfigField(type=bool, default=True, description="离婚消息撤回"),
            "exchange": ConfigField(type=bool, default=True, description="交换老婆消息撤回"),
            "affection": ConfigField(type=bool, default=True, description="亲亲消息撤回"),
            "add": ConfigField(type=bool, default=True, description="添加老婆消息撤回"),
            "remove": ConfigField(type=bool, default=True, description="删除老婆消息撤回"),
            "update": ConfigField(type=bool, default=True, description="更新老婆消息撤回"),
            "archive": ConfigField(type=bool, default=True, description="老婆档案消息撤回"),
            "user_archive": ConfigField(type=bool, default=True, description="用户档案消息撤回"),
            "sync": ConfigField(type=bool, default=True, description="同步数据消息撤回"),
            "rename": ConfigField(type=bool, default=True, description="重命名老婆消息撤回"),
        },
    }

    def get_plugin_components(self) -> List[Tuple[CommandInfo, Type[BaseCommand]]]:
        components: List[Tuple[CommandInfo, Type[BaseCommand]]] = []
        if not self.get_config("plugin.enabled", True):
            return components
        for command_cls in COMMAND_CLASSES:
            components.append((command_cls.get_command_info(), command_cls))
        return components
