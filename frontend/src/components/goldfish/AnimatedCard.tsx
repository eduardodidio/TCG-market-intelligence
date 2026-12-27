import { type ReactNode, useMemo } from "react";
import { motion, AnimatePresence } from "framer-motion";

function getReducedMotion(): boolean {
  if (typeof window === "undefined") return false;
  if (typeof window.matchMedia !== "function") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function getSpringTransition(reduced: boolean) {
  return reduced
    ? { duration: 0 }
    : { type: "spring" as const, stiffness: 300, damping: 25 };
}

function getTapSpring(reduced: boolean) {
  return reduced
    ? { duration: 0 }
    : { type: "spring" as const, stiffness: 200, damping: 20 };
}

function getAttackSpring(reduced: boolean) {
  return reduced
    ? { duration: 0 }
    : {
        type: "spring" as const,
        stiffness: 400,
        damping: 15,
        repeat: 1,
        repeatType: "reverse" as const,
      };
}

interface AnimatedCardProps {
  children: ReactNode;
  layoutId?: string;
  tapped?: boolean;
  attacking?: boolean;
  className?: string;
}

export default function AnimatedCard({
  children,
  layoutId,
  tapped = false,
  attacking = false,
  className = "",
}: AnimatedCardProps) {
  const reduced = useMemo(() => getReducedMotion(), []);

  const animateState = useMemo(
    () => ({
      opacity: 1,
      scale: 1,
      rotate: tapped ? 90 : 0,
      y: attacking ? -12 : 0,
    }),
    [tapped, attacking],
  );

  const transition = useMemo(() => {
    if (tapped) return getTapSpring(reduced);
    if (attacking) return getAttackSpring(reduced);
    return getSpringTransition(reduced);
  }, [tapped, attacking, reduced]);

  return (
    <motion.div
      layout
      layoutId={layoutId}
      initial={
        reduced
          ? false
          : { opacity: 0, scale: 0.85 }
      }
      animate={animateState}
      exit={
        reduced
          ? { opacity: 0 }
          : { opacity: 0, scale: 0.85 }
      }
      transition={transition}
      className={className}
      data-testid="animated-card"
    >
      {children}
    </motion.div>
  );
}

/* Re-export AnimatePresence for convenience */
export { AnimatePresence };
