import AntSwitch, { type SwitchProps } from "antd/es/switch"
import { cn } from "cn"

function Switch({
  className,
  size = "default",
  onCheckedChange,
  ...props
}: Omit<SwitchProps, "size" | "onChange"> & {
  size?: "sm" | "default"
  onCheckedChange?: (checked: boolean) => void
}) {
  return (
    <AntSwitch
      data-slot="switch"
      className={cn("shrink-0", className)}
      size={size === "sm" ? "small" : "default"}
      onChange={onCheckedChange}
      {...props}
    />
  )
}

export { Switch }
