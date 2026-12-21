import { ImagePlus, Loader2, Trash2 } from "lucide-react";
import { type ChangeEvent, useEffect, useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiClient } from "../api/client";
import type { UploadBucket, UploadContentType } from "../api/types";
import {
  getStoragePublicUrl,
  uploadFileToSignedStorage,
  validateImageFile,
} from "../lib/supabase";

interface ImageUploadFieldProps {
  bucket: UploadBucket;
  label: string;
  value: string | null;
  onChange: (nextPath: string | null) => void;
  disabled?: boolean;
}

export function ImageUploadField({
  bucket,
  label,
  value,
  onChange,
  disabled = false,
}: ImageUploadFieldProps) {
  const { t } = useTranslation();
  const inputId = useId();
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [localPreviewUrl, setLocalPreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (localPreviewUrl) {
        URL.revokeObjectURL(localPreviewUrl);
      }
    };
  }, [localPreviewUrl]);

  const resolvedPreviewUrl = localPreviewUrl ?? getStoragePublicUrl(value);

  const handleFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setError(null);
    const validationIssue = validateImageFile(file);
    if (validationIssue) {
      setError(t(`upload.${validationIssue}`));
      return;
    }

    setUploading(true);
    const objectUrl = URL.createObjectURL(file);
    try {
      const signed = await apiClient.createSignedUploadUrl({
        bucket,
        filename: file.name,
        content_type: file.type.toLowerCase() as UploadContentType,
      });

      const savedPath = await uploadFileToSignedStorage({
        bucket,
        file,
        signed,
      });

      if (localPreviewUrl) {
        URL.revokeObjectURL(localPreviewUrl);
      }
      setLocalPreviewUrl(objectUrl);
      onChange(savedPath);
    } catch (err) {
      URL.revokeObjectURL(objectUrl);
      setError(err instanceof Error && err.message ? err.message : t("upload.uploadFailed"));
    } finally {
      setUploading(false);
    }
  };

  const handleClear = () => {
    if (localPreviewUrl) {
      URL.revokeObjectURL(localPreviewUrl);
      setLocalPreviewUrl(null);
    }
    setError(null);
    onChange(null);
  };

  return (
    <div className="space-y-2">
      <label htmlFor={inputId} className="block text-sm font-semibold text-espresso">
        {label}{" "}
        <span className="text-xs font-normal text-hazelnut">({t("app.optional")})</span>
      </label>

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-stone-border bg-parchment/60 p-3">
        {resolvedPreviewUrl ? (
          <img
            src={resolvedPreviewUrl}
            alt={label}
            className="h-16 w-16 rounded-lg border border-stone-border object-cover"
          />
        ) : value ? (
          <div className="flex h-16 w-16 items-center justify-center rounded-lg border border-stone-border bg-oat px-1 text-center text-[10px] font-medium break-all text-hazelnut">
            {value.split("/").pop()}
          </div>
        ) : (
          <div className="flex h-16 w-16 items-center justify-center rounded-lg border border-stone-border bg-white text-hazelnut">
            <ImagePlus className="h-6 w-6" aria-hidden="true" />
          </div>
        )}

        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <label
              htmlFor={inputId}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-stone-border bg-white px-3 py-1.5 text-xs font-semibold text-espresso shadow-2xs transition-colors hover:bg-oat ${
                disabled || uploading ? "pointer-events-none opacity-60" : ""
              }`}
            >
              {uploading ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-terracotta" />
                  {t("upload.uploading")}
                </>
              ) : (
                <>
                  <ImagePlus className="h-3.5 w-3.5 text-terracotta" />
                  {value ? t("upload.changeImage") : t("upload.chooseImage")}
                </>
              )}
            </label>

            {value && !uploading && (
              <button
                type="button"
                disabled={disabled}
                onClick={handleClear}
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-berry hover:bg-berry-soft"
              >
                <Trash2 className="h-3.5 w-3.5" />
                {t("upload.removeImage")}
              </button>
            )}
          </div>
          <p className="text-xs text-hazelnut">{t("upload.hint")}</p>
          {value && (
            <p className="truncate font-mono text-[11px] text-hazelnut" data-testid="uploaded-path">
              {value}
            </p>
          )}
        </div>

        <input
          id={inputId}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          disabled={disabled || uploading}
          onChange={(e) => {
            void handleFileChange(e);
          }}
          className="sr-only"
        />
      </div>

      {error && (
        <p role="alert" className="text-xs font-medium text-berry">
          {error}
        </p>
      )}
    </div>
  );
}
