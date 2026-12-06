import type { Transition, Variants } from "framer-motion";

/** Tight, damped spring per Swiss Fintech rules — zero bouncy overshoot. */
export const spring: Transition = { type: "spring", stiffness: 420, damping: 34 };
export const softSpring: Transition = { type: "spring", stiffness: 420, damping: 34 };
export const quickTransition: Transition = { duration: 0.16, ease: [0.16, 1, 0.3, 1] };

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
  show: { opacity: 1, y: 0, transition: { duration: 0.15, ease: "easeOut" } },
};

/** Tactile press for buttons. */
export const tap = { whileTap: { scale: 0.98 }, transition: spring } as const;
