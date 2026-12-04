"""业务路由汇总：施药批签等固定路径路由先注册，通用资源路由兜底。"""
from __future__ import annotations

from app.routers import pesticide_batch, resource

# 固定路径的专用路由必须排在通配 /api/{module} 之前，否则会被动态路由抢先匹配。
ROUTERS = [pesticide_batch, resource]
