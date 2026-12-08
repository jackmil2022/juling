import AntEmpty, { type EmptyProps } from "antd/es/empty"
import { cn } from "cn"

function Empty({ className, image, description, children }: Pick<EmptyProps, "className" | "image" | "description" | "children">) {
  return (
    <AntEmpty
      data-slot="empty"
      className={cn(
        "m-0 flex w-full min-w-0 flex-1 flex-col items-center justify-center gap-4 rounded-xl border-dashed p-6 text-center text-balance",
        className
      )}
      image={image ?? false}
      description={description ?? false}
      classNames={{
        image: image ? "m-0 flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted text-foreground [&_svg]:size-4" : "hidden",
        description: "flex max-w-sm flex-col items-center gap-2",
        footer: "m-0 flex w-full min-w-0 justify-center",
      }}
    >
      {children}
    </AntEmpty>
  )
}

function EmptyTitle({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="empty-title"
      className={cn(
        "text-sm font-medium tracking-tight",
        className
      )}
      {...props}
    />
  )
}

function EmptyDescription({ className, ...props }: React.ComponentProps<"p">) {
  return (
    <div
      data-slot="empty-description"
      className={cn(
        "text-sm/relaxed text-muted-foreground [&>a]:underline [&>a]:underline-offset-4 [&>a:hover]:text-primary",
        className
      )}
      {...props}
    />
  )
}

function EmptyContent({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="empty-content"
      className={cn(
        "flex w-full max-w-sm min-w-0 flex-col items-center gap-2.5 text-sm text-balance",
        className
      )}
      {...props}
    />
  )
}

export {
  Empty,
  EmptyTitle,
  EmptyDescription,
  EmptyContent,
}
