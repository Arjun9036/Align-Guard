import React from "react";

export function ToastBanner({
  message,
  tone = "success",
  onDismiss,
}: {
  message: string | null;
  tone?: "success" | "error";
  onDismiss?: () => void;
}) {
  if (!message) return null;
  const cls =
    tone === "error"
      ? "border-rose-500/40 bg-rose-950/95 text-rose-100"
      : "border-emerald-400/30 bg-[#141b2d]/95 text-white";

  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`animate-fade-in-up fixed bottom-5 right-5 z-50 flex max-w-md items-center gap-3 rounded-2xl border px-4 py-3 text-xs font-medium shadow-2xl backdrop-blur-md ${cls}`}
    >
      <span className={`h-2 w-2 shrink-0 rounded-full ${tone === "error" ? "bg-rose-400" : "bg-emerald-400"}`} />
      <span className="flex-1">{message}</span>
      {onDismiss && (
        <button type="button" onClick={onDismiss} className="text-[11px] font-semibold text-slate-400 hover:text-white">
          Dismiss
        </button>
      )}
    </div>
  );
}
