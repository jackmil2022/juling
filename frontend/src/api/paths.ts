

export /** 路径参数里可能带 `/` 的值（如模型 ID）：逐段编码，保留分隔符，对应服务端的 `{name:path}`。 */
function encodePath(value: string): string {
  return value.split("/").map(encodeURIComponent).join("/");
}
