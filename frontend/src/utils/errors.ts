import type { TFunction } from "i18next";

import { ApiClientError } from "../api/client";

export function getApiErrorMessage(err: unknown, t: TFunction): string {
  if (err instanceof ApiClientError) {
    if (err.code) {
      const translated = t(`errors.codes.${err.code}`, { defaultValue: "" });
      if (translated) {
        return translated;
      }
    }
    return err.message || t("errors.generic");
  }
  if (err instanceof Error && err.message.trim()) {
    return err.message;
  }
  return t("errors.generic");
}
