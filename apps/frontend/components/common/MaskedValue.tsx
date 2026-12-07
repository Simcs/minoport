"use client";
import { usePrivacy } from "@/contexts/PrivacyContext";

interface Props { value: string; itemId?: string; className?: string; testId?: string }

export default function MaskedValue({ value, itemId, className, testId }: Props) {
  const { isMasked, revealedIds, toggleItemReveal } = usePrivacy();
  const masked = isMasked && (!itemId || !revealedIds.has(itemId));
  const clickable = !!itemId && isMasked;
  return (
    <span
      className={className}
      data-testid={testId ?? (itemId ? `masked-value-${itemId}` : "masked-value")}
      data-masked={masked ? "true" : "false"}
      title={clickable ? "클릭하여 확인/가리기" : undefined}
      onClick={itemId ? () => toggleItemReveal(itemId) : undefined}
      style={{
        filter: masked ? "blur(6px)" : "none",
        userSelect: masked ? "none" : "auto",
        cursor: clickable ? "pointer" : "inherit",
        transition: "filter 0.15s",
      }}
    >
      {value}
    </span>
  );
}
