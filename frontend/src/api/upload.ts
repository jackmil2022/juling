import i18n from "@/i18n";
import {
API_BASE,throwIfNotOk,
withAuth
} from "./client";


/** 单文件 multipart 上传 POST，返回 JSON 响应体。 */
export async function postFileUpload<T>(url: string, file: File): Promise<T> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`${API_BASE}${url}`, withAuth(url, { method: "POST", body: formData }));
  await throwIfNotOk(response, i18n.t("errors:upload_failed"));
  return (await response.json()) as T;
}
