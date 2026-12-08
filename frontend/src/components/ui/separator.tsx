import Divider from "antd/es/divider"
import { cn } from "cn"

function Separator({
  className,
  orientation = "horizontal",
  ...props
}: React.ComponentProps<"div"> & { orientation?: "horizontal" | "vertical" }) {
  return (
    <Divider
      data-slot="separator"
      orientation={orientation}
      className={cn("m-0 shrink-0", orientation === "vertical" ? "h-auto self-stretch" : "w-full", className)}
      {...props}
    />
  )
}

export { Separator }
