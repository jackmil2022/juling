import * as React from "react"
import AntInput from "antd/es/input/Input"
import type { InputRef } from "antd/es/input/Input"
import { cn } from "cn"

// 相对生成代码的改动：variant="plain" 是正文样式的字段（如故事设定），静止时没有边框与底色，悬停或聚焦时显出边框。
// mono 换成等宽字体，用于代码、模型 ID、令牌与请求路径；它管字体、variant 管外观，两者独立，可同时使用。
// 相对上游：降低 input 填充不透明度以保留文字对比度；失败态用完整红色描边与较强光晕。
function Input({
  className,
  type,
  size,
  ref,
  variant = "default",
  mono = false,
  ...props
}: React.ComponentProps<"input"> & { variant?: "default" | "plain"; mono?: boolean }) {
  const classes = cn(
        "h-8 w-full min-w-0 rounded-lg border border-input bg-transparent px-2.5 py-1 text-base transition-colors outline-none file:inline-flex file:h-6 file:border-0 file:bg-transparent file:text-sm file:font-medium file:text-foreground placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:pointer-events-none disabled:cursor-not-allowed disabled:bg-input/20 disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/40 md:text-sm dark:bg-input/12 dark:disabled:bg-input/32",
        variant === "plain" && "border-transparent bg-transparent hover:border-input dark:bg-transparent",
        mono && "font-mono",
        className
  )
  // Keep native file pickers and the HTML size attribute where those semantics are used.
  if (type === "file" || size !== undefined) {
    return <input data-slot="input" className={classes} type={type} size={size} ref={ref} {...props} />
  }
  function setRef(handle: InputRef | null) {
    const input = handle?.input ?? null
    if (typeof ref === "function") return ref(input)
    if (ref) ref.current = input
  }
  return (
    <AntInput
      {...props}
      type={type}
      data-slot="input"
      className={classes}
      ref={ref ? setRef : undefined}
    />
  )
}

export { Input }
