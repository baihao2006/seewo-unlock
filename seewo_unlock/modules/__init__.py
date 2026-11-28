# -*- coding: utf-8 -*-
"""处置模块集合。每个模块只做一件事，失败不影响后续。"""
from .base import Module, Context
from .filter_guard import FilterGuardModule
from .services import ServicesModule
from .processes import ProcessesModule
from .windows import WindowsModule
from .freeze import FreezeModule
from .ipc import IpcModule
from .report import ReportModule

__all__ = [
    "Module", "Context",
    "FilterGuardModule", "ServicesModule", "ProcessesModule",
    "WindowsModule", "FreezeModule", "IpcModule", "ReportModule",
]
