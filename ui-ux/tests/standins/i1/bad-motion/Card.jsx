import { motion } from "framer-motion";

export function Card({ title }) {
  return (
    <motion.div
      initial={{ opacity: 0, marginTop: 20 }}
      animate={{ opacity: 1, marginTop: 0 }}
    >
      {title}
    </motion.div>
  );
}
