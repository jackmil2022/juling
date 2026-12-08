import SkeletonNode from "antd/es/skeleton/Node"
import { cn } from "cn"

function Skeleton({ className }: Pick<React.ComponentProps<"div">, "className">) {
  return (
    <SkeletonNode
      active
      className={cn("block", className)}
      classNames={{ content: "size-full rounded-md" }}
    />
  )
}

export { Skeleton }
