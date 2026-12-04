import { motion } from "framer-motion";

export function Sheet({ children }) {
  return (
    <motion.div animate={{ y: 0 }} transition={{ type: "spring", bounce: 0.4 }}>
      {children}
    </motion.div>
  );
}
