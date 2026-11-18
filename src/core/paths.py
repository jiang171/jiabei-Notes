"""统一管理开发环境与 PyInstaller 打包环境的路径寻址。"""
import os
import sys

IS_FROZEN = bool(getattr(sys, "frozen", False))

if IS_FROZEN:
    # 打包后的 exe 环境，用户数据与外部资源优先放在 exe 同级目录
    BASE_DIR = os.path.dirname(sys.executable)
    BUNDLE_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    # 源码运行环境：src/core/paths.py -> 上两级为仓库根目录
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    BUNDLE_DIR = BASE_DIR

DATA_FILE = os.path.join(BASE_DIR, "tasks.json")
PETS_EXTERNAL_DIR = os.path.join(BASE_DIR, "pets")
PETS_BUNDLED_DIR = os.path.join(BUNDLE_DIR, "pets")


def resolve_asset_path(*relative_parts: str) -> str | None:
    """优先查找外部可覆盖目录（BASE_DIR），不存在则回退查找内置打包目录（BUNDLE_DIR）。"""
    ext_candidate = os.path.join(BASE_DIR, *relative_parts)
    if os.path.exists(ext_candidate):
        return ext_candidate

    bundle_candidate = os.path.join(BUNDLE_DIR, *relative_parts)
    if os.path.exists(bundle_candidate):
        return bundle_candidate

    return None


def get_pet_search_roots() -> list[str]:
    """返回所有可用的角色包根目录（外部目录优先，去重）。"""
    roots = []
    for candidate in (PETS_EXTERNAL_DIR, PETS_BUNDLED_DIR):
        norm = os.path.normcase(os.path.abspath(candidate))
        if os.path.isdir(candidate) and all(os.path.normcase(os.path.abspath(r)) != norm for r in roots):
            roots.append(candidate)
    return roots
