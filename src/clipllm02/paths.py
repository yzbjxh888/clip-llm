"""应用数据目录的统一定义（XDG 基础目录规范 + 兼容回退）。

所有模块共用这里的实现，避免各处 ``os.environ.get(...) or ...`` 与
``os.environ.get(..., default)`` 的空字符串语义漂移：设为空值等同于未设置。
"""
from __future__ import annotations

import os
from pathlib import Path

APP_DIR = "clip-llm02"


def _xdg_root(env_var: str, fallback: Path) -> Path:
    value = os.environ.get(env_var)
    return Path(value) if value else fallback


def config_root() -> Path:
    """用户配置根目录。"""
    return _xdg_root("XDG_CONFIG_HOME", Path.home() / ".config") / APP_DIR


def data_root() -> Path:
    """用户数据根目录（知识库等）。"""
    return _xdg_root("XDG_DATA_HOME", Path.home() / ".local" / "share") / APP_DIR


def cache_root() -> Path:
    """缓存根目录（结果缓存、IPC 等）。"""
    return _xdg_root("XDG_CACHE_HOME", Path.home() / ".cache") / APP_DIR
