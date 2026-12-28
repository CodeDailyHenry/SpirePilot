"""Declarative capability registry by character, act, scene, and run goal."""

SUPPORTED_CHARACTERS = frozenset({"IRONCLAD", "THE_SILENT", "DEFECT", "WATCHER"})
CHARACTER_NAMES = {
    "IRONCLAD": "铁甲战士",
    "THE_SILENT": "静默猎手",
    "DEFECT": "故障机器人",
    "WATCHER": "观者",
}
SUPPORTED_ACTS = frozenset({1, 2, 3, 4})
SUPPORTED_SCENES = frozenset(
    {
        "combat",
        "neow",
        "map",
        "combat_reward",
        "card_reward",
        "boss_relic",
        "chest",
        "proceed",
        "campfire",
        "shop",
        "event",
        "upgrade",
        "remove",
        "transform",
    }
)
GOALS = {
    "act3": "通关第三章",
    "heart": "集齐钥匙击杀心脏",
}


def check_combat(character: str, act: int, unsupported_cls):
    if character not in SUPPORTED_CHARACTERS:
        supported = "、".join(CHARACTER_NAMES.get(c, c) for c in sorted(SUPPORTED_CHARACTERS))
        raise unsupported_cls(f"当前仅支持{supported} · 收到 {character}")
    if act not in SUPPORTED_ACTS:
        raise unsupported_cls(f"当前支持第 1～4 章，暂不支持第 {act} 章")


def check_scene(character: str, act: int, scene: str, unsupported_cls):
    if character not in SUPPORTED_CHARACTERS:
        supported = "、".join(CHARACTER_NAMES.get(c, c) for c in sorted(SUPPORTED_CHARACTERS))
        raise unsupported_cls(f"当前仅支持{supported} · 收到 {character}")
    if act not in SUPPORTED_ACTS:
        raise unsupported_cls(f"当前支持第 1～4 章，暂不支持第 {act} 章")
    if scene not in SUPPORTED_SCENES:
        raise unsupported_cls(f"暂未支持场景 · {scene}")


def capability_manifest() -> dict:
    return {
        "characters": sorted(SUPPORTED_CHARACTERS),
        "acts": sorted(SUPPORTED_ACTS),
        "scenes": sorted(SUPPORTED_SCENES),
        "goals": sorted(GOALS),
        "read_only_default": True,
        "execution_hotkeys": {
            "cycle_strategy": "F6",
            "dry_run": "F7",
            "toggle_hud": "F8",
            "single_step": "F9",
            "combat_auto": "F10",
            "full_act_auto": "F11",
        },
    }
