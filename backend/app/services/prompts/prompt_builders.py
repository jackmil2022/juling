"""图像 / 视频 / 资产 prompt 的统一真相源。

WebUI（backend/app/services/tasks/generation_tasks.py）和 Skill（skills/generate-assets）
都从这里取最终 prompt 文本，确保入口一致、不漂移。

资产图与参考图的系统包装由内置模版渲染；本模块提供参考图的渲染出口，把投影与「图N」编号作为槽位值装配。
图片约束写进提示词正文；视频保留 Avoid 行。
"""

from __future__ import annotations

from collections.abc import Sequence

from app.services.prompts.prompt_style import normalize_style_value
from app.services.prompts.prompt_templates.builtin import builtin_templates
from app.services.prompts.prompt_utils import (
    image_prompt_to_yaml,
    normalize_image_prompt,
    project_storyboard_image_prompt,
    yaml_section,
)
from app.services.prompts.reference_image_numbering import (
    REFERENCE_IMAGES_KEY,
    ReferenceImageSlot,
    reference_images_declaration,
    render_reference_mentions,
)


def _asset_prompt(
    asset_type: str, name: str, description: str, style: str = "", style_description: str = "", *, wide: bool = True
) -> str:
    prompt = builtin_templates.render(
        "asset/sheet",
        asset_type=asset_type,
        show_style=asset_type not in {"character_derivative", "product"},
        name=name,
        description=description,
        style=normalize_style_value(style),
        style_description=normalize_style_value(style_description),
        wide=wide,
    )
    return normalize_image_prompt(prompt)


def build_character_prompt(
    name: str, description: str, style: str = "", style_description: str = "", *, canvas_ratio: str = "16:9"
) -> str:
    """角色资产图包含正脸大特写、不含头部的正视图及完整侧视图和背视图。"""
    width, _, height = canvas_ratio.partition(":")
    wide = not (width.isdecimal() and height.isdecimal()) or int(width) >= 1.5 * int(height)
    return _asset_prompt("character", name, description, style, style_description, wide=wide)


def build_character_derivative_prompt(description: str) -> str:
    """保留本体视图布局，更新所描述的外观，并规范正脸特写取景。"""
    return _asset_prompt("character_derivative", "", description)


def build_scene_prompt(name: str, description: str, style: str = "", style_description: str = "") -> str:
    """无人场景资产图。"""
    return _asset_prompt("scene", name, description, style, style_description)


def build_prop_prompt(name: str, description: str, style: str = "", style_description: str = "") -> str:
    """道具资产图。"""
    return _asset_prompt("prop", name, description, style, style_description)


def build_product_prompt(name: str, description: str, style: str = "", style_description: str = "") -> str:
    """忠实于实拍参考的商品资产图，风格变体为空。"""
    return _asset_prompt("product", name, description, style, style_description)


# ---------------------------------------------------------------------------
# 参考图提示词渲染出口
# ---------------------------------------------------------------------------


def render_storyboard_image_prompt(
    image_prompt: object,
    *,
    style: str = "",
    style_description: str = "",
    references: Sequence[ReferenceImageSlot] = (),
    preserve_mentions: bool = False,
) -> str:
    """参考图最终提示词文本的唯一出口。

    执行路径、Skill 入队校验与预览接口共用本函数：结构形态经项目风格投影为 YAML、文本形态原样
    作提示词主体，两者同样注入项目风格、参考图槽位清单与画面要求。``references``
    是实际随请求发出的参考图列表（编排层最终装配序），其位置即「图N」编号：清单
    ``Reference_Images`` 插在风格块与 ``Scene`` 之间。执行路径把正文的 ``@[名称]`` 换成对应编号，
    对不上的渲染为裸名；预览路径可通过 ``preserve_mentions`` 保留 ``@[名称]``，供前端显示和编辑。
    没有参考图就没有清单。每张图的用途与商品保真要求随清单发送。
    """

    projected, projected_style = project_storyboard_image_prompt(image_prompt, style)
    normalized_style = normalize_style_value(projected_style)
    normalized_description = normalize_style_value(style_description)
    declaration = reference_images_declaration(references)
    render_scene = (lambda text: text) if preserve_mentions else lambda text: render_reference_mentions(text, references)

    if isinstance(projected, dict):
        projected["scene"] = normalize_image_prompt(render_scene(projected["scene"]))
        return image_prompt_to_yaml(
            projected,
            normalized_style,
            reference_images=declaration,
            style_description=normalized_description,
        ).rstrip()
    prompt = builtin_templates.render(
        "storyboard/image",
        style=normalized_style,
        style_description=normalized_description,
        reference_images=yaml_section({REFERENCE_IMAGES_KEY: declaration}) if declaration else "",
        structured_body="",
        text_body=render_scene(projected),
    )
    return normalize_image_prompt(prompt)
