import { motion } from "framer-motion";

// animate={{ height: 0 }} is no longer used
export function Card({ title }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      whileHover={{ scale: 1.02 }}
      style={{ height: 40, marginTop: 8 }}
    >
      {title}
    </motion.div>
  );
}
