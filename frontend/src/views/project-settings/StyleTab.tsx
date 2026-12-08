import { ResolutionImage } from "@/components/shared/ResolutionImage";
import { TruncatedText } from "@/components/shared/TruncatedText";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ImageOff } from "lucide-react";
import AntModal from "antd/es/modal/Modal";

import { Button } from "@/components/ui/button";
import { DialogBody } from "@/components/ui/dialog";
import { StylePicker, type StylePickerValue } from "@/components/shared/StylePicker";
import { STYLE_TEMPLATES } from "@/data/style-templates";

import type { ProjectStyle } from "./project-settings-form";
import { TabHeader } from "./SettingsBlock";

function toPickerValue(style: ProjectStyle): StylePickerValue {
  if (style.kind === "image") {
    return { mode: "custom", templateId: null, activeCategory: "live", uploadedFile: style.file, uploadedPreview: style.preview };
  }
  const templateId = style.kind === "template" ? style.templateId : null;
  const category = STYLE_TEMPLATES.find((tpl) => tpl.id === templateId)?.category ?? "live";
  return { mode: "template", templateId, activeCategory: category, uploadedFile: null, uploadedPreview: null };
}

/** 选择器里是否已选定风格：模版选了卡片，或参考图有图。 */
function draftComplete(draft: StylePickerValue): boolean {
  return draft.mode === "template" ? !!draft.templateId : !!(draft.uploadedFile ?? draft.uploadedPreview);
}

/** 选择器里的选择换算成项目风格；还没选定时返回 null。只在采用时调用：新参考图会新建预览地址。 */
function fromPickerValue(draft: StylePickerValue, current: ProjectStyle): ProjectStyle | null {
  if (draft.mode === "template") {
    return draft.templateId ? { kind: "template", templateId: draft.templateId } : null;
  }
  if (draft.uploadedFile) {
    if (current.kind === "image" && current.file === draft.uploadedFile) return current;
    // 选择器只在自己挂载期间持有文件的预览地址；写进项目风格的这一个归页面，由页面在不再使用时收回
    // react-doctor-disable-next-line react-doctor/no-create-object-url-without-revoke -- 地址经 onChange 存入表单值，ProjectSettingsPage 的 effect 在换图、放弃、保存或卸载时 revoke
    return { kind: "image", preview: URL.createObjectURL(draft.uploadedFile), description: "", file: draft.uploadedFile };
  }
  // 沿用已保存的参考图
  return draft.uploadedPreview && current.kind === "image" ? current : null;
}

function CurrentStyle({ value: style }: { value: ProjectStyle }) {
  const { t } = useTranslation(["dashboard", "templates"]);
  const template = style.kind === "template" ? STYLE_TEMPLATES.find((tpl) => tpl.id === style.templateId) : undefined;
  const thumbnail = template?.thumbnail ?? (style.kind === "image" ? style.preview : null);

  let name: string;
  let summary: string;
  if (style.kind === "template") {
    name = t(`templates:name.${style.templateId}`);
    summary = t(`templates:tagline.${style.templateId}`, "");
  } else if (style.kind === "image") {
    name = t("style_custom");
    summary = style.file ? t("style_pending_upload_desc") : style.description;
  } else {
    name = t("style_not_set");
    summary = t("style_not_set_desc");
  }

  return (
    <div className="flex min-w-0 items-center gap-3">
      <div className="grid h-18 w-13.5 shrink-0 place-items-center overflow-hidden rounded-md border border-border bg-muted">
        {thumbnail ? (
          <ResolutionImage frameClassName="size-full" src={thumbnail} alt="" className="size-full object-cover" />
        ) : (
          <ImageOff aria-hidden className="size-4 text-muted-foreground" />
        )}
      </div>
      <div className="flex min-w-0 flex-col gap-0.5">
        <TruncatedText text={name} className="text-sm font-medium text-foreground" />
        {summary && <p className="line-clamp-2 max-w-[40em] text-sm text-muted-foreground">{summary}</p>}
      </div>
    </div>
  );
}

/** 「风格」：只显示当前风格；「更换」在对话框里选，「使用此风格」写回未保存修改，随其他修改一起保存。 */
export function StyleTab({ value: style, onChange }: { value: ProjectStyle; onChange: (next: ProjectStyle) => void }) {
  const { t } = useTranslation("dashboard");
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<StylePickerValue>(() => toPickerValue(style));

  return (
    <div className="flex flex-col gap-6">
      <TabHeader title={t("project_settings_tab_style")} description={t("project_style_desc")} />

      <div className="flex items-center justify-between gap-4">
        <CurrentStyle value={style} />
        <div className="flex shrink-0 items-center gap-2">
          {style.kind !== "none" && (
            <Button variant="ghost" onClick={() => onChange({ kind: "none" })}>
              {t("style_clear")}
            </Button>
          )}
          <Button
            variant="outline"
            onClick={() => {
              setDraft(toPickerValue(style));
              setOpen(true);
            }}
          >
            {t("style_change")}
          </Button>
        </div>
      </div>

      <AntModal
        open={open}
        centered
        destroyOnHidden
        width={896}
        focusable={{ trap: true, focusTriggerAfterClose: true }}
        mask={{ blur: false }}
        onCancel={() => setOpen(false)}
        title={(
          <div>
            <h2>{t("style_dialog_title")}</h2>
            <p className="mt-1 text-sm font-normal text-muted-foreground">{t("style_dialog_desc")}</p>
          </div>
        )}
        footer={(
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setOpen(false)}>{t("common:cancel")}</Button>
            <Button
              disabled={!draftComplete(draft)}
              onClick={() => {
                const chosen = fromPickerValue(draft, style);
                if (chosen) onChange(chosen);
                setOpen(false);
              }}
            >
              {t("style_dialog_apply")}
            </Button>
          </div>
        )}
        classNames={{ body: "flex min-h-0 flex-1", container: "flex max-h-[calc(100dvh-2rem)] flex-col" }}
        styles={{ mask: { backgroundColor: "var(--scrim)" } }}
        rootStyle={{ zIndex: "var(--z-overlay)" }}
      >
        <DialogBody className="p-0">
          <StylePicker value={draft} onChange={setDraft} />
        </DialogBody>
      </AntModal>
    </div>
  );
}
