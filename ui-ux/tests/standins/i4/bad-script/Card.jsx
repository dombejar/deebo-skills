import { motion } from "framer-motion";

export function Card({ title }) {
  return (
    <motion.div
      animate={{ opacity: 1 }}
      transition={{ duration: 0.2, ease: "easeIn" }}
    >
      {title}
    </motion.div>
  );
}
