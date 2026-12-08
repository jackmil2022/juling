import AntProgress from "antd/es/progress"

function Progress({ value, ...props }: React.ComponentProps<"div"> & { value: number }) {
  return (
    <AntProgress
      data-slot="progress"
      percent={value}
      status="normal"
      showInfo={false}
      size={{ height: 4 }}
      {...props}
    />
  )
}

export { Progress }
