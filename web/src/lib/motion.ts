import type { Transition, Variants } from "framer-motion";

/** Strong ease-out and drawer curves (Emil Kowalski design engineering). */
export const EASE_OUT = [0.23, 1, 0.32, 1] as const;
export const EASE_DRAWER = [0.32, 0.72, 0, 1] as const;

/** Tight, damped spring per Swiss Fintech rules — zero bouncy overshoot. */
export const spring: Transition = { type: "spring", stiffness: 420, damping: 34 };
export const softSpring: Transition = { type: "spring", stiffness: 420, damping: 34 };
export const quickTransition: Transition = { duration: 0.16, ease: EASE_OUT };
export const popoverTransition: Transition = { duration: 0.16, ease: EASE_OUT };
export const drawerTransition: Transition = { duration: 0.32, ease: EASE_DRAWER };

/** Staggered entrance: put `variants={container}` on the parent and `variants={item}` on each child. */
export const container: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.04, delayChildren: 0.02 } },
};

export const item: Variants = {
  hidden: { opacity: 0, y: 8 },
  show: { opacity: 1, y: 0, transition: spring },
};

/** 25ms staggered entrance for ledger table rows. */
export const staggerRowContainer: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.025 } },
};

export const staggerRowItem: Variants = {
  hidden: { opacity: 0, y: 4 },
  show: { opacity: 1, y: 0, transition: { duration: 0.15, ease: EASE_OUT } },
};

/** Tactile press for buttons (160ms ease-out, scale 0.97). */
export const tap = { whileTap: { scale: 0.97 }, transition: { duration: 0.16, ease: EASE_OUT } } as const;
