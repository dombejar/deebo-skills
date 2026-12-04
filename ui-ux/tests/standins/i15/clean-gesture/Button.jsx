import { motion } from "motion/react";

// A press and a live value: a fade alone would be CSS, these are not.
export function BuyButton() {
  return (
    <motion.button animate={{ opacity: 1 }} whileTap={{ scale: 0.97 }}>
      Buy
    </motion.button>
  );
}

export function Badge({ x }) {
  return <motion.span animate={{ opacity: 1 }} style={{ x }}>3 new</motion.span>;
}
