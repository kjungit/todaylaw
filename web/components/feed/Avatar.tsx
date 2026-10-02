import { Avatar as UIAvatar, AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";

/** 이니셜 원형 아바타. `ring` 을 주면 테두리 색(정당색)을 두른다. */
export function InitialAvatar({
  text,
  color,
  ring,
  size = "md",
}: {
  text: string;
  color: string;
  ring?: string;
  size?: "sm" | "md";
}) {
  return (
    <UIAvatar
      className={cn(size === "md" ? "h-10 w-10" : "h-7 w-7", ring && "ring-2 ring-offset-2 ring-offset-bg")}
      style={ring ? ({ "--tw-ring-color": ring } as React.CSSProperties) : undefined}
    >
      <AvatarFallback
        className={cn("font-bold text-white", size === "md" ? "text-[13px]" : "text-[10px]")}
        style={{ backgroundColor: color }}
      >
        {text}
      </AvatarFallback>
    </UIAvatar>
  );
}
