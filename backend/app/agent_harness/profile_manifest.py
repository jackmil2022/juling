"""Profile manifest materialization system.

将内置 profile 和仓库根 skills/ 同步到项目的 .claude/。可选的 CLAUDE.md 仍纳入同步，
以兼容旧配置和项目定制。manifest 与 sha256 区分未改内置文件、用户修改和用户主动删除。

manifest 落在 ``{project_dir}/.juling_profile_manifest.json``（项目根，跨 .claude
和顶层 CLAUDE.md 一并管理）。schema 版本化，``profile_id`` 不匹配等价于 reset。

决策表共 15 行覆盖 ``{P 存/缺} × {D 存/缺} × {M 无/active/tombstone}``，由
``_apply_decision`` 用 match 实现 exhaustive，任何未列状态显式 NotImplementedError。
"""

from __future__ import annotations

import contextlib
import dataclasses
import errno
import json
import logging
import os
import posixpath
import shutil
import tempfile
import time
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Literal, cast

import portalocker

from app.agent_harness.agent_profile import SKILL_AGENT_PATHS, agent_skills_dir
from app.services.artifacts.formal_write import project_metadata_lock
from app.utils.content_digest import sha256_file
from app.utils.json_io import atomic_write_bytes
from app.utils.legacy_compat import LEGACY_PROFILE_ID
from app.utils.path_safety import PathTraversalError, safe_join
from app.services.project import project_trash

logger = logging.getLogger(__name__)

MANIFEST_FILENAME = ".juling_profile_manifest.json"
LOCK_FILENAME = ".profile_sync.lock"
MANIFEST_SCHEMA_VERSION = 1
EXPECTED_PROFILE_ID = "juling/builtin"
LOCK_TIMEOUT_SECONDS = 10

# profile 端要物化的两个根：``.claude/**`` 目录树 + 顶层 ``CLAUDE.md``
_PROFILE_TREE_ROOT = ".claude"
_SKILLS_PREFIX = ".claude/skills/"
_PROFILE_TOP_FILE = "CLAUDE.md"
_RETIRED_SKILL_INDEX = ".claude/skills/SKILL.md"
_LEGACY_AGENT_PATHS = {
    ".claude/skills/video-workflow/agents/review-footage.md": SKILL_AGENT_PATHS["review-footage"],
    **{
        f".claude/skills/generate-script/agents/{name}.md": path
        for name, path in SKILL_AGENT_PATHS.items()
        if path.startswith(".claude/skills/h3-prompt-writing/")
    },
    **{f".claude/agents/{name}.md": path for name, path in SKILL_AGENT_PATHS.items()},
}
_MOVED_REFERENCES = {
    **{
        f".claude/skills/generate-script/references/{name}": f".claude/skills/h3-prompt-writing/references/{name}"
        for name in ("generation-modes.md", "script-authoring.md")
    },
    ".claude/references/generation-modes.md": ".claude/skills/h3-prompt-writing/references/generation-modes.md",
    ".claude/references/generation-results.md": ".claude/skills/generate-assets/references/generation-results.md",
    **{
        f".claude/skills/{skill}/references/{name}": f".claude/skills/video-production/references/{name}"
        for skill, names in (
            ("video-workflow", ("workflow.md", "workflow-plan.md", "narration-audio.md", "timeline-editing.md")),
            ("generate-video", ("video-generation.md", "veo_prompts.md")),
        )
        for name in names
    },
    ".claude/references/workflow-plan.md": ".claude/skills/video-production/references/workflow-plan.md",
}


class ProfileMissingError(RuntimeError):
    """profile 目录不存在 → 部署错误。物化流程拒绝运行以防 mass prune 所有项目。"""


class ProfileEmptyError(RuntimeError):
    """profile 目录无可物化文件 → 部署错误。同上拒绝运行。"""


class ProfileMisconfiguredError(RuntimeError):
    """profile 端变体文件不合法（成对缺失或与通用文件并存）→ 部署错误。物化流程拒绝运行。"""


ContentMode = Literal["narration", "drama", "ad"]
VALID_CONTENT_MODES: frozenset[str] = frozenset({"narration", "drama", "ad"})


# ---------- 基础工具 ----------


def _is_skippable_dest(rel: str) -> bool:
    return rel in (MANIFEST_FILENAME, LOCK_FILENAME)


def _walk_files(root: Path, rel_to: Path) -> set[str]:
    out: set[str] = set()
    if not root.is_dir():
        return out
    for p in root.rglob("*"):
        if p.is_file():
            out.add(p.relative_to(rel_to).as_posix())
    return out


def _parse_variant_suffix(rel: str) -> tuple[str, str | None]:
    """把 ``foo.narration.md`` 拆成 (logical_rel="foo.md", mode="narration")。
    非变体文件返回 (rel, None)。只识别 stem 中最后一段。
    """
    path = PurePosixPath(rel)
    # path.stem 是去掉最后一个扩展名的部分；再 split 一次拿"次外层后缀"
    stem_parts = path.stem.rsplit(".", 1)
    if len(stem_parts) == 2 and stem_parts[1] in VALID_CONTENT_MODES:
        # 重组为 logical_parent/<logical_stem><ext>；顶层文件时 parent == PurePosixPath('.')，
        # ``PurePosixPath('.') / 'foo.md'`` 仍然产生 ``PurePosixPath('foo.md')``，无需单独分支
        logical_name = stem_parts[0] + path.suffix
        return (path.parent / logical_name).as_posix(), stem_parts[1]
    return rel, None


def enumerate_profile_files(profile_dir: Path) -> set[str]:
    """物化前的 POSIX 相对路径集合（含 CLAUDE.<mode>.md 变体）。

    顶层只收 CLAUDE 家族：``CLAUDE.md`` + ``CLAUDE.<mode>.md``。其它顶层文件被
    刻意忽略，以与 ``enumerate_dest_files`` 口径对称——否则源端会扫到、目标端
    枚举不到，state machine 会把那些"目标缺失"的文件判进 tombstone 分支。
    扩展需要新增顶层逻辑文件时，应同时更新这里和 ``enumerate_dest_files``。
    """
    files: set[str] = set()
    if profile_dir.is_dir():
        for p in profile_dir.iterdir():
            if not p.is_file():
                continue
            logical, _ = _parse_variant_suffix(p.name)
            if logical == _PROFILE_TOP_FILE:
                files.add(p.name)
    files |= _walk_files(profile_dir / _PROFILE_TREE_ROOT, profile_dir)
    skills_dir = agent_skills_dir(profile_dir)
    if skills_dir != profile_dir / _PROFILE_TREE_ROOT / "skills":
        skill_files = _walk_files(skills_dir, skills_dir)
        if not skill_files:
            raise ProfileMisconfiguredError(f"Built-in Skills directory is missing or empty: {skills_dir}")
        if any(path.startswith(_SKILLS_PREFIX) for path in files):
            raise ProfileMisconfiguredError(f"Built-in Skills must live only in {skills_dir}")
        files.update(_SKILLS_PREFIX + path for path in skill_files)
    return files


def _profile_source(profile_dir: Path, source_rel: str) -> Path:
    if source_rel.startswith(_SKILLS_PREFIX):
        return agent_skills_dir(profile_dir) / source_rel[len(_SKILLS_PREFIX):]
    return profile_dir / source_rel


def resolve_profile_files_for_mode(
    profile_dir: Path,
    content_mode: ContentMode,
) -> dict[str, str]:
    """把 profile 端文件树投影成 ``{logical_rel: source_rel}`` 映射。

    通用文件沿用源路径。变体文件仅保留当前模式，目标路径去掉 ``.<mode>`` 后缀。
    子智能体部署到所属技能目录。旧版内置角色源文件也同步到相同位置。

    Raises:
        ValueError: content_mode 不在 ``VALID_CONTENT_MODES``
        ProfileMisconfiguredError: 变体不完整、通用文件与变体并存或子智能体路径冲突
    """
    if content_mode not in VALID_CONTENT_MODES:
        raise ValueError(f"content_mode must be one of {VALID_CONTENT_MODES}, got {content_mode!r}")

    profile_files = enumerate_profile_files(profile_dir)

    # variants[logical_rel][mode] = source_rel
    variants: dict[str, dict[str, str]] = {}
    commons: dict[str, str] = {}
    for src in profile_files:
        logical, mode = _parse_variant_suffix(src)
        logical = _LEGACY_AGENT_PATHS.get(logical, logical)

        if mode is None:
            destinations, key = commons, logical
        else:
            destinations, key = variants.setdefault(logical, {}), mode
        if key in destinations:
            raise ProfileMisconfiguredError(
                f"目标路径 {logical!r} 同时对应 {destinations[key]!r} 和 {src!r}"
            )
        destinations[key] = src

    # 校验 1：通用 + 变体互斥
    collisions = set(commons) & set(variants)
    if collisions:
        sample = sorted(collisions)[0]
        raise ProfileMisconfiguredError(
            f"profile has both common and variant for {sample!r}; remove one. all collisions: {sorted(collisions)}"
        )

    # 校验 2：变体配对完整
    for logical, by_mode in variants.items():
        missing = VALID_CONTENT_MODES - set(by_mode)
        if missing:
            raise ProfileMisconfiguredError(
                f"profile variant {logical!r} missing variant for mode(s): {sorted(missing)}; "
                f"all variants of a logical file must exist together"
            )

    mapping: dict[str, str] = dict(commons)
    for logical, by_mode in variants.items():
        mapping[logical] = by_mode[content_mode]
    return mapping


@contextlib.contextmanager
def _project_lock(project_dir: Path):
    """``portalocker.Lock`` 对 path 内部 ``open()`` 会跟符号链接。攻击者预置
    ``.profile_sync.lock`` symlink → ``/etc/x`` 时，加锁阶段就会先 truncate 项目外
    文件。这里改用 ``os.open(O_CREAT|O_WRONLY|O_NOFOLLOW)`` 自己开 fd，确保
    symlink 形态的锁文件直接 ELOOP 拒绝；拿到真实 fd 后用 portalocker 的 lower-level
    ``lock()`` / ``unlink()`` 加锁，timeout 自轮询。

    Windows 上 ``os`` 没有 ``O_NOFOLLOW``（POSIX 专属），改用 lstat 预检 +
    无 flag 的 ``os.open`` 降级。Windows 创建 symlink 需要 SeCreateSymbolicLinkPrivilege
    或开发者模式，攻击模型本就低；预检与 open 之间的 TOCTOU 窗口与 剧灵
    本地用户、portalocker 持锁的部署模型一致。
    """
    lock_path = project_dir / LOCK_FILENAME
    if lock_path.is_symlink():
        raise ValueError(f"lock path is a symlink, refusing: {lock_path}")
    o_nofollow = getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_WRONLY | o_nofollow, 0o600)
    except OSError as e:
        if e.errno == errno.ELOOP:
            raise ValueError(f"lock path is a symlink, refusing: {lock_path}") from e
        raise
    f = os.fdopen(fd, "wb")
    deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
    try:
        while True:
            try:
                portalocker.lock(f, portalocker.LOCK_EX | portalocker.LOCK_NB)
                break
            except (portalocker.AlreadyLocked, portalocker.LockException):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        try:
            yield
        finally:
            portalocker.unlock(f)
    finally:
        f.close()


def _ensure_dest_within(project_dir: Path, rel: str) -> Path:
    """解析 ``project_dir / rel`` 后必须仍在 ``project_dir`` 内，否则 ``raise``。

    防止恶意 symlink 把物化 I/O 引到项目根之外。攻击模型：导入的归档 / 用户手放
    的 symlink 让 ``.claude`` 或其祖先目录指向 ``/etc`` 等外部位置，sync 跑
    ``_safe_copy`` / ``_safe_unlink_if_file`` 时就会读写项目外文件。

    rel 本身已经过 ``_normalize_profile_rel_path``（force_resync）或 enumerate
    走文件系统真实路径（主入口），形态可信；这层只防 dest 端 symlink 跳板。
    """
    # rel 路径段可能还未存在 → realpath 走到第一个不存在段就停，仍正确反映前缀。
    try:
        return safe_join(project_dir, rel, allow_base=True)
    except PathTraversalError as exc:
        raise ValueError(f"dest path escapes project_dir: {rel!r}") from exc


def _normalize_profile_rel_path(rel: object) -> str:
    """force_resync 的 ``paths`` 来自 UI / 外部输入，必须拒掉绝对路径和 ``..``，
    否则 ``profile_dir / rel`` 和 ``project_dir / rel`` 会逃逸到 profile / 项目
    根目录之外，读写任意可写文件。

    校验规则：POSIX 相对路径，无 ``..``，不能是 manifest 自身或锁文件。
    返回规范化后的 POSIX 字符串。
    """
    if not isinstance(rel, str) or rel == "":
        raise ValueError(f"Invalid profile sync path: {rel!r}")
    pp = PurePosixPath(rel)
    # PurePosixPath 已折叠连续斜杠并剥掉 ``.`` 段，所以 ``parts`` 不可能含空字符串；
    # ``..`` 段会保留，必须显式拒掉以堵路径穿越。
    if pp.is_absolute() or ".." in pp.parts:
        raise ValueError(f"Invalid profile sync path: {rel!r}")
    out = pp.as_posix()
    if _is_skippable_dest(out):
        raise ValueError(f"Path not eligible for profile sync: {rel!r}")
    return out


def enumerate_dest_files(project_dir: Path) -> set[str]:
    """项目内 ``.claude/**`` + ``CLAUDE.md`` 集合，跳过 manifest 和锁文件自身。"""
    files: set[str] = set()
    if (project_dir / _PROFILE_TOP_FILE).is_file():
        files.add(_PROFILE_TOP_FILE)
    dest_tree = project_dir / _PROFILE_TREE_ROOT
    if dest_tree.is_symlink():
        raise ValueError(f"profile tree is a symlink, refusing to enumerate: {dest_tree}")
    files |= {rel for rel in _walk_files(dest_tree, project_dir) if not _is_skippable_dest(rel)}
    return files


def _enumerate_dest_symlinks(project_dir: Path) -> set[str]:
    """Return profile symlink entries without traversing directory targets."""
    links: set[str] = set()
    dest_top = project_dir / _PROFILE_TOP_FILE
    if dest_top.is_symlink():
        links.add(_PROFILE_TOP_FILE)

    dest_tree = project_dir / _PROFILE_TREE_ROOT
    if not dest_tree.is_dir() or dest_tree.is_symlink():
        return links
    for dirpath, dirnames, filenames in os.walk(dest_tree, followlinks=False):
        for name in (*dirnames, *filenames):
            path = Path(dirpath) / name
            if path.is_symlink():
                links.add(path.relative_to(project_dir).as_posix())
    return links


# ---------- Manifest 数据类 ----------


@dataclasses.dataclass
class Manifest:
    schema_version: int
    profile_id: str
    entries: dict[str, dict]
    # None ≡ "未迁移": 来自 content_mode 字段引入前写的老 manifest；首次新 sync
    # 会通过 needs_migration 路径回填实际 mode，不触发破坏性 reset。
    # 非空 ≡ 上次 sync 时使用的 content_mode；与本次请求不一致会触发 reset。
    content_mode: ContentMode | None = None

    @classmethod
    def empty(cls) -> Manifest:
        return cls(
            schema_version=MANIFEST_SCHEMA_VERSION,
            profile_id=EXPECTED_PROFILE_ID,
            entries={},
            content_mode=None,
        )

    def to_jsonable(self) -> dict:
        data: dict = {
            "schema_version": self.schema_version,
            "profile_id": self.profile_id,
            "entries": dict(sorted(self.entries.items())),
        }
        # None 时省略字段：兼容老 manifest 紧凑形态 + 减少 diff 噪音
        if self.content_mode is not None:
            data["content_mode"] = self.content_mode
        return data

    def normalized_bytes(self) -> bytes:
        """deterministic 序列化：sort_keys + indent + UTF-8，用于 diff 友好 + 写前比对。"""
        return json.dumps(
            self.to_jsonable(),
            sort_keys=True,
            indent=2,
            ensure_ascii=False,
        ).encode("utf-8")


def load_manifest(project_dir: Path) -> tuple[Manifest, bytes] | None:
    """读 manifest 并返回 ``(manifest, raw_bytes)``。

    任一情况返回 None（触发首次迁移分支）：
    - 文件不存在
    - JSON 损坏
    - schema_version 不匹配（destructive wipe 比兼容旧版本逻辑干净）
    - profile_id 不匹配（换 profile = 换源 = 等价 reset）
    """
    path = project_dir / MANIFEST_FILENAME
    # symlink 形态的 manifest 拒绝信任：``read_bytes`` 会跟 symlink 读外部文件
    # （信息泄露 + 让 sync 基于错误的 manifest 决策）。视同损坏 → 走 reset。
    if path.is_symlink():
        logger.warning("manifest %s is a symlink, refusing to follow; will reset", path)
        return None
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    # 故意不吞 PermissionError / OSError —— 那些是真实 I/O 故障，
    # 静默 reset 会把暂时性问题升级成破坏性覆盖项目内 .claude/CLAUDE.md。
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("manifest %s corrupt, will reset", path)
        return None
    if not isinstance(data, dict):
        return None
    if data.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        logger.info("manifest %s schema_version mismatch, will reset", path)
        return None
    if data.get("profile_id") not in (EXPECTED_PROFILE_ID, LEGACY_PROFILE_ID):
        logger.info("manifest %s profile_id mismatch, will reset", path)
        return None
    entries = data.get("entries")
    if not isinstance(entries, dict):
        return None
    # 每条 entry 必须是 dict，且 active/tombstone 两类形状都得规整。
    # 不规整就视同损坏 manifest，走 reset 而不是让下游 _apply_decision
    # 撞 AttributeError 整体崩。
    for key, entry in entries.items():
        if not isinstance(key, str) or not isinstance(entry, dict):
            logger.warning("manifest %s has malformed entry %r, will reset", path, key)
            return None
        source = entry.get("source")
        if source == "profile":
            if not isinstance(entry.get("sha256"), str):
                logger.warning("manifest %s entry %s missing sha256, will reset", path, key)
                return None
        elif source == "tombstone":
            pass
        else:
            logger.warning("manifest %s entry %s unknown source=%r, will reset", path, key, source)
            return None
    raw_mode = data.get("content_mode")
    content_mode: ContentMode | None
    if raw_mode is None:
        content_mode = None
    elif isinstance(raw_mode, str) and raw_mode in VALID_CONTENT_MODES:
        content_mode = cast(ContentMode, raw_mode)
    else:
        logger.warning("manifest %s invalid content_mode=%r, will reset", path, raw_mode)
        return None
    return (
        Manifest(
            schema_version=data["schema_version"],
            profile_id=data["profile_id"],
            entries=entries,
            content_mode=content_mode,
        ),
        raw,
    )


def save_manifest(
    project_dir: Path,
    manifest: Manifest,
    original_bytes: bytes | None = None,
) -> bool:
    """原子写 + in-memory 写前比对。返回是否实际写盘。

    ``original_bytes is None``（首次迁移）直接落盘；否则规范化字节等于 original
    则跳过写。
    """
    new_bytes = manifest.normalized_bytes()
    if original_bytes is not None and new_bytes == original_bytes:
        return False
    path = project_dir / MANIFEST_FILENAME
    # 用 mkstemp 替代 ``path.with_suffix("...tmp")``：predictable 名字会被攻击者
    # 预置成 symlink → /etc/x，写时跟 symlink 截断项目外文件。mkstemp 用
    # O_CREAT|O_EXCL|O_RDWR + 不可预测名字 + same dir，跨平台拒绝 symlink。
    # os.replace 用 rename(2)，dst 是 symlink 也只替换 symlink 本体不跟 target。
    parent = path.parent
    fd, tmp_str = tempfile.mkstemp(prefix=MANIFEST_FILENAME + ".", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(new_bytes)
        os.replace(tmp_str, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp_str)  # hard-delete: temp -- 清单原子写的临时文件
        raise
    return True


# ---------- entry / 时间戳工具 ----------


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _profile_active_entry(sha: str, size: int) -> dict:
    return {"sha256": sha, "size": size, "source": "profile"}


def _tombstone_entry() -> dict:
    return {"source": "tombstone", "deleted_at": _now_iso()}


def _safe_unlink_if_file(path: Path) -> None:
    # ``is_file`` 跟符号链接（走 stat），``unlink`` 不跟（lstat）。组合起来的语义：
    # symlink to file → 识别成 True，unlink 删 symlink 本体而非 target；
    # 真 file → 识别 True + unlink。这是安全的，target 文件永远不会被误删。
    if path.is_file():
        path.unlink()  # hard-delete: derived -- 上游移除且用户未改过的 profile 物化文件，可由 profile 重新物化


def _safe_copy(source: Path, dest: Path) -> None:
    """copy src → dest，先剥掉 symlink 形态的 dest。

    TOCTOU 防御：``_ensure_dest_within`` guard 之后到这里之间 dest 可能被外部进程
    race 替换成 symlink 指向项目外。若直接 ``shutil.copy2`` 会跟 symlink 写到项目外
    文件——即便参数本身是 resolve 过的绝对路径，``open()`` 写入时仍会按字符串
    解析。所以 dest 是 symlink 时先 ``unlink``（lstat 不解引用，删的是 symlink
    本体）再写，把 file-level race 窗口压到 unlink→open 之间的微秒级。

    残余风险：dest 父目录（``.claude`` 或更上层）被 race 替换成指向项目外的
    symlink 时仍跟。剧灵 项目目录由 server 自创、普通用户无 shell + portalocker
    持锁，此攻击需要外部 root 进程，接受残余风险。彻底防需要 openat +
    O_NOFOLLOW 沿路径每级验证，工程成本超出攻击模型边界。
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        dest.unlink()  # hard-delete: infra -- 复制前移除目标处的符号链接，防止写穿到链接目标
    # 拒绝 dest 是真实目录的情况：``shutil.copy2(src, dest_dir)`` 会变成 copy 到
    # ``dest_dir/src.name`` 这种意外路径而不是失败。决策表里 rel 永远是文件级别，
    # 出现 dest 是目录 = 用户/归档预置的同名目录，应显式失败让上层计 errors。
    if dest.exists() and dest.is_dir():
        raise ValueError(f"dest is a directory, refusing copy: {dest}")
    shutil.copy2(source, dest)


def _new_stats() -> dict:
    return {
        # 向后兼容 4 个 key
        "created": 0,
        "repaired": 0,
        "skipped": 0,
        "errors": 0,
        # 新增 stat
        "upgraded": 0,
        "user_modified": 0,
        "user_only": 0,
        "pruned": 0,
        "orphaned": 0,
        "deleted_user": 0,
        "tombstoned": 0,
        "unchanged": 0,
        "collision": 0,
        "migrated_total": 0,
    }


# ---------- 首次迁移分支 ----------


def _trash_discarded_files(profile_dir: Path, project_dir: Path, mapping: dict[str, str]) -> None:
    """重置会丢掉的文件（项目独有的、内容与内置 profile 不同的）先成为一条删除记录。

    只收普通文件；不进入符号链接目录，链接本身不是内容。
    """
    discarded: list[str] = []
    top = project_dir / _PROFILE_TOP_FILE
    candidates = [top] if top.is_file() and not top.is_symlink() else []
    tree = project_dir / _PROFILE_TREE_ROOT
    if tree.is_dir() and not tree.is_symlink():
        for dirpath, _dirnames, filenames in os.walk(tree, followlinks=False):
            candidates.extend(Path(dirpath) / name for name in filenames)
    for path in candidates:
        rel = path.relative_to(project_dir).as_posix()
        if path.is_symlink() or not path.is_file() or _is_skippable_dest(rel):
            continue
        source = _profile_source(profile_dir, mapping[rel]) if rel in mapping else None
        if source is None or not source.is_file() or sha256_file(source) != sha256_file(path):
            discarded.append(rel)
    if not discarded:
        return
    with project_metadata_lock(project_dir):
        project_trash.record_deletion(
            project_dir, {"kind": "agent_profile", "path": _PROFILE_TREE_ROOT}, sorted(discarded)
        )


def _full_reset_from_profile(
    profile_dir: Path,
    project_dir: Path,
    mapping: dict[str, str],
    *,
    content_mode: ContentMode | None = None,
) -> dict:
    """删除 dest，从 profile 全量物化，写 manifest baseline。

    场景：manifest 缺失 / 损坏 / schema_version 不匹配 / profile_id 不匹配 /
    content_mode 不匹配（destructive 切换模式）。

    Args:
        mapping: ``{logical_rel: source_rel}`` 映射，由 resolve_profile_files_for_mode 生成。
        content_mode: 写入 manifest 的 content_mode 字段；None 时省略（老 force_resync 路径）。
    """
    stats = _new_stats()

    # 清空 dest 端两个根——必须覆盖所有文件系统类型，否则后续 mkdir()/_safe_copy()
    # 会被"错误类型"的占位（普通文件 ``.claude`` / 目录 ``CLAUDE.md``）挡住，导致
    # reset 留下半完成状态 + 不完整 manifest。
    dest_tree = project_dir / _PROFILE_TREE_ROOT
    dest_top = project_dir / _PROFILE_TOP_FILE
    _trash_discarded_files(profile_dir, project_dir, mapping)
    # 下面删的只剩与内置 profile 一致、随即重新物化的文件，以及符号链接和目录：定制已先进回收站。
    if dest_tree.is_symlink() or dest_tree.is_file():
        dest_tree.unlink()  # hard-delete: derived -- 定制已进回收站，其余由 profile 重新物化
    elif dest_tree.is_dir():
        shutil.rmtree(dest_tree)  # hard-delete: derived -- 定制已进回收站，其余由 profile 重新物化
    if dest_top.is_symlink() or dest_top.is_file():
        dest_top.unlink()  # hard-delete: derived -- 定制已进回收站，其余由 profile 重新物化
    elif dest_top.is_dir():
        shutil.rmtree(dest_top)  # hard-delete: derived -- 定制已进回收站，其余由 profile 重新物化

    manifest = Manifest.empty()
    for rel in sorted(mapping):
        source_rel = mapping[rel]
        source = _profile_source(profile_dir, source_rel)
        try:
            _safe_copy(source, project_dir / rel)
            sha = sha256_file(source)
            size = source.stat().st_size
            manifest.entries[rel] = _profile_active_entry(sha, size)
            stats["migrated_total"] += 1
            stats["created"] += 1
        except OSError as e:
            logger.warning("profile reset skip %s: %s", rel, e)
            stats["errors"] += 1

    manifest.content_mode = content_mode
    save_manifest(project_dir, manifest, original_bytes=None)
    return stats


# ---------- 决策表（15 行 exhaustive match） ----------


def _apply_decision(
    profile_dir: Path,
    project_dir: Path,
    rel: str,
    source_rel: str,
    p_exists: bool,
    d_exists: bool,
    m: dict | None,
    manifest: Manifest,
    stats: dict,
) -> None:
    """对单个文件应用决策表。OSError 由调用方捕获。

    Args:
        rel: dest 端逻辑相对路径（无 .<mode> 后缀），用于写入 manifest.entries 和 dest 路径。
        source_rel: profile 端实际文件相对路径（可能带 .<mode> 后缀），用于读取 profile 文件。
    """
    if m is None:
        m_kind = "none"
    elif m.get("source") == "tombstone":
        m_kind = "tombstone"
    else:
        m_kind = "active"

    p = _profile_source(profile_dir, source_rel)
    d = project_dir / rel
    # p_hash/p_size 只在 p_exists=True 的 match 分支中被读取，所以 not-exists 时给空字符串/0
    # 占位即可（永远不会出现在写入路径），同时让类型系统看到非 Optional，省掉 4 处 narrow assert。
    p_hash = sha256_file(p) if p_exists else ""
    p_size = p.stat().st_size if p_exists else 0
    d_hash: str | None = sha256_file(d) if d_exists else None
    m_hash: str | None = m.get("sha256") if (m_kind == "active" and m is not None) else None

    match (p_exists, d_exists, m_kind):
        case (True, False, "none"):
            # #1 首次下发
            _safe_copy(p, d)
            manifest.entries[rel] = _profile_active_entry(p_hash, p_size)
            stats["created"] += 1
        case (True, False, "active"):
            # #2 用户删过 active 内置 skill → 转 tombstone，不补回
            manifest.entries[rel] = _tombstone_entry()
            stats["deleted_user"] += 1
            stats["skipped"] += 1
        case (True, True, "active"):
            if d_hash == p_hash and m_hash == p_hash:
                # #3 三态一致
                stats["unchanged"] += 1
                stats["skipped"] += 1
            elif d_hash == m_hash and d_hash != p_hash:
                # #4 用户未改，profile 升级 → 覆盖 + 刷 manifest
                _safe_copy(p, d)
                manifest.entries[rel] = _profile_active_entry(p_hash, p_size)
                stats["upgraded"] += 1
                stats["repaired"] += 1
            elif d_hash != m_hash and d_hash == p_hash:
                # #5 状态机回流：用户改完恰好 = profile 当前版
                manifest.entries[rel] = _profile_active_entry(p_hash, p_size)
                stats["unchanged"] += 1
                stats["skipped"] += 1
            else:
                # #6 用户改过（d_hash != m_hash 且 != p_hash）
                stats["user_modified"] += 1
                stats["skipped"] += 1
        case (False, True, "active"):
            if d_hash == m_hash:
                if rel == _RETIRED_SKILL_INDEX:
                    # 自定义项目指令若仍引用旧索引，就保留它，直到项目改用新入口。
                    instructions = _ensure_dest_within(project_dir, _PROFILE_TOP_FILE)
                    try:
                        if _RETIRED_SKILL_INDEX.encode() in instructions.read_bytes():
                            stats["skipped"] += 1
                            return
                    except FileNotFoundError:
                        pass
                # #7 profile 上游删，用户未改 → 物化时删除 D + tombstone
                _safe_unlink_if_file(d)
                manifest.entries[rel] = _tombstone_entry()
                stats["pruned"] += 1
                stats["repaired"] += 1
            else:
                # #8 profile 上游删，用户改过 → 保留 D 及旧 baseline。保留 entry
                # 让设置页仍能识别这是从内置 profile 分叉的 legacy 定制，而不是
                # 无来源的 project-only 文件；后续物化继续按三方语义保护它。
                stats["orphaned"] += 1
                stats["skipped"] += 1
        case (False, True, "none"):
            # #9 项目独有 skill
            stats["user_only"] += 1
            stats["skipped"] += 1
        case (True, True, "tombstone"):
            # #10 用户删过又手动恢复 → 清 tombstone，下轮按 user_only
            manifest.entries.pop(rel, None)
            stats["user_only"] += 1
            stats["skipped"] += 1
        case (True, False, "tombstone"):
            # #11 稳态：用户已删 + profile 仍在
            stats["tombstoned"] += 1
            stats["skipped"] += 1
        case (False, True, "tombstone"):
            # #12 P 没了 tombstone 不适用，D 是孤儿 → 清 entry
            manifest.entries.pop(rel, None)
            stats["user_only"] += 1
            stats["skipped"] += 1
        case (False, False, "tombstone"):
            # #13 双方都没，tombstone 延续 → no-op
            stats["tombstoned"] += 1
            stats["skipped"] += 1
        case (False, False, "active"):
            # #14 双方同轮删 → 转 tombstone（隐含假设：D 缺=用户主动删，
            # 卷切换 / 故障导致 D 临时空时需 force_resync_profile 清 tombstone）
            manifest.entries[rel] = _tombstone_entry()
            stats["pruned"] += 1
            stats["repaired"] += 1
        case (True, True, "none"):
            # #15 命名碰撞：profile 新增 + 项目恰好已有同名
            if d_hash == p_hash:
                # 内容一致 → 视为已下发，写 active entry
                manifest.entries[rel] = _profile_active_entry(p_hash, p_size)
            # 内容不一致 → 保留 D，不写 entry（下轮归 #9 user_only）
            stats["collision"] += 1
            stats["skipped"] += 1
        case _:
            raise NotImplementedError(f"unreachable case: {p_exists=} {d_exists=} {m_kind=}")


# ---------- 公开 API ----------


def _customized_retired_skills(
    project_dir: Path,
    mapping: dict[str, str],
    dest_files: set[str],
    entries: dict[str, dict],
) -> set[str]:
    """找出项目仍有定制内容的已退役技能目录，用于保护入口依赖的正文和脚本。"""
    retired = {
        rel.rsplit("/", 1)[0]
        for rel in dest_files
        if rel.startswith(".claude/skills/")
        and rel.endswith("/SKILL.md")
        and rel.count("/") == 3
        and rel not in mapping
        and entries.get(rel, {}).get("source") == "profile"
    }
    if not retired:
        return set()

    customized: set[str] = set()
    for rel in dest_files:
        skill_dir = "/".join(rel.split("/", 3)[:3])
        if skill_dir not in retired or skill_dir in customized:
            continue
        try:
            if sha256_file(_ensure_dest_within(project_dir, rel)) != entries.get(rel, {}).get("sha256"):
                customized.add(skill_dir)
        except (OSError, ValueError):
            # 遇到暂时读不到的资源时，保留相关文件供项目继续同步或恢复。
            customized.add(skill_dir)
    return customized


def _migrate_skill_agents(
    project_dir: Path, moved: dict[str, str], dest_files: set[str], manifest: Manifest
) -> None:
    """迁移定义与清单基线。新位置若已有配置，以新位置为准，冲突的旧定义进回收站。"""
    entries = manifest.entries
    for old_rel, new_rel in moved.items():
        old_entry = entries.get(old_rel)
        if old_rel not in dest_files and old_entry is None:
            continue
        if old_rel in dest_files:
            _ensure_dest_within(project_dir, old_rel)
            _ensure_dest_within(project_dir, new_rel)
            old_path, new_path = project_dir / old_rel, project_dir / new_rel
            if new_rel not in dest_files and new_rel not in entries:
                if new_path.exists() or new_path.is_symlink() or old_path.is_symlink():
                    raise ValueError(f"无法迁移子智能体 {old_rel!r} 到 {new_rel!r}")
                new_path.parent.mkdir(parents=True, exist_ok=True)
                old_path.replace(new_path)
                dest_files.add(new_rel)
            elif (new_rel in dest_files and sha256_file(old_path) == sha256_file(new_path)) or (
                old_entry is not None and sha256_file(old_path) == old_entry.get("sha256")
            ):
                _safe_unlink_if_file(old_path)
            else:
                with project_metadata_lock(project_dir):
                    project_trash.record_deletion(
                        project_dir, {"kind": "agent_profile", "path": _PROFILE_TREE_ROOT}, [old_rel]
                    )
            dest_files.discard(old_rel)
        if new_rel not in entries and old_entry is not None:
            if new_rel not in dest_files:
                entries[new_rel] = _tombstone_entry()
            elif old_entry.get("source") == "profile":
                entries[new_rel] = old_entry
        entries.pop(old_rel, None)

    # 只清理空目录，保留项目独有角色。
    with contextlib.suppress(OSError):
        (project_dir / _PROFILE_TREE_ROOT / "agents").rmdir()


def _prepare_moved_references(
    project_dir: Path,
    moved: dict[str, str],
    dest_files: set[str],
    manifest: Manifest,
    stats: dict,
) -> set[str]:
    """继承旧参考文档的定制和主动删除，保留定制提示词仍引用的旧路径。"""
    entries = manifest.entries
    old_files = moved.keys() & dest_files
    protected: set[str] = set()
    handled_targets: set[str] = set()
    for old_rel, new_rel in moved.items():
        if new_rel in dest_files or new_rel in entries or new_rel in handled_targets:
            continue
        entry = entries.get(old_rel)
        has_old_file = old_rel in old_files
        if not has_old_file and entry is None:
            continue
        # 同一目标按旧路径从新到旧处理；更早的删除记录不能覆盖较新的基线。
        handled_targets.add(new_rel)
        if not has_old_file:
            entries[new_rel] = _tombstone_entry()
            continue
        try:
            old_path = _ensure_dest_within(project_dir, old_rel)
            if entry is not None and sha256_file(old_path) == entry.get("sha256"):
                continue  # 未改的文件由正常同步下发当前版本。
            _ensure_dest_within(project_dir, new_rel)
            new_path = project_dir / new_rel
            if new_path.is_symlink():
                raise ValueError(f"参考文档目标是符号链接：{new_rel!r}")
            content = old_path.read_bytes()
            # 定制正文原件留在原处。新副本中的内置链接改为相对新位置的路径。
            for old_target, new_target in moved.items():
                name = PurePosixPath(old_target).name
                target = posixpath.relpath(new_target, posixpath.dirname(new_rel))
                for suffix in (")", "#", " "):
                    content = content.replace(f"]({name}{suffix}".encode(), f"]({target}{suffix}".encode())
                content = content.replace(old_target.encode(), new_target.encode())
            new_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_bytes(new_path, content)
            dest_files.add(new_rel)
            stats["created"] += 1
            if entry is not None and entry.get("source") == "profile":
                entries[new_rel] = entry.copy()
        except (OSError, ValueError) as exc:
            logger.warning("项目配置同步未能迁移参考文档 %s：%s", old_rel, exc)
            stats["errors"] += 1
            protected.update((old_rel, new_rel))

    if old_files:
        # 旧定制正文可能仍互相链接。存在旧链接时一起保留可用的旧参考文档。
        for rel in dest_files:
            if not rel.endswith(".md"):
                continue
            try:
                path = _ensure_dest_within(project_dir, rel)
                if sha256_file(path) == entries.get(rel, {}).get("sha256"):
                    continue
                content = path.read_bytes()
                if any(
                    old.encode() in content
                    or f"../../../references/{PurePosixPath(old).name}".encode() in content
                    or (rel in old_files and f"]({PurePosixPath(old).name}".encode() in content)
                    for old in moved
                ):
                    protected.update(old_files)
                    break
            except (OSError, ValueError):
                protected.update(old_files)
    return protected


def sync_profile_to_project(
    profile_dir: Path,
    project_dir: Path,
    content_mode: ContentMode,
) -> dict:
    """profile → project_dir 物化主入口。

    Raises:
        ProfileMissingError: profile 目录不存在
        ProfileEmptyError: profile 目录无可物化文件
        ProfileMisconfiguredError: 变体文件配置违规
        ValueError: content_mode 非 ad、drama 或 narration
    """
    if not profile_dir.exists():
        raise ProfileMissingError(f"Profile dir not found: {profile_dir}")
    mapping = resolve_profile_files_for_mode(profile_dir, content_mode)
    if not mapping:
        raise ProfileEmptyError(f"Profile dir empty, likely deploy misconfig: {profile_dir}")

    project_dir.mkdir(parents=True, exist_ok=True)

    with _project_lock(project_dir):
        loaded = load_manifest(project_dir)
        moved_agents = {old: new for old, new in _LEGACY_AGENT_PATHS.items() if new in mapping}
        if loaded is None:
            if (project_dir / _PROFILE_TREE_ROOT).is_symlink():
                return _full_reset_from_profile(profile_dir, project_dir, mapping, content_mode=content_mode)
            manifest, original_bytes = Manifest.empty(), None
        else:
            manifest, original_bytes = loaded

        # mode_status 判定：missing(None)=needs_migration，存在但不匹配=mismatch → reset
        if manifest.content_mode is not None and manifest.content_mode != content_mode:
            logger.info(
                "manifest %s content_mode %r != requested %r, resetting",
                project_dir / MANIFEST_FILENAME,
                manifest.content_mode,
                content_mode,
            )
            return _full_reset_from_profile(profile_dir, project_dir, mapping, content_mode=content_mode)

        stats = _new_stats()
        dest_files = enumerate_dest_files(project_dir)
        if loaded is None and dest_files.isdisjoint(moved_agents.keys() | set(moved_agents.values())):
            return _full_reset_from_profile(profile_dir, project_dir, mapping, content_mode=content_mode)
        # 老项目没有可用基线时，仍保留已有的角色定制。
        _migrate_skill_agents(project_dir, moved_agents, dest_files, manifest)
        customized_skills = _customized_retired_skills(project_dir, mapping, dest_files, manifest.entries)
        moved_references = {old: new for old, new in _MOVED_REFERENCES.items() if new in mapping and old not in mapping}
        protected_paths = _prepare_moved_references(project_dir, moved_references, dest_files, manifest, stats)
        all_keys = mapping.keys() | dest_files | manifest.entries.keys()
        retired_paths = moved_references.keys() | {_RETIRED_SKILL_INDEX}

        # 先同步新参考文档和项目指令，再处理旧参考文档及索引。
        for rel in sorted(all_keys, key=lambda rel: (rel in retired_paths, rel)):
            new_rel = moved_references.get(rel)
            if rel in protected_paths or (
                new_rel is not None and new_rel not in manifest.entries and new_rel not in dest_files
            ):
                stats["skipped"] += 1
                continue
            p_exists = rel in mapping
            d_exists = rel in dest_files
            m = manifest.entries.get(rel)
            try:
                _ensure_dest_within(project_dir, rel)
                if (
                    not p_exists
                    and d_exists
                    and m is not None
                    and m.get("source") == "profile"
                    and customized_skills
                    and "/".join(rel.split("/", 3)[:3]) in customized_skills
                ):
                    stats["orphaned"] += 1
                    stats["skipped"] += 1
                    continue
                _apply_decision(
                    profile_dir,
                    project_dir,
                    rel,
                    mapping.get(rel, rel),  # source_rel；rel 不在 mapping 时（p 不存在）用 rel 占位
                    p_exists,
                    d_exists,
                    m,
                    manifest,
                    stats,
                )
            except ValueError as e:
                logger.warning("profile sync skip %s (escape guard): %s", rel, e)
                stats["errors"] += 1
            except OSError as e:
                logger.warning("profile sync skip %s: %s", rel, e)
                stats["errors"] += 1

        # sync 主体完成后写入 mode（无论 needs_migration 还是 match）
        manifest.content_mode = content_mode
        save_manifest(project_dir, manifest, original_bytes)
        return stats


def get_profile_status(
    profile_dir: Path,
    project_dir: Path,
    content_mode: ContentMode,
) -> dict[str, object]:
    """列出完全恢复内置配置时会被覆盖或移除的项目定制。

    定制包括偏离内置基线的文件、用户删除的当前内置文件，以及项目独有文件。
    常规同步会将已退役技能的定制文件与配套资源一起保留。
    """
    if not profile_dir.exists():
        raise ProfileMissingError(f"Profile dir not found: {profile_dir}")
    mapping = resolve_profile_files_for_mode(profile_dir, content_mode)
    if not mapping:
        raise ProfileEmptyError(f"Profile dir empty, likely deploy misconfig: {profile_dir}")

    loaded = load_manifest(project_dir)
    dest_files = enumerate_dest_files(project_dir)
    dest_symlinks = _enumerate_dest_symlinks(project_dir)
    if loaded is None:
        # Without a trustworthy baseline, existing destination files may be
        # customized and missing projected files may be user deletions. A full
        # reset repairs both shapes, so keep the reset action available for the
        # complete affected set.
        customized_files = sorted(dest_files | dest_symlinks | mapping.keys())
        return {"customized": bool(customized_files), "customized_files": customized_files}

    manifest, _ = loaded
    customized = set(dest_symlinks)
    for rel in dest_files:
        entry = manifest.entries.get(rel)
        if entry is None:
            customized.add(rel)
            continue
        if entry.get("source") == "tombstone":
            customized.add(rel)
            continue
        try:
            dest = _ensure_dest_within(project_dir, rel)
            if sha256_file(dest) != entry.get("sha256"):
                customized.add(rel)
        except (OSError, ValueError):
            customized.add(rel)

    for rel in mapping:
        if rel in dest_files:
            continue
        # Any missing file still shipped by the current projection is a user
        # deletion, whether or not the manifest tracked the path yet.
        customized.add(rel)

    files = sorted(customized)
    return {"customized": bool(files), "customized_files": files}


def force_resync_profile(
    profile_dir: Path,
    project_dir: Path,
    content_mode: ContentMode,
    *,
    paths: Iterable[str] | None = None,
) -> dict:
    """强制按 P 覆盖 D 并更新 manifest，清除 tombstone。

    给 UI"恢复内置 skill"按钮使用。``paths=None`` 表示全量。
    ``paths`` 是**逻辑路径**（如 ``CLAUDE.md``），内部按 content_mode 查源路径。
    """
    if not profile_dir.exists():
        raise ProfileMissingError(f"Profile dir not found: {profile_dir}")
    mapping = resolve_profile_files_for_mode(profile_dir, content_mode)
    if not mapping:
        raise ProfileEmptyError(f"Profile dir empty, likely deploy misconfig: {profile_dir}")

    target = (
        {_LEGACY_AGENT_PATHS.get(rel, rel) for rel in map(_normalize_profile_rel_path, paths)}
        if paths is not None
        else set(mapping)
    )

    project_dir.mkdir(parents=True, exist_ok=True)

    with _project_lock(project_dir):
        if paths is None:
            return _full_reset_from_profile(profile_dir, project_dir, mapping, content_mode=content_mode)
        loaded = load_manifest(project_dir)
        if loaded is None:
            manifest, original_bytes = Manifest.empty(), None
        else:
            manifest, original_bytes = loaded

        stats = _new_stats()
        for rel in sorted(target):
            source_rel = mapping.get(rel)
            p = _profile_source(profile_dir, source_rel) if source_rel else None
            if p is None or not p.is_file():
                logger.warning("force_resync skip missing profile file: %s", rel)
                continue
            try:
                _ensure_dest_within(project_dir, rel)
                d = project_dir / rel
                _safe_copy(p, d)
                sha = sha256_file(p)
                manifest.entries[rel] = _profile_active_entry(sha, p.stat().st_size)
                stats["created"] += 1
                stats["repaired"] += 1
            except ValueError as e:
                logger.warning("force_resync skip %s (escape guard): %s", rel, e)
                stats["errors"] += 1
            except OSError as e:
                logger.warning("force_resync skip %s: %s", rel, e)
                stats["errors"] += 1

        manifest.content_mode = content_mode
        save_manifest(project_dir, manifest, original_bytes)
        return stats
