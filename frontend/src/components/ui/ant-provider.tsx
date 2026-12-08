import { StyleProvider } from "@ant-design/cssinjs";
import ConfigProvider, { type ThemeConfig } from "antd/es/config-provider";
import enUS from "antd/es/locale/en_US";
import ruRU from "antd/es/locale/ru_RU";
import viVN from "antd/es/locale/vi_VN";
import zhCN from "antd/es/locale/zh_CN";
import darkAlgorithm from "antd/es/theme/themes/dark";
import defaultAlgorithm from "antd/es/theme/themes/default";
import type { PropsWithChildren } from "react";
import { useTranslation } from "react-i18next";
import { useResolvedDarkTheme } from "@/theme";

const lightTheme: ThemeConfig = {
  algorithm: defaultAlgorithm,
  token: {
    colorPrimary: "#254da5",
    colorTextBase: "#1b2432",
    colorBgBase: "#f5f7fa",
    borderRadius: 8,
    fontFamily: "inherit",
  },
  components: { Button: { defaultShadow: "none", primaryShadow: "none" } },
};

const darkTheme: ThemeConfig = {
  ...lightTheme,
  algorithm: darkAlgorithm,
  token: {
    ...lightTheme.token,
    colorPrimary: "#a0baff",
    colorTextBase: "#eef1f6",
    colorBgBase: "#171a1f",
  },
};

const locales = { zh: zhCN, en: enUS, vi: viVN, ru: ruRU };
const button = { autoInsertSpace: false };
const wave = { disabled: true };

export function AntProvider({ children }: PropsWithChildren) {
  const dark = useResolvedDarkTheme();
  const { i18n } = useTranslation();
  const language = (i18n.resolvedLanguage ?? i18n.language)?.split("-")[0];
  const locale = language === "vi" || language === "en" || language === "ru" ? locales[language] : locales.zh;

  return (
    <StyleProvider layer>
      <ConfigProvider theme={dark ? darkTheme : lightTheme} locale={locale} button={button} wave={wave}>
        {children}
      </ConfigProvider>
    </StyleProvider>
  );
}
