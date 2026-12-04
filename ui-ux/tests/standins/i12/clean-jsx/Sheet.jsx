import { motion } from "framer-motion";

// bounce: 0.4 was too much
export function Sheet({ children }) {
  return (
    <motion.div
      animate={{ y: 0 }}
      transition={{ type: "spring", bounce: 0, duration: 0.3, ease: "easeOut" }}
    >
      {children}
    </motion.div>
  );
}
