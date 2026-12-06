import Tag from "antd/es/tag";
import { cn } from "cn";
import { useState, type ComponentPropsWithoutRef } from "react";

type Resolution = { width: number; height: number };

export function getImageResolution({ naturalWidth, naturalHeight }: HTMLImageElement): Resolution | null {
  return naturalWidth > 0 && naturalHeight > 0 ? { width: naturalWidth, height: naturalHeight } : null;
}

export function ImageResolutionTag({ resolution, overlay = true }: { resolution: Resolution | null; overlay?: boolean }) {
  if (!resolution) return null;
  return (
    <Tag
      variant="solid"
      className={cn(
        "pointer-events-none shrink-0 whitespace-nowrap tabular-nums",
        overlay && "absolute right-0.5 bottom-0.5",
      )}
      style={{
        position: overlay ? "absolute" : undefined,
        marginInlineEnd: 0,
        paddingInline: 3,
        fontSize: 10,
        lineHeight: "14px",
        background: "rgb(0 0 0 / 80%)",
        color: "white",
      }}
    >
      {resolution.width}×{resolution.height} px
    </Tag>
  );
}

type ResolutionImageProps = ComponentPropsWithoutRef<"img"> & {
  frameClassName?: string;
  placement?: "overlay" | "beside" | "below";
};

export function ResolutionImage({
  frameClassName,
  placement = "overlay",
  src,
  srcSet,
  onLoad,
  onError,
  ...props
}: ResolutionImageProps) {
  const [loaded, setLoaded] = useState<{
    src: string | undefined;
    srcSet: string | undefined;
    resolution: Resolution | null;
  } | null>(null);

  return (
    <span className={cn(
      "relative inline-flex max-w-full",
      placement === "beside" && "items-center gap-1",
      placement === "below" && "flex-col items-center gap-1",
      frameClassName,
    )}>
      <img
        {...props}
        src={src}
        srcSet={srcSet}
        onLoad={(event) => {
          const image = event.currentTarget;
          const currentSrc = image.currentSrc;
          if (srcSet && currentSrc) {
            // srcset 的 naturalWidth 会按候选密度换算。复用已加载的 URL，读取该文件的像素尺寸。
            const candidate = new Image();
            candidate.onload = () => {
              if (image.isConnected && image.complete && image.naturalWidth > 0 && image.currentSrc === currentSrc) {
                setLoaded({ src, srcSet, resolution: getImageResolution(candidate) });
              }
            };
            candidate.src = currentSrc;
          } else {
            setLoaded({ src, srcSet, resolution: getImageResolution(image) });
          }
          onLoad?.(event);
        }}
        onError={(event) => {
          setLoaded(null);
          onError?.(event);
        }}
      />
      <ImageResolutionTag
        resolution={loaded && loaded.src === src && loaded.srcSet === srcSet ? loaded.resolution : null}
        overlay={placement === "overlay"}
      />
    </span>
  );
}
