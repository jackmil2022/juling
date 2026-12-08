"""Present final-cut artifacts consistently to REST and tool clients."""

from urllib.parse import quote


def final_cut_download_url(project_name: str, artifact_path: str, version: int) -> str:
    """成片的下载地址；``v`` 随版本变化，旧版本的缓存不会遮住新文件。"""
    return f"/api/v1/files/{quote(project_name, safe='')}/{quote(artifact_path)}?v={version}"
