import { useState } from "react";
import { ResolutionImage } from "@/components/shared/ResolutionImage";
import { Dialog, DialogBody, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

/**
 * 在详情 Sheet 里查看大图。放在 Sheet 的子树里渲染：Sheet 是模态弹层，挂到别处的浮层会被它
 * 当作外部点击而关闭 Sheet。
 */
export function AssetImageDialog({
  src,
  title,
  alt,
  onClose,
}: {
  /** 为 null 时关闭。 */
  src: string | null;
  title: string;
  alt: string;
  onClose: () => void;
}) {
  // 关闭动画期间沿用上一张图
  const [shown, setShown] = useState(src);
  if (src !== null && src !== shown) setShown(src);
  return (
    <Dialog
      open={src !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      {/* 看图区域固定深色：浅底会干扰对画面明暗的判断 */}
      <DialogContent size="xl" className="dark">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <DialogBody>
          {shown && (
            <ResolutionImage
              src={shown}
              alt={alt}
              className="max-h-[70dvh] w-auto max-w-full object-contain"
              frameClassName="w-full"
              placement="below"
            />
          )}
        </DialogBody>
      </DialogContent>
    </Dialog>
  );
}
