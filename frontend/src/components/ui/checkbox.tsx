import AntCheckbox, { type CheckboxProps } from "antd/es/checkbox"
import { cn } from "cn"

function Checkbox({
  className,
  onCheckedChange,
  ...props
}: Omit<CheckboxProps, "onChange"> & { onCheckedChange?: (checked: boolean) => void }) {
  return (
    <AntCheckbox
      data-slot="checkbox"
      className={cn("shrink-0", className)}
      onChange={(event) => onCheckedChange?.(event.target.checked)}
      {...props}
    />
  )
}

export { Checkbox }
