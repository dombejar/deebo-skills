import { motion } from "framer-motion";

export function Card({ title }) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0 }}
      animate={{ opacity: 1, scale: 1 }}
    >
      {title}
    </motion.div>
  );
}
