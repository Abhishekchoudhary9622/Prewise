"use client";

import { type PointerEvent, type ReactNode, useRef } from "react";
import { cn } from "@/lib/utils";

/**
 * Dark charcoal analytics panel featuring:
 * - Animated fine technical grid (paused under prefers-reduced-motion)
 * - Low-opacity cursor-following radial lime spotlight via CSS variables
 * - Automatically disabled on touch devices
 */
export function SpotlightPanel({
  children,
  className,
  animatedGrid = true,
}: {
  children: ReactNode;
  className?: string;
  animatedGrid?: boolean;
}) {
  const ref = useRef<HTMLElement>(null);

  function onMove(e: PointerEvent<HTMLElement>) {
    if (e.pointerType !== "mouse" || !ref.current) return;
    const rect = ref.current.getBoundingClientRect();
    ref.current.style.setProperty("--spot-x", `${e.clientX - rect.left}px`);
    ref.current.style.setProperty("--spot-y", `${e.clientY - rect.top}px`);
    ref.current.style.setProperty("--spot-opacity", "1");
  }

  function onLeave() {
    ref.current?.style.setProperty("--spot-opacity", "0");
  }

  return (
    <section
      ref={ref}
      onPointerMove={onMove}
      onPointerLeave={onLeave}
      className={cn(
        "spotlight-panel panel-grid-bg overflow-hidden rounded-panel border border-panel-border bg-panel text-panel-ink",
        animatedGrid && "panel-grid-animated",
        className
      )}
    >
      {children}
    </section>
  );
}
