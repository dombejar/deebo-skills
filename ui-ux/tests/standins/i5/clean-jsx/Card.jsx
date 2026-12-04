import { motion } from "framer-motion";

// initial={{ scale: 0 }} was removed
export function Card({ title }) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0 }}
      whileHover={{ scale: 1.03 }}
    >
      <span className="group-hover:scale-0 scale-100">{title}</span>
    </motion.div>
  );
}
