import { useState, type ReactNode } from "react";
import { cn } from "cn";
import { getImageResolution, ImageResolutionTag } from "@/components/shared/ResolutionImage";

/**
 * 换图时交叉淡入：新图加载完成前保留上一张，加载后在上一张之上淡入，过渡结束再移除上一张。
 * 首次加载同样淡入；没有图或新图加载失败时显示占位，不让上一张冒充新图。只过渡透明度，减少动态效果时由全局规则保留。
 */
export function CrossfadeImage({
  src,
  alt,
  fallback,
  className,
  loading,
  onError,
}: {
  src: string | null;
  alt: string;
  fallback: ReactNode;
  /** 作用于图片元素，如 `object-contain`。 */
  className?: string;
  /** 透传给图片元素；列表里的卡片传 `"lazy"`，滚到视口附近才加载。 */
  loading?: "lazy" | "eager";
  onError?: () => void;
}) {
  const [shown, setShown] = useState<{
    src: string | null;
    loaded: boolean;
    failed: boolean;
    resolution: ReturnType<typeof getImageResolution>;
    previous: { src: string; resolution: ReturnType<typeof getImageResolution> } | null;
  }>({
    src,
    loaded: false,
    failed: false,
    resolution: null,
    previous: null,
  });

  // 随 props 调整 state：换图时把已加载的当前图降为底图，新图从透明开始。
  if (shown.src !== src) {
    setShown({
      src,
      loaded: false,
      failed: false,
      resolution: null,
      previous: shown.loaded && shown.src ? { src: shown.src, resolution: shown.resolution } : shown.previous,
    });
  }

  if (!src || (shown.src === src && shown.failed)) return <>{fallback}</>;

  return (
    <span className="relative block size-full">
      {shown.previous && (
        <img
          src={shown.previous.src}
          alt=""
          aria-hidden
          loading={loading}
          decoding="async"
          className={cn("absolute inset-0 size-full", className)}
        />
      )}
      <img
        key={src}
        src={src}
        alt={alt}
        loading={loading}
        decoding="async"
        onLoad={(event) => {
          const resolution = getImageResolution(event.currentTarget);
          setShown((current) => (current.src === src ? { ...current, loaded: true, resolution } : current));
        }}
        onError={() => {
          setShown((current) => (current.src === src ? { ...current, failed: true, previous: null } : current));
          onError?.();
        }}
        onTransitionEnd={() => setShown((current) => (current.src === src ? { ...current, previous: null } : current))}
        className={cn(
          "relative size-full transition-opacity duration-base ease-emphasized",
          shown.loaded ? "opacity-100" : "opacity-0",
          className,
        )}
      />
      <ImageResolutionTag resolution={shown.loaded ? shown.resolution : (shown.previous?.resolution ?? null)} />
    </span>
  );
}
